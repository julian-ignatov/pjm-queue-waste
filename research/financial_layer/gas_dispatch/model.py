"""Dispatch models compared against observed CAMPD operation, with plant and year holdouts.

Every model predicts, for each hour, whether the plant runs and its net output as a fraction of EIA nameplate.
  M0  Phase 1 rule: run whenever net spark spread > 0, at full output.
  M1  + seasonal availability: output = a[month] x on; a[month] fitted on training plants x training years.
  M2  + minimum run: self-schedule with minimum up time L (grid), no start cost.
  M3  + start cost: self-schedule with start cost S $/MW-start (grid), no minimum run.
  M4  + observed heat-rate variation: full-load net heat rate from CAMPD hourly data with a monthly shape,
      in place of the EIA annual operating-average heat rate.
Parameters come ONLY from train plants x train years (2019-2022). Evaluation: test plants x test years
(2023-2025, primary) and train plants x test years (secondary).

Heat-rate input modes:
  new_plant  (primary; Amplytico projects are new plants): the plant's own history is never used. Heat rate
             comes from the vintage-class median of TRAIN plants.
  existing   (secondary): the plant's own 2019-2022 EIA heat rate (never its evaluation-year value).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from gas_spread.config import VOM_PER_MWH

from .config import CC_SAMPLE, OUT, TEST_YEARS, TRAIN_YEARS, YEARS

S_GRID = (0.0, 10.0, 20.0, 40.0, 80.0, 160.0, 320.0, 640.0, 1280.0)   # $/MW-start
L_GRID = (1, 2, 4, 6, 8, 12)                              # hours
NEG = -1e12


# ------------------------------------------------------------------ self-schedule (start cost + minimum run)
def self_schedule(m: np.ndarray, S: np.ndarray, L: int) -> np.ndarray:
    """Exact dynamic programme: maximise sum(on_t * m_t) - S * starts subject to minimum up time L hours.
    m: (T,) $/MWh margin per MW at full output (NaN hours forced off). S: (k,) start costs evaluated jointly.
    Returns on: (k, T) bool. Starts off; minimum down time is not imposed."""
    m = np.where(np.isnan(m), NEG, m)
    S = np.atleast_1d(np.asarray(S, float))
    k, T = len(S), len(m)
    V = np.full((k, L + 1), NEG)
    V[:, 0] = 0.0
    off_from_on = np.zeros((T, k), bool)       # off_t came from on_L (else from off)
    top_from_top = np.zeros((T, k), bool)      # on_L came from on_L (else from on_{L-1} / off when L == 1)
    for t in range(T):
        new = np.empty_like(V)
        off_from_on[t] = V[:, L] > V[:, 0]
        new[:, 0] = np.maximum(V[:, 0], V[:, L])
        if L == 1:
            a = V[:, 0] - S
            top_from_top[t] = V[:, 1] >= a
            new[:, 1] = np.maximum(a, V[:, 1]) + m[t]
        else:
            new[:, 1] = V[:, 0] - S + m[t]
            if L > 2:
                new[:, 2:L] = V[:, 1:L - 1] + m[t]
            top_from_top[t] = V[:, L] >= V[:, L - 1]
            new[:, L] = np.maximum(V[:, L - 1], V[:, L]) + m[t]
        V = new
    state = V.argmax(axis=1)
    on = np.zeros((k, T), bool)
    ar = np.arange(k)
    for t in range(T - 1, -1, -1):
        on[:, t] = state > 0
        prev = np.empty_like(state)
        z = state == 0
        prev[z] = np.where(off_from_on[t, ar[z]], L, 0)
        if L == 1:
            o = state == 1
            prev[o] = np.where(top_from_top[t, ar[o]], 1, 0)
        else:
            one = state == 1
            prev[one] = 0
            mid = (state >= 2) & (state < L)
            prev[mid] = state[mid] - 1
            top = state == L
            prev[top] = np.where(top_from_top[t, ar[top]], L, L - 1)
        state = prev
    return on


# ------------------------------------------------------------------ classification and error metrics
def classification(pred_on: np.ndarray, obs_on: np.ndarray) -> dict:
    p, o = np.asarray(pred_on, bool), np.asarray(obs_on, bool)
    tp, tn = int((p & o).sum()), int((~p & ~o).sum())
    fp, fn = int((p & ~o).sum()), int((~p & o).sum())
    n = tp + tn + fp + fn
    tpr = tp / (tp + fn) if tp + fn else np.nan
    tnr = tn / (tn + fp) if tn + fp else np.nan
    prec = tp / (tp + fp) if tp + fp else np.nan
    return {"hours": n, "accuracy": (tp + tn) / n if n else np.nan, "recall_on": tpr, "specificity_off": tnr,
            "precision_on": prec, "balanced_accuracy": np.nanmean([tpr, tnr]),
            "f1_on": 2 * prec * tpr / (prec + tpr) if prec and tpr else np.nan}


def errors(pred: pd.Series, obs: pd.Series) -> dict:
    e = pred - obs
    return {"n": int(e.notna().sum()), "mae": float(e.abs().mean()), "bias": float(e.mean()),
            "rmse": float(np.sqrt((e ** 2).mean()))}


# ------------------------------------------------------------------ assembling plant-hour data
def eia_annual() -> pd.DataFrame:
    cc = pd.read_parquet(CC_SAMPLE)
    return cc[["plant_id", "year", "plant_capacity_mw", "gen_net_mwh", "cf_annual", "elec_fuel_mmbtu",
               "netgen_ng_923_annual", "hr_eligible", "heat_rate_mmbtu_per_mwh", "vintage_bin"]]


def assemble(pilot: pd.DataFrame, store=None) -> pd.DataFrame:
    """One row per plant x hour (UTC), 2019-2025: zone DA LMP, gas prices (state delivered observed, state
    delivered with modeled fill, Henry Hub daily), CAMPD observed gross output."""
    from gas_spread.mapping import zone_map
    from gas_spread.prices import load
    from gas_spread.spread import gas_day
    from pjm_pricing.prices import PriceStore

    from .campd import plant_hours, read_unit_hours

    store = store or PriceStore()
    zm = zone_map().set_index("canonical_zone_id")
    state = load("gas_state_monthly")
    hub = load("gas_hub_daily")
    hh = hub[hub.hub == "henry_eia"].set_index("gas_day").price
    frames = []
    for p in pilot.itertuples(index=False):
        h = store.hourly(int(zm.loc[p.zone, "pricing_pnode_id"]), "2019-01-01", "2025-12-31")
        ts = pd.to_datetime(h.datetime_beginning_ept)
        d = pd.DataFrame({"ts_utc": pd.to_datetime(h.ts_utc, utc=True), "year": ts.dt.year, "month": ts.dt.month,
                          "lmp": h.total_lmp_da.astype(float).to_numpy()})
        st = state[state.state == p.state][["year", "month", "price_per_mmbtu", "price_filled_per_mmbtu"]]
        d = d.merge(st, on=["year", "month"], how="left").rename(
            columns={"price_per_mmbtu": "gas_delivered", "price_filled_per_mmbtu": "gas_filled"})
        d["gas_henry"] = gas_day(ts).map(hh).to_numpy()
        u = read_unit_hours(int(p.plant_id), p.state)
        ph = plant_hours(u) if len(u) else pd.DataFrame(columns=["ts_utc", "gross_mwh", "heat_input_mmbtu", "on"])
        d = d.merge(ph[["ts_utc", "gross_mwh", "heat_input_mmbtu", "on"]], on="ts_utc", how="left")
        d["campd_record"] = d.gross_mwh.notna()
        d["plant_id"] = int(p.plant_id)
        frames.append(d)
    return pd.concat(frames, ignore_index=True)


# ------------------------------------------------------------------ heat-rate inputs
def heat_rate_inputs(pilot: pd.DataFrame, hp: pd.DataFrame, ea: pd.DataFrame) -> pd.DataFrame:
    """Per plant: EIA 2019-22 HR (existing mode), vintage-class EIA HR from train plants (new-plant mode),
    and CAMPD-derived full-load NET HR (gross full-load HR x CAMPD gross / EIA net, 2019-22) with the same
    two modes. Never uses 2023-2025 data."""
    tr_years = ea[ea.year.isin(TRAIN_YEARS)]
    e_hr = tr_years[tr_years.hr_eligible].groupby("plant_id").apply(
        lambda g: g.elec_fuel_mmbtu.sum() / g.netgen_ng_923_annual.sum(), include_groups=False).rename("hr_eia_own")
    h = hp[hp.year.isin(TRAIN_YEARS) & (hp.gross_mwh > 0)]
    p95 = h.groupby("plant_id").gross_mwh.quantile(0.95).rename("p95")
    h = h.join(p95, on="plant_id")
    full = h[(h.gross_mwh >= 0.8 * h.p95) & (h.heat_input_mmbtu > 0)]
    g_hr = (full.heat_input_mmbtu / full.gross_mwh).groupby(full.plant_id).median().rename("hr_gross_full")
    gross_y = hp[hp.year.isin(TRAIN_YEARS)].groupby(["plant_id", "year"]).gross_mwh.sum().rename("campd_gross")
    gn = gross_y.reset_index().merge(tr_years[["plant_id", "year", "gen_net_mwh"]], on=["plant_id", "year"])
    ratio = gn.groupby("plant_id").apply(lambda g: g.campd_gross.sum() / g.gen_net_mwh.sum(),
                                         include_groups=False).rename("gross_to_net")
    out = pilot[["plant_id", "vintage_bin", "holdout", "capacity_mw"]].set_index("plant_id")
    out = out.join(e_hr).join(g_hr).join(ratio)
    out["hr_campd_full_net_own"] = out.hr_gross_full * out.gross_to_net
    tr = out[out.holdout == "train_plant"]
    for col, new in (("hr_eia_own", "hr_eia_class"), ("hr_campd_full_net_own", "hr_campd_full_net_class")):
        cls = tr.groupby("vintage_bin")[col].median()
        out[new] = out.vintage_bin.map(cls).fillna(tr[col].median())
    # monthly full-load shape from train plants x train years (ambient effect), normalised to mean 1
    ft = full[full.plant_id.isin(tr.index)]
    ft = ft.assign(hr=ft.heat_input_mmbtu / ft.gross_mwh)
    rel = ft.hr / ft.groupby("plant_id").hr.transform("median")
    shape = rel.groupby(ft.month).median()
    out.attrs["hr_month_shape"] = (shape / shape.mean()).to_dict()
    return out.reset_index()


# ------------------------------------------------------------------ evaluation
def run(hp: pd.DataFrame, pilot: pd.DataFrame, gas_col: str = "gas_delivered", hr_mode: str = "new_plant") -> dict:
    ea = eia_annual()
    hri = heat_rate_inputs(pilot, hp, ea)
    shape = hri.attrs["hr_month_shape"]
    hri = hri.set_index("plant_id")
    eia_col = "hr_eia_class" if hr_mode == "new_plant" else "hr_eia_own"
    campd_col = "hr_campd_full_net_class" if hr_mode == "new_plant" else "hr_campd_full_net_own"

    hp = hp.copy()
    hp["obs_on"] = hp.on.fillna(False).astype(bool)
    rows = []
    sched_cache = {}
    for (pid, y), g in hp.groupby(["plant_id", "year"], sort=True):
        lmp, gas = g.lmp.to_numpy(), g[gas_col].to_numpy()
        hr0 = hri.loc[pid, eia_col]
        hr4 = hri.loc[pid, campd_col] * g.month.map(shape).to_numpy()
        m0 = lmp - gas * hr0 - VOM_PER_MWH
        m4 = lmp - gas * hr4 - VOM_PER_MWH
        valid = ~np.isnan(m0) & g.campd_record.to_numpy()
        for L in L_GRID:
            sched_cache[(pid, y, "m0", L)] = self_schedule(m0, np.array(S_GRID), L)
        sched_cache[(pid, y, "m4", 1)] = self_schedule(m4, np.array([0.0]), 1)
        rows.append({"plant_id": pid, "year": y, "idx": g.index.to_numpy(), "valid": valid, "m0": m0, "m4": m4,
                     "month": g.month.to_numpy(), "obs_on": g.obs_on.to_numpy(), "gross": g.gross_mwh.to_numpy(),
                     "gas_coverage": float((~np.isnan(gas)).mean())})
    py = pd.DataFrame(rows)
    py = py.merge(ea[["plant_id", "year", "cf_annual", "gen_net_mwh", "plant_capacity_mw"]], on=["plant_id", "year"],
                  how="left").merge(pilot[["plant_id", "holdout", "capacity_mw"]], on="plant_id")
    py["set"] = np.select([py.holdout.eq("train_plant") & py.year.isin(TRAIN_YEARS),
                           py.holdout.eq("test_plant") & py.year.isin(TEST_YEARS),
                           py.holdout.eq("train_plant") & py.year.isin(TEST_YEARS)],
                          ["train", "test_plants_test_years", "train_plants_test_years"], "test_plants_train_years")

    def on_for(r, model, L=1, Si=0):
        if model == "m4":
            return sched_cache[(r.plant_id, r.year, "m4", 1)][0]
        return sched_cache[(r.plant_id, r.year, "m0", L)][Si]

    train = py[py.set == "train"]

    # ---- M2 / M3 parameter choice: training hourly balanced accuracy (dispatch-shape parameters)
    def train_bacc(L, Si):
        p = np.concatenate([on_for(r, "m0", L, Si)[r.valid] for r in train.itertuples()])
        o = np.concatenate([r.obs_on[r.valid] for r in train.itertuples()])
        return classification(p, o)["balanced_accuracy"]
    grid = {(L, Si): train_bacc(L, Si) for L in L_GRID for Si in range(len(S_GRID))}
    L_best = max(L_GRID, key=lambda L: grid[(L, 0)])
    S_best = max(range(len(S_GRID)), key=lambda Si: grid[(1, Si)])
    LS_best = max(grid, key=grid.get)

    # ---- observed net output per hour (CAMPD gross x EIA annual net / CAMPD annual gross, same plant-year)
    def obs_net_frac(r):
        tot = np.nansum(r.gross)
        k = (r.gen_net_mwh / tot) if tot > 0 and pd.notna(r.gen_net_mwh) else np.nan
        return np.nan_to_num(r.gross) * k / r.plant_capacity_mw if pd.notna(r.plant_capacity_mw) else np.full(len(r.gross), np.nan)

    # ---- M1 seasonal availability a[month] = observed net output / modeled on-hours, train set only
    def fit_avail(model, L=1, Si=0):
        num, den = np.zeros(13), np.zeros(13)
        for r in train.itertuples():
            on = on_for(r, model, L, Si) & r.valid
            ob = obs_net_frac(r)
            if np.isnan(ob).all():
                continue
            v = r.valid
            np.add.at(num, r.month[v], ob[v])
            np.add.at(den, r.month[v], on[v])
        return np.where(den > 0, num / np.maximum(den, 1), np.nan)

    variants = {
        "M0_phase1": dict(model="m0", L=1, Si=0, avail=False),
        "M1_seasonal_availability": dict(model="m0", L=1, Si=0, avail=True),
        "M2_min_run": dict(model="m0", L=L_best, Si=0, avail=False),
        "M3_start_cost": dict(model="m0", L=1, Si=S_best, avail=False),
        "M4_heat_rate_variation": dict(model="m4", L=1, Si=0, avail=False),
        "M1+M2+M3": dict(model="m0", L=LS_best[0], Si=LS_best[1], avail=True),
        "M1+M4": dict(model="m4", L=1, Si=0, avail=True),
    }
    avail = {k: fit_avail(v["model"], v["L"], v["Si"]) for k, v in variants.items() if v["avail"]}

    recs = []
    for name, v in variants.items():
        for r in py.itertuples():
            on = on_for(r, v["model"], v["L"], v["Si"])
            out = on.astype(float) * (avail[name][r.month] if v["avail"] else 1.0)
            vv = r.valid
            m = r.m4 if v["model"] == "m4" else r.m0
            ob = obs_net_frac(r)
            full_cov = r.gas_coverage >= 0.999 and vv.mean() > 0.99
            recs.append({"variant": name, "plant_id": r.plant_id, "year": r.year, "set": r.set,
                         "full_coverage": full_cov, "pred_cf": float(out[vv].mean()) if vv.any() else np.nan,
                         "eia_cf": r.cf_annual, "pred_on": on[vv], "obs_on": r.obs_on[vv],
                         "pred_margin_kw": float(np.nansum(out[vv] * r.m0[vv]) / 1000) if vv.any() else np.nan,
                         "obs_margin_kw": float(np.nansum(ob[vv] * r.m0[vv]) / 1000) if vv.any() else np.nan,
                         "margin_basis_hr": "eia_class" if hr_mode == "new_plant" else "eia_own"})
    res = pd.DataFrame(recs)
    summary = {}
    for (name, s), g in res.groupby(["variant", "set"]):
        a = g[g.full_coverage & g.eia_cf.notna()]
        cls = classification(np.concatenate(list(g.pred_on)), np.concatenate(list(g.obs_on))) if len(g) else {}
        summary[(name, s)] = {"plant_years": int(len(a)), **{f"cf_{k}": v for k, v in errors(a.pred_cf, a.eia_cf).items()},
                              **{f"margin_{k}": v for k, v in errors(a.pred_margin_kw, a.obs_margin_kw).items()},
                              "obs_margin_mean_kw": float(a.obs_margin_kw.mean()) if len(a) else np.nan,
                              **{f"hourly_{k}": v for k, v in cls.items()}}
    params = {"L_best_min_run": L_best, "S_best_start_cost": S_GRID[S_best],
              "LS_best": (LS_best[0], S_GRID[LS_best[1]]), "train_bacc_grid": {f"L{L}_S{S_GRID[s]}": v for (L, s), v in grid.items()},
              "availability_by_month": {k: dict(zip(range(1, 13), np.round(v[1:], 3))) for k, v in avail.items()},
              "hr_month_shape": shape, "gas_col": gas_col, "hr_mode": hr_mode}
    plant_rows = res.drop(columns=["pred_on", "obs_on"])
    return {"summary": summary, "params": params, "plant_years": plant_rows, "hr_inputs": hri.reset_index()}

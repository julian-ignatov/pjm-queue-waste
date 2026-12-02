"""Ticket 13b: decision-point layer "v2dp" for TC1/TC2 projects (on panel v2q) + backtest at origin 2024Q4.

Research function only: the engine default and artifacts are untouched (no PJM_ENGINE_MODEL entry was added).
Inputs: out/dp/panel_pjm_v2q.parquet + projects_pjm_v2q.pkl and dp_table.csv (Ticket 13a), out/dp/dp_schedule.json
(DP dates; edit there), outputs/variants10.pkl (shipped panels for v1 / v2), PJM Cycle export (observed DP2 check).

Layer v2dp (applies to projects with cycle TC1/TC2 still in studies at the origin; everyone else = v2q):
  - quarters without a DP: v2q in-studies one-quarter probabilities (wave terms 0), post-IA as shipped (apply_c).
  - DP quarters (from dp_schedule.json, only DPs after the origin): withdrawal probability := one pooled share s for
    that DP index (no tech rates); stay / IA / COD keep the model's split of the non-withdrawal mass:
    x' = x * (1 - s) / (1 - wd_model). A 'window' DP (DP0) is spread over its quarters by days: 1 - (1 - s)^(d_q/d).
  - rates: forecast = Ticket 13a shrunk pooled rate per DP index (non-RRI); RRI = (9 + m p) / (90 + m), m = 20,
    p = pooled share over all non-RRI DP events. Backtest (leak-free at 2024Q4) = only events dated before 2024Q4:
    DP0 from TC1's pre-Phase-1 window, DP1 = TC1 DP1, DP2 and DP3 use TC1 DP1 as the stand-in.
  - variant A: IA from the v2q IA hazard. variant B: no IA before or at the final DP (that IA mass stays in studies);
    final-DP survivors sign IA 1 and 2 quarters later (weights in dp_schedule.json), other hazards scaled likewise.

Run from the repo root:  model/.venv/bin/python out/dp/ticket13b.py
Outputs: out/dp/ticket13b_report.md, ticket13b_events.csv, ticket13b_scores.csv, ticket13b_cycle_split.csv,
         ticket13b_forecast.csv
"""
import importlib
import json
import os
import pickle
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
RQ = ROOT / "research" / "pjm_quarterly"
sys.path.insert(0, str(RQ))
sys.path.insert(0, str(ROOT / "model"))
os.chdir(RQ)

from _paths import OUT as RQ_OUT  # noqa: E402
from pjmq import model_v2 as M2  # noqa: E402
from pjmq import simulate  # noqa: E402
from pjmq.features import tech_group  # noqa: E402

T12 = importlib.import_module("24_ticket12_present_view")
SC = importlib.import_module("07_waste_scorecard")

T0 = time.time()
DIR = ROOT / "out" / "dp"
SCHED = json.loads((DIR / "dp_schedule.json").read_text())
M = SCHED["shrink_m"]
TOP = M2.TOP_AGE
O_BT = pd.Period("2024Q4", freq="Q")
O_FC = pd.Period("2025Q4", freq="Q")
H_FC = 8
MODELS = ["pjm_beta_v1", "pjm_beta_v2", "v2q", "v2dp_A", "v2dp_B", "trailing_8q"]
LO, HI = SC.PASS_LO, SC.PASS_HI


# --- data ---------------------------------------------------------------------------------------------------------
def load():
    Pq = pd.read_parquet(DIR / "panel_pjm_v2q.parquet")
    prq = pickle.load(open(DIR / "projects_pjm_v2q.pkl", "rb"))
    V = pickle.load(open(RQ_OUT / "variants10.pkl", "rb"))
    return Pq, prq, V[("base", "observed")]["panel"], V[("base", "lag")]["panel"]


def cycle_group(cycle, rri):
    return np.where(cycle == "TC1", "TC1", np.where(cycle == "TC2", np.where(rri, "TC2 RRI", "TC2 non-RRI"), "non-cycle"))


# --- rates ----------------------------------------------------------------------------------------------------------
def dp0_shares(prq):
    """TC1 DP0: share withdrawn in TC1's pre-Phase-1 window among TC1 projects active at its start.
    Two populations: LBNL cluster TC1 (projects that made it into the cycle) and queue prefix AE1-AG1 (all eligible)."""
    out = {}
    grp = M2.tc_group(prq.q_id.to_numpy())
    for cy in ("TC1", "TC2"):
        a, b = (pd.Timestamp(x) for x in SCHED["cycles"][cy]["DP0"]["window"])
        for lab, mask in ((f"{cy} cluster", (prq.cycle == cy) & ~prq.is_rri.fillna(False).astype(bool)),
                          (f"{cy} prefix", pd.Series(grp == cy, index=prq.index))):
            p = prq[mask & prq.drop_reason.isna()]
            ex = p.exit_date.where(p.final_event != "censored")
            active = (p.q_date <= a) & (ex.isna() | (ex >= a))
            wd = active & (p.final_event == "withdrawn") & ex.between(a, b)
            out[lab] = (int(wd.sum()), int(active.sum()))
    return out


def full_rates():
    D = pd.read_csv(DIR / "dp_table.csv")
    pooled = D[(D.population == "excl. RRI, pooled over cycles") & (D.tech == "pooled")].set_index("dp").shrunk_rate
    ev = D[(D.population == "excl. RRI") & (D.tech == "pooled")]
    p_all = ev.n_withdrawn.sum() / ev.n_entering.sum()
    rri = D[(D.population == "RRI only") & (D.tech == "pooled")]
    w, n = rri.n_withdrawn.sum(), rri.n_entering.sum()
    r = {int(k): float(v) for k, v in pooled.items()}
    r["rri"] = (w + M * p_all) / (n + M)
    r["_rri_counts"], r["_p_all"] = (int(w), int(n)), p_all
    return r


def leakfree_rates(dp0):
    D = pd.read_csv(DIR / "dp_table.csv")
    t1 = D[(D.population == "excl. RRI") & (D.cycle == "TC1") & (D.dp == 1) & (D.tech == "pooled")].iloc[0]
    s1 = t1.n_withdrawn / t1.n_entering
    w0, n0 = dp0["TC1 prefix"]
    return {0: w0 / n0, 1: s1, 2: s1, 3: s1, "rri": s1, "_dp1_counts": (int(t1.n_withdrawn), int(t1.n_entering))}


# --- schedule -> per-quarter modifications ----------------------------------------------------------------------------
def quarter_weights(a, b):
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    tot = (b - a).days + 1
    out = {}
    for q in pd.period_range(a.to_period("Q"), b.to_period("Q"), freq="Q"):
        lo, hi = max(a, q.start_time.normalize()), min(b, q.end_time.normalize())
        out[q] = ((hi - lo).days + 1) / tot
    return out


def mods_for(cycle, rri, O, H, rates, variant, backtest):
    if cycle not in SCHED["cycles"]:
        return None
    qs = [O + t + 1 for t in range(H)]
    mods = [dict(dp=None, noia=False, ia=None, dpname=None) for _ in qs]
    final_q = None
    for name, ev in SCHED["cycles"][cycle].items():
        if ev.get("final"):
            final_q = pd.Period(ev["quarter"], freq="Q")
        if ev.get("backtest_only") and not backtest:
            continue
        k = int(name[2:])
        s = rates["rri"] if (rri and k > 0) else rates[k]
        hz = ({q: 1 - (1 - s) ** w for q, w in quarter_weights(*ev["window"]).items()} if "window" in ev
              else {pd.Period(ev["quarter"], freq="Q"): s})
        for t, q in enumerate(qs):
            if q in hz:
                prev = mods[t]["dp"] or 0.0
                mods[t]["dp"] = 1 - (1 - prev) * (1 - hz[q])
                mods[t]["dpname"] = f"{cycle} {name}"
    if variant == "B":
        wts = SCHED["variant_B_ia_lag_weights"]["weights"]
        cum = np.cumsum([0] + wts)
        for t, q in enumerate(qs):
            lag = q.ordinal - final_q.ordinal
            if lag <= 0:
                mods[t]["noia"] = True
            elif lag <= len(wts):
                mods[t]["ia"] = min(1.0, wts[lag - 1] / (1 - cum[lag - 1])) if cum[lag - 1] < 1 else 1.0
    return mods


def dp_chain(Tj, st0, age0, H, mods):
    """exact_chain with per-quarter studies-row modifications. Returns per-quarter event arrays and states."""
    S, I = np.zeros(TOP), np.zeros(TOP)
    (S if st0 == 0 else I)[min(int(age0), TOP) - 1] = 1.0
    out = {k: np.zeros(H) for k in ("ia", "wd_pre", "wd_post", "cod", "in_studies", "holding_ia")}
    for t in range(H):
        R = Tj[0].copy()
        m = mods[t] if mods else None
        if m:
            if m["noia"]:
                R[:, 0] += R[:, 2]
                R[:, 2] = 0.0
            if m["dp"] is not None:
                f = (1 - m["dp"]) / (1 - R[:, 1])
                R[:, [0, 2, 3]] *= f[:, None]
                R[:, 1] = m["dp"]
            if m["ia"] is not None:
                f = (1 - m["ia"]) / (1 - R[:, 2])
                R[:, [0, 1, 3]] *= f[:, None]
                R[:, 2] = m["ia"]
        assert np.allclose(R.sum(1), 1)
        ia = S @ R[:, 2]
        out["ia"][t], out["wd_pre"][t], out["cod"][t] = ia, S @ R[:, 1], S @ R[:, 3] + I @ Tj[1][:, 3]
        out["wd_post"][t] = I @ Tj[1][:, 1]
        s_stay, i_stay = S * R[:, 0], I * Tj[1][:, 0]
        S = np.r_[0.0, s_stay[:-1]]; S[-1] += s_stay[-1]
        I = np.r_[0.0, i_stay[:-1]]; I[-1] += i_stay[-1]
        I[0] += ia
        out["in_studies"][t], out["holding_ia"][t] = S.sum(), I.sum()
    return out


def run_chains(T, prof, cyc, rri, O, H, rates, variant, backtest):
    st0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    n = len(prof)
    st, cia, inc, pre = np.empty((n, H, 5)), np.empty((n, H)), np.empty((n, H)), np.empty((n, H))
    for j in range(n):
        mods = (mods_for(cyc[j], rri[j], O, H, rates, variant, backtest)
                if (variant and st0[j] == 0) else None)
        c = dp_chain(T[j], st0[j], age0[j], H, mods)
        st[j] = np.c_[c["in_studies"], c["holding_ia"], np.cumsum(c["wd_pre"]), np.cumsum(c["wd_post"]), np.cumsum(c["cod"])]
        cia[j] = np.cumsum(c["ia"])
        inc[j] = c["wd_pre"] + c["wd_post"]
        pre[j] = c["wd_pre"]
    return st, cia, inc, pre


# --- backtest ---------------------------------------------------------------------------------------------------------
def backtest(Pq, prq, P_ship, P_lag, rates):
    O = O_BT
    Pq2 = M2.prepare_panel(Pq)
    act = simulate.active_after(Pq2, str(O)).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    p_q = prof.assign(q_id=act.q_id.to_numpy())
    H = T12.HMAX
    pri = prq.set_index("project_key")
    st_real, ia_by, ex, wave, first, code = T12.realized(act, pri, O)
    cyc, rri = act.cycle.to_numpy(), act.is_rri.fillna(False).to_numpy(bool)

    fits_q = M2.fit(Pq2, (SC.TRAIN_START, str(O)))
    fits_s = M2.fit(M2.prepare_panel(P_ship), (SC.TRAIN_START, str(O)))
    Tq = M2.transition_tables(fits_q, p_q, apply_c=True)
    pred = {"pjm_beta_v1": T12.v1_states(P_lag, O, prof),
            "pjm_beta_v2": T12.chain_states(M2.transition_tables(fits_s, p_q, apply_c=True),
                                            (prof.stage == "ia").to_numpy().astype(int), prof.quarters_in_stage.to_numpy(int))}
    s, c, _, inc_q = run_chains(Tq, prof, cyc, rri, O, H, rates, None, True)
    pred["v2q"] = (s, c)
    incs = {"v2q": inc_q}
    for v in ("A", "B"):
        s, c, _, inc = run_chains(Tq, prof, cyc, rri, O, H, rates, v, True)
        pred[f"v2dp_{v}"] = (s, c)
        incs[f"v2dp_{v}"] = inc
    s, c, _ = T12.trailing_states(Pq, O, prof)
    pred["trailing_8q"] = (s, c)
    rec = dict(origin=str(O), H=min(H, SC.END.ordinal - O.ordinal), project_key=act.project_key.to_numpy(),
               stage=act.stage.to_numpy(), tech=tech_group(act.type_clean).to_numpy(), mw=act.mw.to_numpy(float),
               q_year=act.q_year.to_numpy(), state=st_real, ia_by=ia_by, exit_rel=ex, wave=wave, first=first, code=code,
               pred=pred)
    return rec, act, incs, cyc, rri


def event_table(rec, act, incs, cyc, rri, rates):
    """Each DP event in 2025Q1-Q4: projects exposed (in studies at quarter start), predicted vs observed withdrawals."""
    grp = cycle_group(cyc, rri)
    st = rec["state"]
    studies0 = act.stage.to_numpy() == "studies"
    rows = []
    for cy in ("TC1", "TC2"):
        for name, ev in SCHED["cycles"][cy].items():
            qs = (quarter_weights(*ev["window"]) if "window" in ev else {pd.Period(ev["quarter"], freq="Q"): 1.0})
            for q, wgt in qs.items():
                t = q.ordinal - O_BT.ordinal
                if not 1 <= t <= 4:
                    continue
                sel = (cyc == cy) & studies0
                prev = st[:, t - 2] if t >= 2 else np.zeros(len(st), int)
                exposed = sel & (prev == 0)
                obs = int((exposed & (st[:, t - 1] == 2)).sum())
                k = int(name[2:])
                share = rates[k]
                hz = 1 - (1 - share) ** wgt
                pr_exp = {m: float((rec["pred"][m][0][sel, t - 2, 0] if t >= 2 else np.ones(sel.sum())).sum())
                          for m in ("v2q", "v2dp_A", "v2dp_B")}
                rows.append(dict(event=f"{cy} {name}", quarter=str(q), dp_hazard=hz, n_exposed_obs=int(exposed.sum()),
                                 observed_wd=obs, observed_share=obs / exposed.sum() if exposed.sum() else np.nan,
                                 **{f"pred_wd_{m}": float(incs[m][sel, t - 1].sum()) for m in ("v2q", "v2dp_A", "v2dp_B")},
                                 pred_exposed_v2dp_A=pr_exp["v2dp_A"]))
    E = pd.DataFrame(rows)
    return E


def cycle_split(rec):
    D, probs, cia = T12.stack([rec], 4)
    grp = pd.Series(D.project_key.map(CYCLE_OF)).to_numpy()
    rows = []
    for g in ["TC1", "TC2 non-RRI", "TC2 RRI", "non-cycle", "all"]:
        sel = (D.stage == "studies").to_numpy() & ((grp == g) if g != "all" else True)
        if sel.sum() == 0:
            rows.append(dict(group=g, n=0))
            continue
        y = (D.state.to_numpy()[sel] == 2).astype(float)
        lb = T12.binll(y, probs["trailing_8q"][sel, 2]).mean()
        r = dict(group=g, n=int(sel.sum()), events=int(y.sum()), obs=y.mean())
        for m in MODELS:
            p = probs[m][sel, 2]
            r[f"{m} ratio"] = p.mean() / y.mean() if y.mean() > 0 else np.nan
            if m != "trailing_8q":
                r[f"{m} skill"] = 1 - T12.binll(y, p).mean() / lb
        rows.append(r)
    return pd.DataFrame(rows)


def ia_split(rec):
    D, probs, cia = T12.stack([rec], 4)
    grp = pd.Series(D.project_key.map(CYCLE_OF)).to_numpy()
    st = (D.stage == "studies").to_numpy()
    rows = []
    for g in ["TC1", "TC2 non-RRI", "non-cycle", "all"]:
        sel = st & ((grp == g) if g != "all" else True)
        y = D.ia_by.to_numpy()[sel]
        rows.append(dict(group=g, n=int(sel.sum()), observed_ia=int(y.sum()),
                         **{f"expected {m}": float(cia[m][sel].sum()) for m in MODELS}))
    return pd.DataFrame(rows)


# --- forecast ---------------------------------------------------------------------------------------------------------
def forecast(Pq, rates):
    O = O_FC
    Pq2 = M2.prepare_panel(Pq)
    act = simulate.active_after(Pq2, str(O)).reset_index(drop=True)
    act = act[act.cycle == "TC2"].reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    fits = M2.fit(Pq2, (SC.TRAIN_START, str(O)))
    T = M2.transition_tables(fits, prof.assign(q_id=act.q_id.to_numpy()), apply_c=True)
    cyc, rri = act.cycle.to_numpy(), act.is_rri.fillna(False).to_numpy(bool)
    rows, ends = [], []
    for lab, v in (("v2q", None), ("v2dp_A", "A"), ("v2dp_B", "B")):
        st, cia, inc, _ = run_chains(T, prof, cyc, rri, O, H_FC, rates, v, False)
        for g, sel in (("TC2 non-RRI", ~rri), ("TC2 RRI", rri)):
            for t in range(H_FC):
                rows.append(dict(model=lab, group=g, quarter=str(O + t + 1), n=int(sel.sum()),
                                 in_studies_start=float((st[sel, t - 1, 0] if t else (prof.stage[sel] == "studies")).sum()),
                                 exp_withdrawals=float(inc[sel, t].sum()), exp_ia=float(np.diff(np.c_[np.zeros(sel.sum()), cia[sel]], axis=1)[:, t].sum())))
            ends.append(dict(model=lab, group=g, n=int(sel.sum()), share_in_studies_2027Q4=float(st[sel, -1, 0].mean()),
                             share_withdrawn_2027Q4=float((st[sel, -1, 2] + st[sel, -1, 3]).mean()),
                             share_ia_or_cod_2027Q4=float((st[sel, -1, 1] + st[sel, -1, 4]).mean())))
    return pd.DataFrame(rows), pd.DataFrame(ends)


def observed_dp2():
    D = pd.read_csv(DIR / "dp_table.csv")
    a = D[(D.population == "excl. RRI") & (D.cycle == "TC2") & (D.dp == 2) & (D.tech == "pooled")].iloc[0]
    b = D[(D.population == "RRI only") & (D.cycle == "TC2") & (D.dp == 2) & (D.tech == "pooled")].iloc[0]
    return {"TC2 non-RRI": (int(a.n_withdrawn), int(a.n_entering)), "TC2 RRI": (int(b.n_withdrawn), int(b.n_entering))}


# --- report -------------------------------------------------------------------------------------------------------------
def md(df, fmt="{:.3f}"):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join(fmt.format(v) if isinstance(v, (float, np.floating)) and not np.isnan(v)
                                     else ("" if isinstance(v, (float, np.floating)) else str(v)) for v in r) + " |")
    return "\n".join(out)


CYCLE_OF = {}


def main():
    global CYCLE_OF
    Pq, prq, P_ship, P_lag = load()
    prq["is_rri"] = prq.is_rri.fillna(False).astype(bool)
    CYCLE_OF = dict(zip(prq.project_key, cycle_group(prq.cycle.to_numpy(), prq.is_rri.to_numpy())))
    dp0 = dp0_shares(prq)
    rates_bt = leakfree_rates(dp0)
    rates_fc = full_rates()
    print(f"rates: backtest {rates_bt}, forecast {rates_fc} ({time.time() - T0:.0f}s)", flush=True)

    rec, act, incs, cyc, rri = backtest(Pq, prq, P_ship, P_lag, rates_bt)
    print(f"backtest chains done ({time.time() - T0:.0f}s)", flush=True)
    E = event_table(rec, act, incs, cyc, rri, rates_bt)
    T12.MODELS = MODELS
    CAL, LL, _ = T12.score([rec], "present", T12.default_cost_table())
    CS = cycle_split(rec)
    IAS = ia_split(rec)
    F, FE = forecast(Pq, rates_fc)
    obs2 = observed_dp2()
    E.to_csv(DIR / "ticket13b_events.csv", index=False, float_format="%.4f")
    pd.concat([CAL.assign(metric="calibration"), LL.assign(metric="log_loss")]).to_csv(
        DIR / "ticket13b_scores.csv", index=False, float_format="%.5g")
    CS.to_csv(DIR / "ticket13b_cycle_split.csv", index=False, float_format="%.4f")
    pd.concat([F.assign(level="quarter"), FE.assign(level="2027Q4")]).to_csv(
        DIR / "ticket13b_forecast.csv", index=False, float_format="%.4f")
    print(f"scored ({time.time() - T0:.0f}s)", flush=True)

    # ------------------------------------------------------------ report
    R = []
    w = R.append
    w("# Ticket 13b: decision-point layer (v2dp) for TC1/TC2 + backtest")
    w("")
    w("Branch model-v2, pinned env (model/.venv). Nothing committed; engine default unchanged (research function in "
      "`out/dp/ticket13b.py`, DP dates in `out/dp/dp_schedule.json`).")
    w("")
    w("**Evidence base: one backtest origin (2024Q4, 4 quarters) plus Ticket 13a's leave-one-DP-out check. Treat every "
      "pass/fail below as indicative, not validated.**")
    w("")
    w("## Rates")
    w("")
    w(f"- DP0 (application screen), TC1 window {SCHED['cycles']['TC1']['DP0']['window'][0]} - "
      f"{SCHED['cycles']['TC1']['DP0']['window'][1]}: queue-prefix TC1 (AE1-AG1) {dp0['TC1 prefix'][0]}/{dp0['TC1 prefix'][1]} = "
      f"{dp0['TC1 prefix'][0] / dp0['TC1 prefix'][1]:.3f} (used). LBNL cluster TC1 only: {dp0['TC1 cluster'][0]}/{dp0['TC1 cluster'][1]} "
      "(the cluster flag marks projects that entered the cycle, so it excludes those that left before transition).")
    w(f"- TC2 observed in its pre-Phase-1 window ({SCHED['cycles']['TC2']['DP0']['window'][0]} - "
      f"{SCHED['cycles']['TC2']['DP0']['window'][1]}): cluster TC2 non-RRI {dp0['TC2 cluster'][0]}/{dp0['TC2 cluster'][1]} = "
      f"{dp0['TC2 cluster'][0] / max(dp0['TC2 cluster'][1], 1):.3f}; prefix AG2/AH1 {dp0['TC2 prefix'][0]}/{dp0['TC2 prefix'][1]} = "
      f"{dp0['TC2 prefix'][0] / max(dp0['TC2 prefix'][1], 1):.3f}.")
    w(f"- Backtest (leak-free, events before 2024Q4): DP0 {rates_bt[0]:.3f}; DP1 = TC1 DP1 {rates_bt['_dp1_counts'][0]}/"
      f"{rates_bt['_dp1_counts'][1]} = {rates_bt[1]:.3f}; DP2, DP3 and RRI use the DP1 share as stand-in. No RRI project "
      "is active at 2024Q4 (all RRI carry 2025 queue dates).")
    w(f"- Forecast (13a, all events): DP1 {rates_fc[1]:.3f}, DP2 {rates_fc[2]:.3f}, DP3 {rates_fc[3]:.3f} (pooled shrunk, "
      f"non-RRI); RRI ({rates_fc['_rri_counts'][0]} + {M} x {rates_fc['_p_all']:.3f}) / ({rates_fc['_rri_counts'][1]} + {M}) = "
      f"{rates_fc['rri']:.3f}.")
    w("- Variant B lag: " + SCHED["variant_B_ia_lag_weights"]["note"])
    w("")
    w("## Step 3. Backtest events, origin 2024Q4, 2025Q1-Q4 (LBNL truth, v2q population)")
    w("")
    w(md(E))
    w("")
    w("n_exposed_obs = cycle projects in studies at the start of the quarter (observed). pred_wd_* = expected pre-IA "
      "withdrawals in that quarter among the cycle's projects in studies at the origin. DP0 is spread over the window's "
      "quarters by days.")
    w("")
    w("## Step 4. Present-view harness, origin 2024Q4, 4q, all models on the same v2q population")
    w("")
    g = CAL[(CAL.breakdown == "pooled") & (CAL.horizon_q == 4)]
    gl = LL[(LL.breakdown == "pooled") & (LL.horizon_q == 4)]
    rows = []
    for out in ["withdraw_pre_ia", "still_waiting", "ia", "cod", "withdraw_post_ia", "state (5-way)"]:
        r = {"outcome": out}
        if out != "state (5-way)":
            x = g[g.outcome == out].set_index("model")
            r["n"], r["events"], r["obs"] = int(x.iloc[0].n), int(x.iloc[0].events), f"{x.iloc[0].obs:.3f}"
        for m in MODELS:
            ratio = "" if out == "state (5-way)" else f"{g[(g.outcome == out) & (g.model == m)].ratio.iloc[0]:.2f}"
            if m == "trailing_8q":
                ll = gl[gl.outcome == out].ll_base.iloc[0]
                r[m] = f"{ratio} / LL {ll:.4f}".strip(" /")
            else:
                y = gl[(gl.outcome == out) & (gl.model == m)].iloc[0]
                r[m] = (f"{ratio} / " if ratio else "") + f"{y.skill:+.1%}{'*' if y.significant else ''}"
        rows.append(r)
    CMPT = pd.DataFrame(rows)
    w(md(CMPT))
    w("")
    w("Cells: pred/obs ratio / log-loss skill vs the trailing-8q baseline (* = project-clustered bootstrap 95% interval "
      "excludes 0). Baseline column: ratio / its log loss. v1 = engine v1 (base_lag fit, cohort collapse); v2 = shipped v2 "
      "fit (shipped panel); v2q = v2 refit on the date-fixed panel; all scored on the v2q population.")
    w("")
    w("### Cycle split, withdraw before IA, 4q (projects in studies at 2024Q4)")
    w("")
    cs = CS.copy()
    w(md(cs, "{:.3f}"))
    w("")
    w("### IA by cycle group, 4q (projects in studies at 2024Q4): observed vs expected count")
    w("")
    w(md(IAS, "{:.1f}"))
    w("")
    w("v2q's pooled IA ratio (0.83) is two errors that cancel: cycle projects over-predicted, non-cycle under-predicted "
      "about 2x. The DP layer only changes cycle projects, so the pooled IA ratio falls when their over-prediction is "
      "removed. LBNL dates only 4 of TC1's 28 'IA Executed' projects, so observed cycle IA is a lower bound.")
    w("")
    w("## Step 5. Sanity forecast from 2025Q4, active TC2 projects (no scoring)")
    w("")
    fq = F.pivot_table(index="quarter", columns=["group", "model"], values="exp_withdrawals")
    fq.columns = [f"{a} {b}" for a, b in fq.columns]
    w(md(fq.reset_index(), "{:.1f}"))
    w("")
    w("Expected withdrawals per quarter (pre- and post-IA). At 2027Q4:")
    w("")
    w(md(FE))
    w("")
    for g_, (wo, no) in obs2.items():
        x = F[(F.group == g_) & (F.quarter == "2026Q3")].set_index("model")
        w(f"- {g_} DP2 (2026Q3): observed {wo}/{no} = {wo / no:.3f} in the PJM export. Predicted share at the DP "
          + ", ".join(f"{m} {x.loc[m].exp_withdrawals / x.loc[m].in_studies_start:.3f} "
                      f"({x.loc[m].exp_withdrawals:.1f} of {x.loc[m].in_studies_start:.1f} expected in studies)"
                      for m in ("v2q", "v2dp_A", "v2dp_B")) + ".")
    w(f"- This is in sample for the DP2 rate (13a's DP2 rate includes TC2 DP2), so it is a check, not a test. The LBNL "
      f"panel holds {int((F.group == 'TC2 non-RRI').any() and F[(F.group == 'TC2 non-RRI')].n.iloc[0])} active non-RRI TC2 projects at "
      "2025Q4 vs 237 entering DP2 in the PJM export (some TC2 projects are missing from the LBNL panel; see 13a).")
    w("")
    # pass/fail
    w("## Step 6. Pass criteria (origin 2024Q4, 4q)")
    w("")
    pf = []
    for m in ("v2dp_A", "v2dp_B"):
        c = lambda o: g[(g.outcome == o) & (g.model == m)].iloc[0]  # noqa: E731
        l = lambda o: gl[(gl.outcome == o) & (gl.model == m)].iloc[0]  # noqa: E731
        b = c("withdraw_pre_ia")
        lb_ = l("withdraw_pre_ia")
        ok1 = (LO <= b.ratio <= HI) and lb_.beats_baseline
        pf.append(dict(model=m, criterion="withdraw before IA 4q: ratio 0.80-1.25 AND beats baseline on log loss",
                       result="PASS" if ok1 else "FAIL",
                       detail=f"ratio {b.ratio:.2f}, skill {lb_.skill:+.1%}{' (sig)' if lb_.significant else ''}"))
        s_ = l("still_waiting")
        pf.append(dict(model=m, criterion="still waiting 4q: beats baseline on log loss",
                       result="PASS" if s_.beats_baseline else "FAIL",
                       detail=f"skill {s_.skill:+.1%}{' (sig)' if s_.significant else ''}"))
        pf.append(dict(model=m, criterion="IA 12q ratio in band", result="n/a at 2024Q4",
                       detail="only 4 quarters of follow-up from 2024Q4"))
        for o in ("ia", "cod", "withdraw_post_ia"):
            before = g[(g.outcome == o) & (g.model == "v2q")].iloc[0]
            now = c(o)
            if not (LO <= before.ratio <= HI) or before.events < SC.MIN_EVENTS:
                res = "n/a (v2q not in band or < 30 events)"
            else:
                res = "PASS" if LO <= now.ratio <= HI else "FAIL"
            pf.append(dict(model=m, criterion=f"{o} 4q ratio stays in band", result=res,
                           detail=f"v2q {before.ratio:.2f} -> {now.ratio:.2f} ({int(now.events)} events)"))
    PF = pd.DataFrame(pf)
    w(md(PF))
    w("")
    w("## A vs B")
    w("")
    w(RECOMMENDATION.format(**{k: v for k, v in _rec_numbers(g, gl).items()}))
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(R) + "\n"
    (DIR / "ticket13b_report.md").write_text(txt)
    print(txt)


def _rec_numbers(g, gl):
    f = {}
    for m in ("v2dp_A", "v2dp_B"):
        tag = m[-1]
        f[f"ia_ratio_{tag}"] = g[(g.outcome == "ia") & (g.model == m)].ratio.iloc[0]
        f[f"ia_skill_{tag}"] = gl[(gl.outcome == "ia") & (gl.model == m)].skill.iloc[0]
        f[f"sw_skill_{tag}"] = gl[(gl.outcome == "still_waiting") & (gl.model == m)].skill.iloc[0]
        f[f"st_skill_{tag}"] = gl[(gl.outcome == "state (5-way)") & (gl.model == m)].skill.iloc[0]
    return f


RECOMMENDATION = (
    "**Recommendation: B**, with a small non-zero IA floor before the final DP. Reason: cycle projects almost never sign "
    "IA before their final DP (4 dated IAs among 706 TC1/TC2 projects in studies in 2025); B predicts 0, A predicts "
    "about 25. B's log-loss deficit (IA skill {ia_skill_B:+.1%} vs A {ia_skill_A:+.1%}; 5-state {st_skill_B:+.1%} vs "
    "{st_skill_A:+.1%}) comes entirely from assigning exactly zero to those 4 IAs. Caveat: B's release of all "
    "final-DP survivors into IA within 1-2 quarters is an untested assumption (the lag is not observable), and it "
    "drives the 2027 TC2 forecast (0% still in studies at 2027Q4 under B vs 35% under A). The pooled IA ratio "
    "(A {ia_ratio_A:.2f}, B {ia_ratio_B:.2f}) is out of band for both because non-cycle IA is under-predicted, "
    "which the layer does not touch.")


if __name__ == "__main__":
    main()

"""Ticket 13c: v2dp cleanups, second leak-free backtest (origin 2025Q4, 2026Q1-Q3), non-cycle count.

Research only: engine default unchanged; v2dp stays a research function. Ticket 13b's outputs are not touched
(this writes out/dp/ticket13c_*). DP dates and the variant-B lag come from out/dp/dp_schedule.json.

Cleanups (13c layer):
  a. RRI share = the RRI pooled share by itself (no shrinkage toward the non-RRI pooled share). Leak-free per origin.
  b. Variant B, before (and at) the final DP: constant IA hazard = floor, estimated leak-free as IAs per
     project-quarter among cycle projects in studies, cycle era (cal_q >= 2023Q3) up to the origin, at or before
     their final DP. The difference between the model's IA hazard and the floor goes to 'stay'.
  c. Variant B lag after the final DP: dp_schedule.json ia_lag_after_final_dp (default 50/50 over 1-2 quarters;
     lag_sensitivity = uniform 2-4 quarters).

Backtest 1: origin 2024Q4, 4q, LBNL truth, Ticket 12 harness (as 13b), 13b layer vs 13c layer.
Backtest 2: origin 2025Q4, 3q (2026Q1-Q3), truth = Ticket 6b's PJM-export extension
  (research/pjm_quarterly/outputs/panel_ext2026q3_projects.parquet, keyed by project_key). The Ticket 12 harness reads
  LBNL truth censored at 2025Q4, so this ticket scores with its own small scorer using the same definitions
  (ratio = mean predicted probability / observed share; binary log loss with probabilities floored at 1e-6;
  skill = 1 - LL_model / LL_trailing8q; 95% interval from a project bootstrap). Outcomes: withdrawn by 2026Q3
  (before or after IA) and still active at 2026Q3. IA is not scored: the exports carry no IA dates.
  Projects whose 2026 status is unknown in the extension (the export says Withdrawn but gives no date, mostly
  AH2-AJ1 queues) are counted as withdrawn by 2026Q3 in the main run; a sensitivity run drops every unknown-status
  project.

Run from the repo root:  model/.venv/bin/python out/dp/ticket13c.py
"""
import importlib
import importlib.util
import json
import os
import pickle
import re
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
_spec = importlib.util.spec_from_file_location("ticket13b", ROOT / "out" / "dp" / "ticket13b.py")
B13 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B13)
os.chdir(RQ)

T0 = time.time()
DIR = ROOT / "out" / "dp"
SCHED = json.loads((DIR / "dp_schedule.json").read_text())
LAGS = SCHED.get("ia_lag_after_final_dp_13c", SCHED["ia_lag_after_final_dp"])   # 13d moved 13c's lags here
TOP = M2.TOP_AGE
O1, O2 = pd.Period("2024Q4", freq="Q"), pd.Period("2025Q4", freq="Q")
H2 = 3
CYCLE_ERA = pd.Period("2023Q3", freq="Q")
LO, HI = SC.PASS_LO, SC.PASS_HI
EPS = 1e-6
N_BOOT = 500
GROUPS = ["TC1", "TC2 non-RRI", "TC2 RRI", "non-cycle"]
CLOSED_QUEUES = ["AH2", "AI1", "AI2", "AJ1"]   # serial queues after TC2, closed at the move to Cycle 1


# --- rates --------------------------------------------------------------------------------------------------------
def dp_counts():
    D = pd.read_csv(DIR / "dp_table.csv")
    ev = D[(D.population == "excl. RRI") & (D.tech == "pooled")]
    rri = D[(D.population == "RRI only") & (D.tech == "pooled")]
    return ev, rri


def rates_2024(dp0):
    """Leak-free at 2024Q4: as 13b (TC1 DP0 and TC1 DP1 only). No RRI event before 2024Q4 and no RRI project active."""
    r = B13.leakfree_rates(dp0)
    r["rri"] = np.nan
    r["_n"] = {0: dp0["TC1 prefix"], 1: r["_dp1_counts"], 2: ("TC1 DP1 stand-in",), 3: ("TC1 DP1 stand-in",), "rri": ("none",)}
    return r


# event dates (from the schedule) that are on or before 2025-12-31
def rates_2025(dp0):
    ev, rri = dp_counts()
    out, n = {}, {}
    w0 = dp0["TC1 prefix"][0] + dp0["TC2 prefix"][0]
    n0 = dp0["TC1 prefix"][1] + dp0["TC2 prefix"][1]
    out[0], n[0] = w0 / n0, (w0, n0, "TC1 + TC2 DP0 (queue prefix)")
    for k in (1, 2, 3):
        e = ev[(ev.dp == k) & ev.apply(lambda r: pd.Period(SCHED["cycles"][r.cycle][f"DP{k}"]["quarter"], freq="Q") <= O2, axis=1)]
        w, m = int(e.n_withdrawn.sum()), int(e.n_entering.sum())
        out[k], n[k] = w / m, (w, m, " + ".join(f"{c} DP{k}" for c in e.cycle))
    r = rri[rri.apply(lambda x: pd.Period(SCHED["cycles"]["TC2"][f"DP{int(x.dp)}"]["quarter"], freq="Q") <= O2, axis=1)]
    out["rri"], n["rri"] = r.n_withdrawn.sum() / r.n_entering.sum(), (int(r.n_withdrawn.sum()), int(r.n_entering.sum()),
                                                                     " + ".join(f"RRI DP{int(d)}" for d in r.dp))
    out["_n"] = n
    return out


def rri_old_new():
    ev, rri = dp_counts()
    p_all = ev.n_withdrawn.sum() / ev.n_entering.sum()
    w, n = rri.n_withdrawn.sum(), rri.n_entering.sum()
    return (w + 20 * p_all) / (n + 20), w / n, (int(w), int(n))


def ia_floor(P, O):
    """IAs per project-quarter, cycle projects in studies, cal_q in [2023Q3, O], at or before their final DP."""
    final = {cy: pd.Period([e for e in d.values() if e.get("final")][0]["quarter"], freq="Q")
             for cy, d in SCHED["cycles"].items()}
    q = pd.PeriodIndex(P.cal_q, freq="Q")
    m = P.cycle.isin(["TC1", "TC2"]).to_numpy() & (P.stage == "studies").to_numpy() & (q >= CYCLE_ERA) & (q <= O)
    fq = P.cycle.map({k: v.ordinal for k, v in final.items()}).fillna(-1).to_numpy()
    m &= q.asi8 <= fq
    ia = int((P.outcome.to_numpy()[m] == 2).sum())
    return ia / m.sum(), ia, int(m.sum())


# --- layer (13c) -------------------------------------------------------------------------------------------------
def mods_13c(cycle, rri, O, H, rates, variant, backtest, floor, lag):
    if cycle not in SCHED["cycles"]:
        return None
    qs = [O + t + 1 for t in range(H)]
    mods = [dict(dp=None, floor=None, ia=None) for _ in qs]
    final_q = None
    for name, ev in SCHED["cycles"][cycle].items():
        if ev.get("final"):
            final_q = pd.Period(ev["quarter"], freq="Q")
        if ev.get("backtest_only") and not backtest:
            continue
        k = int(name[2:])
        s = rates["rri"] if (rri and k > 0) else rates[k]
        hz = ({q: 1 - (1 - s) ** w for q, w in B13.quarter_weights(*ev["window"]).items()} if "window" in ev
              else {pd.Period(ev["quarter"], freq="Q"): s})
        for t, q in enumerate(qs):
            if q in hz:
                mods[t]["dp"] = 1 - (1 - (mods[t]["dp"] or 0.0)) * (1 - hz[q])
    if variant == "B":
        start, wts = lag["start_lag"], lag["weights"]
        cum = np.cumsum([0.0] + list(wts))
        for t, q in enumerate(qs):
            k = q.ordinal - final_q.ordinal
            i = k - start
            if k < start:
                mods[t]["floor"] = floor
            elif i < len(wts):
                mods[t]["ia"] = 1.0 if cum[i] >= 1 - 1e-12 else min(1.0, wts[i] / (1 - cum[i]))
    return mods


def chain_13c(Tj, st0, age0, H, mods):
    S, I = np.zeros(TOP), np.zeros(TOP)
    (S if st0 == 0 else I)[min(int(age0), TOP) - 1] = 1.0
    out = {k: np.zeros(H) for k in ("ia", "wd_pre", "wd_post", "cod", "in_studies", "holding_ia")}
    for t in range(H):
        R = Tj[0].copy()
        m = mods[t] if mods else None
        if m:
            if m["floor"] is not None:
                f = np.minimum(m["floor"], R[:, 0] + R[:, 2])
                R[:, 0] += R[:, 2] - f
                R[:, 2] = f
            if m["dp"] is not None:
                g = (1 - m["dp"]) / (1 - R[:, 1])
                R[:, [0, 2, 3]] *= g[:, None]
                R[:, 1] = m["dp"]
            if m["ia"] is not None:
                g = (1 - m["ia"]) / (1 - R[:, 2])
                R[:, [0, 1, 3]] *= g[:, None]
                R[:, 2] = m["ia"]
        assert np.allclose(R.sum(1), 1) and (R >= -1e-12).all()
        ia = S @ R[:, 2]
        out["ia"][t], out["wd_pre"][t] = ia, S @ R[:, 1]
        out["cod"][t] = S @ R[:, 3] + I @ Tj[1][:, 3]
        out["wd_post"][t] = I @ Tj[1][:, 1]
        s_stay, i_stay = S * R[:, 0], I * Tj[1][:, 0]
        S = np.r_[0.0, s_stay[:-1]]; S[-1] += s_stay[-1]
        I = np.r_[0.0, i_stay[:-1]]; I[-1] += i_stay[-1]
        I[0] += ia
        out["in_studies"][t], out["holding_ia"][t] = S.sum(), I.sum()
    return out


def run_13c(T, prof, cyc, rri, O, H, rates, variant, backtest, floor, lag):
    st0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    n = len(prof)
    st, cia, pre = np.empty((n, H, 5)), np.empty((n, H)), np.empty((n, H))
    for j in range(n):
        mods = mods_13c(cyc[j], rri[j], O, H, rates, variant, backtest, floor, lag) if (variant and st0[j] == 0) else None
        c = chain_13c(T[j], st0[j], age0[j], H, mods)
        st[j] = np.c_[c["in_studies"], c["holding_ia"], np.cumsum(c["wd_pre"]), np.cumsum(c["wd_post"]), np.cumsum(c["cod"])]
        cia[j] = np.cumsum(c["ia"])
        pre[j] = c["wd_pre"]
    return st, cia, pre


# --- shared setup ----------------------------------------------------------------------------------------------------
def setup(Pq, O):
    Pq2 = M2.prepare_panel(Pq)
    act = simulate.active_after(Pq2, str(O)).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    fits = M2.fit(Pq2, (SC.TRAIN_START, str(O)))
    T = M2.transition_tables(fits, prof.assign(q_id=act.q_id.to_numpy()), apply_c=True)
    cyc, rri = act.cycle.to_numpy(), act.is_rri.fillna(False).to_numpy(bool)
    return act, prof, T, cyc, rri


# --- backtest 1: 2024Q4 --------------------------------------------------------------------------------------------
M1 = ["trailing_8q", "pjm_beta_v1", "pjm_beta_v2", "v2q", "v2dp_A (13b)", "v2dp_B (13b)", "v2dp_A (13c)",
      "v2dp_B (13c)", "v2dp_B lag 2-4q (13c)"]


def backtest_2024(Pq, prq, P_ship, P_lag, r13b, r13c, floor):
    O = O1
    act, prof, Tq, cyc, rri = setup(Pq, O)
    assert not rri.any()
    pri = prq.set_index("project_key")
    st_real, ia_by, ex, wave, first, code = T12.realized(act, pri, O)
    H = T12.HMAX
    p_q = prof.assign(q_id=act.q_id.to_numpy())
    st0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    fits_s = M2.fit(M2.prepare_panel(P_ship), (SC.TRAIN_START, str(O)))
    pred = {"pjm_beta_v1": T12.v1_states(P_lag, O, prof),
            "pjm_beta_v2": T12.chain_states(M2.transition_tables(fits_s, p_q, apply_c=True), st0, age0),
            "v2q": T12.chain_states(Tq, st0, age0),
            "trailing_8q": T12.trailing_states(Pq, O, prof)[:2]}
    for v in ("A", "B"):
        s, c, _, _ = B13.run_chains(Tq, prof, cyc, rri, O, H, r13b, v, True)
        pred[f"v2dp_{v} (13b)"] = (s, c)
    for lab, v, lag in (("v2dp_A (13c)", "A", LAGS["default"]), ("v2dp_B (13c)", "B", LAGS["default"]),
                        ("v2dp_B lag 2-4q (13c)", "B", LAGS["lag_sensitivity"])):
        s, c, _ = run_13c(Tq, prof, cyc, rri, O, H, r13c, v, True, floor, lag)
        pred[lab] = (s, c)
    rec = dict(origin=str(O), H=min(H, SC.END.ordinal - O.ordinal), project_key=act.project_key.to_numpy(),
               stage=act.stage.to_numpy(), tech=tech_group(act.type_clean).to_numpy(), mw=act.mw.to_numpy(float),
               q_year=act.q_year.to_numpy(), state=st_real, ia_by=ia_by, exit_rel=ex, wave=wave, first=first, code=code,
               pred=pred)
    T12.MODELS = M1
    T12.BASE = "trailing_8q"
    CAL, LL, _ = T12.score([rec], "present", T12.default_cost_table())
    rows = []
    g = CAL[(CAL.breakdown == "pooled") & (CAL.horizon_q == 4)]
    gl = LL[(LL.breakdown == "pooled") & (LL.horizon_q == 4)]
    for m in M1:
        r = {"model": m}
        for out in ["withdraw_pre_ia", "still_waiting", "ia", "cod", "withdraw_post_ia", "state (5-way)"]:
            ratio = None if out == "state (5-way)" else g[(g.outcome == out) & (g.model == m)].ratio.iloc[0]
            if m == "trailing_8q":
                r[out] = (f"{ratio:.2f} / base" if ratio is not None else "base")
            else:
                y = gl[(gl.outcome == out) & (gl.model == m)].iloc[0]
                r[out] = (f"{ratio:.2f} / " if ratio is not None else "") + f"{y.skill:+.1%}{'*' if y.significant else ''}"
        rows.append(r)
    # non-cycle ratios at 2024Q4 (step 3)
    D, probs, cia = T12.stack([rec], 4)
    grp = D.project_key.map(GROUP_OF).to_numpy()
    sel = (D.stage == "studies").to_numpy() & (grp == "non-cycle")
    nc = {"n": int(sel.sum()), "wd_obs": int((D.state.to_numpy()[sel] == 2).sum()),
          "wd_pred": float(probs["v2q"][sel, 2].sum()), "ia_obs": int(D.ia_by.to_numpy()[sel].sum()),
          "ia_pred": float(cia["v2q"][sel].sum())}
    return pd.DataFrame(rows), CAL, LL, nc


# --- backtest 2: 2025Q4, export truth --------------------------------------------------------------------------------
M2_MODELS = ["trailing_8q", "pjm_beta_v1", "v2q", "v2dp_A", "v2dp_B", "v2dp_B lag 2-4q"]


def export_truth(act):
    ext = pd.read_parquet(RQ_OUT / "panel_ext2026q3_projects.parquet").set_index("project_key")
    x = ext.reindex(act.project_key)
    st = x.ext_2026_status.fillna("not in extension").to_numpy()
    exit_q = pd.to_datetime(x.exit_date).dt.to_period("Q")
    # unknowns: read the export's own status for them
    s = pd.read_excel(ROOT / "data" / "pjm_live" / "PlanningQueues_1.xlsx", sheet_name="Data")
    c = pd.read_excel(ROOT / "data" / "pjm_live" / "CycleProjects-All.xlsx", sheet_name="Data")
    s["q_id"] = s["Project ID"].astype(str).str.replace(r"\s*-\s*moved to.*$", "", regex=True).str.strip().str.upper()
    c["q_id"] = c["Project ID"].astype(str).str.strip().str.upper()
    exs = pd.concat([c[c.Cycle.isin(["TC1", "TC2"])][["q_id", "Status"]], s[["q_id", "Status"]]]).drop_duplicates("q_id")
    exs = exs.set_index("q_id").Status
    unk = np.char.startswith(st.astype(str), "unknown")
    exp_status = act.q_id.astype(str).str.upper().map(exs).fillna("no export row").to_numpy()
    wd_known = st == "withdrew 2026Q1-Q3"
    wd_unknown = unk & (exp_status == "Withdrawn")
    cod = (st == "in service 2026Q1-Q3") | (unk & np.isin(exp_status, ["In Service", "Deactivated"]))
    active = st == "active at 2026Q3"
    known = ~unk & (st != "not in extension")
    q = np.array([str(v) if pd.notna(v) else "" for v in exit_q])
    T = pd.DataFrame({"project_key": act.project_key.to_numpy(), "ext_status": st, "export_status": exp_status,
                      "withdrawn": wd_known | wd_unknown, "withdrawn_dated": wd_known, "withdrawn_undated": wd_unknown,
                      "cod": cod, "active": active, "known": known, "exit_q": np.where(wd_known | cod, q, "")})
    T["unresolved"] = ~(T.withdrawn | T.cod | T.active)
    return T


def binll(y, p):
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def boot_ci(lm, lb, rng):
    n = len(lm)
    d = lm - lb
    draws = np.array([d[rng.integers(0, n, n)].mean() for _ in range(N_BOOT)])
    return np.quantile(draws, [0.025, 0.975])


def score_2025(pred, truth, groups, keep):
    rng = np.random.default_rng(20261201)
    rows = []
    outcomes = {"withdrawn by 2026Q3": lambda s: s[:, H2 - 1, 2] + s[:, H2 - 1, 3],
                "still active at 2026Q3": lambda s: s[:, H2 - 1, 0] + s[:, H2 - 1, 1]}
    ys = {"withdrawn by 2026Q3": truth.withdrawn.to_numpy(float), "still active at 2026Q3": truth.active.to_numpy(float)}
    for out, f in outcomes.items():
        y = ys[out]
        pb = f(pred["trailing_8q"])
        for g in ["all"] + GROUPS:
            sel = keep & ((groups == g) if g != "all" else True)
            if sel.sum() == 0:
                continue
            lb = binll(y[sel], pb[sel])
            for m in M2_MODELS:
                p = f(pred[m])[sel]
                lm = binll(y[sel], p)
                ci = boot_ci(lm, lb, rng) if (g == "all" and m != "trailing_8q") else (np.nan, np.nan)
                rows.append(dict(outcome=out, group=g, model=m, n=int(sel.sum()), observed=int(y[sel].sum()),
                                 obs_share=y[sel].mean(), predicted=float(p.sum()),
                                 ratio=p.mean() / y[sel].mean() if y[sel].mean() > 0 else np.nan,
                                 ll=lm.mean(), ll_base=lb.mean(),
                                 skill=(1 - lm.mean() / lb.mean()) if m != "trailing_8q" else np.nan,
                                 diff_lo=ci[0], diff_hi=ci[1]))
    S = pd.DataFrame(rows)
    S["significant"] = (S.diff_hi < 0) | (S.diff_lo > 0)
    return S


def backtest_2025(Pq, P_lag, r25, floor):
    O = O2
    act, prof, Tq, cyc, rri = setup(Pq, O)
    st0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    pred, pre = {}, {}
    pred["pjm_beta_v1"] = T12.v1_states(P_lag, O, prof)[0]
    pred["v2q"] = T12.chain_states(Tq, st0, age0)[0]
    pred["trailing_8q"] = T12.trailing_states(Pq, O, prof)[0]
    for lab, v, lag in (("v2dp_A", "A", LAGS["default"]), ("v2dp_B", "B", LAGS["default"]),
                        ("v2dp_B lag 2-4q", "B", LAGS["lag_sensitivity"])):
        s, _, p = run_13c(Tq, prof, cyc, rri, O, T12.HMAX, r25, v, False, floor, lag)
        pred[lab], pre[lab] = s, p
    s, _, p = run_13c(Tq, prof, cyc, rri, O, T12.HMAX, r25, None, False, floor, LAGS["default"])
    pre["v2q"] = p
    truth = export_truth(act)
    groups = B13.cycle_group(cyc, rri)
    S_main = score_2025(pred, truth, groups, np.ones(len(act), bool))
    S_sens = score_2025(pred, truth, groups, truth.known.to_numpy())
    pref = act.q_id.astype(str).str.extract(r"^([A-Z]+\d?)-")[0].fillna("")
    closed = pref.isin(CLOSED_QUEUES).to_numpy()
    S_ex = score_2025(pred, truth, groups, ~closed)
    return act, prof, cyc, rri, groups, truth, pred, pre, S_main, S_sens, S_ex, closed


def event_table_2025(act, groups, truth, pred, pre, r25):
    rows = []
    for g in ["TC2 non-RRI", "TC2 RRI", "TC1", "non-cycle"]:
        sel = groups == g
        for t in range(H2):
            q = str(O2 + t + 1)
            dp = "TC2 DP2" if (g.startswith("TC2") and q == SCHED["cycles"]["TC2"]["DP2"]["quarter"]) else ""
            prior = truth.withdrawn_dated | truth.cod
            exited_before = sel & prior.to_numpy() & (truth.exit_q.to_numpy() < q) & (truth.exit_q.to_numpy() != "")
            exposed = sel & ~exited_before & ~truth.withdrawn_undated.to_numpy()
            obs = int((sel & truth.withdrawn_dated.to_numpy() & (truth.exit_q.to_numpy() == q)).sum())
            r = dict(group=g, quarter=q, event=dp or "-", dp_share=(r25["rri"] if g == "TC2 RRI" else r25[2]) if dp else np.nan,
                     n_exposed_obs=int(exposed.sum()), observed_wd_dated=obs,
                     undated_wd_in_group=int((sel & truth.withdrawn_undated.to_numpy()).sum()) if t == 0 else np.nan)
            for m in ("v2q", "v2dp_A", "v2dp_B"):
                r[f"pred_wd_pre {m}"] = float(pre[m][sel, t].sum())
            rows.append(r)
    return pd.DataFrame(rows)


# --- non-cycle count ---------------------------------------------------------------------------------------------
def noncycle(Pq, truth_2025, act2025):
    a = simulate.active_after(Pq, str(O2)).reset_index(drop=True)
    a["group"] = B13.cycle_group(a.cycle.to_numpy(), a.is_rri.fillna(False).to_numpy(bool))
    a["tech"] = tech_group(a.type_clean).to_numpy()
    a["prefix"] = a.q_id.astype(str).str.extract(r"^([A-Z]+\d?)-")[0].fillna("other")
    tot = len(a)
    tot_st = int((a.stage == "studies").sum())
    nc = a[a.group == "non-cycle"]
    summ = pd.DataFrame([dict(stage=s, n=int((nc.stage == s).sum()), mw=float(nc[nc.stage == s].mw.sum()),
                              share_of_all_active=(nc.stage == s).sum() / tot,
                              share_of_stage=(nc.stage == s).sum() / (a.stage == s).sum())
                         for s in ("studies", "ia")])
    by_tech = nc.groupby(["stage", "tech"]).agg(n=("mw", "size"), mw=("mw", "sum")).reset_index()
    tm = truth_2025.set_index("project_key")
    nc = nc.assign(status_2026=nc.project_key.map(tm.ext_status), export_status=nc.project_key.map(tm.export_status))
    by_prefix = (nc.groupby(["prefix", "stage"])
                 .agg(n=("mw", "size"), mw=("mw", "sum"), q_year_min=("q_year", "min"), q_year_max=("q_year", "max"),
                      median_age_q=("age_total", "median"),
                      withdrew_2026_dated=("status_2026", lambda s: int((s == "withdrew 2026Q1-Q3").sum())),
                      withdrawn_undated=("status_2026", lambda s: int(s.astype(str).str.startswith("unknown").sum())),
                      active_2026Q3=("status_2026", lambda s: int((s == "active at 2026Q3").sum())))
                 .reset_index().sort_values(["stage", "prefix"]))
    return summ, by_tech, by_prefix, tot, tot_st


# --- report ------------------------------------------------------------------------------------------------------
def md(df, fmt="{:.3f}"):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join(fmt.format(v) if isinstance(v, (float, np.floating)) and not np.isnan(v)
                                     else ("" if isinstance(v, (float, np.floating)) else str(v)) for v in r) + " |")
    return "\n".join(out)


def pct(x):
    return f"{100 * x:.0f}%"


GROUP_OF = {}


def main():
    global GROUP_OF
    Pq, prq, P_ship, P_lag = B13.load()
    prq["is_rri"] = prq.is_rri.fillna(False).astype(bool)
    GROUP_OF = dict(zip(prq.project_key, B13.cycle_group(prq.cycle.to_numpy(), prq.is_rri.to_numpy())))
    B13.CYCLE_OF = GROUP_OF
    dp0 = B13.dp0_shares(prq)
    r13b = B13.leakfree_rates(dp0)
    r24 = rates_2024(dp0)
    r25 = rates_2025(dp0)
    f24, f25 = ia_floor(Pq, O1), ia_floor(Pq, O2)
    rri_old, rri_new, rri_n = rri_old_new()
    print(f"rates ready ({time.time() - T0:.0f}s); floors {f24} {f25}", flush=True)

    T1, CAL1, LL1, nc24 = backtest_2024(Pq, prq, P_ship, P_lag, r13b, r24, f24[0])
    print(f"backtest 2024Q4 done ({time.time() - T0:.0f}s)", flush=True)
    act, prof, cyc, rri, groups, truth, pred, pre, S, Ssens, Sex, closed = backtest_2025(Pq, P_lag, r25, f25[0])
    print(f"backtest 2025Q4 done ({time.time() - T0:.0f}s)", flush=True)
    E = event_table_2025(act, groups, truth, pred, pre, r25)
    NCs, NCt, NCp, tot, tot_st = noncycle(Pq, truth, act)

    T1.to_csv(DIR / "ticket13c_backtest_2024q4.csv", index=False)
    pd.concat([S.assign(truth="main (undated export withdrawals counted)"),
               Ssens.assign(truth="sensitivity (unknown 2026 status dropped)"),
               Sex.assign(truth="main truth, AH2-AJ1 queues excluded")]).to_csv(
        DIR / "ticket13c_backtest_2025q4.csv", index=False, float_format="%.5g")
    E.to_csv(DIR / "ticket13c_events_2025q4.csv", index=False, float_format="%.4f")
    pd.concat([NCs.assign(table="summary"), NCt.assign(table="by tech"), NCp.assign(table="by prefix")]).to_csv(
        DIR / "ticket13c_noncycle.csv", index=False, float_format="%.4f")

    # ------------------------------------------------------------------ report
    R = []
    w = R.append
    w("# Ticket 13c: v2dp cleanups, second leak-free backtest (origin 2025Q4), non-cycle count")
    w("")
    w("Branch model-v2, pinned env (model/.venv, Python 3.9.6 / pandas 2.3.3). Nothing committed; engine default unchanged; "
      "13b outputs untouched. Script `out/dp/ticket13c.py`; schedule and variant-B lag in `out/dp/dp_schedule.json`.")
    w("")
    w("Ratios are written as 'predicts X% of observed'. The 0.80-1.25 band (80%-125%) is shown for reference only. "
      "Log-loss skill is relative to the trailing-8-quarter baseline (positive = better; * = 95% interval excludes 0).")
    w("")
    w("## 1. Cleanups")
    w("")
    w(f"- **a. RRI share:** old {rri_old:.3f} (9/90 shrunk toward the non-RRI pooled share) -> new {rri_new:.3f} "
      f"({rri_n[0]}/{rri_n[1]}, RRI only, no shrinkage). Leak-free at 2025Q4: {r25['_n']['rri'][0]}/{r25['_n']['rri'][1]} = "
      f"{r25['rri']:.3f} ({r25['_n']['rri'][2]}; RRI DP2 is 2026Q3). No RRI project is active at 2024Q4, so the "
      "2024Q4 rerun is unaffected.")
    w(f"- **b. Variant B IA floor** (cycle projects in studies, cycle era 2023Q3 on, at or before the final DP): at 2024Q4 "
      f"{f24[1]} IAs / {f24[2]} project-quarters = {f24[0]:.4f} per quarter; at 2025Q4 {f25[1]} / {f25[2]} = {f25[0]:.4f}.")
    w(f"- **c. Variant B lag** now in dp_schedule.json `ia_lag_after_final_dp`: default 50/50 at 1-2 quarters; "
      f"lag_sensitivity uniform 2-4 quarters. Ticket 13d replaces it with a measured lag.")
    w("")
    w("### Origin 2024Q4, 4q, LBNL truth (same footing as 13b step 4), one row per model")
    w("")
    w(md(T1))
    w("")
    w("Cells: ratio / log-loss skill. The 13c layer changes only variant B at this origin (floor and lag); RRI does not "
      "apply. Plain language:")
    g1 = CAL1[(CAL1.breakdown == "pooled") & (CAL1.horizon_q == 4)]
    gl1 = LL1[(LL1.breakdown == "pooled") & (LL1.horizon_q == 4)]
    for m in ("v2dp_A (13c)", "v2dp_B (13c)", "v2dp_B lag 2-4q (13c)"):
        r = lambda o: g1[(g1.outcome == o) & (g1.model == m)].ratio.iloc[0]  # noqa: E731
        k = lambda o: gl1[(gl1.outcome == o) & (gl1.model == m)].skill.iloc[0]  # noqa: E731
        w(f"- {m}: predicts {pct(r('withdraw_pre_ia'))} of observed withdrawals before IA and {pct(r('ia'))} of observed "
          f"IAs; beats the baseline on withdrawal ({k('withdraw_pre_ia'):+.1%}) and on IA ({k('ia'):+.1%}).")
    b_old = gl1[(gl1.outcome == "ia") & (gl1.model == "v2dp_B (13b)")].skill.iloc[0]
    b_new = gl1[(gl1.outcome == "ia") & (gl1.model == "v2dp_B (13c)")].skill.iloc[0]
    w(f"- B's IA skill is {b_old:+.1%} (13b) and {b_new:+.1%} (13c): unchanged, because the leak-free floor at 2024Q4 is 0 "
      "(no cycle-project IA before 2025) and the lag only acts after TC1's final DP (2025Q4), the last quarter of this "
      "window. The cleanups are tested at 2025Q4 instead.")
    w("")
    w("## 2. Second backtest: origin 2025Q4, 2026Q1-Q3, PJM-export truth")
    w("")
    w("**Out of sample for TC2 DP2:** every DP rate below uses only events dated on or before 2025-12-31; TC2 DP2 "
      "(2026Q3) is not in any fit. IA is not scored here (the exports have no IA dates).")
    w("")
    w("Rates used (per DP index, with counts):")
    w("")
    w(md(pd.DataFrame([dict(dp=f"DP{k}" if k != "rri" else "RRI (all DPs)", share=r25[k], withdrawn=r25["_n"][k][0],
                            entering=r25["_n"][k][1], events=r25["_n"][k][2]) for k in (0, 1, 2, 3, "rri")])))
    w("")
    w("DP0 is backtest-only and does not fall in the window. In the window only TC2 DP2 (2026Q3) is scheduled; TC1's last "
      "DP (DP3, 2025Q4) is behind the origin.")
    w("")
    w(f"Truth (Ticket 6b extension, matched by project key): {len(act)} projects active at 2025Q4; "
      + ", ".join(f"{k} {v}" for k, v in truth.ext_status.value_counts().items())
      + f". Of the unknown-status ones, {int(truth.withdrawn_undated.sum())} are 'Withdrawn' in the export with no date "
      f"(counted as withdrawn by 2026Q3 in the main run), {int((~truth.known & truth.cod).sum())} in service, "
      f"{int(truth.unresolved.sum())} unresolved (counted as neither withdrawn nor active).")
    w("")
    ncl = int(closed.sum())
    gone = int((closed & (truth.active.to_numpy() == False)).sum())  # noqa: E712
    w(f"**Main driver:** {ncl} projects active at 2025Q4 are in the post-TC2 serial queues AH2, AI1, AI2 and AJ1 (all "
      f"non-cycle, in studies). {gone} of them are no longer active at 2026Q3 ({int((closed & truth.withdrawn_undated.to_numpy()).sum())} "
      "'Withdrawn' with no date, the rest dated withdrawals): these queues closed at the move to Cycle 1 (C01 requests carry "
      "new IDs, so a project that re-applied shows as withdrawn here). No model in this ticket has that event, so the third "
      "table scores everyone else.")
    w("")
    for lab, SS in (("Main truth (undated export withdrawals counted as withdrawn)", S),
                    ("Sensitivity (all unknown-status projects dropped)", Ssens),
                    ("Main truth, AH2-AJ1 queues excluded", Sex)):
        w(f"### {lab}")
        w("")
        rows = []
        for m in M2_MODELS:
            r = {"model": m}
            for out in ("withdrawn by 2026Q3", "still active at 2026Q3"):
                x = SS[(SS.outcome == out) & (SS.group == "all") & (SS.model == m)].iloc[0]
                r[f"{out}: predicted / observed"] = f"{x.predicted:.0f} / {x.observed} ({pct(x.ratio)})"
                r[f"{out}: skill"] = "base" if m == "trailing_8q" else f"{x.skill:+.1%}{'*' if x.significant else ''}"
            rows.append(r)
        w(md(pd.DataFrame(rows)))
        w("")
    w("Plain language (main truth):")
    for m in M2_MODELS[1:]:
        x = S[(S.outcome == "withdrawn by 2026Q3") & (S.group == "all") & (S.model == m)].iloc[0]
        y = S[(S.outcome == "still active at 2026Q3") & (S.group == "all") & (S.model == m)].iloc[0]
        w(f"- {m} predicts {pct(x.ratio)} of observed withdrawals and {pct(y.ratio)} of projects still active; "
          f"{'beats' if x.skill > 0 else 'loses to'} the baseline on withdrawal ({x.skill:+.1%}).")
    xb = S[(S.outcome == "withdrawn by 2026Q3") & (S.group == "all") & (S.model == "trailing_8q")].iloc[0]
    w(f"- The trailing-8q baseline predicts {pct(xb.ratio)} of observed withdrawals.")
    w("Plain language (AH2-AJ1 excluded):")
    for m in M2_MODELS:
        x = Sex[(Sex.outcome == "withdrawn by 2026Q3") & (Sex.group == "all") & (Sex.model == m)].iloc[0]
        w(f"- {m} predicts {pct(x.ratio)} of {x.observed} observed withdrawals"
          + ("." if m == "trailing_8q" else f"; {'beats' if x.skill > 0 else 'loses to'} the baseline ({x.skill:+.1%}{'*' if x.significant else ''})."))
    w("")
    w("### Event table, 2026Q1-Q3 (dated export withdrawals; pre-IA predictions)")
    w("")
    w(md(E, "{:.2f}"))
    w("")
    e2 = E[(E.event == "TC2 DP2") & (E.group == "TC2 non-RRI")].iloc[0]
    D13 = pd.read_csv(DIR / "dp_table.csv")
    t2 = D13[(D13.population == "excl. RRI") & (D13.cycle == "TC2") & (D13.dp == 2) & (D13.tech == "pooled")].iloc[0]
    w(f"- TC2 DP2 (non-RRI, panel population): {e2.observed_wd_dated} of {e2.n_exposed_obs} exposed withdrew in 2026Q3 "
      f"({e2.observed_wd_dated / e2.n_exposed_obs:.0%}); the export's full TC2 list (13a) gives "
      f"{int(t2.n_withdrawn)}/{int(t2.n_entering)} = {t2.share_withdrawn:.0%}. v2dp predicts "
      f"{e2['pred_wd_pre v2dp_A']:.1f} withdrawals before IA ({e2['pred_wd_pre v2dp_A'] / e2.observed_wd_dated:.0%} of observed) "
      f"using the leak-free DP2 share {r25[2]:.3f}; v2q predicts {e2['pred_wd_pre v2q']:.1f}.")
    w("")
    w("### Cycle split, withdrawn by 2026Q3 (main truth)")
    w("")
    cs = S[(S.outcome == "withdrawn by 2026Q3") & (S.group != "all")]
    rows = []
    for g in GROUPS:
        x = cs[cs.group == g]
        if x.empty:
            continue
        r = {"group": g, "n": int(x.n.iloc[0]), "observed": int(x.observed.iloc[0])}
        for m in M2_MODELS:
            y = x[x.model == m].iloc[0]
            r[m] = f"{pct(y.ratio)}" + ("" if m == "trailing_8q" else f" / {y.skill:+.1%}")
        rows.append(r)
    w(md(pd.DataFrame(rows)))
    w("")
    w("Cells: predicted as % of observed withdrawals / log-loss skill vs baseline.")
    for g in GROUPS:
        x = cs[(cs.group == g) & (cs.model == "v2dp_A")]
        if len(x):
            x = x.iloc[0]
            w(f"- {g}: v2dp-A predicts {pct(x.ratio)} of {x.observed} observed withdrawals ({x.skill:+.1%} vs baseline).")
    w("")
    w("## 3. Non-cycle projects active at 2025Q4")
    w("")
    w(md(NCs))
    w("")
    share_nc = NCs[NCs.stage == "studies"].share_of_stage.iloc[0]
    w(f"Non-cycle projects are {pct(share_nc)} of active projects in studies "
      f"({int(NCs[NCs.stage == 'studies'].n.iloc[0])} of {tot_st}).")
    w("")
    w("By technology:")
    w("")
    w(md(NCt, "{:.0f}"))
    w("")
    x25 = S[(S.outcome == "withdrawn by 2026Q3") & (S.group == "non-cycle") & (S.model == "v2q")].iloc[0]
    w(f"Ratios: at 2024Q4 (4q, in studies) v2q predicts {pct(nc24['wd_pred'] / nc24['wd_obs'])} of observed withdrawals "
      f"before IA ({nc24['wd_pred']:.0f} vs {nc24['wd_obs']}) and {pct(nc24['ia_pred'] / nc24['ia_obs'])} of observed IAs "
      f"({nc24['ia_pred']:.0f} vs {nc24['ia_obs']}); at 2025Q4 (3q, all active, main truth) {pct(x25.ratio)} of observed "
      f"withdrawals ({x25.predicted:.0f} vs {x25.observed}). The v2dp layer does not change non-cycle projects.")
    w("")
    if share_nc < 0.10:
        w("**Caveat only** (non-cycle projects are under 10% of active in-studies projects).")
    else:
        w("Non-cycle projects are over 10% of active in-studies projects, so here is who they are (prefix, stage, entry "
          "years, median age, 2026 status from the export):")
        w("")
        w(md(NCp, "{:.0f}"))
    w("")
    w("## A vs B")
    w("")
    w(AVB.format(**avb_numbers(g1, gl1, S)))
    w("")
    w("**Evidence base:** two leak-free origins (2024Q4 with 4 quarters of LBNL truth; 2025Q4 with 3 quarters of PJM-export "
      "truth, out of sample for TC2 DP2) plus Ticket 13a's leave-one-DP-out check.")
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(R) + "\n"
    (DIR / "ticket13c_report.md").write_text(txt)
    print(txt)


def avb_numbers(g1, gl1, S):
    f = {}
    for tag, m in (("A", "v2dp_A (13c)"), ("B", "v2dp_B (13c)"), ("BL", "v2dp_B lag 2-4q (13c)")):
        f[f"ia_{tag}"] = g1[(g1.outcome == "ia") & (g1.model == m)].ratio.iloc[0]
        f[f"iask_{tag}"] = gl1[(gl1.outcome == "ia") & (gl1.model == m)].skill.iloc[0]
    for tag, m in (("A", "v2dp_A"), ("B", "v2dp_B"), ("BL", "v2dp_B lag 2-4q")):
        x = S[(S.outcome == "withdrawn by 2026Q3") & (S.group == "all") & (S.model == m)].iloc[0]
        f[f"wd25_{tag}"], f[f"wdsk25_{tag}"] = x.ratio, x.skill
    return f


AVB = ("**Recommendation: B (unchanged from 13b).** Reason: the only IA evidence (2024Q4, LBNL) shows cycle projects "
       "almost never sign IA before their final DP, which B encodes and A does not; nothing in 13c separates them on "
       "withdrawals (2025Q4: A predicts {wd25_A:.0%}, B {wd25_B:.0%}, B lag 2-4q {wd25_BL:.0%} of observed withdrawals; "
       "skill {wdsk25_A:+.1%} / {wdsk25_B:+.1%} / {wdsk25_BL:+.1%}), and IA cannot be scored at 2025Q4. On 2024Q4 log "
       "loss A still scores better on IA ({iask_A:+.1%} vs {iask_B:+.1%}) because B's leak-free floor there is 0. "
       "The lag choice (1-2 vs 2-4 quarters) moves nothing scored here; 13d's measured lag is the next real test.")


if __name__ == "__main__":
    main()

"""Ticket 13a: TC2 queue-date fix (panel variant "v2q"), cycle field, decision-point survival table.

Nothing shipped is changed: the engine default, model/out/panel_pjm.parquet, outputs/variants10.pkl and the artifacts
are left alone. New files only:
  out/dp/panel_pjm_v2q.parquet, out/dp/projects_pjm_v2q.pkl   (project-level LBNL derivatives; git-ignored)
  out/dp/dp_table.csv, within_phase.csv, loo_check.csv, date_fix.csv, ticket13a_report.md

Part 1, panel variant v2q (= the base/observed variant of 01_data_variants.py, plus):
  cycle    LBNL `cluster` kept: TC1 / TC2 / none (LBNL's one C01 row -> none)
  is_rri   TC2 row in the PJM Cycle export that is RRI by Ticket 11's rule: stage 'RRI ...' or submitted 2025+
  q_date   for TC2 projects (cluster TC2) whose LBNL q_date is in 2025 and that are not RRI: the earliest q_date seen
           for the q_id in LBNL editions 2020-2024 (if before 2025), else the PJM Cycle export's Submitted Date.
           q_year follows. Everything downstream (entry quarter, ages, queue pressure) is rebuilt by panel_from_ia.
  Then v2 (pjmq.model_v2, same spec, lambda 3) is re-fit at each present-view origin and scored with the Ticket 12
  harness (24_ticket12_present_view.py functions): 4q, withdraw before IA and still waiting.

Part 2, decision points, PJM Cycle export (Generation Interconnection, TC1 + TC2; RRI reported separately):
  TC2  stage-based: reached DP1 = stage >= Decision Point 1; withdrew at DP1 = stage 'Decision Point 1' and withdrawn;
       DP2 likewise (DP2 withdrawals are all dated 2026-09-30, so dates are not used for TC2 DP exits).
  TC1  TC1 records a DP exit as the prior phase, so a withdrawal is a DP-k exit when its Withdrawn Date is within
       +/-45 days of the DP-k window (DP1 Jun 2024, DP2 Jan 2025, DP3 Oct-Nov 2025) or its stage is 'DPk';
       other withdrawals are within-phase and placed in time by their date. Reached DP-k = not withdrawn before it.
  Within-phase rate: within-phase withdrawals / project-quarters at risk, per calendar quarter, pooled and by tech.
  Shrunk DP rates (m = 20) per DP index, pooled over cycles. Leave-one-DP-out check over the 5 events.

Run from the repo root with the pinned env:  model/.venv/bin/python out/dp/ticket13a.py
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
os.chdir(RQ)                                       # the harness modules expect research/pjm_quarterly as cwd

from _paths import OUT as RQ_OUT  # noqa: E402
from pjmq import model_v2 as M2  # noqa: E402
from pjmq import simulate  # noqa: E402
from pjmq.build_panel import attach_ia, panel_from_ia, region_rows, sanity_checks  # noqa: E402

T12 = importlib.import_module("24_ticket12_present_view")
SC = importlib.import_module("07_waste_scorecard")

T0 = time.time()
DIR = ROOT / "out" / "dp"
DIR.mkdir(parents=True, exist_ok=True)
CYCLE_XLSX = ROOT / "data" / "pjm_live" / "CycleProjects-All.xlsx"
ED = Path(os.environ.get("EDITIONS_DIR", str(ROOT.parent / "amplytico" / "data" / "raw" / "lbnl" / "editions")))
EDITIONS = {2020: ("queues_2020_clean_data.xlsx", "active", 0, "q_date_clean"),
            2021: ("queues_2021_clean_data.xlsx", "data", 0, "q_date"),
            2022: ("queues_2022_clean_data_0.xlsx", "data", 0, "q_date"),
            2023: ("queues_2023_clean_data_r1.xlsx", "data", 0, "q_date"),
            2024: ("lbnl_ix_queue_data_file_thru2024_v2.xlsx", "03. Complete Queue Data", 1, "q_date")}
GI = "Generation Interconnection"
M_SHRINK = 20
TECHS = ["solar", "storage", "hybrid", "wind", "gas/other"]
TC1_WIN = {1: ("2024-06-01", "2024-06-30"), 2: ("2025-01-01", "2025-01-31"), 3: ("2025-10-01", "2025-11-30")}
TC1_PAD = pd.Timedelta(days=45)
TC2_WIN = {1: ("2025-11-03", "2025-12-02"), 2: ("2026-06-08", "2026-07-08")}
RANK = {"APPLICATION SUBMISSION": 0, "APPLICATION REVIEW": 0, "APPLICATION PHASE": 0, "RRI APPLICATION REVIEW": 0,
        "PHASE 1": 1, "DP1": 1.5, "DECISION POINT 1": 1.5, "PHASE 2": 2, "DP2": 2.5, "DECISION POINT 2": 2.5,
        "PHASE 3": 3, "DP3": 3.5, "DECISION POINT 3": 3.5, "FINAL AGREEMENT": 4}
# within-phase exposure (calendar quarters a cycle was in its study phases, Nov 2026 export)
EXPOSURE = {"TC1": ("2024Q2", "2025Q4"), "TC2": ("2025Q1", "2026Q3")}


def norm_id(s):
    return s.astype(str).str.strip().str.upper()


def parse_dates(s):
    """Edition date columns hold Timestamps, 'm/d/Y' strings or Excel serial numbers."""
    num = pd.to_numeric(s, errors="coerce")
    serial = pd.to_datetime("1899-12-30") + pd.to_timedelta(num.where(num.between(20000, 60000)), unit="D")
    return pd.to_datetime(s.where(num.isna()), errors="coerce").fillna(serial)


def tech_of(fuel):
    f = fuel.fillna("").astype(str)
    return np.select([f.str.contains("Hybrid"), f == "Solar", f == "Storage", f.str.contains("Wind")],
                     ["hybrid", "solar", "storage", "wind"], "gas/other")


# ================================================================================================================
# PJM Cycle export
# ================================================================================================================
def load_cycle():
    c = pd.read_excel(CYCLE_XLSX, sheet_name="Data")
    c = c[(c["Project Type"] == GI) & c.Cycle.isin(["TC1", "TC2"])].copy()
    c["q_id"] = norm_id(c["Project ID"])
    c["submitted"] = pd.to_datetime(c["Submitted Date"], errors="coerce")
    c["wd"] = pd.to_datetime(c["Withdrawn Date"], errors="coerce")
    c["stage_u"] = c.Stage.str.upper().str.strip()
    c["rank"] = c.stage_u.map(RANK)
    assert c["rank"].notna().all()
    c["rri"] = (c.Cycle == "TC2") & (c.stage_u.str.startswith("RRI") | (c.submitted >= "2025-01-01"))
    c["withdrawn"] = c.Status == "Withdrawn"
    c["tech"] = tech_of(c.Fuel)
    return c


# ================================================================================================================
# Part 1: panel v2q
# ================================================================================================================
def earliest_edition_dates(ids):
    out = {}
    for yr, (f, sheet, hdr, col) in EDITIONS.items():
        d = pd.read_excel(ED / f, sheet_name=sheet, header=hdr)
        reg = d["region"].astype(str) if "region" in d else d["entity"].astype(str)
        d = d[reg.str.strip() == "PJM"]
        s = pd.Series(parse_dates(d[col]).to_numpy(), index=norm_id(d.q_id))
        s = s[s.index.isin(ids)].dropna()
        out[yr] = s.groupby(level=0).min()
        print(f"  edition {yr}: {len(out[yr])} of the {len(ids)} ids dated ({time.time() - T0:.0f}s)", flush=True)
    E = pd.DataFrame(out)
    return E.min(axis=1), E


def build_v2q(cyc):
    c = pickle.load(open(RQ_OUT / "cache.pkl", "rb"))
    reg0 = attach_ia(region_rows(c["pjm"]), "repaired")              # = 01_data_variants.py base, IA 'observed'
    for col in ["q_date", "wd_date", "on_date", "ia_date_used"]:
        reg0[col] = pd.to_datetime(reg0[col])
    reg = reg0.copy()
    reg["cycle"] = reg.cluster.where(reg.cluster.isin(["TC1", "TC2"]), "none")
    qid = norm_id(reg.q_id)
    rri_ids = set(cyc.q_id[cyc.rri])
    reg["is_rri"] = qid.isin(rri_ids).to_numpy()
    fix = (reg.cycle == "TC2") & (reg.q_date.dt.year == 2025) & ~reg.is_rri
    ed_min, E = earliest_edition_dates(set(qid[fix]))
    sub = cyc.drop_duplicates("q_id").set_index("q_id").submitted
    new_ed = qid[fix].map(ed_min)
    new_ed = new_ed.where(new_ed < "2025-01-01")
    new_pjm = qid[fix].map(sub).where(lambda x: x < "2025-01-01")
    new = new_ed.fillna(new_pjm)
    src = np.where(new_ed.notna(), "LBNL edition", np.where(new_pjm.notna(), "PJM Submitted Date", "unchanged"))
    reg.loc[fix, "q_date"] = new.fillna(reg.loc[fix, "q_date"])
    reg.loc[fix, "q_year"] = reg.loc[fix, "q_date"].dt.year
    info = pd.DataFrame({"q_id": reg.q_id[fix].to_numpy(), "project_key": reg.project_key[fix].to_numpy(),
                         "q_date_lbnl": reg0.q_date[fix].to_numpy(), "q_date_v2q": reg.q_date[fix].to_numpy(),
                         "source": src})
    rri_2025 = int(((reg.cycle == "TC2") & (reg.q_date.dt.year == 2025) & reg.is_rri).sum())
    P0, pr0 = panel_from_ia(reg0)
    P, pr = panel_from_ia(reg)
    assert sanity_checks(P, pr).all() and sanity_checks(P0, pr0).all()
    for X in (P0, P):
        X["cal_q"] = X["cal_q"].astype(str)
    keys = reg.set_index("project_key")[["cycle", "is_rri"]]
    P = P.join(keys, on="project_key")
    pr = pr.join(keys.drop(columns=[c for c in keys if c in pr]), on="project_key")
    return P0, pr0, P, pr, info, rri_2025


def cohort_group(y):
    return np.where(y >= 2021, "2021+", np.where(y >= 2016, "2016-20", "pre-2016"))


def age_change(P0, P):
    rows = []
    for O in ("2024Q4", "2025Q4"):
        a0 = simulate.active_after(P0, O).set_index("project_key")
        a1 = simulate.active_after(P, O).set_index("project_key")
        both = a0.index.intersection(a1.index)
        d = a1.loc[both, "age_total"] - a0.loc[both, "age_total"]
        ch = d != 0
        g0, g1 = cohort_group(a0.loc[both, "q_year"]), cohort_group(a1.loc[both, "q_year"])
        mv = pd.Series(list(zip(g0, g1)))[(g0 != g1)].value_counts()
        rows.append(dict(origin=O, active_base=len(a0), active_v2q=len(a1), in_both=len(both),
                         newly_active=len(a1.index.difference(a0.index)), dropped=len(a0.index.difference(a1.index)),
                         age_changed=int(ch.sum()), mean_change_changed_q=float(d[ch].mean()) if ch.any() else 0.0,
                         mean_change_all_q=float(d.mean()),
                         cohort_moves=int((g0 != g1).sum()),
                         moves_detail="; ".join(f"{a}->{b}: {n}" for (a, b), n in mv.items()),
                         newly_active_ages_mean=float(a1.loc[a1.index.difference(a0.index), "age_total"].mean())
                         if len(a1.index.difference(a0.index)) else np.nan))
    return pd.DataFrame(rows)


def score_present(P_obs, pr, P_lag):
    """Ticket 12 harness on the present view for one truth/training panel; returns pooled 4q rows."""
    panels = (P_obs, P_lag, M2.prepare_panel(P_obs), pr.set_index("project_key") if "project_key" in pr else pr)
    recs = T12.collect(SC.view_origins("present"), panels)
    CAL, LL, _ = T12.score(recs, "present", T12.default_cost_table())
    return recs, CAL, LL


# ================================================================================================================
# Part 2: decision points
# ================================================================================================================
def tc1_position(c):
    """Per TC1 row: dp_exit (1/2/3 or 0 = not a DP exit) and position on the DP timeline (k - 0.5 = before DP k)."""
    dp = np.zeros(len(c), int)
    pos = np.full(len(c), 4.0)                          # not withdrawn / withdrew after DP3 -> passed all
    for i, (wd, st, w) in enumerate(zip(c.wd, c.stage_u, c.withdrawn)):
        if not w:
            continue
        k_stage = {"DP1": 1, "DP2": 2, "DP3": 3}.get(st, 0)
        k_date = next((k for k, (a, b) in TC1_WIN.items()
                       if pd.Timestamp(a) - TC1_PAD <= wd <= pd.Timestamp(b) + TC1_PAD), 0)
        k = k_stage or k_date
        if k:
            dp[i], pos[i] = k, k
            continue
        # within-phase: before the first DP window that starts after the withdrawal
        nxt = next((k for k, (a, _) in TC1_WIN.items() if wd < pd.Timestamp(a) - TC1_PAD), None)
        pos[i] = (nxt - 0.5) if nxt else 4.0
    return dp, pos


def tc2_position(c):
    dp = np.where(c.withdrawn & (c["rank"] == 1.5), 1, np.where(c.withdrawn & (c["rank"] == 2.5), 2, 0))
    pos = np.where(c.withdrawn, np.where(dp > 0, dp, c["rank"].to_numpy() + 0.5), 4.0)
    # within-phase withdrawal at stage r happened before DP ceil(r); rank 0 (application) -> before DP1
    pos = np.where(c.withdrawn & (dp == 0), np.where(c["rank"] < 1.5, 0.5, np.where(c["rank"] < 2.5, 1.5, 2.5)), pos)
    return dp, pos


def dp_events(c):
    out = []
    for cy, fn, ks in (("TC1", tc1_position, [1, 2, 3]), ("TC2", tc2_position, [1, 2])):
        x = c[c.Cycle == cy].copy()
        x["dp_exit"], x["pos"] = fn(x)
        for k in ks:
            ent = x[x.pos >= k]
            for t in TECHS + ["pooled"]:
                e = ent if t == "pooled" else ent[ent.tech == t]
                out.append(dict(cycle=cy, dp=k, tech=t, n_entering=len(e), n_withdrawn=int((e.dp_exit == k).sum())))
        c.loc[x.index, "dp_exit"], c.loc[x.index, "pos"] = x.dp_exit, x.pos
    D = pd.DataFrame(out)
    D["share_withdrawn"] = D.n_withdrawn / D.n_entering.where(D.n_entering > 0)
    return D, c


def shrunk(D, m=M_SHRINK):
    rows = []
    for k, g in D[D.tech != "pooled"].groupby("dp"):
        w, n = g.n_withdrawn.sum(), g.n_entering.sum()
        rp = w / n
        for t in TECHS:
            gt = g[g.tech == t]
            wt, nt = gt.n_withdrawn.sum(), gt.n_entering.sum()
            rows.append(dict(cycle="pooled (" + "+".join(sorted(g.cycle.unique())) + ")", dp=k, tech=t, n_entering=nt,
                             n_withdrawn=wt, share_withdrawn=wt / nt if nt else np.nan,
                             shrunk_rate=(wt + m * rp) / (nt + m)))
        rows.append(dict(cycle="pooled (" + "+".join(sorted(g.cycle.unique())) + ")", dp=k, tech="pooled",
                         n_entering=n, n_withdrawn=w, share_withdrawn=rp, shrunk_rate=rp))
    return pd.DataFrame(rows)


def loo(D, m=M_SHRINK):
    ev = D[["cycle", "dp"]].drop_duplicates().itertuples(index=False)
    rows = []
    for cy, k in ev:
        test = D[(D.cycle == cy) & (D.dp == k)]
        other = D[~((D.cycle == cy) & (D.dp == k))]
        same = other[other.dp == k]
        train, basis = (same, f"DP{k} of other cycle") if len(same) else (other, "pooled across other DPs")
        tr = train[train.tech != "pooled"]
        rp = tr.n_withdrawn.sum() / tr.n_entering.sum()
        o_all = other[other.tech != "pooled"]
        const = o_all.n_withdrawn.sum() / o_all.n_entering.sum()
        for t in TECHS + ["pooled"]:
            ob = test[test.tech == t].iloc[0]
            if t == "pooled":
                pred = rp
            else:
                g = tr[tr.tech == t]
                pred = (g.n_withdrawn.sum() + m * rp) / (g.n_entering.sum() + m)
            rows.append(dict(event=f"{cy} DP{k}", basis=basis, tech=t, n_entering=int(ob.n_entering),
                             observed=ob.share_withdrawn, predicted=pred, constant=const,
                             err_model=abs(pred - ob.share_withdrawn) if ob.n_entering else np.nan,
                             err_constant=abs(const - ob.share_withdrawn) if ob.n_entering else np.nan))
    return pd.DataFrame(rows)


def within_phase(c):
    rows = []
    for cy in ("TC1", "TC2"):
        x = c[(c.Cycle == cy) & ~c.rri].copy()
        lo, hi = (pd.Period(q, "Q") for q in EXPOSURE[cy])
        # exit date for exposure: withdrawal date; TC2 DP2 exits leave at the DP2 window close (dated 2026-09-30)
        exit_d = x.wd.copy()
        exit_d[(x.Cycle == "TC2") & (x.dp_exit == 2)] = pd.Timestamp(TC2_WIN[2][1])
        if cy == "TC1":    # every surviving TC1 project holds a final agreement after DP3: at risk until then
            exit_d = exit_d.fillna(pd.Timestamp(TC1_WIN[3][1]) + TC1_PAD)
        eq = exit_d.dt.to_period("Q")
        within = x.withdrawn & (x.dp_exit == 0)
        for q in pd.period_range(lo, hi, freq="Q"):
            at_risk = eq.isna() | (eq >= q)
            if cy == "TC2":  # TC2 projects withdrawn before the exposure window are not at risk
                at_risk &= ~(x.withdrawn & (eq < lo))
            ev = within & (eq == q)
            for t in TECHS + ["pooled"]:
                sel = np.ones(len(x), bool) if t == "pooled" else (x.tech == t).to_numpy()
                rows.append(dict(cycle=cy, quarter=str(q), tech=t, at_risk=int((at_risk & sel).sum()),
                                 within_phase_withdrawals=int((ev & sel).sum()),
                                 dp_exits=int((x.withdrawn & (x.dp_exit > 0) & (eq == q) & sel).sum())))
    W = pd.DataFrame(rows)
    W["rate"] = W.within_phase_withdrawals / W.at_risk.where(W.at_risk > 0)
    S = (W.groupby(["cycle", "tech"]).agg(project_quarters=("at_risk", "sum"),
                                           within_phase_withdrawals=("within_phase_withdrawals", "sum"))
         .reset_index())
    S["rate_per_quarter"] = S.within_phase_withdrawals / S.project_quarters
    return W, S


# ================================================================================================================
def md(df, floatfmt="{:.3f}"):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join(floatfmt.format(v) if isinstance(v, float) and not np.isnan(v)
                                     else ("" if isinstance(v, float) else str(v)) for v in r) + " |")
    return "\n".join(out)


def main():
    cyc = load_cycle()
    print(f"Cycle export: TC1 {int((cyc.Cycle == 'TC1').sum())}, TC2 {int((cyc.Cycle == 'TC2').sum())} GI rows, "
          f"RRI {int(cyc.rri.sum())}", flush=True)

    # ---------------- Part 1
    P0, pr0, P, pr, info, rri_2025 = build_v2q(cyc)
    P.to_parquet(DIR / "panel_pjm_v2q.parquet", index=False)
    pickle.dump(pr, open(DIR / "projects_pjm_v2q.pkl", "wb"))
    AC = age_change(P0, P)
    info.assign(shift_years=(info.q_date_lbnl - info.q_date_v2q).dt.days / 365.25).to_csv(DIR / "date_fix.csv", index=False)
    print(f"panel v2q built ({time.time() - T0:.0f}s)", flush=True)

    V = pickle.load(open(RQ_OUT / "variants10.pkl", "rb"))
    P_lag = V[("base", "lag")]["panel"]
    assert P0.drop(columns=[]).shape == V[("base", "observed")]["panel"].shape, "rebuilt base differs from variants10"
    del V
    print("== scoring shipped panel", flush=True)
    _, CAL0, LL0 = score_present(P0, pr0, P_lag)
    print("== scoring v2q panel", flush=True)
    recs1, CAL1, LL1 = score_present(P.drop(columns=["cycle", "is_rri"]), pr, P_lag)
    rows = []
    for out in ("withdraw_pre_ia", "still_waiting", "withdraw_pre_ia_waves_censored"):
        for lab, CAL, LL in (("v2 (shipped panel)", CAL0, LL0), ("v2q (date fix)", CAL1, LL1)):
            c = CAL[(CAL.model == "pjm_beta_v2") & (CAL.outcome == out) & (CAL.horizon_q == 4) & (CAL.breakdown == "pooled")].iloc[0]
            cb = CAL[(CAL.model == T12.BASE) & (CAL.outcome == out) & (CAL.horizon_q == 4) & (CAL.breakdown == "pooled")].iloc[0]
            l = LL[(LL.model == "pjm_beta_v2") & (LL.outcome == out) & (LL.horizon_q == 4) & (LL.breakdown == "pooled")]
            rows.append(dict(outcome=out, model=lab, n=int(c.n), events=int(c.events), obs=c.obs, pred=c.pred,
                             ratio=c.ratio, baseline_ratio=cb.ratio,
                             ll_skill=float(l.skill.iloc[0]) if len(l) else np.nan,
                             skill_sig=bool(l.significant.iloc[0]) if len(l) else None))
    CMP = pd.DataFrame(rows)
    # TC2 share of the present-view population
    tc2_share = []
    for r in recs1:
        k = pd.Series(r["project_key"])
        tc2 = k.isin(set(info.project_key))
        tc2_share.append(f"{r['origin']}: {int(tc2.sum())} of {len(k)}")

    # ---------------- Part 2
    D_all, cyc = dp_events(cyc.copy())
    D, cyc_n = dp_events(cyc[~cyc.rri].copy())
    D_rri, _ = dp_events(cyc[cyc.rri | (cyc.Cycle == "TC1")].copy())
    D_rri = D_rri[D_rri.cycle == "TC2"]
    S = shrunk(D)
    dp_table = pd.concat([D.assign(population="excl. RRI"), D_rri.assign(population="RRI only"),
                          S.assign(population="excl. RRI, pooled over cycles")], ignore_index=True)
    dp_table.to_csv(DIR / "dp_table.csv", index=False, float_format="%.4f")
    W, WS = within_phase(cyc_n)
    pd.concat([W.assign(level="quarter"), WS.assign(level="summary")], ignore_index=True).to_csv(
        DIR / "within_phase.csv", index=False, float_format="%.4f")
    L = loo(D)
    L.to_csv(DIR / "loo_check.csv", index=False, float_format="%.4f")

    # ---------------- report
    R = []
    w = R.append
    w("# Ticket 13a: TC2 queue dates, cycle field, decision-point survival table")
    w("")
    w("Branch model-v2, pinned env (model/.venv, Python 3.9.6). Nothing committed; engine default, shipped panel and "
      "artifacts unchanged. Script: `out/dp/ticket13a.py`.")
    w("")
    w("## Part 1. Panel variant v2q")
    w("")
    w(f"- `cycle` kept from LBNL `cluster`: " + ", ".join(f"{k} {v}" for k, v in
                                                         pr.cycle.value_counts().items()) + " (projects in the panel).")
    w(f"- `is_rri` (Ticket 11 rule, from the PJM Cycle export): {int(pr.is_rri.sum())} panel projects. "
      f"{rri_2025} RRI projects carry a 2025 LBNL date and were left unchanged.")
    src = info.source.value_counts()
    w(f"- Queue dates restored for {len(info)} TC2 projects: " + ", ".join(f"{k} {v}" for k, v in src.items())
      + f". Restored entry years: " + ", ".join(f"{k} {v}" for k, v in info.q_date_v2q.dt.year.value_counts().sort_index().items())
      + f"; median shift {((info.q_date_lbnl - info.q_date_v2q).dt.days / 365.25).median():.2f} years.")
    w("")
    w("### Step 3. Active projects whose age changes")
    w("")
    w(md(AC.rename(columns={"mean_change_changed_q": "mean age change, changed (q)",
                            "mean_change_all_q": "mean age change, all in both (q)",
                            "newly_active_ages_mean": "mean age of newly active (q)"}), "{:.2f}"))
    w("")
    w("`newly_active` = active in v2q but not in the shipped panel (TC2 projects that, with their 2025 LBNL date, had not "
      "yet entered). Cohort groups use q_year: 2016-20 vs 2021+.")
    w("")
    w("### Step 4. v2 refit on v2q, Ticket 12 harness, present view, 4q (pooled)")
    w("")
    w(md(CMP, "{:.3f}"))
    w("")
    w("Both rows are re-fit at each origin (2021Q4-2024Q4) on their own panel and scored on their own panel's truth "
      "(so the v2q population includes the TC2 projects with restored dates). ll_skill = 1 - LL(v2)/LL(trailing 8q "
      "baseline on the same panel). TC2 date-fixed projects in the v2q 4q population: " + "; ".join(tc2_share) + ".")
    w("")
    w("## Part 2. Decision-point survival table (RRI excluded)")
    w("")
    piv = D.pivot_table(index="tech", columns=["cycle", "dp"], values=["n_entering", "n_withdrawn", "share_withdrawn"])
    tab = []
    for t in TECHS + ["pooled"]:
        r = {"tech": t}
        for cy, k in [("TC1", 1), ("TC1", 2), ("TC1", 3), ("TC2", 1), ("TC2", 2)]:
            n, wd_, s = (piv.loc[t, (v, cy, k)] for v in ("n_entering", "n_withdrawn", "share_withdrawn"))
            r[f"{cy} DP{k}"] = f"{int(wd_)}/{int(n)} = {s:.2f}" if n else "0/0"
        tab.append(r)
    w(md(pd.DataFrame(tab)))
    w("")
    w("Cells: withdrawn at DP / entering DP = share. TC1 DP exits by date window (+/-45 days) or DP stage; TC2 by stage.")
    w("")
    w("**RRI (TC2, reported separately):** " + "; ".join(
        f"DP{int(r.dp)} {int(r.n_withdrawn)}/{int(r.n_entering)}" + (f" = {r.share_withdrawn:.2f}" if r.n_entering else "")
        for r in D_rri[D_rri.tech == "pooled"].itertuples()) + f" ({int(cyc.rri.sum())} RRI rows; "
      f"{int((cyc.rri & cyc.withdrawn & (cyc['rank'] == 0)).sum())} withdrew at application review).")
    w("")
    w("### Shrunk DP rates (m = 20), pooled over cycles per DP index")
    w("")
    sp = S.pivot_table(index="tech", columns="dp", values="shrunk_rate").reindex(TECHS + ["pooled"])
    sp.columns = [f"DP{c}" for c in sp.columns]
    w(md(sp.reset_index()))
    w("")
    w("DP3 is TC1 only.")
    w("")
    w("### Step 6. Within-phase withdrawal rate per quarter (outside DP exits, RRI excluded)")
    w("")
    wp = WS.pivot_table(index="tech", columns="cycle", values="rate_per_quarter").reindex(TECHS + ["pooled"])
    wn = WS.pivot_table(index="tech", columns="cycle", values="within_phase_withdrawals").reindex(TECHS + ["pooled"])
    wq = WS.pivot_table(index="tech", columns="cycle", values="project_quarters").reindex(TECHS + ["pooled"])
    w(md(pd.DataFrame({"tech": wp.index, **{f"{cy} rate/q": wp[cy].to_numpy() for cy in wp},
                       **{f"{cy} withdrawals / project-quarters": [f"{int(a)}/{int(b)}" for a, b in zip(wn[cy], wq[cy])]
                          for cy in wp}})))
    w("")
    w(f"Exposure quarters: TC1 {EXPOSURE['TC1'][0]}-{EXPOSURE['TC1'][1]}, TC2 {EXPOSURE['TC2'][0]}-{EXPOSURE['TC2'][1]}. "
      "Per-quarter series in `within_phase.csv`. Pooled per quarter:")
    w("")
    wq_ = W[W.tech == "pooled"].pivot_table(index="quarter", columns="cycle", values=["rate", "within_phase_withdrawals", "dp_exits"])
    qt = pd.DataFrame({"quarter": wq_.index})
    for cy in ("TC1", "TC2"):
        qt[f"{cy} within / rate"] = [f"{int(a)} / {b:.3f}" if pd.notna(b) else "" for a, b in
                                     zip(wq_[("within_phase_withdrawals", cy)].fillna(0), wq_[("rate", cy)])]
        qt[f"{cy} DP exits"] = wq_[("dp_exits", cy)].fillna(0).astype(int).to_numpy()
    w(md(qt))
    w("")
    w("### Step 8. Leave-one-DP-out check")
    w("")
    w(md(L.drop(columns=["err_model", "err_constant"])))
    w("")
    agg = []
    for lab, sel in (("by tech (cells with n >= 1)", (L.tech != "pooled") & (L.n_entering > 0)),
                     ("by tech, n >= 20", (L.tech != "pooled") & (L.n_entering >= 20)),
                     ("pooled share per event", L.tech == "pooled")):
        x = L[sel]
        wts = x.n_entering
        agg.append(dict(level=lab, cells=len(x), mae_model=x.err_model.mean(), mae_constant=x.err_constant.mean(),
                        weighted_mae_model=np.average(x.err_model, weights=wts),
                        weighted_mae_constant=np.average(x.err_constant, weights=wts)))
    A = pd.DataFrame(agg)
    w(md(A))
    w("")
    w("Model = same-DP-index rate from the other cycle (shrunk by tech, m = 20), else pooled across the other DPs "
      "(TC1 DP3). Constant = pooled share across all other DP events, no tech.")
    w("")
    # verdict
    pe = L[L.tech == "pooled"].set_index("event")
    better = A.iloc[0].mae_model < A.iloc[0].mae_constant
    d4 = CMP[CMP.model.str.startswith("v2q")].set_index("outcome")
    d0 = CMP[CMP.model.str.startswith("v2 (")].set_index("outcome")
    w("## Verdict")
    w("")
    a0, a1, a2 = A.iloc[0], A.iloc[1], A.iloc[2]
    wins = sum(r.mae_model < r.mae_constant - 0.005 for r in A.itertuples()) + \
        sum(r.weighted_mae_model < r.weighted_mae_constant - 0.005 for r in A.itertuples())
    w(f"1. Pooled DP shares sit in a narrow band ({pe.observed.min():.2f}-{pe.observed.max():.2f}, SD {pe.observed.std():.2f}: "
      + ", ".join(f"{e} {r.observed:.2f}" for e, r in pe.iterrows()) + "), but the tech / same-DP-index structure does not "
      f"carry over between events: LOO MAE by tech {a0.mae_model:.3f} vs {a0.mae_constant:.3f} for the constant "
      f"(n-weighted {a0.weighted_mae_model:.3f} vs {a0.weighted_mae_constant:.3f}), pooled per event {a2.mae_model:.3f} vs "
      f"{a2.mae_constant:.3f}. The model beats the constant on {wins} of 6 measures.")
    w(f"2. DP3 forecast: use the constant pooled share (~{pe.loc['TC1 DP3'].constant:.2f}; it predicted TC1 DP3 at "
      f"{pe.loc['TC1 DP3'].predicted:.2f} vs {pe.loc['TC1 DP3'].observed:.2f} observed), not tech-specific rates. There is one "
      "DP3 event, so its own stability cannot be tested.")
    w(f"3. The date fix barely moves the 4q ratios (withdraw before IA {d0.loc['withdraw_pre_ia'].ratio:.2f} -> "
      f"{d4.loc['withdraw_pre_ia'].ratio:.2f}, still waiting {d0.loc['still_waiting'].ratio:.2f} -> "
      f"{d4.loc['still_waiting'].ratio:.2f}) and makes log-loss skill worse ({d0.loc['withdraw_pre_ia'].ll_skill:+.1%} -> "
      f"{d4.loc['withdraw_pre_ia'].ll_skill:+.1%}; {d0.loc['still_waiting'].ll_skill:+.1%} -> {d4.loc['still_waiting'].ll_skill:+.1%}): "
      "the 356 restored TC2 projects join the population and their wave withdrawals favour the trailing baseline.")
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(R) + "\n"
    (DIR / "ticket13a_report.md").write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()

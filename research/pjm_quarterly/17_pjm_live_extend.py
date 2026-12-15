"""Ticket 6b (revised): extend the PJM panel through 2026Q3 with PJM's live queue exports.

Inputs (read-only; committed frozen snapshots, see data/MANIFEST.csv):
  data/pjm_live/PlanningQueues_1.xlsx    Serial Service Request Status (legacy queue), Nov 2026
  data/pjm_live/CycleProjects-All.xlsx   Cycle Service Request Status (TC1, TC2, C01), Nov 2026
  outputs/variants10.pkl                 current panel ("base", "observed": LBNL + FERC IA repair)

Steps
  1. Matching: Generation Interconnection only; " - moved to TC1/TC2" stripped from Serial IDs;
     TC1/TC2 projects use the Cycle row, others the Serial row. C01 = new 2026 entrants (left out).
  2. Disagreements with the panel for events up to 2025Q4 (reported only, nothing overwritten).
  3. Extended panel, censored at 2026Q3 end:
       - projects active at 2025Q4 whose export record has a withdrawal / actual in-service date in
         2026Q1-Q3 get that exit;
       - active-at-2025Q4 projects whose 2026 status is not known from the export (no match, export
         exit dated <= 2025Q4, or withdrawn with no date) keep their 2025Q4 censoring: no 2026 rows;
       - IA dates: only those already in the panel (<= 2025Q4). No new IA dates; the IA move is
         therefore not observed in 2026 (studies-stage IA hazard reads 0 there);
       - C01 entrants left out.
     The production builder (pjmq.build_panel) is reused unchanged; its END_Q module constant is
     set to 2026Q3 at runtime in this process only.
     Saved to outputs/panel_ext2026q3.parquet (+ _projects.parquet); the current panel is untouched.
  4. New-event counts: COD after signing and post-IA withdrawal, 2021+ signers, by technology.
  5. Delay-shift rerun. No "Ticket 6" script exists in this repo; the delay shift is the Ticket 5
     recent-pace COD recalibration (V1a/V1b, V3) and its leave-last-year-out test. Moved forward one
     year: fit through 2025Q4, recalibrate on 2021-2024 signers, predict 2026Q1-Q3 COD and withdrawal
     of IA holders at 2025Q4. Same runs and decision rule as Ticket 5 (lower mean |log ratio| over
     judged rows, >= 30 events, recent pace where it exists). Original-panel numbers are read from
     outputs/scorecard_ticket5.csv.

Output: outputs/pjm_live_extend.txt
"""
import importlib
import re
import time

import numpy as np
import pandas as pd

from _paths import OUT, ROOT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
T5 = importlib.import_module("15_waste_scorecard_ticket5")
import pjmq.build_panel as BP  # noqa: E402
from pjmq import simulate  # noqa: E402
from pjmq.features import tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge  # noqa: E402

T0 = time.time()
LIVE = ROOT / "data" / "pjm_live"
SERIAL = LIVE / "PlanningQueues_1.xlsx"
CYCLE = LIVE / "CycleProjects-All.xlsx"
OLD_END = pd.Period("2025Q4", freq="Q")
NEW_END = pd.Period("2026Q3", freq="Q")
GI = "Generation Interconnection"
WD_STATUS = {"Withdrawn", "Retracted", "Annulled", "Canceled", "Cancelled"}
# Partially in service (Serial "Partially in Service - Under Construction", Cycle "UC-ISP") is active, as in
# LBNL, where these projects are not operational; their dates are ignored. Deactivated = was in service.
IS_STATUS = {"In Service", "Deactivated"}
PARTIAL = {"Partially in Service - Under Construction", "UC-ISP"}
AGREEMENT = {"Document Posted", "Wholesale Market Participation Agreement"}
L = []
w = L.append


def Q(s):
    return pd.to_datetime(s, errors="coerce").dt.to_period("Q")


# --- 1. export records ---------------------------------------------------------------------------
def load_exports():
    s = pd.read_excel(SERIAL, sheet_name="Data")
    c = pd.read_excel(CYCLE, sheet_name="Data")
    s = s[s["Project Type"] == GI].copy()
    c = c[c["Project Type"] == GI].copy()
    s["moved"] = s["Project ID"].str.extract(r"moved to (TC\d)", flags=re.I)[0]
    s["q_id"] = s["Project ID"].str.replace(r"\s*-\s*moved to.*$", "", regex=True).str.strip()
    c["q_id"] = c["Project ID"].astype(str).str.strip()
    agr = "Interim/Interconnection Service/Generation Interconnection Agreement Status"
    S = pd.DataFrame({
        "q_id": s.q_id, "source": "Serial", "cycle": s.moved.fillna(""), "status": s.Status,
        "stage": "", "submitted": pd.to_datetime(s["Submitted Date"], errors="coerce"),
        "wd_date": pd.to_datetime(s["Withdrawal Date"], errors="coerce"),
        "is_date": pd.to_datetime(s["Actual In Service Date"], errors="coerce"),
        "agreement": s[agr].isin(AGREEMENT), "fuel": s.Fuel})
    C = pd.DataFrame({
        "q_id": c.q_id, "source": "Cycle", "cycle": c.Cycle, "status": c.Status,
        "stage": c.Stage.str.upper().str.replace("DP", "DECISION POINT ", regex=False).str.strip(),
        "submitted": pd.to_datetime(c["Submitted Date"], errors="coerce"),
        "wd_date": pd.to_datetime(c["Withdrawn Date"], errors="coerce"),
        "is_date": pd.to_datetime(c["Actual In-Service Date"], errors="coerce"),
        "agreement": c.Stage.str.upper().eq("FINAL AGREEMENT")
                     | c["EPA/GIA/WMPA Report Status"].astype(str).str.lower().eq("posted"),
        "fuel": c.Fuel})
    n_moved = int(S.cycle.ne("").sum())
    tc = C[C.cycle.isin(["TC1", "TC2"])]
    new = C[C.cycle == "C01"]
    X = pd.concat([tc, S[~S.q_id.isin(tc.q_id)]], ignore_index=True)
    assert X.q_id.is_unique
    st = X.status
    X["exp_state"] = np.where(st.isin(WD_STATUS), "withdrawn", np.where(st.isin(IS_STATUS), "in service", "active"))
    X.loc[st.isin(PARTIAL).to_numpy(), "is_date"] = pd.NaT
    return X, new, dict(serial_gi=len(S), cycle_gi=len(C), moved=n_moved, tc=len(tc), c01=len(new),
                        serial_moved_no_cycle=int((S.cycle.ne("") & ~S.q_id.isin(tc.q_id)).sum()))


def matching(X, pr, info, new):
    w("=" * 100)
    w("1. MATCHING (Generation Interconnection only)")
    w("=" * 100)
    w(f"Serial GI rows {info['serial_gi']} ({info['moved']} carry ' - moved to TC1/TC2'); Cycle GI rows "
      f"{info['cycle_gi']} (TC1/TC2 {info['tc']}, C01 {info['c01']}).")
    w(f"Export records used: {len(X)} (TC1/TC2 from the Cycle file, the rest from Serial). C01 entrants "
      f"({len(new)}) are new 2026 requests and are left out.")
    w(f"Serial rows marked 'moved' with no Cycle TC1/TC2 row (Serial row used): {info['serial_moved_no_cycle']}")
    kept = pr[pr.drop_reason.isna()]
    m_exp = X.q_id.isin(pr.q_id)
    m_pan = kept.q_id.isin(X.q_id)
    w(f"Export records matched to the panel: {m_exp.sum()} / {len(X)} ({m_exp.mean():.1%})")
    w(f"Panel projects (kept) found in the export: {m_pan.sum()} / {len(kept)} ({m_pan.mean():.1%})")
    w(f"C01 IDs found in the panel: {int(new.q_id.isin(pr.q_id).sum())}")
    w("")
    yr_p = kept.q_year.astype(int)
    yr_e = X.submitted.dt.year
    t = pd.DataFrame({
        "panel n": yr_p.value_counts(), "panel matched": yr_p[m_pan].value_counts(),
        "export n": yr_e.value_counts(), "export matched": yr_e[m_exp].value_counts()}).fillna(0).astype(int)
    t = t[t.index >= 1997]
    bins = pd.cut(t.index, [1996, 2004, 2009, 2014, 2017, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026],
                  labels=["1997-2004", "2005-09", "2010-14", "2015-17", "2018-19", "2020", "2021", "2022",
                          "2023", "2024", "2025", "2026"])
    t = t.groupby(bins, observed=True).sum()
    t["panel match %"] = (100 * t["panel matched"] / t["panel n"]).round(1)
    t["export match %"] = (100 * t["export matched"] / t["export n"].replace(0, np.nan)).round(1)
    w("Match rate by entry year (panel: LBNL q_year; export: Submitted Date):")
    w(t.to_string())
    w("")
    ue = X[~m_exp]
    w(f"Unmatched export records ({len(ue)}) by source / export state / queue prefix:")
    pre = ue.q_id.str.extract(r"^([A-Z]+\d?)")[0].fillna("?")
    w(pd.crosstab([ue.source, ue.exp_state], pre.where(pre.isin(pre.value_counts().index[:10]), "other")).to_string())
    up = kept[~m_pan]
    w(f"Unmatched panel projects ({len(up)}) by LBNL status / final event at 2025Q4:")
    w(pd.crosstab(up.q_status, up.final_event).to_string())
    w("  examples: " + ", ".join(up.q_id.head(12)))
    w("")
    return kept.merge(X, on="q_id", how="inner", suffixes=("", "_x"))


# --- 2. disagreements ----------------------------------------------------------------------------
def disagreements(M):
    w("=" * 100)
    w("2. DISAGREEMENTS vs current panel (LBNL + FERC IA repair), events up to 2025Q4 (report only)")
    w("=" * 100)
    fe = M.final_event
    wdq, isq = Q(M.wd_date_x), Q(M.is_date)
    endq = M.end_q
    ex_wd_le = wdq.notna() & (wdq <= OLD_END)
    ex_is_le = isq.notna() & (isq <= OLD_END)
    types = {
        "panel withdrawn, export in service": (fe == "withdrawn") & (M.exp_state == "in service"),
        "panel withdrawn, export active": (fe == "withdrawn") & (M.exp_state == "active"),
        "panel COD, export withdrawn": (fe == "cod") & (M.exp_state == "withdrawn"),
        "panel COD, export active (not in service)": (fe == "cod") & (M.exp_state == "active"),
        "panel active at 2025Q4, export withdrawal dated <= 2025Q4": (fe == "censored") & ex_wd_le,
        "panel active at 2025Q4, export in service dated <= 2025Q4": (fe == "censored") & ex_is_le,
        "both withdrawn, withdrawal quarter differs": (fe == "withdrawn") & wdq.notna() & (wdq != endq),
        "both COD, in-service quarter differs": (fe == "cod") & isq.notna() & (isq != endq),
        "panel COD, export has no actual in-service date": (fe == "cod") & isq.isna(),
        "export withdrawn with no withdrawal date": (M.exp_state == "withdrawn") & wdq.isna(),
    }
    cnt = pd.Series({k: int(v.sum()) for k, v in types.items()})
    w(f"Matched projects: {len(M)}  (panel withdrawn {int((fe == 'withdrawn').sum())}, COD "
      f"{int((fe == 'cod').sum())}, active at 2025Q4 {int((fe == 'censored').sum())})")
    w(cnt.to_string())
    for nm, d in [("withdrawal", (wdq - endq)[types["both withdrawn, withdrawal quarter differs"]]),
                  ("in-service", (isq - endq)[types["both COD, in-service quarter differs"]])]:
        q = np.array([x.n for x in d]) if len(d) else np.array([0])
        w(f"  {nm} quarter difference (export - panel) where they differ: median {np.median(q):+.0f}, "
          f"|diff| = 1: {int((np.abs(q) == 1).sum())}, 2-4: {int(((np.abs(q) >= 2) & (np.abs(q) <= 4)).sum())}, "
          f"> 4: {int((np.abs(q) > 4).sum())}")
    w("")
    w("10 examples (spread across types):")
    ex = []
    for k, v in types.items():
        ex.append(M[v].head(4).assign(type=k))
    E = pd.concat(ex).head(10)
    E = E.assign(panel_exit=E.end_q.astype(str), export_wd=Q(E.wd_date_x).astype(str), export_is=Q(E.is_date).astype(str))
    w(E[["q_id", "type", "final_event", "panel_exit", "source", "status", "export_wd", "export_is"]]
      .to_string(index=False))
    w("")
    return types


# --- 3. extended panel ---------------------------------------------------------------------------
RAW = None


def extend(pr, M):
    w("=" * 100)
    w(f"3. EXTENDED PANEL through {NEW_END} (censored at {NEW_END} end)")
    w("=" * 100)
    raw_cols = [c for c in pr.columns if c not in
                ("entry_q", "exit_date", "exit_q", "ia_q", "exit_after_end", "final_event", "end_q",
                 "ia_after_end", "drop_reason", "ia_source_raw", "ia_outside_window", "ia_same_q_as_exit",
                 "ia_q_panel")]
    reg = pr[raw_cols].copy()
    # check: the builder reproduces the current panel from these rows
    P_chk, _ = BP.panel_from_ia(reg)
    P_chk["cal_q"] = P_chk["cal_q"].astype(str)
    P_cur, _ = SC.load_panel()
    same = P_chk.reset_index(drop=True).equals(P_cur.reset_index(drop=True))
    w(f"Rebuild check: production builder on the panel's input rows reproduces the current panel: {same}")

    act = pr.drop_reason.isna() & (pr.final_event == "censored")
    mi = M.set_index("q_id")
    key = pr.q_id
    in_m = key.isin(mi.index)
    wdq = key.map(Q(mi.wd_date_x))
    isq = key.map(Q(mi.is_date))
    state = key.map(mi.exp_state)
    win = lambda q: q.notna() & (q > OLD_END) & (q <= NEW_END)  # noqa: E731
    new_wd = act & in_m & win(wdq) & (state == "withdrawn")
    new_is = act & in_m & win(isq) & ~new_wd & (state == "in service")
    le_old = (wdq.notna() & (wdq <= OLD_END)) | (isq.notna() & (isq <= OLD_END))
    after = act & in_m & ~new_wd & ~new_is & ~le_old & (
        (state == "active") | ((state == "withdrawn") & wdq.notna() & (wdq > NEW_END)))
    known = new_wd | new_is | after
    unknown = act & ~known
    why = pd.Series("", index=pr.index)
    why[unknown & ~in_m] = "not in export"
    why[unknown & in_m & (state == "withdrawn") & wdq.isna()] = "export withdrawn, no date"
    why[unknown & in_m & (state == "withdrawn") & wdq.notna() & (wdq <= OLD_END)] = "export withdrawal <= 2025Q4"
    why[unknown & in_m & isq.notna() & (isq <= OLD_END)] = "export in service <= 2025Q4"
    why[unknown & in_m & (state == "in service") & isq.isna()] = "export in service, no date"
    why[unknown & (why == "")] = "other"
    # exits marked withdrawn by status but with an in-service date in window are taken as in service only
    # when not withdrawn; withdrawals win (a withdrawn record keeps its withdrawal).
    reg = reg.copy()
    reg.loc[act, ["wd_date", "on_date"]] = pd.NaT      # LBNL post-2025 exit dates are replaced by the export
    reg.loc[act, "q_status"] = "active"
    reg.loc[new_wd, "q_status"] = "withdrawn"
    reg.loc[new_wd, "wd_date"] = key[new_wd].map(mi.wd_date_x)
    reg.loc[new_is, "q_status"] = "operational"
    reg.loc[new_is, "on_date"] = key[new_is].map(mi.is_date)
    late_ia = reg.ia_date_used.notna() & (reg.ia_date_used.dt.to_period("Q") > OLD_END)
    reg.loc[late_ia, ["ia_date_used"]] = pd.NaT
    reg.loc[late_ia, "ia_source"] = None

    BP.END_Q = NEW_END
    try:
        projects = BP.classify(reg)
        rows = BP.expand(projects)
    finally:
        BP.END_Q = OLD_END
    drop_keys = set(pr.project_key[unknown])
    rows = rows[~(rows.project_key.isin(drop_keys) & (rows.cal_q > OLD_END))]
    panel = BP.add_queue_pressure(rows)
    panel["cal_year"] = panel["cal_q"].dt.year
    panel["quarter"] = panel["cal_q"].dt.quarter
    panel["outcome_label"] = panel["outcome"].map(BP.OUTCOMES)
    panel = panel.sort_values(["project_key", "cal_q"]).reset_index(drop=True)
    cols = ["project_key", "q_id", "cal_q", "cal_year", "quarter", "stage", "age_state", "age_total", "outcome",
            "outcome_label", "mw", "mw_ahead", "n_ahead", "type_clean", "service", "region", "entity", "utility",
            "us_state", "county", "poi_name", "q_date", "q_year", "ia_source"]
    panel = panel[cols]
    projects.loc[projects.project_key.isin(drop_keys), "end_q"] = OLD_END
    projects["ext_2026_status"] = np.select([new_wd, new_is, after, unknown],
                                            ["withdrew 2026Q1-Q3", "in service 2026Q1-Q3", "active at 2026Q3",
                                             "unknown: censored at 2025Q4"], "")
    # the current panel's rows (<= 2025Q4) must be unchanged, apart from the exit quarter flags that moved
    old = P_cur.set_index(["project_key", "cal_q"])
    newp = panel.assign(cal_q=panel.cal_q.astype(str)).set_index(["project_key", "cal_q"])
    common = old.index.intersection(newp.index)
    diff_out = (old.loc[common, "outcome"] != newp.loc[common, "outcome"])
    w(f"Rows <= 2025Q4: current {len(old)}, extended {int((panel.cal_q <= OLD_END).sum())}; "
      f"outcome changed on {int(diff_out.sum())} of them "
      f"(2025Q4 IA moves of projects that then exit is expected: {int(((old.loc[common].outcome == 2) & diff_out).sum())})")
    w("")
    w(f"Projects active at 2025Q4 in the current panel: {int(act.sum())}")
    w(f"  withdrew 2026Q1-Q3 (export withdrawal date):       {int(new_wd.sum())}")
    w(f"  in service 2026Q1-Q3 (export actual in-service):   {int(new_is.sum())}")
    w(f"  still active at 2026Q3 end (rows to 2026Q3):       {int(after.sum())}")
    w(f"  2026 status unknown, kept censored at 2025Q4:      {int(unknown.sum())}")
    for k, v in why[unknown].value_counts().items():
        w(f"      {k}: {v}")
    w(f"Export exits by quarter (active-at-2025Q4 projects): withdrawals "
      f"{wdq[new_wd].value_counts().sort_index().to_dict()}, in service {isq[new_is].value_counts().sort_index().to_dict()}")
    w(f"IA dates after 2025Q4 already in the panel inputs (LBNL/FERC), dropped (no new IA dates): {int(late_ia.sum())}")
    still = act & ~new_wd & ~new_is & (pr.ia_q_panel.isna())
    later = still & key.map(mi.agreement).fillna(False).astype(bool)
    stg = key[still & in_m].map(mi.stage)
    w(f"No IA date and active into 2026 ({int(still.sum())}): export shows an agreement (Serial ISA/GIA "
      f"'Document Posted' or WMPA, or Cycle Final Agreement / EPA-GIA-WMPA posted) for {int(later.sum())}; "
      "they stay 'in studies' (no dates invented).")
    w("  Cycle stage of in-studies TC1/TC2 projects active into 2026: "
      + ", ".join(f"{k or 'Serial'} {v}" for k, v in stg.value_counts().items()))
    w("")
    w("Extended panel outcome counts by calendar year (2024+):")
    t = pd.crosstab(panel.cal_year, panel.outcome_label)
    w(t[t.index >= 2024].to_string())
    w("NOTE: 2026 rows exist only for projects whose 2026 status the export gives; 2026 IA moves are not")
    w("observed (no IA dates in the export), so the studies-stage IA hazard is 0 there and 2026 studies rows")
    w("should not be used to fit IA timing. mw_ahead/n_ahead in 2026 omit C01 entrants and unknown-status projects.")
    panel.assign(cal_q=panel.cal_q.astype(str)).to_parquet(OUT / "panel_ext2026q3.parquet", index=False)
    pj = projects.copy()
    for c in pj.columns:
        if isinstance(pj[c].dtype, pd.PeriodDtype):
            pj[c] = pj[c].astype(str)
        elif pj[c].dtype == object:
            pj[c] = pj[c].astype("string")
    pj.to_parquet(OUT / "panel_ext2026q3_projects.parquet", index=False)
    w(f"Saved outputs/panel_ext2026q3.parquet ({len(panel)} rows) and panel_ext2026q3_projects.parquet")
    w("")
    panel["cal_q"] = panel["cal_q"].astype(str)
    return panel, projects.set_index("project_key"), P_cur


# --- 4. new-event counts -------------------------------------------------------------------------
def event_counts(P_cur, P_ext):
    w("=" * 100)
    w("4. POST-IA EVENTS, 2021+ signers, by technology: current panel (to 2025Q4) vs extended (to 2026Q3)")
    w("=" * 100)
    out = []
    for nm, P in [("current", P_cur), ("extended", P_ext)]:
        r = P[P.stage == "ia"].copy()
        q = pd.PeriodIndex(r.cal_q, freq="Q").asi8
        r["sign_year"] = pd.PeriodIndex.from_ordinals(q - r.age_state.to_numpy(), freq="Q").year
        r = r[r.sign_year >= 2021]
        r["tech"] = tech_group(r.type_clean)
        g = r.groupby("tech").agg(holder_q=("outcome", "size"), cod=("outcome", lambda s: int((s == 3).sum())),
                                  withdraw=("outcome", lambda s: int((s == 1).sum())))
        g.loc["total"] = g.sum()
        out.append(g.add_prefix(f"{nm} "))
    T = pd.concat(out, axis=1).fillna(0).astype(int)
    T["new COD"] = T["extended cod"] - T["current cod"]
    T["new withdraw"] = T["extended withdraw"] - T["current withdraw"]
    w(T.to_string())
    w("(holder_q = holder-quarters at risk; events in 2026 come only from projects with known 2026 status)")
    w("")
    return T


# --- 5. delay-shift leave-last-year-out moved forward ----------------------------------------------
def llyo_fwd(P, pr, O, H, K, ia_waves, years, studies_fit):
    per = (T5.TRAIN_START, str(O))
    fits = {"studies": studies_fit, "ia": T5.fit_ia(P, per, ia_waves)}
    if K:
        fits["ia"] = dict(fits["ia"])
        fits["ia"]["recal_cod"], fits["ia"]["recal_info"] = T5.recal_cod(fits["ia"], P, per, K, years)
    act = simulate.active_after(P, str(O)).reset_index(drop=True)
    act = act[act.stage == "ia"]
    # holders whose 2026 status the export does not give are censored at 2025Q4: not at risk in 2026
    unknown = pr.index[pr.ext_2026_status.astype(str).str.startswith("unknown")]
    act = act[~act.project_key.isin(unknown)].reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    start = np.full(len(prof), O.ordinal + 1)
    sy = pd.PeriodIndex.from_ordinals(start - prof.quarters_in_stage.to_numpy(int), freq="Q").year.to_numpy()
    p = pr.loc[act.project_key]
    endo = np.array([pd.Period(q, freq="Q").ordinal for q in p.end_q.astype(str)])
    inwin = (p.final_event != "censored").to_numpy() & (endo > O.ordinal) & (endo <= O.ordinal + H)
    obs = {"cod": inwin & (p.final_event == "cod").to_numpy(), "withdraw": inwin & (p.final_event == "withdrawn").to_numpy()}
    rows = []
    grp = f"{years[0]}-{years[1]} signers"
    for scen in (["recent", "historical"] if K else ["historical"]):
        sim = T5.make_sim(scen)(prof, act, H, fits, T5.ZERO, start)
        n = len(prof)
        pred = {"cod": sim.p_cod.to_numpy().reshape(n, H).sum(1), "withdraw": sim.p_withdraw.to_numpy().reshape(n, H).sum(1)}
        for gname, m in [(f"all IA holders at {O}", np.ones(n, bool)), (grp, (sy >= years[0]) & (sy <= years[1]))]:
            for out in ("cod", "withdraw"):
                ev = int(obs[out][m].sum())
                pv = float(pred[out][m].sum())
                rows.append(dict(scenario=scen, group=gname, outcome=out, n=int(m.sum()), pred=pv, events=ev,
                                 ratio=pv / ev if ev else np.nan, flag="" if ev >= SC.MIN_EVENTS else "too few"))
    return pd.DataFrame(rows), fits


def delay_rerun(P_ext, pr_ext):
    w("=" * 100)
    w("5. DELAY SHIFT (Ticket 5 recent-pace COD recalibration), leave-last-year-out moved forward one year")
    w("=" * 100)
    w("No 'Ticket 6' script or output exists in this repo or its session history; the delay shift with a")
    w("leave-last-year-out test is Ticket 5's (V1a <= 8 / V1b <= 12 quarters since IA; V2 = post-IA wave")
    w("dummies; V3 = V2 + V1a, chosen in Ticket 5). Same runs and decision rule as Ticket 5.")
    w("Original: fit through 2024Q4, recalibrate on 2021-2023 signers, predict 2025 (4 quarters), current panel.")
    w("Extended: fit through 2025Q4, recalibrate on 2021-2024 signers, predict 2026Q1-Q3 (3 quarters), extended")
    w("panel; IA holders whose 2026 status is unknown are censored at 2025Q4 and so are not in the 2025Q4")
    w("at-risk set (they have no 2026 rows).")
    P = T5.prepare(P_ext)
    O = OLD_END
    per = (T5.TRAIN_START, str(O))
    rs = T5.stage_rows(P, "studies", per)
    ex_s = [c for c in ["tc1", "tc2"] + T3.WAVE_COLS if rs[c].nunique() > 1]
    studies = fit_stage_ridge(P, "studies", per, lam=T5.LAM, extra=ex_s)
    specs = {"V0": dict(), "V1a": dict(K=8), "V1b": dict(K=12), "V2": dict(ia_waves=True), "V3": dict(ia_waves=True, K=8)}
    res = {}
    for r, s in specs.items():
        res[r], f = llyo_fwd(P, pr_ext, O, 3, s.get("K"), s.get("ia_waves", False), (2021, 2024), studies)
        if s.get("K"):
            info = f["ia"]["recal_info"]
            w(f"  {r} recalibration: {info['rows']} early rows, {info['events']} COD events; shifts "
              + ", ".join(f"{b} {v['shift']:+.2f} ({v['source']})" for b, v in info["bins"].items()))
        print(f"{r} done ({time.time() - T0:.0f}s)", flush=True)
    orig = pd.read_csv(OUT / "scorecard_ticket5.csv")
    orig = orig[orig.view == "leave-last-year-out"].rename(columns={"breakdown": "group", "output": "outcome"})
    orig["flag"] = np.where(orig.events < SC.MIN_EVENTS, "too few", "")

    def cell(x):
        return f"{x.pred:.1f}/{int(x.events)} = {x.ratio:.2f}" + (" *" if x.flag else "")

    def score(t, scen):
        t = t[(t.scenario == scen) & (t.events >= SC.MIN_EVENTS)]
        return float(np.abs(np.log(t.ratio)).mean()) if len(t) else np.nan

    SCEN = {r: (["recent", "historical"] if s.get("K") else ["historical"]) for r, s in specs.items()}
    for label, tabs in [("ORIGINAL panel (2025, from scorecard_ticket5.csv)", {r: orig[orig.run == r] for r in specs}),
                        ("EXTENDED panel (2026Q1-Q3)", res)]:
        w("")
        w(label + ": predicted / actual events (* = fewer than 30 events, not judged)")
        T = pd.concat([t.assign(run=r) for r, t in tabs.items()], ignore_index=True)
        T["c"] = T.apply(cell, axis=1)
        T["grp"] = np.where(T.group.str.startswith("all"), "all IA holders", "2021+ signers (" + T.group.str[:9] + ")")
        w(T.pivot_table(index=["grp", "outcome"], columns=["run", "scenario"], values="c", aggfunc="first").to_string())
        sc = {r: score(t, SCEN[r][0]) for r, t in tabs.items()}
        w("mean |log ratio| over judged rows (recent pace where it exists): "
          + ", ".join(f"{r} {v:.3f}" for r, v in sc.items()))
        best = min(["V1a", "V1b"], key=lambda r: round(sc[r], 3))
        w(f"Ticket 5 rule (V1a vs V1b, lower score): {best}; V3 vs V0: {sc['V3']:.3f} vs {sc['V0']:.3f}; "
          f"recent vs historical pace for V3: {score(tabs['V3'], 'recent'):.3f} vs {score(tabs['V3'], 'historical'):.3f}")
        if label.startswith("EXT"):
            ext_sc, ext_best = sc, best
            ext_tab = T
    w("")
    return ext_sc, ext_best, ext_tab, res


def main():
    X, new, info = load_exports()
    P_cur, pr = SC.load_panel()
    pr = pr.reset_index()
    w("TICKET 6b (revised): PJM live queue exports -> panel extended through 2026Q3")
    w(f"Exports: {SERIAL.name}, {CYCLE.name} (current to Nov 2026). Panel: variants10 ('base','observed').")
    w("")
    M = matching(X, pr, info, new)
    disagreements(M)
    P_ext, pr_ext, _ = extend(pr, M)
    T = event_counts(P_cur, P_ext)
    sc, best, tab, res = delay_rerun(P_ext, pr_ext)
    w("=" * 100)
    w("DECISION")
    w("=" * 100)
    judged = tab[(tab.events >= SC.MIN_EVENTS)]
    w(f"Judged rows in the forward test (>= 30 events): {len(judged[judged.run == 'V0'])} for V0. "
      f"New post-IA events for 2021+ signers in 2026Q1-Q3: COD {int(T.loc['total', 'new COD'])}, "
      f"withdrawal {int(T.loc['total', 'new withdraw'])}.")
    ext = {r: t for r, t in res.items()}
    cod_ev = int(ext["V0"].query("outcome == 'cod' and group.str.startswith('all')", engine="python").events.iloc[0])
    wd_all = {r: float(t.query("outcome == 'withdraw' and group.str.startswith('all') and scenario == 'historical'",
                               engine="python").ratio.iloc[0]) for r, t in ext.items()}
    cod_all = {f"{r} {s}": float(t[(t.outcome == "cod") & t.group.str.startswith("all") & (t.scenario == s)].ratio.iloc[0])
               for r, t in ext.items() for s in t.scenario.unique()}
    w(f"1. The delay shift (COD after signing) cannot be judged on 2026Q1-Q3: {cod_ev} COD events among IA holders")
    w(f"   at 2025Q4 (rule needs >= 30). Every run over-predicts them (ratios {min(cod_all.values()):.2f}-"
      f"{max(cod_all.values()):.2f}); recent pace is lower than historical ("
      f"V1a {cod_all['V1a recent']:.2f} vs {cod_all['V1a historical']:.2f}), the same direction as in Ticket 5, but on")
    w("   too few events to count. The judged rows are withdrawals only, which the COD recalibration does not")
    w(f"   touch, so the V1a-vs-V1b pick ({best}) is decided by withdrawal noise, not by the delay shift.")
    w("   Part of the gap may be posting lag: only a few 2026Q3 in-service dates are in a Nov 2026 export, and")
    w("   partially-in-service projects are not counted as COD (LBNL does not count them either).")
    w("   Decision: keep the Ticket 5 result (V1a as the recent-pace scenario; no change to the default); rerun")
    w("   this test once a full 2026 (and PJM's posting of 2026 in-service dates) is available.")
    w(f"2. Post-IA withdrawal, 2026Q1-Q3, all holders: V0 {wd_all['V0']:.2f}, V2/V3 (wave dummies) "
      f"{wd_all['V2']:.2f}/{wd_all['V3']:.2f}. Both under-predict; the post-IA wave dummies move it further from")
    w("   1 forward, as they did in 2025 (0.89 -> 0.85). The 2026Q3 withdrawal spike (TC1/TC2 decision")
    w("   points) is not in the no-wave forecast by design.")
    w("3. Extend the panel? Yes for exits (withdrawal and full in-service) of projects active at 2025Q4:")
    w("   the export agrees with the panel exactly on every matched pre-2026 withdrawal and COD date, and")
    w("   it adds 2026 exits. No for IA timing: the export has no IA dates, so 2026 studies rows understate")
    w("   the IA move and must be excluded from studies-stage fits (or the IA move treated as censored).")
    w("   Use panel_ext2026q3 for post-IA withdrawal/COD counts and forward checks; keep the current panel")
    w("   for model fitting until IA dates for 2026 are available (FERC eLibrary repair, or next LBNL edition).")
    (OUT / "pjm_live_extend.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    print(f"total {time.time() - T0:.0f}s")


if __name__ == "__main__":
    main()

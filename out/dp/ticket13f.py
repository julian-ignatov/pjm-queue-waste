"""Ticket 13f: tool population fix (closed queues) + production fit of v2dp-B.

1. Closed-queue flag from the export pattern, per queue prefix of projects active at 2025Q4 -> out/dp/population.json.
2. Population file, one row per project active at 2025Q4 (forecast / closed_queue) -> ticket13f_population.csv.
3. Production fit of v2dp-B on all data (not leak-free on purpose) -> out/dp/dp_production.json.
4. Origin check: 2025Q4 -> 2026Q3 forecast vs the export (report only).
5. Production forecast from 2025Q4 for the forecast population (v2q and v2dp-B) -> ticket13f_forecast_2025q4.csv
   in the engine's v2 per-quarter outcome format.
6. Consistency: 13c's 2025Q4 backtest (closed queues out) from 13c's CSV, counts vs step 2.

Reads dp_schedule.json (never writes it); the measured lag is ia_lag_after_final_dp.default (13d).
Engine code is imported read-only for its validated-horizon config. No engine or model_v2 change.

Run from the repo root:  model/.venv/bin/python out/dp/ticket13f.py
"""
import importlib.util
import json
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
T0 = time.time()
ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "out" / "dp"


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, DIR / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


D13 = _load("ticket13d", "ticket13d.py")          # brings 13c, 13b, 13a, the harness and model_v2
C13, B13, A13, M2 = D13.C13, D13.B13, D13.A13, D13.M2
tech_group = C13.tech_group
SCHED = json.loads((DIR / "dp_schedule.json").read_text())
LAG = SCHED["ia_lag_after_final_dp"]["default"]
O = pd.Period("2025Q4", freq="Q")
H = 40                                             # engine v2 horizon (engine/forecast.py H_V2)
GROUPS = ["TC1", "TC2 non-RRI", "TC2 RRI", "non-cycle"]
POP_JSON, PROD_JSON = DIR / "population.json", DIR / "dp_production.json"
RULE = {"min_active_at_origin": 5, "min_share_gone_by_2026Q3": 0.95, "min_share_withdrawals_undated": 0.5,
        "min_share_dated_on_one_day": 0.4, "borderline_share_gone": 0.80}
try:
    from engine.artifact import CONFIG_V2              # read-only: validated horizons per output
    VALID = {k: v["validated_horizon_quarters"] for k, v in CONFIG_V2["output_basis"].items()}
except Exception:                                   # fall back to the values in engine/artifact.py (Ticket 7b)
    VALID = {"ia": 12, "withdraw_pre_ia": 4, "withdraw_post_ia": 12, "cod": 12, "still_waiting": 4}
OUTCOME_KEYS = ["ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"]


def prefix_of(q):
    return q.astype(str).str.extract(r"^([A-Z]+\d?)-")[0].fillna("other")


# ================================================================================================================
# 1. closed queues
# ================================================================================================================
def export_wd_dates():
    s = pd.read_excel(ROOT / "data" / "pjm_live" / "PlanningQueues_1.xlsx", sheet_name="Data")
    c = pd.read_excel(ROOT / "data" / "pjm_live" / "CycleProjects-All.xlsx", sheet_name="Data")
    s["q_id"] = s["Project ID"].astype(str).str.replace(r"\s*-\s*moved to.*$", "", regex=True).str.strip().str.upper()
    c["q_id"] = c["Project ID"].astype(str).str.strip().str.upper()
    a = pd.concat([c[c.Cycle.isin(["TC1", "TC2"])][["q_id", "Withdrawn Date"]].rename(columns={"Withdrawn Date": "d"}),
                   s[["q_id", "Withdrawal Date"]].rename(columns={"Withdrawal Date": "d"})]).drop_duplicates("q_id")
    return pd.to_datetime(a.set_index("q_id").d, errors="coerce")


def prefix_table(act, truth):
    t = truth.set_index("project_key").reindex(act.project_key)
    wdd = act.q_id.astype(str).str.upper().map(export_wd_dates()).to_numpy()
    d = pd.DataFrame({"prefix": prefix_of(act.q_id).to_numpy(), "stage": act.stage.to_numpy(),
                      "mw": act.mw.to_numpy(float), "active": t.active.to_numpy(), "wd_dated": t.withdrawn_dated.to_numpy(),
                      "wd_undated": t.withdrawn_undated.to_numpy(), "cod": t.cod.to_numpy(),
                      "missing": (t.export_status == "no export row").to_numpy(), "unresolved": t.unresolved.to_numpy(),
                      "wd_date": np.where(t.withdrawn_dated.to_numpy(), wdd, np.datetime64("NaT"))})
    top = d.dropna(subset=["wd_date"]).groupby("prefix").wd_date.agg(
        lambda x: x.dt.normalize().value_counts().iloc[0] / len(x) if len(x) else np.nan)
    topd = d.dropna(subset=["wd_date"]).groupby("prefix").wd_date.agg(
        lambda x: str(x.dt.normalize().value_counts().index[0].date()) if len(x) else "")
    g = d.groupby("prefix").agg(n_active_2025Q4=("active", "size"), n_in_studies=("stage", lambda s: int((s == "studies").sum())),
                                gw=("mw", lambda s: s.sum() / 1000), n_active_2026Q3=("active", "sum"),
                                n_withdrawn_dated=("wd_dated", "sum"), n_withdrawn_undated=("wd_undated", "sum"),
                                n_cod=("cod", "sum"), n_missing_from_export=("missing", "sum"),
                                n_other_unresolved=("unresolved", "sum")).reset_index()
    for c in g.columns[4:]:
        g[c] = g[c].astype(int)
    g["share_gone"] = 1 - g.n_active_2026Q3 / g.n_active_2025Q4
    wd = g.n_withdrawn_dated + g.n_withdrawn_undated
    g["share_withdrawals_undated"] = np.where(wd > 0, g.n_withdrawn_undated / wd.where(wd > 0, 1), np.nan)
    g["share_dated_on_top_day"] = g.prefix.map(top)
    g["top_day"] = g.prefix.map(topd).fillna("")
    big = g.n_active_2025Q4 >= RULE["min_active_at_origin"]
    gone = g.share_gone >= RULE["min_share_gone_by_2026Q3"]
    und = (g.share_withdrawals_undated >= RULE["min_share_withdrawals_undated"]) | \
        (g.share_dated_on_top_day >= RULE["min_share_dated_on_one_day"])
    g["flag"] = np.where(big & gone & und, "closed",
                         np.where((gone & ~(big & und)) | (g.share_gone >= RULE["borderline_share_gone"]), "borderline", ""))
    return g.sort_values("prefix").reset_index(drop=True)


def c01_matches(closed):
    """Approximate re-application check: closed-queue Serial rows with a C01 Cycle row of the same POI name,
    state and fuel and MW within 10%."""
    s = pd.read_excel(ROOT / "data" / "pjm_live" / "PlanningQueues_1.xlsx", sheet_name="Data")
    c = pd.read_excel(ROOT / "data" / "pjm_live" / "CycleProjects-All.xlsx", sheet_name="Data")
    s["prefix"] = prefix_of(s["Project ID"])
    s = s[s.prefix.isin(closed)].copy()
    c = c[c.Cycle == "C01"].copy()
    norm = lambda x: x.astype(str).str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
    for d in (s, c):
        d["k"] = norm(d.Name) + "|" + d.State.astype(str) + "|" + d.Fuel.astype(str)
        d["mwx"] = pd.to_numeric(d["MW Energy"], errors="coerce").fillna(pd.to_numeric(d["MW Capacity"], errors="coerce"))
    m = s[["Project ID", "prefix", "k", "mwx", "Status", "Withdrawal Date"]].merge(c[["k", "mwx", "Project ID"]], on="k",
                                                                                   suffixes=("", "_c01"))
    m = m[(m.mwx - m.mwx_c01).abs() <= 0.1 * m[["mwx", "mwx_c01"]].max(axis=1)]
    hit = m.drop_duplicates("Project ID")
    by = s.groupby("prefix").size().rename("serial_rows").to_frame()
    by["with_c01_match"] = hit.groupby("prefix").size().reindex(by.index).fillna(0).astype(int)
    st = s.groupby("prefix").Status.agg(lambda x: "; ".join(f"{k} {v}" for k, v in x.value_counts().items()))
    by["serial_status"] = st
    rem = s.groupby("prefix")["Withdrawn Remarks"].agg(lambda x: int(x.notna().sum()))
    by["withdrawn_remarks_filled"] = rem
    by["moved_to_tag"] = s.groupby("prefix")["Project ID"].agg(lambda x: int(x.astype(str).str.contains("moved").sum()))
    return by.reset_index(), len(c)


def closure_evidence():
    """Repo docs/notes that mention the queues or Cycle 1."""
    hits = []
    pats = re.compile(r"\b(AH2|AI1|AI2|AJ1)\b|Cycle 1\b|C01|ER22-2110", re.I)
    for f in list((ROOT / "docs").glob("*.md")) + [ROOT / "research" / "pjm_quarterly" / "beta_generator.py",
                                                   ROOT / "research" / "pjm_quarterly" / "engine" / "registry.py",
                                                   ROOT / "research" / "pjm_quarterly" / "outputs" / "pjm_live_extend.txt"]:
        if not f.exists():
            continue
        for i, line in enumerate(f.read_text(errors="ignore").split("\n"), 1):
            if pats.search(line) and ("closed" in line.lower() or "ER22-2110" in line or "C01" in line or "Cycle" in line):
                hits.append(dict(file=str(f.relative_to(ROOT)), line=i, text=line.strip()[:200]))
    return pd.DataFrame(hits)


# ================================================================================================================
# 2. population
# ================================================================================================================
def population(act, prof, truth, prq, closed):
    t = truth.set_index("project_key").reindex(act.project_key)
    grp = B13.cycle_group(act.cycle.to_numpy(), act.is_rri.fillna(False).to_numpy(bool))
    pre = prefix_of(act.q_id)
    entry = act.project_key.map(prq.set_index("project_key").entry_q)
    in_closed = pre.isin(closed).to_numpy()
    still = t.active.to_numpy()
    flag = np.where(in_closed & ~still, "closed_queue", "forecast")
    reason = np.where(in_closed & ~still, "queue " + pre + " closed (population.json); not active in the export at 2026Q3",
                      np.where(in_closed, "queue " + pre + " closed, but this project is active in the export at 2026Q3",
                               "active at 2025Q4; queue open"))
    P = pd.DataFrame({
        "q_id": act.q_id.to_numpy(), "project_key": act.project_key.to_numpy(), "queue_prefix": pre.to_numpy(),
        "cycle_group": grp, "tech": tech_group(act.type_clean).to_numpy(), "mw": act.mw.to_numpy(float),
        "entry_quarter": entry.astype(str).to_numpy(), "quarters_in_queue_2025Q4": act.age_total.to_numpy(),
        "stage_2025Q4": np.where(prof.stage.to_numpy() == "studies", "in studies",
                                 np.where(prof.stage.to_numpy() == "ia", "IA held", "MISSING")),
        "quarters_in_stage_2025Q4": prof.quarters_in_stage.to_numpy(),
        "export_status_2026Q3": t.ext_status.to_numpy(), "export_raw_status": t.export_status.to_numpy(),
        "population_flag": flag, "reason": reason})
    return P


def population_checks(P):
    f = P[P.population_flag == "forecast"]
    sv = pd.read_csv(DIR / "ticket13d_survivors.csv", parse_dates=["executed_date"])
    signed25 = set(sv.q_id[sv.executed_date <= "2025-12-31"])
    rows = [
        ("forecast project with no stage", int((f.stage_2025Q4 == "MISSING").sum())),
        ("forecast project with missing / zero MW", int((f.mw.isna() | (f.mw <= 0)).sum())),
        ("forecast project with no export row", int((f.export_raw_status == "no export row").sum())),
        ("forecast project withdrawn in the export with no date (open queue)",
         int(f.export_status_2026Q3.astype(str).str.startswith("unknown").sum())),
        ("closed-queue prefix but active in the export (kept as forecast)", int(f.reason.str.contains("but this project").sum())),
        ("TC2 project holding an IA at 2025Q4", int(((f.cycle_group.str.startswith("TC2")) & (f.stage_2025Q4 == "IA held")).sum())),
        ("entry quarter after 2025Q4 or missing", int(((f.entry_quarter > "2025Q4") | (f.entry_quarter.isin(["NaT", "nan"]))).sum())),
        ("quarters in queue <= 0", int((f.quarters_in_queue_2025Q4 <= 0).sum())),
        ("duplicate queue ID", int(P.q_id.duplicated().sum())),
        ("tech gas/other", int((f.tech == "gas/other").sum())),
        ("TC1 'in studies' at 2025Q4 but agreement effective by 2025-12-31 per 13d's PDFs (stale origin stage)",
         int(((f.cycle_group == "TC1") & (f.stage_2025Q4 == "in studies") & f.q_id.isin(signed25)).sum())),
    ]
    return pd.DataFrame(rows, columns=["check", "n"])


# ================================================================================================================
# 3. production rates
# ================================================================================================================
def production_rates(prq, Pq):
    D = pd.read_csv(DIR / "dp_table.csv")
    ev = D[(D.population == "excl. RRI") & (D.tech == "pooled")]
    rri = D[(D.population == "RRI only") & (D.tech == "pooled")]
    dp0 = B13.dp0_shares(prq)
    out = {}
    w0 = dp0["TC1 prefix"][0] + dp0["TC2 prefix"][0]
    n0 = dp0["TC1 prefix"][1] + dp0["TC2 prefix"][1]
    out[0] = dict(rate=w0 / n0, withdrawn=int(w0), n=int(n0), events=["TC1 DP0 (queue prefix AE1-AG1)", "TC2 DP0 (queue prefix AG2/AH1)"],
                  detail={"TC1 DP0": list(dp0["TC1 prefix"]), "TC2 DP0": list(dp0["TC2 prefix"])})
    for k in (1, 2, 3):
        e = ev[ev.dp == k]
        w, n = int(e.n_withdrawn.sum()), int(e.n_entering.sum())
        out[k] = dict(rate=w / n, withdrawn=w, n=n, events=[f"{c} DP{k}" for c in e.cycle],
                      detail={f"{r.cycle} DP{k}": [int(r.n_withdrawn), int(r.n_entering)] for r in e.itertuples()})
    w, n = int(rri.n_withdrawn.sum()), int(rri.n_entering.sum())
    out["rri"] = dict(rate=w / n, withdrawn=w, n=n, events=[f"RRI {r.cycle} DP{int(r.dp)}" for r in rri.itertuples()],
                      detail={f"RRI DP{int(r.dp)}": [int(r.n_withdrawn), int(r.n_entering)] for r in rri.itertuples()},
                      shrinkage="none (Ticket 13c cleanup)")
    f = C13.ia_floor(Pq, O)
    floor = dict(rate=f[0], ia=f[1], project_quarters=f[2],
                 definition="IAs per project-quarter, TC1/TC2 projects in studies, 2023Q3-2025Q4 (all panel quarters), "
                            "at or before their cycle's final DP")
    return out, floor


def write_production(rates, floor):
    j = {
        "_note": ("Ticket 13f production fit of v2dp-B: ALL observed data, not leak-free on purpose. DP withdrawal "
                  "share per DP index pooled over every observed DP of that index (excl. RRI), as in 13c: pooled "
                  "counts, no per-tech split (the 13a 20-pseudo-row shrinkage is per tech and the layer applies the "
                  "pooled share). DP2 includes TC2 DP2 from the PJM export (2026Q3). RRI pooled over all RRI DP "
                  "events, no shrinkage toward non-RRI. Dates and DP calendar: dp_schedule.json (cycles). "
                  "Population: population.json. Engine wiring is a later ticket."),
        "model": "pjm_beta_v2dp (variant B)", "fit_panel": "out/dp/panel_pjm_v2q.parquet, train to 2025Q4",
        "dp_share": {f"DP{k}": rates[k] for k in (0, 1, 2, 3)}, "rri_share": rates["rri"],
        "ia_floor_before_final_dp": floor,
        "ia_lag_after_final_dp": dict(LAG, source="dp_schedule.json ia_lag_after_final_dp.default (Ticket 13d, measured "
                                                  "from TC1 DP3 survivors; GIAs filed unexecuted count as IA)"),
        "keys_untouched": ["dp_schedule.json variant_B_ia_lag_weights (13b)", "ia_lag_after_final_dp_13c (13c)",
                           "ia_lag_after_final_dp (13d)"],
    }
    PROD_JSON.write_text(json.dumps(j, indent=1) + "\n")
    return j


# ================================================================================================================
# 4/5. forecasts
# ================================================================================================================
def run(T, prof, cyc, rri, rates_d, floor, variant):
    return D13.run_13d(T, prof, cyc, rri, O, H, rates_d, variant, False, floor, LAG)


def expected_table(st, cia, grp, horizons=(4, 8, 12)):
    rows = []
    for g in GROUPS + ["all"]:
        m = np.ones(len(grp), bool) if g == "all" else grp == g
        for h in horizons:
            e = st[m, h - 1]
            rows.append(dict(group=g, horizon_q=h, quarter=str(O + h), n=int(m.sum()),
                             withdraw_pre_ia=e[:, 2].sum(), ia=cia[m, h - 1].sum(), withdraw_post_ia=e[:, 3].sum(),
                             cod=e[:, 4].sum(), still_waiting=(e[:, 0] + e[:, 1]).sum(), in_studies=e[:, 0].sum()))
    return pd.DataFrame(rows)


def engine_rows(P, st, cia, model):
    """Per project x quarter, cumulative outcomes from the origin: engine v2 'outcomes.quarters' format, flattened."""
    n = len(P)
    k = np.tile(np.arange(1, H + 1), n)
    ia = cia.copy()
    ia[(P.stage_2025Q4 == "IA held").to_numpy()] = 0.0       # engine: IA holders' cumulative new IA stays 0
    df = pd.DataFrame({
        "queue_id": np.repeat(P.q_id.to_numpy(), H), "project_key": np.repeat(P.project_key.to_numpy(), H),
        "model_version": model, "scenario_id": "pjm.v2.default", "origin": str(O),
        "stage_at_origin": np.repeat(np.where(P.stage_2025Q4 == "IA held", "ia", "studies"), H),
        "cycle_group": np.repeat(P.cycle_group.to_numpy(), H),
        "quarter_index": k, "quarter": [str(O + int(x)) for x in k],
        "ia": ia.ravel(), "withdraw_pre_ia": st[:, :, 2].ravel(), "withdraw_post_ia": st[:, :, 3].ravel(),
        "cod": st[:, :, 4].ravel(), "still_waiting": (st[:, :, 0] + st[:, :, 1]).ravel()})
    df["beyond_validated"] = [";".join(o for o in OUTCOME_KEYS if VALID[o] is None or x > VALID[o]) for x in k]
    return df


# ================================================================================================================
def md(df, fmt="{:.3f}"):
    return D13.md(df, fmt)


def main():
    Pq, prq, _, _ = B13.load()
    prq["is_rri"] = prq.is_rri.fillna(False).astype(bool)
    act, prof, T, cyc, rri = C13.setup(Pq, O)
    truth = C13.export_truth(act)
    print(f"setup + export truth ({time.time() - T0:.0f}s)", flush=True)

    # ---- 1 ----
    G = prefix_table(act, truth)
    closed_rule = G[G.flag == "closed"].prefix.tolist()
    manual = None
    if POP_JSON.exists():
        manual = json.loads(POP_JSON.read_text()).get("manual_override")
    closed = manual if manual else closed_rule
    C01, n_c01 = c01_matches(closed)
    EV = closure_evidence()
    expected = ["AH2", "AI1", "AI2", "AJ1"]
    evid = {r.prefix: {k: (int(v) if isinstance(v, (np.integer, int)) else v if isinstance(v, str)
                           else (None if pd.isna(v) else float(v)))
                       for k, v in r._asdict().items() if k not in ("prefix", "flag")}
            for r in G[G.flag.isin(["closed", "borderline"])].itertuples(index=False)}
    pop_j = {
        "_note": ("Queues treated as closed for the forecast population (Ticket 13f). Projects in these queues that "
                  "are not active in the export at 2026Q3 are kept in the population file with population_flag = "
                  "closed_queue and are not forecast. Set 'manual_override' to a list of prefixes to replace the "
                  "rule's list without a code change."),
        "origin": str(O), "export_asof": "PJM Serial + Cycle exports, Nov 2026 (data/pjm_live)",
        "closed_queue_prefixes": closed, "manual_override": manual,
        "rule": dict(RULE, text=(f"closed if >= {RULE['min_active_at_origin']} projects active at 2025Q4, >= "
                                 f"{RULE['min_share_gone_by_2026Q3']:.0%} of them not active in the export at 2026Q3, and "
                                 f">= {RULE['min_share_withdrawals_undated']:.0%} of their withdrawals undated or >= "
                                 f"{RULE['min_share_dated_on_one_day']:.0%} of the dated ones on a single day (bulk "
                                 f"withdrawal); borderline "
                                 f"if >= {RULE['borderline_share_gone']:.0%} gone or gone but failing the size/undated test")),
        "reason": ("inferred from export pattern: every request in these queues is Withdrawn in the Serial export, "
                   "most with no withdrawal date or on one bulk date, none carries a 'moved to TC1/TC2' tag, and the export has no field "
                   "stating a closure. Consistent with FERC ER22-2110 transition rules (AE1-AG1 -> TC1, AG2/AH1 -> "
                   "TC2; later queues not transitioned) and with new C01 requests in the Cycle export."),
        "evidence": evid,
        "borderline": G[G.flag == "borderline"].prefix.tolist(),
    }
    POP_JSON.write_text(json.dumps(pop_j, indent=1) + "\n")

    # ---- 2 ----
    P = population(act, prof, truth, prq, closed)
    P.to_csv(DIR / "ticket13f_population.csv", index=False)
    CK = population_checks(P)
    cnt = P.groupby(["population_flag", "cycle_group", "stage_2025Q4"]).agg(n=("mw", "size"), gw=("mw", lambda s: s.sum() / 1000)).reset_index()
    fmask = (P.population_flag == "forecast").to_numpy()
    n_tc2_studies = int(((P.population_flag == "forecast") & P.cycle_group.str.startswith("TC2") & (P.stage_2025Q4 == "in studies")).sum())
    print(f"population: forecast {fmask.sum()}, closed {(~fmask).sum()} ({time.time() - T0:.0f}s)", flush=True)

    # ---- 3 ----
    rates, floor = production_rates(prq, Pq)
    PJ = write_production(rates, floor)
    rates_d = {k: rates[k]["rate"] for k in (0, 1, 2, 3)}
    rates_d["rri"] = rates["rri"]["rate"]

    # ---- 4/5 ----
    idx = np.where(fmask)[0]
    Pf = P.iloc[idx].reset_index(drop=True)
    Tf, pf, cf, rf = [T[j] for j in idx], prof.iloc[idx].reset_index(drop=True), cyc[idx], rri[idx]
    grp = Pf.cycle_group.to_numpy()
    st_q, cia_q, pre_q = run(Tf, pf, cf, rf, rates_d, floor["rate"], None)
    st_b, cia_b, pre_b = run(Tf, pf, cf, rf, rates_d, floor["rate"], "B")
    for st in (st_q, st_b):
        assert np.allclose(st[:, :, 0] + st[:, :, 1] + st[:, :, 2:].sum(2), 1)
    print(f"forecasts ({time.time() - T0:.0f}s)", flush=True)

    tf = truth.set_index("project_key").reindex(Pf.project_key)
    OC = []
    for g in GROUPS + ["all"]:
        m = np.ones(len(grp), bool) if g == "all" else grp == g
        r = dict(group=g, n=int(m.sum()), export_withdrawn=int(tf.withdrawn.to_numpy()[m].sum()),
                 export_withdrawn_dated=int(tf.withdrawn_dated.to_numpy()[m].sum()),
                 export_withdrawn_undated=int(tf.withdrawn_undated.to_numpy()[m].sum()),
                 export_active=int(tf.active.to_numpy()[m].sum()), export_cod=int(tf.cod.to_numpy()[m].sum()),
                 export_unresolved=int(tf.unresolved.to_numpy()[m].sum()))
        for lab, st in (("v2q", st_q), ("v2dp_B", st_b)):
            e = st[m, 2]
            r[f"{lab}_withdrawn"] = float((e[:, 2] + e[:, 3]).sum())
            r[f"{lab}_active"] = float((e[:, 0] + e[:, 1]).sum())
            r[f"{lab}_cod"] = float(e[:, 4].sum())
        OC.append(r)
    OC = pd.DataFrame(OC)

    EX = pd.concat([expected_table(st_q, cia_q, grp).assign(model="v2q"),
                    expected_table(st_b, cia_b, grp).assign(model="v2dp_B (production)")])
    k27 = (pd.Period("2027Q4", freq="Q") - O).n - 1
    IS27 = pd.DataFrame([dict(group=g, n=int((grp == g).sum()),
                              v2q=st_q[grp == g, k27, 0].mean(), v2dp_B=st_b[grp == g, k27, 0].mean())
                         for g in GROUPS])
    tdp3 = (pd.Period(SCHED["cycles"]["TC2"]["DP3"]["quarter"], freq="Q") - O).n - 1
    DP3 = []
    for g in ("TC2 non-RRI", "TC2 RRI"):
        m = grp == g
        for lab, st, pre in (("v2q", st_q, pre_q), ("v2dp_B (production)", st_b, pre_b)):
            DP3.append(dict(group=g, model=lab, n_projects=int(m.sum()), expected_exposed=float(st[m, tdp3 - 1, 0].sum()),
                            expected_withdrawals_2027Q1=float(pre[m, tdp3].sum()),
                            share=float(pre[m, tdp3].sum() / st[m, tdp3 - 1, 0].sum())))
    DP3 = pd.DataFrame(DP3)

    ER = pd.concat([engine_rows(Pf, st_b, cia_b, "pjm_beta_v2dp_B (research, production rates)"),
                    engine_rows(Pf, st_q, cia_q, "v2q (research)")])
    ER.to_csv(DIR / "ticket13f_forecast_2025q4.csv", index=False, float_format="%.6g")
    ident = np.abs(ER[["withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"]].sum(1) - 1).max()

    # ---- 6 ----
    S13 = pd.read_csv(DIR / "ticket13c_backtest_2025q4.csv")
    S13 = S13[S13.truth == "main truth, AH2-AJ1 queues excluded"]
    n13 = S13[(S13.model == "v2dp_B") & (S13.outcome == "withdrawn by 2026Q3")].set_index("group").n
    npop = pd.Series({g: int((grp == g).sum()) for g in GROUPS}, name="n")
    npop["all"] = len(Pf)
    CONS = pd.DataFrame({"n_13c_excluded_view": n13.reindex(npop.index), "n_13f_forecast": npop})
    CONS["match"] = CONS.n_13c_excluded_view == CONS.n_13f_forecast

    # ---- save CSVs ----
    G.to_csv(DIR / "ticket13f_closed_queues.csv", index=False, float_format="%.4f")
    cnt.to_csv(DIR / "ticket13f_population_counts.csv", index=False, float_format="%.3f")
    OC.to_csv(DIR / "ticket13f_origin_check.csv", index=False, float_format="%.3f")
    EX.to_csv(DIR / "ticket13f_expected_outcomes.csv", index=False, float_format="%.3f")
    DP3.to_csv(DIR / "ticket13f_tc2_dp3.csv", index=False, float_format="%.4f")

    # ---- report ----
    L = []
    w = L.append
    nf, nc = int(fmask.sum()), int((~fmask).sum())
    gw_f, gw_c = P[fmask].mw.sum() / 1000, P[~fmask].mw.sum() / 1000
    ok_exp = sorted(set(expected) & set(closed)) == expected
    others = [p for p in closed if p not in expected]
    w("# Ticket 13f: population fix (closed queues) + production fit of v2dp-B")
    w("")
    w(f"Branch model-v2, pinned env. Run: `model/.venv/bin/python out/dp/ticket13f.py` ({time.time() - T0:.0f}s). "
      "No engine, model_v2 or dp_schedule.json change. New files only.")
    w("")
    w("## In plain words")
    w("")
    w(f"- Closed queues: the export rule flags {', '.join(closed)}" + (" (the four expected)" if ok_exp and not others else "")
      + (f"; also {', '.join(others)}" if others else "") + ". "
      + (f"Borderline: {', '.join(pop_j['borderline'])}." if pop_j["borderline"] else "No other prefix is borderline."))
    w(f"- Population at 2025Q4: {len(P)} active projects, {nf} to forecast ({gw_f:.1f} GW) and {nc} in closed queues "
      f"({gw_c:.1f} GW) kept in the file but not forecast. TC2 projects to forecast: {n_tc2_studies} "
      f"({'matches' if n_tc2_studies == 231 else 'differs from'} 13d's 231).")
    w(f"- Production DP shares: DP0 {rates[0]['rate']:.3f}, DP1 {rates[1]['rate']:.3f}, DP2 {rates[2]['rate']:.3f}, "
      f"DP3 {rates[3]['rate']:.3f}; RRI {rates['rri']['withdrawn']}/{rates['rri']['n']} = {rates['rri']['rate']:.3f}; "
      f"IA floor {floor['rate']:.4f} per quarter; lag after the final DP = 13d's measured lag.")
    oa = OC.set_index("group").loc["all"]
    w(f"- Origin check: of the {nf} forecast projects, the export already shows {oa.export_withdrawn} withdrawn by 2026Q3; "
      f"v2dp-B from 2025Q4 expects {oa.v2dp_B_withdrawn:.0f} (v2q {oa.v2q_withdrawn:.0f}). These production rates include "
      "TC2 DP2, so this is in-sample for TC2.")
    ea = EX[(EX.group == "all") & (EX.model == "v2dp_B (production)")].set_index("horizon_q")
    w(f"- Production forecast (v2dp-B, forecast population): expected withdrawals before IA "
      f"{ea.loc[4].withdraw_pre_ia:.0f} / {ea.loc[8].withdraw_pre_ia:.0f} / {ea.loc[12].withdraw_pre_ia:.0f} at 4 / 8 / 12 "
      f"quarters; still waiting {ea.loc[4].still_waiting:.0f} / {ea.loc[8].still_waiting:.0f} / {ea.loc[12].still_waiting:.0f}.")
    w(f"- Format: `ticket13f_forecast_2025q4.csv` is the engine's v2 per-quarter outcomes table, flattened; it cannot be "
      "dropped in as-is (the engine computes outcomes per request from its artifact and has no loader for precomputed "
      "paths). See section 5.")
    w(f"- Consistency: 13c's closed-queues-excluded backtest has the same project counts as this forecast population: "
      f"{'yes' if CONS.match.all() else 'NO, see section 6'}.")
    bad = CK[CK.n > 0]
    w(f"- Population flags: " + ("; ".join(f"{r.check}: {r.n}" for r in bad.itertuples()) if len(bad) else "none") + ".")
    w("")

    w("## 1. Closed queues")
    w("")
    w("Per queue prefix with projects active at 2025Q4 (panel), status in the PJM export at 2026Q3 (Ticket 6b "
      "extension + raw export status for unknowns). 'gone' = not active at 2026Q3.")
    w("")
    show = G.copy()
    show["gw"] = show.gw.map(lambda v: f"{v:.2f}")
    show["share_dated_on_top_day"] = show.share_dated_on_top_day.map(lambda v: "" if pd.isna(v) else f"{v:.0%}")
    show["share_gone"] = show.share_gone.map(lambda v: f"{v:.0%}")
    show["share_withdrawals_undated"] = show.share_withdrawals_undated.map(lambda v: "" if pd.isna(v) else f"{v:.0%}")
    w(md(show))
    w("")
    w(f"Rule (in population.json): {pop_j['rule']['text']}. Flagged closed: **{', '.join(closed)}**. "
      f"AH2/AI1/AI2/AJ1 flagged: {'yes' if ok_exp else 'NO'}. "
      + (f"Other closed: {', '.join(others)}. " if others else "No other prefix flagged closed. ")
      + (f"Borderline: {', '.join(pop_j['borderline'])}." if pop_j["borderline"] else "None borderline."))
    w("")
    w("**Is the closure stated anywhere?** Not in the export: no status or remarks value says 'closed' or 'moved to "
      "Cycle 1' for these queues. What the Serial export does show for the closed prefixes:")
    w("")
    w(md(C01))
    w("")
    w(f"`with_c01_match` = Serial rows with a C01 row in the Cycle export ({n_c01} C01 rows) at the same POI name, "
      "state and fuel and MW within 10%. It is an approximate re-application count, not a link PJM publishes.")
    w("")
    w("Repo docs/notes:")
    w("")
    w(md(EV) if len(EV) else "nothing found")
    w("")
    w("None states the AH2-AJ1 closure. Reason recorded in population.json: **inferred from export pattern** "
      "(consistent with the ER22-2110 transition mapping, which assigns only AE1-AG1 and AG2/AH1 to transition cycles).")
    w("")

    w("## 2. Population")
    w("")
    w(f"`ticket13f_population.csv`: {len(P)} rows (every project active at 2025Q4). Counts and GW:")
    w("")
    w(md(cnt, fmt="{:.2f}"))
    w("")
    w(f"TC2 projects to forecast: {n_tc2_studies} in studies (13d: 231); TC2 holding an IA: "
      f"{int(((P.population_flag == 'forecast') & P.cycle_group.str.startswith('TC2') & (P.stage_2025Q4 == 'IA held')).sum())}.")
    w("")
    w("Checks (anything that looks wrong):")
    w("")
    w(md(CK))
    w("")
    od = P[fmask & P.export_status_2026Q3.astype(str).str.startswith("unknown").to_numpy()]
    if len(od):
        w("Forecast projects withdrawn in the export with no date, by prefix (open queues; they count as withdrawn in "
          "the origin check): " + ", ".join(f"{k} {v}" for k, v in od.queue_prefix.value_counts().items()) + ".")
        w("")

    w("## 3. Production fit of v2dp-B (all data)")
    w("")
    w("Not leak-free on purpose. Written to `out/dp/dp_production.json`; 13b/13c/13d keys and files untouched.")
    w("")
    RT = pd.DataFrame([dict(rate_for=f"DP{k}" if k != "rri" else "RRI (all DPs)", share=rates[k]["rate"],
                            withdrawn=rates[k]["withdrawn"], n=rates[k]["n"],
                            events="; ".join(f"{e} {v[0]}/{v[1]}" for e, v in rates[k]["detail"].items()))
                       for k in (0, 1, 2, 3, "rri")])
    w(md(RT))
    w("")
    w(f"RRI: {rates['rri']['withdrawn']}/{rates['rri']['n']} from RRI DP1 + DP2 (dp_table.csv). The ticket expected about "
      "10/131; 131 = 90 + 41 and 10 = 9 + 1 would count TC2 DP2's RRI events (1/41) twice, so 9/90 is used.")
    w("")
    w("Method as 13c: pooled counts per DP index (no per-tech split, so no shrinkage applies); RRI pooled over all RRI "
      "DP events with no shrinkage toward non-RRI. DP0 is used only in backtests (its windows are before 2025Q4).")
    w("")
    w(f"- IA floor before the final DP: {floor['ia']} IAs in {floor['project_quarters']} project-quarters = "
      f"{floor['rate']:.5f} ({floor['definition']}). The export has no 2026 IA dates, so the floor cannot use 2026.")
    w(f"- Lag after the final DP: 13d's measured lag (main variant, GIAs filed unexecuted count as IA): weights "
      f"{', '.join(f'{x:.3f}' for x in LAG['weights'])} for k = 0..{len(LAG['weights']) - 1}, then the floor.")
    w("")

    w("## 4. Forecast origin check (report only)")
    w("")
    w("Forecast population, 2025Q4 -> 2026Q3: the export vs v2dp-B and v2q from 2025Q4 (production rates, so TC2 "
      "DP2 is in the fit).")
    w("")
    w(md(OC, fmt="{:.1f}"))
    w("")
    w("**Options.** (a) *Keep the origin at 2025Q4* and overlay what the export already shows: for 2026Q1-Q3, mark "
      "projects the export shows withdrawn (dated, or undated as 'by 2026Q3') or in service as 'already happened', "
      "and keep the model path for the rest. It needs only the export join already built here and a display rule. "
      "Risk: the model's 2026 quarters and the overlay disagree (the forecast still carries probability mass for "
      "projects known to be gone, and undated withdrawals cannot be placed in a quarter), and IA in 2026 stays "
      "model-only for every non-TC1 project. (b) *Move the origin to 2026Q3*: rebuild the start state from export "
      "withdrawals plus 13d's TC1 IA dates, with IA status unknown in 2026 for non-TC1 projects (treated as still in "
      "studies unless dated). It needs a 2026Q3 panel row per project (stage, quarters in stage), a decision for "
      "undated withdrawals (assign to a quarter or drop), and a refit or a check that 2025Q4 tables still apply. "
      "Risk: non-TC1 projects that signed an IA in 2026 would be forecast as in studies (IA and still-waiting "
      "biased), and TC2's DP2 then sits before the origin, so the DP layer only has DP3 left to act on.")
    w("")

    w("## 5. Production forecast from 2025Q4 (forecast population)")
    w("")
    w("Expected counts (sum of probabilities). ia = cumulative new IAs; still_waiting = in studies + holding an IA.")
    w("")
    w(md(EX[["model", "group", "horizon_q", "quarter", "n", "withdraw_pre_ia", "ia", "withdraw_post_ia", "cod",
             "still_waiting", "in_studies"]], fmt="{:.1f}"))
    w("")
    w("Share still in studies at 2027Q4:")
    w("")
    w(md(IS27.assign(v2q=IS27.v2q.map(lambda v: f"{v:.1%}"), v2dp_B=IS27.v2dp_B.map(lambda v: f"{v:.1%}"))))
    w("")
    w(f"TC2 DP3 ({SCHED['cycles']['TC2']['DP3']['quarter']}), event view (exposed = expected in studies at the start "
      "of the quarter):")
    w("")
    w(md(DP3, fmt="{:.2f}"))
    w("")
    w("### Format check against the engine")
    w("")
    w("Engine (read-only): `engine/forecast.py` `outcomes_v2` returns, per project, `outcomes.quarters`: one entry per "
      "quarter k = 1..40 with `quarter_index`, `quarter` (origin + k), cumulative `ia`, `withdraw_pre_ia`, "
      "`withdraw_post_ia`, `cod`, `still_waiting` (in studies + holding IA) and `beyond_validated`; plus record-level "
      "`origin`, `stage_at_origin`, `scenario_id`, `variant`. It is JSON inside `forecast_v2` records; the engine has "
      "no flat per-quarter export.")
    w("")
    w(f"`ticket13f_forecast_2025q4.csv` columns: {', '.join(ER.columns)}. {len(ER):,} rows "
      f"({len(Pf)} projects x {H} quarters x 2 models). Identity withdraw_pre + withdraw_post + cod + still_waiting = 1: "
      f"max error {ident:.1e}. IA holders' `ia` is 0 (new signings only), as in the engine. `beyond_validated` uses "
      f"the engine's validated horizons {VALID}.")
    w("")
    w("Drop-in: **no, it needs engine-side changes.** (1) The engine computes outcomes on request from an artifact "
      "(transition tables + exact chain); nothing reads precomputed paths, so it needs either a pjm_beta_v2dp model "
      "version that applies the DP layer inside `_simulate_many_v2` (reading dp_schedule.json, dp_production.json, "
      "population.json) or a loader keyed on queue_id. (2) The tables here are fitted on the v2q panel (TC2 dates "
      "fixed), not the shipped pjm_beta_v2 panel, so even v2q rows differ from the engine's v2. (3) The engine's "
      "`ia_date_sensitivity` lo/hi come from several IA-date variants; this file has the central run only. (4) The "
      "engine needs the cycle group and RRI flag per profile and the population flag. Column names and the "
      "cumulative definitions already match.")
    w("")

    w("## 6. Consistency with 13c (no refit)")
    w("")
    w("13c's 2025Q4 backtest, truth view 'AH2-AJ1 queues excluded', from `ticket13c_backtest_2025q4.csv`:")
    w("")
    sh = S13[S13.model.isin(["trailing_8q", "pjm_beta_v1", "v2q", "v2dp_A", "v2dp_B"])][
        ["outcome", "group", "model", "n", "observed", "predicted", "ratio", "skill", "significant"]]
    w(md(sh, fmt="{:.3f}"))
    w("")
    w("Counts vs step 2's forecast population:")
    w("")
    w(md(CONS.reset_index().rename(columns={"index": "group"})))
    w("")
    w("13c excluded every project in the four prefixes; step 2 excludes those not active at 2026Q3. "
      + ("They coincide because no closed-queue project is active at 2026Q3." if CONS.match.all()
         else "The gap is closed-queue projects still active in the export."))
    w("")
    w("## Notes")
    w("")
    w("- population.json and dp_production.json are inputs for the engine-wiring ticket; nothing reads them yet.")
    w("- The production DP2 share includes TC2 DP2 (2026Q3), so the origin check in section 4 is in-sample for TC2.")
    w("- Closed-queue projects keep their rows: their waste so far is real; only the forecast skips them.")
    (DIR / "ticket13f_report.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

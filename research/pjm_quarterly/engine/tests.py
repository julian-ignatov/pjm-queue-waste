"""Parity and reproducibility tests A-H for pjm_beta_v1.   python -m engine.tests   (from research/pjm_quarterly)"""

import json
import pickle
import random

import numpy as np
import pandas as pd

from engine.artifact import CENTRAL, VARIANTS, _vkey, load_artifact, load_records
from engine.common import EXPORTS, OUT, RESEARCH_DIR, dumps
from engine.export import active_profiles
from engine.forecast import _cif, _forecast_many, flat_row, forecast_project, forecast_projects, score_once
from engine.profile import from_lbnl_record, from_user_form

GEN = "2026-11-23T00:00:00Z"
ANALYTIC = ["support", "forecast", "timing", "peers", "scenarios", "drivers"]
results = {}


def record(name, ok, detail):
    results[name] = {"pass": bool(ok), "detail": detail}
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}", flush=True)


A = load_artifact()
rec = load_records()
act = rec[rec.final_event == "censored"].copy()
act["entry_year"] = act.entry_q.str[:4].astype(int)

# ---------------------------------------------------------------- Test A: record vs identical user form
def twin(r):
    p = from_lbnl_record(r, "2025Q4")
    form = dict(technology=p.technology, mw=p.mw, service_type=p.service_type, state=p.state, zone=p.zone, county=p.county,
                current_stage=p.current_stage, queue_entry_quarter=p.queue_entry_quarter, ia_quarter=p.ia_quarter,
                queue_id=p.queue_id, label=p.label, state_as_of="2025Q4")
    return p, from_user_form(form)


picks = {
    "studies, entered <=2020": act[(act.entry_year <= 2020) & (act.ia_q == "") & (act.IA_phase_clean != "IA Executed")
                                   & (act.legacy_redated_entry_q == "")].iloc[0],
    "IA signed": act[act.ia_q != ""].iloc[0],
    "2021+ entrant": act[(act.entry_year >= 2021) & (act.legacy_redated_entry_q == "") & (act.ia_q == "")].iloc[0],
}
okA, det = True, {}
for name, r in picks.items():
    pr, pu = twin(r)
    a, b = forecast_project(pr, generated_at=GEN), forecast_project(pu, generated_at=GEN)
    same = all(dumps(a[k]) == dumps(b[k]) for k in ANALYTIC)
    fa = [f for f in a["confidence"]["flags"] if f != "hypothetical_input"]
    fb = [f for f in b["confidence"]["flags"] if f != "hypothetical_input"]
    okA &= same and fa == fb
    det[name] = {"analytic_blocks_identical": same, "flags_identical_except_hypothetical_input": fa == fb,
                 "confidence": [a["confidence"]["overall"], b["confidence"]["overall"]]}
record("A record == user-defined twin", okA, det)

# ---------------------------------------------------------------- Test B: byte-identical reproduction
p = from_lbnl_record(picks["studies, entered <=2020"], "2025Q4")
x1, x2 = dumps(forecast_project(p, generated_at=GEN)), dumps(forecast_project(p, generated_at=GEN))
load_artifact.cache_clear()
x3 = dumps(forecast_project(p, generated_at=GEN))                 # fresh artifact load + hash verification
random.seed(7)
sample = random.sample(active_profiles(), 40)
batch = _forecast_many(sample, "pjm_beta_v1", "2025Q4", ("long_run", "recent_processing", "baseline_2015_19"), GEN)
single = [forecast_project(s, generated_at=GEN) for s in sample]
same_batch = sum(dumps(b) == dumps(s) for b, s in zip(batch, single))
exp_dir = EXPORTS / "pjm_beta_v1" / "pjm_lbnl_thru2025_v1" / "2025Q4"
record("B byte-identical", x1 == x2 == x3 and same_batch == len(sample),
       {"repeat_identical": x1 == x2, "after_reload_identical": x1 == x3, "batch_vs_single_identical": f"{same_batch}/{len(sample)}"})

# ---------------------------------------------------------------- Test C: reproduce the beta-generator example
from pjmq import final_model                                   # noqa: E402
from pjmq.fitting import fit_stage_ridge                       # noqa: E402
from pjmq.model import STAGES                                  # noqa: E402
V = pickle.load(open(RESEARCH_DIR / "outputs" / "variants10.pkl", "rb"))
GEN_PLAUS = [("redated", "lag"), ("base", "observed"), ("base", "lag"), ("base", "mid"), ("redated", "observed"), ("redated", "mid")]
gfits, gpos = {}, {}
for v in GEN_PLAUS:                                            # generator settings: no cohort merge, 2005Q1-2025Q4
    P = V[v]["panel"]
    gfits[v] = {st: fit_stage_ridge(P, st, ("2005Q1", "2025Q4"), lam=final_model.LAM) for st in STAGES}
    last = P[P.cal_q == "2025Q4"]
    gpos[v] = (float(last.mw_ahead.median()), int(last.n_ahead.median()))
zero = {st: [0.0] * (len(STAGES[st]["names"]) - 1) for st in STAGES}
EX = {"ex1 solar 20 MW, 12q": (dict(type_clean="Solar", mw=20.0, age=12),
                                {"ia1": (19, 14, 22), "ia2": (30, 23, 34), "ia3": (37, 32, 42), "nq": (5, 2, 5),
                                 "timing": ("2026Q1", "2027Q1", "2029Q1"), "peer": (787, 32, 23, 32), "waited": (61, 56, 61)}),
      "ex2 solar 200 MW, 19q": (dict(type_clean="Solar", mw=200.0, age=19),
                                 {"ia1": (14, 12, 16), "ia2": (24, 20, 27), "ia3": (30, 24, 33), "nq": (3, 2, 3)})}
okC, detC = True, {}
for name, (e, want) in EX.items():
    got = {}
    for v in GEN_PLAUS:
        cov = dict(type_clean=e["type_clean"], service="NRIS", q_year=2020.0, mw=e["mw"], mw_ahead=gpos[v][0],
                   n_ahead=float(gpos[v][1]), stage="studies", quarters_in_stage=e["age"])  # generator age convention
        got[v] = score_once(gfits[v], zero, cov, horizon=20)
    c = got[("redated", "lag")]
    pct = lambda k: (round(c["ia"][k - 1] * 100), round(min(got[v]["ia"][k - 1] for v in got) * 100),
                     round(max(got[v]["ia"][k - 1] for v in got) * 100))
    g = {"ia1": pct(4), "ia2": pct(8), "ia3": pct(12), "nq": pct(1)}
    if "timing" in want:
        tot = c["ia"][19]
        t = [int(np.argmax(c["ia"] >= x * tot) + 1) for x in (0.1, 0.5, 0.9)]
        g["timing"] = tuple(str(pd.Period("2025Q4", freq="Q") + k) for k in t)
        tabs = {v: A["peers"][_vkey(v)]["studies"] for v in GEN_PLAUS}
        reach, wait = [], []
        for v in GEN_PLAUS:
            pool = tabs[v][(tabs[v].tech == "Solar") & tabs[v].q_year.between(2015, 2019) & (tabs[v].band == "<=50 MW")]
            reach.append(_cif(pool, 2, 12)[-1]); wait.append(float((pool.dur[pool.outcome == 2] < 12).mean()))
        g["peer"] = (len(tabs[("redated", "lag")][(tabs[("redated", "lag")].tech == "Solar") & tabs[("redated", "lag")].q_year.between(2015, 2019)
                                                 & (tabs[("redated", "lag")].band == "<=50 MW")]),
                     round(reach[0] * 100), round(min(reach) * 100), round(max(reach) * 100))
        g["waited"] = (round(wait[0] * 100), round(min(wait) * 100), round(max(wait) * 100))
    match = {k: tuple(g[k]) == tuple(want[k]) for k in want}
    okC &= all(match.values())
    detC[name] = {"match": match, "got": {k: g[k] for k in want}, "recorded": want}
record("C reproduces beta-generator example (generator settings)", okC, detC)

# ---------------------------------------------------------------- Test D-G on the active-queue export
recs = [json.loads(l) for l in open(exp_dir / "projects.jsonl", encoding="utf-8")]
bad_d = 0
for r in recs:
    bands = list(r["forecast"].get("p_ia") or [])
    for env in r["scenarios"]["values"].values():
        bands += [b for b in env.values() if isinstance(b, dict)]
    if r["forecast"].get("next_quarter") and "p_ia" in r["forecast"]["next_quarter"]:
        bands.append(r["forecast"]["next_quarter"]["p_ia"])
    pr_ = r["peers"]
    if pr_.get("reached_by_age"): bands.append(pr_["reached_by_age"])
    for x in pr_.get("progression", []): bands.append(x)
    bad_d += sum(not (b["lo"] - 1e-9 <= b["central"] <= b["hi"] + 1e-9) for b in bands)
record("D variant bands bound the central value", bad_d == 0, {"records": len(recs), "violations": bad_d})

und = [r for r in recs if r["project"]["ia_status"] == "signed_undated"]
bad_e = [r["project"]["label"] for r in und if r["forecast"]["p_ia"] or r["timing"]["ia"]["shown"] or r["forecast"]["next_quarter"]
         or r["scenarios"]["values"]]
pu = from_user_form(dict(technology="Solar", mw=80, service_type="NRIS", current_stage="ia_signed", queue_entry_quarter="2018Q1",
                         state_as_of="2025Q4"))
ru = forecast_project(pu, generated_at=GEN)
bad_e += [] if (ru["forecast"]["p_ia"] is None and not ru["timing"]["ia"]["shown"]) else ["user-defined ia_signed without date"]
record("E signed-undated never receives P(IA)", not bad_e, {"signed_undated_in_export": len(und), "violations": bad_e,
                                                           "user_form_ia_signed_no_date_status": ru["project"]["ia_status"]})

pre_forms = [dict(technology=t, mw=m, service_type=s, state=stt, zone=z, current_stage="pre_queue", expected_queue_entry_quarter=e)
             for t, m, s, stt, z, e in [("Solar", 200, "NRIS", "VA", "Dominion", "2027Q1"), ("Storage", 100, "NRIS", "NJ", "PSEG", "2027Q2"),
                                        ("Wind", 150, "NRIS", "IL", "ComEd", "2028Q1"), ("Gas", 600, "ERIS", "PA", "PPL", "2026Q3"),
                                        ("Solar", 20, "unknown", None, None, "2027Q1")]]
pre_recs = [forecast_project(from_user_form(f), generated_at=GEN) for f in pre_forms]
bad_f = [i for i, r in enumerate(pre_recs) if not (r["support"]["level"] in ("HISTORICAL_ANALOG_ONLY", "OUT_OF_SUPPORT")
         and r["confidence"]["overall"] == "NOT_RATED" and r["forecast"]["basis"] in ("historical_analog", "not_available")
         and r["forecast"]["p_ia"] is None and r["forecast"]["next_quarter"] is None
         and r["drivers"]["rules_based"]["deadline"]["state"] == "not_applicable" and not r["timing"]["operation"]["shown"])]
record("F pre-queue never gets a normal forecast label", not bad_f,
       {"profiles": len(pre_recs), "levels": [r["support"]["level"] for r in pre_recs], "violations": bad_f})

g_bad, g_n = [], 0
for r in recs:
    ey = int(r["project"]["queue_entry_quarter"][:4])
    if ey >= 2021:
        g_n += 1
        lvl = r["support"]["level"]
        if lvl == "OUT_OF_SUPPORT" or r["project"]["ia_status"] == "signed_undated":
            if r["support"]["checks"]["cohort"]["level"] != "UNPROCESSED_COHORT": g_bad.append(r["project"]["label"])
        elif not (lvl == "UNPROCESSED_COHORT" and r["forecast"]["p_ia"] is None and
                  r["forecast"]["basis"] == "scenario_outlook" and "unprocessed_cohort" in r["confidence"]["flags"]):
            if not (r["project"]["current_stage"] == "ia_signed" and lvl == "UNPROCESSED_COHORT"):
                g_bad.append(r["project"]["label"])
record("G 2021+ entrants always get the unprocessed-cohort treatment", not g_bad, {"2021+ entrants": g_n, "violations": g_bad[:10]})

# ---------------------------------------------------------------- Test H: no project-specific position enters outputs
base = dict(technology="Solar", mw=100, service_type="NRIS", state="OH", zone="AEP", current_stage="studies",
            queue_entry_quarter="2019Q3", state_as_of="2025Q4", label="H")
outs = [forecast_project(from_user_form({**base, **pos}), generated_at=GEN) for pos in
        [{}, {"reported_mw_ahead": 0, "reported_n_ahead": 0}, {"reported_mw_ahead": 300000, "reported_n_ahead": 3000}]]
same = all(dumps({k: o[k] for k in ANALYTIC + ["confidence"]}) == dumps({k: outs[0][k] for k in ANALYTIC + ["confidence"]}) for o in outs)
cols = list(pd.read_csv(exp_dir / "comparison.csv", nrows=1).columns)
pos_cols = [c for c in cols if "ahead" in c or "position" in c]
record("H no project-specific queue position in central output", same and not pos_cols,
       {"outputs_identical_across_reported_positions": same, "position_columns_in_comparison_csv": pos_cols})

(OUT / "test_results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
print("ALL PASS" if all(r["pass"] for r in results.values()) else "SOME FAILED")

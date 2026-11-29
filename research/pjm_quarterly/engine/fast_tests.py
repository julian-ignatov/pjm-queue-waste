"""Regression: fast deterministic path vs the original reference path.   py -m engine.fast_tests

Every check is exact: arrays with np.array_equal, outputs as raw JSON with full float repr (no rounding) and as the
engine's canonical dumps / output_sha256. Writes outputs/engine/fast_test_results.json.

R1 design rows        fastpath.design == add_constant(_scale(onehot_design(...))).to_numpy(), values and strides
R2 transition tables  transition_probabilities fast == reference
R3 deterministic runs every cumulative IA / COD array, every variant x environment
R4 named cases        forecast_projects raw JSON identical, one case at a time and as one 11-project batch
R5 5-project compare  pairwise statuses, comparison rows, records
R6 active queue       the full 2025Q4 active-queue batch (every record) raw JSON identical
"""

import json
import time

import numpy as np
import pandas as pd

from engine import fastpath, forecast as F
from engine.artifact import load_artifact, load_records
from engine.common import OUT, dumps, q
from engine.export import active_profiles
from engine.profile import from_lbnl_record, from_user_form

from pjmq.features import AGE_BINS, TECH_MAP
from pjmq.fitting import _scale, onehot_design
from statsmodels.tools import add_constant

GEN = "2026-11-24T00:00:00Z"
results = {}


def record(name, ok, detail):
    results[name] = {"pass": bool(ok), "detail": detail}
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {json.dumps(detail, default=str)[:700]}", flush=True)


def raw(o):
    """Full-precision JSON (repr floats): stricter than the engine's 6-dp canonical dumps."""
    return json.dumps(o, sort_keys=True, default=str, allow_nan=True)


def both(fn):
    F.USE_REFERENCE = True
    t = time.perf_counter(); r = fn(); tr = time.perf_counter() - t
    F.USE_REFERENCE = False
    t = time.perf_counter(); f = fn(); tf = time.perf_counter() - t
    return r, f, tr, tf


A = load_artifact()
ref = A["ref_pos"]

# ---------------------------------------------------------------- R1 design rows
grid = []
for tech in list(TECH_MAP) + ["Nuclear", "Hydro", "Solar+Gas"]:
    for svc in ("NRIS", "ERIS", "unknown", "Unknown"):
        for qy in (2005.0, 2010.0, 2010.5, 2011.0, 2015.0, 2016.0, 2020.0, 2021.0, 2025.0):
            for mw in (0.05, 1.0, 20.0, 137.25, 1500.0):
                grid.append(dict(type_clean=tech, service=svc, q_year=qy, mw=mw, mw_ahead=float(ref["mw_ahead"]), n_ahead=float(ref["n_ahead"])))
G = pd.DataFrame(grid)
bad, n_mat = 0, 0
for v, fits in A["fits"].items():
    for st, fit in fits.items():
        for _, lo, _ in AGE_BINS:
            for n in (1, 2, 5, len(G)):
                rows = G.iloc[:n]
                Xr = add_constant(_scale(onehot_design(rows.assign(age_state=lo), fit["collapse"], fit["extra"])[fit["columns"]],
                                         fit["scaler"]), has_constant="add").to_numpy()
                Xf = fastpath.design(fit, {k: rows[k].to_numpy() for k in rows}, lo)
                n_mat += 1
                bad += not (np.array_equal(Xr, Xf) and Xr.strides == Xf.strides and np.array_equal(Xr @ fit["params"].to_numpy(),
                                                                                                     fastpath.linear_predictor(fit, {k: rows[k].to_numpy() for k in rows}, lo)))
record("R1 design rows and linear predictor identical (values, layout, BLAS result)", bad == 0,
       {"matrices": n_mat, "grid_rows": len(G), "mismatches": bad})

# ---------------------------------------------------------------- R2 transition tables
states = pd.DataFrame([{**g, "stage": st, "age_state": a} for g in grid[::7] for st in ("studies", "ia") for a in (1, 2, 3, 7, 12, 20, 21, 33)])
states = states.drop(columns=["mw_ahead", "n_ahead"])
mism = 0
for v in A["manifest"]["variants"]:
    for env in ("long_run", "recent_processing", "baseline_2015_19"):
        r_ = F._transition_probabilities(states, v, env, "pjm_beta_v1", reference=True)
        f_ = F._transition_probabilities(states, v, env, "pjm_beta_v1", reference=False)
        mism += not r_.equals(f_) or not np.array_equal(r_.to_numpy(), f_.to_numpy(), equal_nan=True)
record("R2 transition_probabilities identical", mism == 0, {"states": len(states), "variant_x_env": 18, "mismatches": mism})

# ---------------------------------------------------------------- named cases
rec = load_records()
act = rec[rec.final_event == "censored"].copy()
act["ey"] = act.entry_q.str[:4].astype(int)
clean = act[(act.ey <= 2020) & (act.legacy_redated_entry_q == "") & ~((act.IA_phase_clean == "IA Executed") & (act.ia_q == ""))]
studies = clean[clean.ia_q == ""]


def pick(df, mw):
    return df.assign(d=(df.mw - mw).abs()).sort_values(["d", "project_key"]).iloc[0]


def lab(p, l):
    p.label = l
    return p


def uf(l, **kw):
    return lab(from_user_form({**dict(service_type="NRIS", current_stage="studies", queue_entry_quarter="2019Q3", state_as_of="2025Q4"), **kw}), l)


legacy = act[act.legacy_redated_entry_q != ""]
CASES = {
    "supported studies (solar)": lab(from_lbnl_record(pick(studies[studies.type_clean == "Solar"], 100), "2025Q4"), "solar"),
    "storage": lab(from_lbnl_record(pick(studies[studies.type_clean == "Battery"], 100), "2025Q4"), "storage"),
    "wind": uf("wind", technology="Wind", mw=150, state="IL", zone="ComEd"),
    "gas": lab(from_lbnl_record(pick(studies[studies.type_clean == "Gas"], 300), "2025Q4"), "gas"),
    "IA-stage": lab(from_lbnl_record(pick(clean[(clean.ia_q != "") & (clean.type_clean == "Solar")], 100), "2025Q4"), "IA-stage"),
    "2021+ unprocessed": lab(from_lbnl_record(pick(act[(act.ey >= 2021) & (act.type_clean == "Solar") & (act.ia_q == "")], 100), "2025Q4"), "2021+"),
    "pre-queue": lab(from_user_form(dict(technology="Storage", mw=100, service_type="NRIS", state="NJ", zone="PSEG",
                                         current_stage="pre_queue", expected_queue_entry_quarter="2027Q2")), "pre-queue"),
    "signed-undated": lab(from_lbnl_record(pick(act[(act.IA_phase_clean == "IA Executed") & (act.ia_q == "")], 50), "2025Q4"), "signed-undated"),
    "out-of-support": uf("out-of-support", technology="Solar", mw=1500, queue_entry_quarter="2019Q1"),
    "legacy redated (variant-specific covariates)": lab(from_lbnl_record(legacy.iloc[0], "2025Q4"), "legacy"),
    "unknown service, hybrid": uf("hybrid", technology="Hybrid", mw=75, service_type="unknown", queue_entry_quarter="2017Q2"),
}
profiles = list(CASES.values())

# ---------------------------------------------------------------- R3 deterministic runs
plans = [F._plan(p, A, q("2025Q4")) for p in profiles]
r_, f_, tr, tf = both(lambda: F._simulate_many(A, plans, F.DEFAULT_SCENARIOS))
n_arr = sum(len(x) * 2 for x in r_)
mis = sum(not np.array_equal(a[k][kk], b[k][kk]) for a, b in zip(r_, f_) for k in a for kk in ("ia", "cod"))
record("R3 deterministic runs identical (every variant x environment)", mis == 0 and all(set(a) == set(b) for a, b in zip(r_, f_)),
       {"arrays": n_arr, "mismatches": mis, "reference_s": round(tr, 3), "fast_s": round(tf, 4)})

# ---------------------------------------------------------------- R4 named cases, one at a time and as a batch
det = {}
ok4 = True
for name, p in CASES.items():
    r1, f1, _, _ = both(lambda: F.forecast_project(p, generated_at=GEN))
    same = raw(r1) == raw(f1) and dumps(r1) == dumps(f1) and r1["provenance"]["output_sha256"] == f1["provenance"]["output_sha256"]
    ok4 &= same
    det[name] = {"identical": same, "support": f1["support"]["level"], "basis": f1["forecast"]["basis"],
                 "confidence": f1["confidence"]["overall"], "sha": f1["provenance"]["output_sha256"][:12]}
rb, fb, tr, tf = both(lambda: F.forecast_projects(profiles, generated_at=GEN))
batch_same = raw(rb) == raw(fb)
record("R4 named cases identical (single and 11-project batch, raw JSON + sha)", ok4 and batch_same,
       {"cases": det, "batch_identical": batch_same, "batch_reference_s": round(tr, 2), "batch_fast_s": round(tf, 3)})

# ---------------------------------------------------------------- R5 5-project comparison
five = [CASES[k] for k in ("supported studies (solar)", "storage", "wind", "2021+ unprocessed", "pre-queue")]
r5, f5, tr, tf = both(lambda: F.forecast_projects(five, generated_at=GEN))
record("R5 5-project comparison identical", raw(r5) == raw(f5),
       {"pairwise": [(x["a"], x["b"], x["comparison_status"]) for x in f5["pairwise"]],
        "statuses_identical": [x["comparison_status"] for x in r5["pairwise"]] == [x["comparison_status"] for x in f5["pairwise"]],
        "rows_identical": raw(r5["comparison"]) == raw(f5["comparison"]), "reference_s": round(tr, 2), "fast_s": round(tf, 3)})

# ---------------------------------------------------------------- R6 full active queue in one batch
aq = active_profiles()
ra, fa, tr, tf = both(lambda: F._forecast_many(aq, "pjm_beta_v1", "2025Q4", F.DEFAULT_SCENARIOS, GEN))
diff = [r["project"]["label"] for r, f in zip(ra, fa) if raw(r) != raw(f)]
record("R6 full active-queue batch identical", not diff, {"records": len(aq), "differing": diff[:10],
                                                         "reference_s": round(tr, 2), "fast_s": round(tf, 2)})

F.USE_REFERENCE = False
(OUT / "fast_test_results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
print("ALL PASS" if all(r["pass"] for r in results.values()) else "SOME FAILED")

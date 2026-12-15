"""pjm_beta_v2 tests (Ticket 7). Run from research/pjm_quarterly:  py -m engine.v2_tests

V1 artifact + manifest: hashes verify, six variants, central base_observed, one scenario, 40-quarter horizon
V2 engine tables == production pjmq.model_v2 tables; v2 fits == a fresh production fit (base_observed)
V3 observed post-IA hazards reproduce the cumulative 1/2/3-year rates exactly (COD switched off)
V4 outcome identity: withdraw_pre + withdraw_post + COD + still waiting = 1 every quarter; cumulatives monotone
V5 parity gate: Monte Carlo == exact chain within 4 MC SE (IA, withdraw pre/post, COD, waiting) + timing DKW, 40 quarters
V6 path consistency: no COD after a withdrawal; path table sums to n_paths and reproduces the simulated cumulatives
V7 reproducibility: same request -> byte-identical simulation output; fewer paths = prefix
V8 basis / warnings / validated-horizon flags on the four example projects (Ticket 7b horizons; 2021+ entrants
   get the forecast with a cohort warning in v2 and stay scenario outlook in v1)
V9 scenario and horizon separation: v1 scenarios rejected for v2 and vice versa; horizon 40 only for v2
V10 API: meta default is api.MODEL_VERSION (v2dp unless PJM_ENGINE_MODEL is set), v2 meta; v2 outcomes action returns the five outputs, warnings and path table
"""

import json
import pickle

import numpy as np
import pandas as pd

from engine.artifact import CENTRAL_V2, MODEL_VERSION, MODEL_VERSION_V2, _load_variants, load_artifact
from engine.common import OUT
from engine.common import dumps
from engine import api, simulate as sim
from engine.forecast import _plan, _tables_v2, forecast_project
from engine.profile import from_user_form

from pjmq import model_v2  # noqa: E402

GEN = "2026-01-15T00:00:00Z"
EXAMPLES = [("Solar in studies (AF1-030)", "PJM|PJM|AF1-030"), ("Solar holding IA (AC1-034)", "PJM|PJM|AC1-034"),
            ("2021+ solar signer (AB2-036)", "PJM|PJM|AB2-036"), ("Storage in studies (AE2-156)", "PJM|PJM|AE2-156")]
results = {}


def record(name, ok, detail):
    results[name] = {"pass": bool(ok), "detail": detail}
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {json.dumps(detail, default=str)[:400]}", flush=True)


def example_profiles():
    A = load_artifact(MODEL_VERSION_V2)
    items = [{"label": l, "source": "existing", "project_id": k} for l, k in EXAMPLES]
    return api.build_profiles(items, A["manifest"]["data_asof"], A["manifest"]["data_version"], min_n=1), items


A = load_artifact(MODEL_VERSION_V2)
man, cfg = A["manifest"], A["config"]
record("V1 artifact + manifest", man["central_variant"] == "base_observed" and len(man["variants"]) == 6
       and man["scenarios"] == ["pjm.v2.default"] and man["horizon_max_quarters"] == 40 and cfg["scenarios"] == ["default"]
       and "sensitivity only" in man["ia_data_method"]
       and {k: v["validated_horizon_quarters"] for k, v in man["validated_horizons"]["by_output"].items()}
       == {"ia": 12, "withdraw_pre_ia": 4, "cod": 12, "withdraw_post_ia": 12}
       and man["pinned_versions"] == {k: man["dependencies"][k] for k in man["pinned_versions"]}
       and man["pinned_versions"]["python"] == "3.9.6",
       {"central": man["central_variant"], "pinned_versions": man["pinned_versions"],
        "validated_horizons": {k: v["validated_horizon_quarters"] for k, v in man["validated_horizons"]["by_output"].items()}, "variants": man["variants"], "scenarios": man["scenarios"],
        "files_hashed": len(man["files"]), "hash_verified_on_load": True})

# V2 -----------------------------------------------------------------------------------------------------
profiles, items = example_profiles()
plans = [_plan(p, A, pd.Period("2025Q4", freq="Q")) for p in profiles]
covs = [pl["covs"]["base_observed"] for pl in plans]
T_eng = _tables_v2(A, "base_observed", covs)
frame = pd.DataFrame([{k: c[k] for k in ("type_clean", "service", "q_year", "mw")} for c in covs]).assign(
    mw_ahead=A["ref_pos"]["mw_ahead"], n_ahead=A["ref_pos"]["n_ahead"], tc_group=[c["tc_group"] for c in covs])
T_prod = model_v2.transition_tables(A["fits"]["base_observed"], frame)
V = _load_variants()
fresh = model_v2.fit(model_v2.prepare_panel(V[CENTRAL_V2]["panel"]))
fit_same = all(np.array_equal(fresh[st]["params"].to_numpy(), A["fits"]["base_observed"][st]["params"].to_numpy()) for st in fresh)
record("V2 engine tables == production model_v2; artifact fit == fresh production fit",
       np.array_equal(T_eng, T_prod) and fit_same,
       {"tables_identical": bool(np.array_equal(T_eng, T_prod)), "fit_identical": fit_same,
        "tc_groups": [c["tc_group"] for c in covs]})

# V3 -----------------------------------------------------------------------------------------------------
hz = A["c_hazards"]["by_tech"]
dev = {}
for t, h in hz.items():
    T = T_prod[0].copy()
    T[1, :, 1] = model_v2.c_hazard_by_age(h["quarterly_hazard"])
    T[1, :, 3] = 0.0
    T[1, :, 0] = 1 - T[1, :, 1]
    ch = model_v2.exact_chain(T, 1, 1, 12)
    got = np.cumsum(ch["wd_post"])[[3, 7, 11]]
    dev[t] = float(np.abs(got - np.asarray(model_v2.C_OBSERVED[h["source_row"]][1])).max())
record("V3 observed post-IA hazards reproduce the 1/2/3-year rates", max(dev.values()) < 1e-12,
       {"max_abs_dev_by_tech": dev, "source_rows": {t: h["source_row"] for t, h in hz.items()}})

# V4 -----------------------------------------------------------------------------------------------------
recs = [forecast_project(p, model_version=MODEL_VERSION_V2, generated_at=GEN) for p in profiles]
bad = []
for r in recs:
    o = r["outcomes"]
    for row in o["quarters"]:
        if abs(row["withdraw_pre_ia"] + row["withdraw_post_ia"] + row["cod"] + row["still_waiting"] - 1) > 1e-12:
            bad.append((r["project"]["label"], row["quarter_index"]))
    for k in ("ia", "withdraw_pre_ia", "withdraw_post_ia", "cod"):
        x = np.array([row[k] for row in o["quarters"]])
        if (np.diff(x) < -1e-15).any():
            bad.append((r["project"]["label"], k, "not monotone"))
record("V4 outcome identity and monotone cumulatives (40 quarters)", not bad and all(len(r["outcomes"]["quarters"]) == 40 for r in recs),
       {"violations": bad[:5], "projects": len(recs)})

# V5 / V6 ------------------------------------------------------------------------------------------------
extra_forms = [dict(label=f"user {t} {m}", technology=t, mw=m, service_type="NRIS", state="VA", zone="Dominion", current_stage=s,
                    queue_entry_quarter=e, state_as_of="2025Q4", **({"ia_quarter": "2022Q2"} if s == "ia_signed" else {}))
               for t, m, s, e in [("Solar", 20, "studies", "2018Q1"), ("Wind", 200, "studies", "2016Q3"),
                                  ("Solar+Battery", 150, "studies", "2019Q4"), ("Battery", 100, "ia_signed", "2019Q1"),
                                  ("Solar", 120, "studies", "2023Q2")]]
users = []
for f in extra_forms:
    p = from_user_form(f)
    p.label = f["label"]
    users.append(p)
allp = profiles + users
s = sim.simulate_projects(allp, model_version=MODEL_VERSION_V2, n_paths=10_000, horizon_quarters=40, generated_at=GEN,
                          include_internal=True)
zs = {pr["label"]: max(m["diff_in_se"] for m in pr["parity"]["metrics"].values()) for pr in s["projects"] if pr.get("simulated")}
record("V5 parity gate (Monte Carlo vs exact chain, 40 quarters, 10,000 paths)", s["validation"]["status"] == "passed",
       {"status": s["validation"]["status"], "failures": s["validation"]["failures"], "max_z_by_project": {k: round(v, 2) for k, v in zs.items()},
        "metrics_per_project": len(s["projects"][0]["parity"]["metrics"])})

bad6 = []
for pr, it in zip(s["projects"], s["_internal"]):
    if it is None:
        continue
    if ((it["wd_q"] > 0) & (it["cod_q"] > 0)).any():
        bad6.append((pr["label"], "COD after withdrawal"))
    rows = pr["path_table"]["rows"]
    if sum(r["count"] for r in rows) != 10_000:
        bad6.append((pr["label"], "path table count"))
    q40 = pr["outcomes"]["quarters"][-1]
    shares = {k: sum(r["share"] for r in rows if r["exit_type"] == k) for k in sim.EXIT_TYPES}
    if any(abs(shares[k] - q40[k]) > 1e-12 for k in sim.EXIT_TYPES):
        bad6.append((pr["label"], "path table vs outcomes"))
record("V6 path consistency (no COD after withdrawal; path table exact)", not bad6, {"violations": bad6})

# V7 -----------------------------------------------------------------------------------------------------
s2 = sim.simulate_projects(allp, model_version=MODEL_VERSION_V2, n_paths=10_000, horizon_quarters=40, generated_at=GEN)
s_small = sim.simulate_projects(allp[:1], model_version=MODEL_VERSION_V2, n_paths=1_000, horizon_quarters=40, generated_at=GEN,
                                include_internal=True)
s_strip = {k: v for k, v in s.items() if k != "_internal"}
prefix = bool(np.array_equal(s_small["_internal"][0]["ia_q"], s["_internal"][0]["ia_q"][:1000]))
record("V7 reproducibility", dumps(s2) == dumps({**s_strip, "output_sha256": s2["output_sha256"]}) and s2["output_sha256"] == s["output_sha256"]
       and prefix, {"byte_identical": s2["output_sha256"] == s["output_sha256"], "1k_prefix_of_10k": prefix})

# V8 -----------------------------------------------------------------------------------------------------
want_basis = {"ia": "validated", "withdraw_pre_ia": "model, no-wave baseline", "withdraw_post_ia": "observed 2021+ rates",
              "cod": "model, historical pace"}
b_ok = all(r["outcomes"]["outputs"][k]["basis"] == v for r in recs for k, v in want_basis.items())
note_ok = all("slower to reach COD" in r["outcomes"]["outputs"]["cod"]["note"] for r in recs)
WANT_VH = {"ia": 12, "withdraw_pre_ia": 4, "withdraw_post_ia": 12, "cod": 12, "still_waiting": 4}


def flags_ok(r):
    qs, outs = r["outcomes"]["quarters"], r["outcomes"]["outputs"]
    ok = all(outs[o]["validated_horizon_quarters"] == h for o, h in WANT_VH.items())
    for o, h in WANT_VH.items():
        if o == "ia" and r["outcomes"]["stage_at_origin"] == "ia":
            continue
        ok &= o not in qs[h - 1]["beyond_validated"] and o in qs[h]["beyond_validated"]
    return ok


hz_ok = all(flags_ok(r) for r in recs)
sto = recs[3]["outcomes"]["outputs"]
sol = recs[0]["outcomes"]["outputs"]
non_cohort = lambda ws: [w for w in ws if w["source_output"] != "cohort_2021"]  # noqa: E731
NEW21 = ("2022 solar entrant in studies (AH2-066)", "PJM|PJM|AH2-066")
p21 = api.build_profiles([{"label": NEW21[0], "source": "existing", "project_id": NEW21[1]}], man["data_asof"], man["data_version"], min_n=1)[0]
r21 = forecast_project(p21, model_version=MODEL_VERSION_V2, generated_at=GEN)
r_v1 = forecast_project(p21, model_version=MODEL_VERSION, generated_at=GEN)
cohort_ok = (r21["support"]["level"] == "UNPROCESSED_COHORT" and r21["forecast"]["basis"] == "forecast"
             and r21["outcomes"]["analytical_basis"] == "forecast" and "cohort_warning" in r21["outcomes"]
             and r21["forecast"]["p_ia"] is not None and "unprocessed_cohort" in r21["confidence"]["flags"]
             and any(w["source_output"] == "cohort_2021" for w in r21["outcomes"]["outputs"]["withdraw_pre_ia"]["warnings"])
             and not any(r["support"]["level"] == "UNPROCESSED_COHORT" for r in recs))
v1_blocks = r_v1["support"]["level"] == "UNPROCESSED_COHORT" and r_v1["forecast"]["basis"] == "scenario_outlook" and r_v1["forecast"]["p_ia"] is None
w_ok = (any(w["source_output"] == "D_COD_all" for w in sto["cod"]["warnings"]) and non_cohort(sto["withdraw_pre_ia"]["warnings"])
        and not any(non_cohort(sol[k]["warnings"]) for k in sol))
record("V8 basis, COD note, validated-horizon flags, warnings, 2021+ cohort", b_ok and note_ok and hz_ok and w_ok and cohort_ok and v1_blocks,
       {"basis_ok": b_ok, "cod_note": note_ok, "flags_at_ticket7b_horizons": hz_ok,
        "first_flagged_quarter": {o: recs[0]["outcomes"]["outputs"][o]["first_quarter_beyond_validated"] for o in WANT_VH},
        "cohort_2021_warn_not_block_v2": cohort_ok, "v1_still_scenario_outlook": v1_blocks,
        "cohort_example": {"project": NEW21[1], "v2_basis": r21["forecast"]["basis"], "v2_confidence": r21["confidence"]["overall"],
                           "v2_p_ia_3y": r21["forecast"]["p_ia"][2]["central"] if r21["forecast"]["p_ia"] else None,
                           "v1_basis": r_v1["forecast"]["basis"], "warning": r21["outcomes"].get("cohort_warning")},
        "storage_warnings": {k: [w["text"] for w in v["warnings"]] for k, v in sto.items() if v["warnings"]},
        "solar_warnings": {k: [w["text"] for w in v["warnings"]] for k, v in sol.items() if v["warnings"]}})

# V9 -----------------------------------------------------------------------------------------------------
rej = {}
for label, kw in {"v1 scenario on v2": dict(scenario="pjm.long_run@v1", model_version=MODEL_VERSION_V2),
                  "v2 scenario on v1": dict(scenario="pjm.v2.default", model_version=MODEL_VERSION),
                  "horizon 40 on v1": dict(horizon_quarters=40, model_version=MODEL_VERSION),
                  "horizon 41 on v2": dict(horizon_quarters=41, model_version=MODEL_VERSION_V2)}.items():
    try:
        sim.simulate_projects(allp[:1], n_paths=1000, generated_at=GEN, **kw)
        rej[label] = False
    except ValueError:
        rej[label] = True
try:
    forecast_project(allp[0], model_version=MODEL_VERSION_V2, scenarios=("long_run",), generated_at=GEN)
    rej["v1 environment in v2 forecast"] = False
except ValueError:
    rej["v1 environment in v2 forecast"] = True
v1_ok = sim.simulate_projects(allp[:1], n_paths=1000, generated_at=GEN)["validation"]["status"] == "passed"
record("V9 scenario / horizon separation (v1 keeps working)", all(rej.values()) and v1_ok, {"rejected": rej, "v1_default_run": v1_ok})

# V10 ----------------------------------------------------------------------------------------------------
# Ticket 26 made pjm_beta_v2dp the API default (PJM_ENGINE_MODEL switches it), so v2 is requested explicitly here.
m0 = api.handle({"action": "meta"})["result"]
m = api.handle({"action": "meta", "model_version": MODEL_VERSION_V2})["result"]
m1 = api.handle({"action": "meta", "model_version": MODEL_VERSION})["result"]
o = api.handle({"action": "outcomes", "model_version": MODEL_VERSION_V2, "profiles": items, "n_paths": 10_000, "horizon_quarters": 40})
ok10 = (m0["model_version"] == api.MODEL_VERSION and m["model_version"] == MODEL_VERSION_V2 and [x["scenario_id"] for x in m["simulation"]["scenarios"]] == ["pjm.v2.default"]
        and m["simulation"]["max_horizon_quarters"] == 40 and m1["simulation"]["max_horizon_quarters"] == 12
        and len(m1["simulation"]["scenarios"]) == 3 and o["ok"] and o["result"]["validation"]["status"] == "passed"
        and all(set(p["outcomes"]["outputs"]) == {"ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"}
                and p["simulation"]["path_table"]["rows"] for p in o["result"]["projects"]))
record("V10 API default and v2 meta; outcomes action", ok10, {"meta_default": m0["model_version"], "v2_meta": m["model_version"], "v1_meta_scenarios": len(m1["simulation"]["scenarios"]),
                                                       "outcomes_ok": o["ok"]})
if o["ok"]:
    (OUT / "v2_examples_outcomes.json").write_text(json.dumps(o["result"], indent=1, default=str) + "\n")

(OUT / "v2_test_results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
print("ALL PASS" if all(r["pass"] for r in results.values()) else "SOME FAILED")

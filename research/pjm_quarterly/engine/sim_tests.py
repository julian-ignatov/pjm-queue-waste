"""Simulation V1 validation suite (permanent).   py -m engine.sim_tests   (from research/pjm_quarterly)

A probability parity      B timing parity        C state invariants    D seed reproducibility
E order invariance        F expansion stability  G convergence         H support gating
I output safety (no withdrawal / unresolved / 5-year keys; request limits)
T table exactness (transition table + exact chain == production simulator, every case x environment)

Writes outputs/engine/sim_test_results.json.
"""

import json

import numpy as np

from engine import api, simulate as S
from engine.artifact import load_artifact, load_records
from engine.common import OUT, dumps, q
from engine.forecast import _plan, _simulate_many, forecast_project
from engine.profile import from_lbnl_record, from_user_form

GEN = "2026-11-23T00:00:00Z"
SEEDS = (101, 20261123, 987654321)                 # declared fixed seed schedule
ENVS = list(S.SCENARIOS)
results = {}


def record(name, ok, detail):
    results[name] = {"pass": bool(ok), "detail": detail}
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {json.dumps(detail, default=str)[:900]}", flush=True)


A = load_artifact()
rec = load_records()
act = rec[rec.final_event == "censored"].copy()
act["ey"] = act.entry_q.str[:4].astype(int)
clean = act[(act.ey <= 2020) & (act.legacy_redated_entry_q == "") & ~((act.IA_phase_clean == "IA Executed") & (act.ia_q == ""))]
studies = clean[clean.ia_q == ""]


def pick(df, mw):
    return df.assign(d=(df.mw - mw).abs()).sort_values(["d", "project_key"]).iloc[0]


def labelled(p, label):
    p.label = label
    return p


def uf(label, **kw):
    base = dict(service_type="NRIS", current_stage="studies", queue_entry_quarter="2019Q3", state_as_of="2025Q4")
    return labelled(from_user_form({**base, **kw}), label)


CASES = {
    "small solar (studies)": labelled(from_lbnl_record(pick(studies[studies.type_clean == "Solar"], 20), "2025Q4"), "small solar"),
    "large solar (studies)": labelled(from_lbnl_record(pick(studies[studies.type_clean == "Solar"], 180), "2025Q4"), "large solar"),
    "storage (studies)": labelled(from_lbnl_record(pick(studies[studies.type_clean == "Battery"], 100), "2025Q4"), "storage"),
    "gas (studies)": labelled(from_lbnl_record(pick(studies[studies.type_clean == "Gas"], 300), "2025Q4"), "gas"),
    "young solar (studies, 2q)": uf("young solar", technology="Solar", mw=80, queue_entry_quarter="2020Q4"),
    "IA-stage solar": labelled(from_lbnl_record(pick(clean[(clean.ia_q != "") & (clean.type_clean == "Solar")], 100), "2025Q4"), "IA-stage"),
    "2021+ unprocessed": labelled(from_lbnl_record(pick(act[(act.ey >= 2021) & (act.type_clean == "Solar") & (act.ia_q == "")
                                                            & act.q_id.str.startswith("AH1")], 100), "2025Q4"), "2021+"),
    "pre-queue solar": labelled(from_user_form(dict(technology="Solar", mw=200, service_type="NRIS", state="VA", zone="Dominion",
                                                    current_stage="pre_queue", expected_queue_entry_quarter="2027Q1")), "pre-queue"),
    "signed-undated": labelled(from_lbnl_record(pick(act[(act.IA_phase_clean == "IA Executed") & (act.ia_q == "")
                                                         & (act.type_clean == "Solar")], 50), "2025Q4"), "signed-undated"),
    "out-of-support": uf("out-of-support", technology="Solar", mw=1500, queue_entry_quarter="2019Q1"),
}
PROFILES = list(CASES.values())
SIMMABLE = [p for p in PROFILES if p.label not in ("signed-undated", "out-of-support")]


def run(profiles, **kw):
    kw.setdefault("generated_at", GEN)
    return S.simulate_projects(profiles, **kw)


def by_label(res):
    return {p["label"]: p for p in res["projects"]}


# ---------------------------------------------------------------- T: table + exact chain == production simulator
worst, n_cmp = 0.0, 0
cv = A["manifest"]["central_variant"]
for p in SIMMABLE:
    pl = _plan(p, A, q(A["manifest"]["data_asof"]))
    for sid in ENVS:
        env = S.SCENARIOS[sid]["environment"]
        det = _simulate_many(A, [pl], (env,))[0][(cv, env)]
        T = S.transition_table(pl["covs"][cv], cv, env)
        st = pl["st"]
        ia, cod = S.deterministic_chain(T, S.STUDIES if st["stage_model"] == "studies" else S.IA, st["sim_age"], 12)
        worst = max(worst, float(np.abs(ia - det["ia"]).max()), float(np.abs(cod - det["cod"]).max()))
        n_cmp += 1
record("T transition table reproduces the production simulator", worst < 1e-12,
       {"profile_x_environment_pairs": n_cmp, "max_abs_diff_cumulative_ia_cod": worst})

# ---------------------------------------------------------------- A + B: parity across seeds x scenarios x project types
zmax, tmax, n_runs, fails, qdiff = 0.0, 0.0, 0, [], []
per_metric = {}
for seed in SEEDS:
    for sid in ENVS:
        r = run(PROFILES, scenario=sid, seed=seed, n_paths=10_000, include_internal=True)
        n_runs += 1
        if r["validation"]["status"] != "passed":
            fails.append((seed, sid, r["validation"]["failures"]))
        for pr, internal in zip(r["projects"], r["_internal"]):
            if not pr.get("simulated") or internal is None:
                continue
            for k, m in pr["parity"]["metrics"].items():
                zmax = max(zmax, m["diff_in_se"])
                per_metric.setdefault(k, []).append(m["diff_in_se"])
            # operation parity from internal numbers too (pre-queue keeps it internal)
            for y in (1, 2, 3):
                op = S._metric_parity(float(internal["operation_cum"][4 * y - 1]), float(internal["det_cod"][4 * y - 1]), 10_000)
                zmax = max(zmax, op["diff_in_se"])
                per_metric.setdefault(f"p_operation_{y}y(internal)", []).append(op["diff_in_se"])
            for kind, t in pr["parity"]["timing"].items():
                if t.get("dkw_bound"):
                    tmax = max(tmax, t["max_abs_cdf_diff"] / t["dkw_bound"])
                if t.get("quarter_diff"):
                    qdiff += [abs(x) for x in t["quarter_diff"]]
summary = {k: {"n": len(v), "max_z": round(max(v), 2), "mean_abs_z": round(float(np.mean(v)), 2)} for k, v in sorted(per_metric.items())}
record("A probability parity (|sim-det| <= 4 MC SE)", zmax <= S.PARITY_Z and not fails,
       {"runs": n_runs, "seeds": SEEDS, "scenarios": ENVS, "project_types": len(SIMMABLE), "max_z": round(zmax, 3),
        "by_metric": summary, "withheld_runs": fails})
record("B timing parity (conditional CDF within DKW bound, alpha 1e-4; quantiles within 1 quarter)",
       tmax <= 1 and (max(qdiff) if qdiff else 0) <= 1,
       {"max_sup_cdf_diff_over_dkw_bound": round(tmax, 3), "quantile_quarter_diffs": {d: qdiff.count(d) for d in sorted(set(qdiff))}})

# ---------------------------------------------------------------- C: invariants
r = run(SIMMABLE, include_internal=True)
okc, detc = r["validation"]["status"] == "passed", {}
for pr, it in zip(r["projects"], r["_internal"]):
    ia_q, cod_q, term = it["ia_q"], it["cod_q"], it["terminal_stage"]
    ia_start = pr["current_stage"] == "ia_signed"
    detc[pr["label"]] = {"withdrawn_paths_internal": int((term == S.WITHDRAWN).sum()), "operation_paths": int((cod_q > 0).sum()),
                         "ia_paths": int((ia_q > 0).sum()), "dtype": str(ia_q.dtype)}
    okc &= ia_q.dtype == np.int8 and cod_q.dtype == np.int8
    okc &= bool(((cod_q > 0) == (term == S.OPERATION)).all())
    okc &= bool((~((ia_q > 0) & (cod_q > 0)) | (cod_q > ia_q)).all())
    okc &= (not ia_start) or bool((ia_q == -1).all())
    okc &= bool((term >= 0).all() and (term <= 3).all())


def raises(fn):
    try:
        fn()
    except S.SimulationInvariantError:
        return True
    return False


T0 = S.transition_table(_plan(CASES["small solar (studies)"], A, q("2025Q4"))["covs"][cv], cv, "long_run")
bad_T = T0.copy(); bad_T[S.IA, 3, S.EV_IA] = 0.01; bad_T[S.IA, 3, S.EV_STAY] -= 0.01
bad_sum = T0.copy(); bad_sum[S.STUDIES, 0, 0] += 0.1
H = 12
st_ok, a8 = np.array([0, 2, 3], np.int8), np.array([2, 4, 1], np.int16)
synthetic = {
    "IA stage cannot sign IA again (table)": raises(lambda: S.check_table(bad_T)),
    "rows must sum to 1": raises(lambda: S.check_table(bad_sum)),
    "operation absorbing (state change)": raises(lambda: S.check_step((np.array([2], np.int8), np.array([-1], np.int8), np.array([3], np.int8)),
                                                                      (np.array([3], np.int8), np.array([-1], np.int8), np.array([3], np.int8)),
                                                                      np.array([], int), np.array([], np.int8), np.array([], np.int8), np.array([1], np.int16))),
    "withdrawal absorbing (milestone change)": raises(lambda: S.check_step((np.array([3], np.int8), np.array([-1], np.int8), np.array([-1], np.int8)),
                                                                           (np.array([3], np.int8), np.array([5], np.int8), np.array([-1], np.int8)),
                                                                           np.array([], int), np.array([], np.int8), np.array([], np.int8), np.array([1], np.int16))),
    "IA cannot return to studies": raises(lambda: S.check_step((np.array([1], np.int8), np.array([2], np.int8), np.array([-1], np.int8)),
                                                               (np.array([0], np.int8), np.array([2], np.int8), np.array([-1], np.int8)),
                                                               np.array([0]), np.array([1], np.int8), np.array([0], np.int8), np.array([3], np.int16))),
    "IA cannot occur twice": raises(lambda: S.check_step((np.array([0], np.int8), np.array([2], np.int8), np.array([-1], np.int8)),
                                                         (np.array([1], np.int8), np.array([4], np.int8), np.array([-1], np.int8)),
                                                         np.array([0]), np.array([0], np.int8), np.array([2], np.int8), np.array([1], np.int16))),
    "operation cannot occur twice": raises(lambda: S.check_step((np.array([1], np.int8), np.array([2], np.int8), np.array([3], np.int8)),
                                                                (np.array([2], np.int8), np.array([2], np.int8), np.array([5], np.int8)),
                                                                np.array([0]), np.array([1], np.int8), np.array([3], np.int8), np.array([2], np.int16))),
    "age never below 1": raises(lambda: S.check_step((np.array([0], np.int8), np.array([-1], np.int8), np.array([-1], np.int8)),
                                                     (np.array([0], np.int8), np.array([-1], np.int8), np.array([-1], np.int8)),
                                                     np.array([0]), np.array([0], np.int8), np.array([0], np.int8), np.array([0], np.int16))),
    "milestone within 1..horizon": raises(lambda: S.check_final(np.array([1], np.int8), np.array([13], np.int8), np.array([-1], np.int8),
                                                                np.array([3], np.int16), 0, H)),
    "operation after IA quarter": raises(lambda: S.check_final(np.array([2], np.int8), np.array([5], np.int8), np.array([5], np.int8),
                                                               np.array([3], np.int16), 0, H)),
    "operation state == milestone": raises(lambda: S.check_final(np.array([2], np.int8), np.array([-1], np.int8), np.array([-1], np.int8),
                                                                 np.array([3], np.int16), 0, H)),
    "IA-start project never records a new IA": raises(lambda: S.check_final(np.array([1], np.int8), np.array([2], np.int8), np.array([-1], np.int8),
                                                                            np.array([0], np.int16), 1, H)),
    "negative quarters in studies": raises(lambda: S.check_final(np.array([0], np.int8), np.array([-1], np.int8), np.array([-1], np.int8),
                                                                 np.array([-1], np.int16), 0, H)),
}
record("C state invariants", okc and all(synthetic.values()), {"real_runs": detc, "synthetic_violations_rejected": synthetic})

# ---------------------------------------------------------------- D: reproducibility
x1 = dumps(run(SIMMABLE, seed=777))
x2 = dumps(run(SIMMABLE, seed=777))
load_artifact.cache_clear()
x3 = dumps(run(SIMMABLE, seed=777))                 # fresh artifact load, empty run cache
x4 = dumps(run(SIMMABLE, seed=778))
bg = np.random.Philox(key=int.from_bytes(S._h("fingerprint")[:16], "big"))
fingerprint = [int(v) for v in bg.random_raw(3)]
record("D seed reproducibility (byte-identical)", x1 == x2 == x3 and x1 != x4,
       {"repeat_identical": x1 == x2, "after_reload_and_cache_clear_identical": x1 == x3, "different_seed_differs": x1 != x4,
        "bytes": len(x1), "numpy": np.__version__, "bit_generator": S.BIT_GENERATOR, "philox_raw_fingerprint": fingerprint})

# ---------------------------------------------------------------- E + F: order invariance and expansion stability
a, b, c = CASES["small solar (studies)"], CASES["storage (studies)"], CASES["2021+ unprocessed"]
abc = run([a, b, c], include_internal=True)
cab = run([c, a, b], include_internal=True)
ab = run([a, b], include_internal=True)
arr = lambda res: {p["label"]: (it["ia_q"].tobytes(), it["cod_q"].tobytes()) for p, it in zip(res["projects"], res["_internal"])}
okE = all(dumps(by_label(abc)[k]) == dumps(by_label(cab)[k]) for k in ("small solar", "storage", "2021+")) and arr(abc) == arr(cab)
okF = all(dumps(by_label(abc)[k]) == dumps(by_label(ab)[k]) for k in ("small solar", "storage")) and \
    all(arr(abc)[k] == arr(ab)[k] for k in ("small solar", "storage"))
record("E order invariance (A,B,C vs C,A,B)", okE, {"per_project_blocks_and_path_arrays_identical": okE,
                                                    "simulation_id_order_free": abc["simulation_id"] == cab["simulation_id"]})
record("F expansion stability (adding C leaves A, B unchanged)", okF, {"A_B_identical": okF})

# ---------------------------------------------------------------- G: convergence
conv, okG = {}, True
G_CASES = [CASES[k] for k in ("small solar (studies)", "storage (studies)", "2021+ unprocessed", "pre-queue solar")]
for n in (1_000, 5_000, 10_000, 50_000):
    r = run(G_CASES, n_paths=n, seed=4242)
    diffs = [m["abs_diff"] for pr in r["projects"] for k, m in pr["parity"]["metrics"].items() if "abs_diff" in m]
    zs = [m["diff_in_se"] for pr in r["projects"] for m in pr["parity"]["metrics"].values()]
    conv[n] = {"rms_abs_diff": float(np.sqrt(np.mean(np.square(diffs)))), "max_abs_diff": float(max(diffs)), "max_z": float(max(zs)),
               "status": r["validation"]["status"]}
    okG &= r["validation"]["status"] == "passed"
small = run(G_CASES[:1], n_paths=1_000, seed=4242, include_internal=True)["_internal"][0]
big = run(G_CASES[:1], n_paths=50_000, seed=4242, include_internal=True)["_internal"][0]
nested = bool((small["ia_q"] == big["ia_q"][:1000]).all())
okG &= conv[50_000]["rms_abs_diff"] < conv[1_000]["rms_abs_diff"] and nested
record("G convergence toward the deterministic engine", okG,
       {"by_paths": {k: {kk: (round(vv, 5) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in conv.items()},
        "expected_rms_scaling_1k_to_50k": round(np.sqrt(50), 2),
        "observed_ratio": round(conv[1_000]["rms_abs_diff"] / conv[50_000]["rms_abs_diff"], 2),
        "1k_paths_are_prefix_of_50k_paths": nested})

# ---------------------------------------------------------------- H: support gating
r = by_label(run(PROFILES))
det = {p.label: forecast_project(p, generated_at=GEN) for p in PROFILES}
checks = {
    "OUT_OF_SUPPORT -> no simulation": (not r["out-of-support"]["simulated"]) and r["out-of-support"]["reason"] == "OUT_OF_SUPPORT",
    "signed-undated -> no simulation (no IA, no operation context)": (not r["signed-undated"]["simulated"]) and "ia" not in r["signed-undated"],
    "pre-queue -> historical analog paths": r["pre-queue"]["simulation_mode"] == "historical_analog_paths"
                                             and r["pre-queue"]["copy"] == S.MODE_COPY["historical_analog_paths"]
                                             and r["pre-queue"]["operation"] is None and not r["pre-queue"]["operation_timing"]["shown"],
    "2021+ entrant -> scenario paths": r["2021+"]["simulation_mode"] == "scenario_paths"
                                       and r["2021+"]["copy"] == "Scenario paths if processed like historical cohorts.",
    "IA-stage -> operation only": r["IA-stage"]["ia"] is None and not r["IA-stage"]["ia_timing"]["shown"] and bool(r["IA-stage"]["operation"]),
    "in-queue supported -> forecast paths": r["small solar"]["simulation_mode"] == "forecast_paths",
    "basis always equals the deterministic basis": all(r[k]["analytical_basis"] == det[k]["forecast"]["basis"] for k in r),
    "support always equals the deterministic support": all(r[k]["support"] == det[k]["support"]["level"] for k in r),
}
record("H support gating", all(checks.values()), checks)

# ---------------------------------------------------------------- I: output safety + request limits
FORBIDDEN = ("withdraw", "unresolved", "5y", "_20q", "5_year")


def keys(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield f"{path}.{k}"
            yield from keys(v, f"{path}.{k}")
    elif isinstance(o, list):
        for v in o:
            yield from keys(v, path)


served = api.simulate({"profiles": [{"label": "x", "source": "user", "form": dict(technology="Solar", mw=100, service_type="NRIS",
                                                                                     current_stage="studies", queue_entry_quarter="2019Q3")}],
                       "n_paths": 1000, "horizon_quarters": 12, "model_version": "pjm_beta_v1"})   # v1 safety rules (api default is v2)
bad_keys = sorted({k for k in keys(served) if any(f in k.lower() for f in FORBIDDEN)})
numeric_op = [k for k in keys(served) if "operation" in k and k.endswith((".simulated", ".deterministic"))]
limits = {}
for name, req in {"horizon 16 rejected": {"horizon_quarters": 16}, "unlisted path count rejected": {"n_paths": 12345},
                  "unknown scenario rejected": {"scenario": "pjm.policy_reform@v1"}, "negative seed rejected": {"seed": -1}}.items():
    out = api.handle({"action": "simulate", "profiles": served and [{"label": "x", "source": "user", "form": dict(
        technology="Solar", mw=100, current_stage="studies", queue_entry_quarter="2019Q3")}], "n_paths": 1000,
        "model_version": "pjm_beta_v1", **req})
    limits[name] = not out["ok"]
no_internal = "_internal" not in served and "timings_ms" not in served
record("I output safety and request limits", not bad_keys and not numeric_op and all(limits.values()) and no_internal,
       {"forbidden_keys": bad_keys, "numeric_operation_keys": numeric_op, "limits": limits, "no_internal_arrays_served": no_internal})

# ---------------------------------------------------------------- J: Simulate parity targets are Compare's exact values
from engine.forecast import forecast_projects   # noqa: E402
cmp_ = forecast_projects(PROFILES[:5], generated_at=GEN)
simr = run(PROFILES[:5], include_internal=True)
checked, same = 0, True
for rec_, pr, it in zip(cmp_["projects"], simr["projects"], simr["_internal"]):
    if it is None or not pr.get("ia"):
        continue
    want = (rec_["forecast"]["p_ia"][2]["central"] if rec_["forecast"].get("p_ia")
            else rec_["scenarios"]["values"]["long_run"]["p_ia_3y"]["central"])
    same &= float(it["det_ia"][11]) == want      # exact float equality, no tolerance
    checked += 1
record("J simulation parity targets equal Compare values exactly", same and checked > 0, {"projects_checked": checked})

(OUT / "sim_test_results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
print("ALL PASS" if all(r["pass"] for r in results.values()) else "SOME FAILED")

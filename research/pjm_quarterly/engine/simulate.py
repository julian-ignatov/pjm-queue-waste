"""Amplytico Simulation V1: reproducible Monte Carlo paths over the pjm_beta_v1 quarterly transition model.

Research only. This is a path-generation layer, not a second probability model:

    state_t -> transition_probabilities() -> sample next state -> record milestones -> next quarter

* One-quarter probabilities come only from ``forecast.transition_probabilities`` (the frozen fitted model, the
  central variant, the selected versioned environment, queue position fixed at ref_pos_v1).
* Eligibility, basis, horizon anchoring and display gates are inherited from the deterministic engine
  (``forecast._plan`` / ``forecast._assemble``). The deterministic engine stays the source of truth.
* Only process uncertainty is simulated. Coefficients are fixed; the six IA-date variants stay a separate
  deterministic data-sensitivity band and are never mixed into path randomness.
* Every run is checked against the deterministic chain (probability and timing parity) and against the
  state-transition invariants. If any check fails the whole run is withheld.
* Withdrawal is sampled internally (it is a competing risk) and never reported. No 5-year or
  "still unresolved" output exists.

    py -m engine.simulate            # (from research/pjm_quarterly) one demo run, printed as JSON
"""

import hashlib
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from engine.common import dumps, q, sha256_bytes
from engine.artifact import MODEL_VERSION, MODEL_VERSION_V2, MODEL_VERSION_V2DP, is_v2, is_v2dp, load_artifact
from engine import v2dp                        # Ticket 13g: per-quarter tables for pjm_beta_v2dp
from engine.forecast import _assemble, _coarse, _plan, _quantiles, _simulate_many, _tables_v2, transition_probabilities

from pjmq.simulate import TOP_AGE              # noqa: E402  (age states above the last bin share one state)

SIM_VERSION = "pjm_sim_v1"
SEED_DOMAIN = "amplytico/pjm-sim/v1"
BIT_GENERATOR = "Philox"                       # numpy.random.Philox (4x64, counter-based), keyed from SHA-256
UNIFORM_RULE = "u = (random_raw >> 11) * 2**-53; draws laid out path-major (path i uses raw[i*H:(i+1)*H])"
DEFAULT_SCENARIO = "pjm.long_run@v1"
DEFAULT_SEED = 12345
DEFAULT_PATHS = 10_000
MAX_HORIZON = 12                               # validated product window (v1)
MAX_HORIZON_BY_MODEL = {MODEL_VERSION: 12, MODEL_VERSION_V2: 40, MODEL_VERSION_V2DP: 40}
DEFAULT_SCENARIO_BY_MODEL = {MODEL_VERSION: "pjm.long_run@v1", MODEL_VERSION_V2: "pjm.v2.default",
                             MODEL_VERSION_V2DP: v2dp.SCENARIO_V2DP}
PATH_LIMITS = (100, 200_000)
N_REPRESENTATIVE = 20
PARITY_Z = 4.0                                 # |sim - det| <= 4 Monte Carlo standard errors (per probability)
TIMING_ALPHA = 1e-4                            # timing parity: DKW uniform bound on the conditional timing CDF
STUDIES, IA, OPERATION, WITHDRAWN = 0, 1, 2, 3   # path stage codes (WITHDRAWN is internal only)
EV_STAY, EV_WITHDRAW, EV_IA, EV_COD = 0, 1, 2, 3

SCENARIOS = {
    "pjm.long_run@v1": {"environment": "long_run", "display_name": "Long-run processing",
                        "description": "Trained intercepts, no shift (default)."},
    "pjm.recent_processing@v1": {"environment": "recent_processing", "display_name": "Recent processing",
                                 "description": "Intercepts matched to 2023Q3-2025Q4 counts, excluding the deadline quarters "
                                                "2024Q4 and 2025Q1."},
    "pjm.baseline_2015_19@v1": {"environment": "baseline_2015_19", "display_name": "2015-19 environment",
                                "description": "Intercepts matched to 2015-2019 counts."},
}
for _v in SCENARIOS.values():                  # SCENARIOS stays the v1 set (v1 tests and benches iterate over it)
    _v.setdefault("model_version", MODEL_VERSION)
SCENARIOS_V2 = {
    "pjm.v2.default": {"environment": "default", "display_name": "Default",
                       "description": "Long-run intercepts, historical post-IA COD pace, observed 2021+ post-IA withdrawal.",
                       "model_version": MODEL_VERSION_V2},
}
SCENARIOS_V2DP = {
    v2dp.SCENARIO_V2DP: {"environment": "default", "display_name": "Default (decision points, known status 2026Q3)",
                         "description": "pjm.v2.default tables refit on the v2q panel, with the cycle decision-point layer "
                                        "(variant B) and the PJM export's 2026Q3 status.",
                         "model_version": MODEL_VERSION_V2DP},
}
ALL_SCENARIOS = {**SCENARIOS, **SCENARIOS_V2, **SCENARIOS_V2DP}


def scenarios_for(model_version):
    return {k: v for k, v in ALL_SCENARIOS.items() if v["model_version"] == model_version}
MODE_COPY = {
    "forecast_paths": "Simulated quarter-by-quarter paths from the in-queue forecast.",
    "scenario_paths": "Scenario paths if processed like historical cohorts.",
    "historical_analog_paths": "Historical analog paths based on comparable historical PJM projects. "
                               "Not a forecast of PJM's reformed process.",
}
NOT_SIMULATED_COPY = {
    "OUT_OF_SUPPORT": "No simulation: outside the historical support of the PJM model.",
    "signed_undated": "No simulation: IA already executed (date unknown), so there is no IA path to simulate, and the "
                      "deterministic engine has no operation context for this project.",
    "queue_closed": "No simulation: queue closed (moved to Cycle 1).",
}


class SimulationInvariantError(RuntimeError):
    """A path violated a state-transition rule; the run must be withheld."""


# --- scenario + seeds -----------------------------------------------------------------------------------

def scenario_object(scenario_id, horizon, A):
    allowed = scenarios_for(A["manifest"]["model_version"])
    if scenario_id not in allowed:
        raise ValueError(f"unknown scenario {scenario_id!r} for {A['manifest']['model_version']}; expected one of {sorted(allowed)}")
    s = ALL_SCENARIOS[scenario_id]
    name, version = scenario_id.split("@") if "@" in scenario_id else (scenario_id, "v2")
    return {"scenario_id": scenario_id, "name": name, "version": version, "display_name": s["display_name"],
            "environment": s["environment"], "description": s["description"],
            "environment_shift_ref": f"environment_shifts.json[<variant>][{s['environment']}]",
            "horizon_quarters": horizon, "model_version": A["manifest"]["model_version"], "manifest_sha256": A["manifest_hash"],
            "assumptions": ["fixed fitted coefficients: process uncertainty only (no coefficient draws)",
                            "central IA-date variant for paths; the six variants remain a separate deterministic band",
                            "environment held constant across the horizon",
                            "queue position fixed at ref_pos_v1; no new arrivals; no policy change modelled",
                            "withdrawal sampled as an internal competing risk and never reported"]}


def _h(*parts):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).digest()


def root_seed(manifest_sha, scenario_id, horizon, user_seed):
    """Identity-rooted run root: SHA256(domain | manifest | scenario | horizon | seed)."""
    return _h(SEED_DOMAIN, manifest_sha, scenario_id, int(horizon), int(user_seed))


def profile_hash(p):
    """Canonical profile hash: every profile field except the display label (so renaming never changes paths)."""
    d = {k: v for k, v in p.to_dict().items() if k != "label"}
    return sha256_bytes(dumps(d).encode())


def project_stream(root, phash, variant, environment, origin):
    """One independent Philox stream per project identity; batch composition and order never enter."""
    digest = _h(root.hex(), "project", phash, variant, environment, str(origin))
    key = int.from_bytes(digest[:16], "big")
    return np.random.Philox(key=key), digest.hex()


def uniforms(bitgen, n_paths, horizon):
    raw = bitgen.random_raw(n_paths * horizon)
    return ((raw >> np.uint64(11)).astype(np.float64) * (1.0 / 9007199254740992.0)).reshape(n_paths, horizon)


# --- transition table (from the fitted model, never refit) ---------------------------------------------

def transition_tables(covs, variant, environment, model_version=MODEL_VERSION):
    """One (2 stages, TOP_AGE ages, 4 events) table [stay, withdraw, ia, cod] per covariate profile.

    Built by calling transition_probabilities() for every (project, stage, age) state in one batch (rows are scored
    independently, so batching never changes a project's table). IA-stage rows carry 0 for ia.
    """
    if not covs:
        return []
    A = load_artifact(model_version)
    if is_v2(A):    # the same tables the deterministic v2 chain propagates (observed post-IA withdrawal applied)
        T = _tables_v2(A, variant, covs)
        for t in T:
            check_table(t)
        return list(T)
    ages = np.arange(1, TOP_AGE + 1)
    rows = [{**{k: c[k] for k in ("type_clean", "service", "q_year", "mw")}, "stage": st, "age_state": int(a)}
            for c in covs for st in ("studies", "ia") for a in ages]
    P = transition_probabilities(pd.DataFrame(rows), variant=variant, environment=environment, model_version=model_version)
    out = []
    for j in range(len(covs)):
        blk = P.iloc[j * 2 * TOP_AGE:(j + 1) * 2 * TOP_AGE]
        s, i = blk.iloc[:TOP_AGE], blk.iloc[TOP_AGE:]
        T = np.zeros((2, TOP_AGE, 4))
        T[STUDIES] = s[["p_stay", "p_withdraw", "p_ia", "p_cod"]].to_numpy(float)
        T[IA, :, EV_STAY] = i["p_stay"].to_numpy(float)
        T[IA, :, EV_WITHDRAW] = i["p_withdraw"].to_numpy(float)
        T[IA, :, EV_COD] = i["p_cod"].to_numpy(float)
        check_table(T)
        out.append(T)
    return out


def transition_table(cov, variant, environment, model_version=MODEL_VERSION):
    return transition_tables([cov], variant, environment, model_version)[0]


def check_table(T):
    if not np.isfinite(T).all() or (T < 0).any() or (T > 1).any():
        raise SimulationInvariantError("transition table has probabilities outside [0, 1]")
    if np.abs(T.sum(-1) - 1).max() > 1e-9:
        raise SimulationInvariantError("transition table rows do not sum to 1")
    if (T[IA, :, EV_IA] != 0).any():
        raise SimulationInvariantError("IA stage cannot sign an IA again")


def deterministic_chain(T, start_stage, start_age, horizon):
    """Exact probability propagation through the same table (used to prove table == production simulator)."""
    S, I = np.zeros(TOP_AGE), np.zeros(TOP_AGE)
    (S if start_stage == STUDIES else I)[min(start_age, TOP_AGE) - 1] = 1.0
    ia, cod = np.zeros(horizon), np.zeros(horizon)
    for t in range(horizon):
        ia[t] = S @ T[STUDIES, :, EV_IA]
        cod[t] = S @ T[STUDIES, :, EV_COD] + I @ T[IA, :, EV_COD]
        s_stay, i_stay = S * T[STUDIES, :, EV_STAY], I * T[IA, :, EV_STAY]
        S = np.r_[0.0, s_stay[:-1]]; S[-1] += s_stay[-1]
        I = np.r_[0.0, i_stay[:-1]]; I[-1] += i_stay[-1]
        I[0] += ia[t]
    return ia.cumsum(), cod.cumsum()


# --- vectorized path engine ---------------------------------------------------------------------------

def run_paths(T, start_stage, start_age, start_studies_q, u):
    """Advance all paths quarter by quarter. u: (n_paths, horizon) uniforms.

    Returns ia_q, cod_q (int8, -1 = not reached; quarter 1..H otherwise) and the internal terminal stage.
    Only milestone quarters are kept; no per-quarter history is stored.
    """
    ia_q, cod_q, stage, _ = run_paths_full(T, start_stage, start_age, start_studies_q, u)
    return ia_q, cod_q, stage


def run_paths_full(T, start_stage, start_age, start_studies_q, u):
    """run_paths plus wd_q (int8 withdrawal quarter, -1 = none). Same uniforms, same events."""
    n, H = u.shape
    cum = np.cumsum(T, axis=-1)[:, :, :3]                  # thresholds for stay | withdraw | ia | cod
    stage = np.full(n, start_stage, np.int8)
    age = np.full(n, start_age, np.int16)                 # quarters in stage during the quarter being scored
    studies_q = np.full(n, start_studies_q, np.int16)     # quarters spent in studies (internal)
    ia_q = np.full(n, -1, np.int8)
    cod_q = np.full(n, -1, np.int8)
    wd_q = np.full(n, -1, np.int8)
    for t in range(1, H + 1):
        idx = np.flatnonzero(stage < OPERATION)
        if idx.size == 0:
            break
        before = (stage.copy(), ia_q.copy(), cod_q.copy())
        s = stage[idx]
        a = np.minimum(age[idx], TOP_AGE) - 1
        ev = (u[idx, t - 1][:, None] >= cum[s, a]).sum(1).astype(np.int8)
        studies_q[idx[s == STUDIES]] += 1
        new_stage, new_age = s.copy(), age[idx] + 1
        new_stage[ev == EV_WITHDRAW] = WITHDRAWN
        new_stage[ev == EV_IA] = IA
        new_age[ev == EV_IA] = 1
        new_stage[ev == EV_COD] = OPERATION
        ia_q[idx[ev == EV_IA]] = t
        cod_q[idx[ev == EV_COD]] = t
        wd_q[idx[ev == EV_WITHDRAW]] = t
        stage[idx], age[idx] = new_stage, new_age
        check_step(before, (stage, ia_q, cod_q), idx, s, ev, age)
    check_final(stage, ia_q, cod_q, studies_q, start_stage, H)
    if ((wd_q > 0) & (cod_q > 0)).any() or ((stage == WITHDRAWN) != (wd_q > 0)).any():
        raise SimulationInvariantError("withdrawal and COD on the same path, or withdrawn state without a withdrawal quarter")
    return ia_q, cod_q, stage, wd_q


def check_step(before, after, idx, s, ev, age):
    (st0, ia0, cod0), (st1, ia1, cod1) = before, after
    live = np.zeros(st0.size, bool); live[idx] = True
    if (st1[~live] != st0[~live]).any() or (ia1[~live] != ia0[~live]).any() or (cod1[~live] != cod0[~live]).any():
        raise SimulationInvariantError("absorbing state changed (operation and withdrawal are absorbing)")
    if ((s == IA) & (ev == EV_IA)).any():
        raise SimulationInvariantError("IA-stage path signed an IA again")
    if ((st0[idx] == IA) & (st1[idx] == STUDIES)).any():
        raise SimulationInvariantError("IA cannot return to studies")
    if (ia0[idx[ev == EV_IA]] != -1).any():
        raise SimulationInvariantError("IA milestone recorded twice")
    if (cod0[idx[ev == EV_COD]] != -1).any():
        raise SimulationInvariantError("operation occurred twice")
    if (age < 1).any():
        raise SimulationInvariantError("negative or zero stage age")


def check_final(stage, ia_q, cod_q, studies_q, start_stage, H):
    for name, m in (("IA", ia_q), ("COD", cod_q)):
        if not (((m >= 1) & (m <= H)) | (m == -1)).all():
            raise SimulationInvariantError(f"{name} milestone quarter outside 1..{H}")
    both = (ia_q > 0) & (cod_q > 0)
    if (cod_q[both] <= ia_q[both]).any():
        raise SimulationInvariantError("operation recorded in or before the IA quarter")
    if ((stage == OPERATION) != (cod_q > 0)).any():
        raise SimulationInvariantError("operation state and operation milestone disagree")
    if start_stage == IA and (ia_q != -1).any():
        raise SimulationInvariantError("IA-stage project recorded a new IA")
    if start_stage == STUDIES and ((stage == IA) & (ia_q == -1)).any():
        raise SimulationInvariantError("path in IA stage without an IA milestone")
    if (studies_q < 0).any():
        raise SimulationInvariantError("negative quarters in studies")


# --- aggregation ---------------------------------------------------------------------------------------

def _hist(m, H):
    return np.bincount(m[m > 0].astype(np.int64), minlength=H + 1)[1:]


def _qcounts(counts):
    """Same quantile rule as the deterministic engine (first quarter whose cumulative share reaches x)."""
    return _quantiles(np.cumsum(counts).astype(float))


def _se(p, n):
    return float(np.sqrt(max(p * (1 - p), 0.0) / n))


def _metric_parity(sim, det, n):
    se_det = _se(det, n)
    diff = abs(sim - det)
    z = diff / se_det if se_det > 0 else (0.0 if diff < 1e-12 else float("inf"))
    return {"deterministic": float(det), "simulated": float(sim), "abs_diff": float(diff), "mc_se": _se(sim, n),
            "diff_in_se": float(z), "pass": bool(z <= PARITY_Z)}


def _cdf_parity(counts, det_cum, H):
    """Timing parity: conditional milestone-timing CDF within the horizon, simulated vs deterministic."""
    m = int(counts.sum())
    tot = float(det_cum[H - 1])
    if m == 0 or tot <= 1e-12:
        return {"events": m, "max_abs_cdf_diff": None, "pass": m == 0 or tot > 1e-12}
    F_sim = np.cumsum(counts) / m
    F_det = det_cum[:H] / tot
    sup = float(np.abs(F_sim - F_det).max())
    eps = float(np.sqrt(np.log(2 / TIMING_ALPHA) / (2 * m)))        # DKW: P(sup|F_m - F| > eps) <= alpha, any F
    se = np.sqrt(np.maximum(F_det * (1 - F_det), 1e-12) / m)
    return {"events": m, "max_abs_cdf_diff": sup, "dkw_bound": eps, "max_diff_in_se": float((np.abs(F_sim - F_det) / se).max()),
            "pass": bool(sup <= eps)}


def representative_paths(ia_q, cod_q, H, label, show_ia, show_cod, k=N_REPRESENTATIVE):
    """k paths at evenly spaced quantiles of the joint milestone-timing order (IA quarter, then COD quarter).

    Chosen systematically from the sorted order, never by post-hoc random picks.
    """
    n = ia_q.size
    ia_key = np.where(ia_q > 0, ia_q, H + 1) if show_ia else np.zeros(n, int)
    cod_key = np.where(cod_q > 0, cod_q, H + 1) if show_cod else np.zeros(n, int)
    order = np.lexsort((np.arange(n), cod_key, ia_key))
    out = []
    for j in range(k):
        qtl = (j + 0.5) / k
        i = int(order[min(int(qtl * n), n - 1)])
        a = int(ia_q[i]) if show_ia and ia_q[i] > 0 else None
        c = int(cod_q[i]) if show_cod and cod_q[i] > 0 else None
        parts = []
        if show_ia:
            parts.append(f"IA in {label(a)}" if a else f"No IA within {H} quarters")
        if show_cod:
            parts.append(f"operation in {label(c)}" if c else f"no operation within {H} quarters")
        out.append({"quantile": round(qtl, 4), "path_index": i, "ia_quarter_index": a, "ia_quarter": label(a) if a else None,
                    "cod_quarter_index": c, "cod_quarter": label(c) if c else None, "summary": "; ".join(parts)})
    return out


# --- v2 path outputs (waste estimator) ------------------------------------------------------------------

EXIT_TYPES = ("cod", "withdraw_pre_ia", "withdraw_post_ia", "still_waiting")


def _exits(ia_q, cod_q, wd_q, stage0):
    """Exit type and exit quarter per path (still_waiting: exit quarter -1)."""
    signed = (ia_q > 0) | (stage0 == IA)
    exit_type = np.where(cod_q > 0, "cod", np.where(wd_q > 0, np.where(signed, "withdraw_post_ia", "withdraw_pre_ia"), "still_waiting"))
    exit_q = np.where(cod_q > 0, cod_q, np.where(wd_q > 0, wd_q, -1)).astype(int)
    return exit_type, exit_q


def path_table(ia_q, cod_q, wd_q, stage0, label, H):
    """Path-level table compressed to distinct (exit type, exit quarter, IA quarter) rows with counts; exact."""
    exit_type, exit_q = _exits(ia_q, cod_q, wd_q, stage0)
    n = ia_q.size
    df = pd.DataFrame({"exit_type": exit_type, "exit_q": exit_q, "ia_q": ia_q.astype(int)})
    g = df.groupby(["exit_type", "exit_q", "ia_q"], sort=True).size().reset_index(name="count")
    g["_o"] = g.exit_type.map({k: i for i, k in enumerate(EXIT_TYPES)})
    g = g.sort_values(["_o", "exit_q", "ia_q"])
    rows = [{"exit_type": r.exit_type, "exit_quarter_index": int(r.exit_q) if r.exit_q > 0 else None,
             "exit_quarter": label(int(r.exit_q)) if r.exit_q > 0 else None,
             "ia_quarter_index": int(r.ia_q) if r.ia_q > 0 else None, "ia_quarter": label(int(r.ia_q)) if r.ia_q > 0 else None,
             "count": int(r.count), "share": float(r.count / n)} for r in g.itertuples()]
    return {"n_paths": n, "horizon_quarters": H, "ia_before_origin": stage0 == IA,
            "note": "Each row is a set of identical paths: exit type, exit quarter and IA quarter (if reached within the horizon). "
                    "still_waiting = no exit by the horizon end.", "rows": rows}


def _v2_cumulative(ia_q, cod_q, wd_q, n, H, stage0):
    signed = (ia_q > 0) | (stage0 == IA)
    pre = (wd_q > 0) & ~signed
    post = (wd_q > 0) & signed
    out = {"ia": np.cumsum(_hist(ia_q, H)) / n, "cod": np.cumsum(_hist(cod_q, H)) / n}
    out["withdraw_pre_ia"] = np.cumsum(_hist(np.where(pre, wd_q, -1), H)) / n
    out["withdraw_post_ia"] = np.cumsum(_hist(np.where(post, wd_q, -1), H)) / n
    out["still_waiting"] = 1 - out["withdraw_pre_ia"] - out["withdraw_post_ia"] - out["cod"]
    return out


def _v2_outcomes(sim_cum, det_outcomes, label, H):
    keys = ("ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting")
    return {"note": "Simulated cumulative shares per quarter (Monte Carlo); the deterministic values, basis and warnings are in "
                    "the forecast record's outcomes block.",
            "quarters": [{"quarter_index": k, "quarter": label(k), **{o: float(sim_cum[o][k - 1]) for o in keys}}
                         for k in range(1, H + 1)],
            "basis": {o: {kk: vv for kk, vv in (det_outcomes or {}).get("outputs", {}).get(o, {}).items()
                          if kk in ("basis", "validated_horizon_quarters", "note", "warnings")} for o in keys}}


# --- main entry point ----------------------------------------------------------------------------------

def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_request(scenario, n_paths, horizon, seed, model_version=MODEL_VERSION):
    allowed = scenarios_for(model_version)
    if scenario not in allowed:
        raise ValueError(f"unknown scenario {scenario!r} for {model_version}; expected one of {sorted(allowed)}")
    max_h = MAX_HORIZON_BY_MODEL[model_version]
    if not (isinstance(n_paths, int) and PATH_LIMITS[0] <= n_paths <= PATH_LIMITS[1]):
        raise ValueError(f"n_paths must be an integer between {PATH_LIMITS[0]:,} and {PATH_LIMITS[1]:,}")
    if not (isinstance(horizon, int) and 1 <= horizon <= max_h):
        raise ValueError(f"horizon_quarters must be an integer between 1 and {max_h}"
                         + (" (the validated window)" if max_h == MAX_HORIZON else ""))
    if not (isinstance(seed, int) and 0 <= seed < 2 ** 63):
        raise ValueError("seed must be a non-negative integer below 2**63")


def simulate_projects(profiles, scenario=None, n_paths=DEFAULT_PATHS, horizon_quarters=None, seed=DEFAULT_SEED,
                      model_version=MODEL_VERSION, forecast_origin=None, generated_at=None, include_internal=False,
                      profile_timing=False, path_detail="table"):
    """Simulate every eligible profile. Same inputs + same seed (+ same generated_at) -> byte-identical output.

    include_internal adds numeric operation probabilities and terminal-stage arrays (tests only; never served).
    profile_timing adds a non-deterministic ``timings_ms`` block (benchmarks / service diagnostics).
    """
    t0 = time.perf_counter()
    scenario = scenario or DEFAULT_SCENARIO_BY_MODEL[model_version]
    horizon_quarters = horizon_quarters or MAX_HORIZON_BY_MODEL[model_version]
    _validate_request(scenario, n_paths, horizon_quarters, seed, model_version)
    if path_detail not in ("table", "full", "none"):
        raise ValueError("path_detail must be 'table', 'full' or 'none'")
    A = load_artifact(model_version)
    v2 = is_v2(A)
    man, cfg = A["manifest"], A["config"]
    cv, H = man["central_variant"], horizon_quarters
    origin = q(forecast_origin or man["data_asof"])
    generated_at = generated_at or _now()
    sc = scenario_object(scenario, H, A)
    env = sc["environment"]
    root = root_seed(A["manifest_hash"], scenario, H, seed)

    # deterministic engine: plans, records and cumulative paths (source of truth, same code as Compare)
    env0 = cfg["environment_default"]
    scens = (env0,) + ((env,) if env != env0 else ())
    plans = [_plan(p, A, origin) for p in profiles]
    runs = _simulate_many(A, plans, scens)       # same batch as Compare -> the same deterministic values
    recs = [_assemble(A, pl, r, origin, scens, generated_at) for pl, r in zip(plans, runs)]
    t_det = time.perf_counter()
    elig = [i for i, pl in enumerate(plans) if pl["model_ok"]]
    tables = dict(zip(elig, transition_tables([plans[i]["covs"][cv] for i in elig], cv, env, model_version)))
    t_tab = time.perf_counter()

    tim = {"table_ms": (t_tab - t_det) * 1e3, "simulate_ms": 0.0, "aggregate_ms": 0.0}
    projects, internal, failures = [], [], []
    for j, (pl, run, rec) in enumerate(zip(plans, runs, recs)):
        p, st = pl["p"], pl["st"]
        phash = profile_hash(p)
        level, basis = rec["support"]["level"], rec["forecast"]["basis"]
        ident = {"label": rec["project"]["label"], "profile_hash": phash, "support": level, "analytical_basis": basis,
                 "current_stage": p.current_stage, "ia_status": p.ia_status}
        if not pl["model_ok"]:
            why = pl.get("not_modelled_reason") or ("signed_undated" if p.ia_status == "signed_undated" else "OUT_OF_SUPPORT")
            projects.append({**ident, "simulated": False, "simulation_mode": None, "reason": why, "copy": NOT_SIMULATED_COPY[why]})
            internal.append(None)
            continue

        pre = p.current_stage == "pre_queue"
        mode = "historical_analog_paths" if basis == "historical_analog" else "scenario_paths" if basis == "scenario_outlook" else "forecast_paths"
        stage0 = STUDIES if st["stage_model"] == "studies" else IA
        age0 = int(st["sim_age"])
        first_q = q(st["first_quarter"])
        label = lambda k: str(first_q + (k - 1)) if k else None

        T = tables[j]
        b = time.perf_counter()
        bitgen, stream_hex = project_stream(root, phash, cv, env, origin)
        u = uniforms(bitgen, n_paths, H)
        try:
            if is_v2dp(A):   # per-quarter tables (DP layer + known status), the same ones the exact chain used
                ia_q, cod_q, term, wd_q = v2dp.run_paths_tv(pl["dp_tables"], stage0, age0, (age0 - 1) if stage0 == STUDIES else 0, u)
            else:
                ia_q, cod_q, term, wd_q = run_paths_full(T, stage0, age0, (age0 - 1) if stage0 == STUDIES else 0, u)
            invariant_error = None
        except SimulationInvariantError as e:
            ia_q = cod_q = term = wd_q = None
            invariant_error = str(e)
        c = time.perf_counter()
        tim["simulate_ms"] += (c - b) * 1e3

        det = run[(cv, env)]
        det_ia, det_cod = det["ia"], det["cod"]
        years = [y for y in (1, 2, 3) if 4 * y <= H]
        prov = {"simulation_version": SIM_VERSION, "model_version": man["model_version"], "manifest_sha256": A["manifest_hash"],
                "scenario_id": scenario, "environment": env, "variant": cv, "seed": seed, "stream_identity": stream_hex,
                "bit_generator": BIT_GENERATOR, "numpy_version": np.__version__, "uniform_rule": UNIFORM_RULE,
                "profile_hash": phash, "n_paths": n_paths, "horizon_quarters": H, "forecast_origin": str(origin),
                "horizon_anchor": st["horizon_anchor"], "first_quarter": str(first_q), "generated_at": generated_at}
        if invariant_error:
            failures.append(f"{ident['label']}: {invariant_error}")
            projects.append({**ident, "simulated": True, "simulation_mode": mode, "copy": MODE_COPY[mode], "status": "invariant_failed",
                             "invariant_error": invariant_error, "provenance": prov})
            internal.append(None)
            continue

        ia_hist, cod_hist = _hist(ia_q, H), _hist(cod_q, H)
        ia_cum, cod_cum = np.cumsum(ia_hist) / n_paths, np.cumsum(cod_hist) / n_paths
        show_ia_metrics = stage0 == STUDIES
        show_ia_timing = show_ia_metrics and det_ia[H - 1] >= cfg["ia_timing"]["show_if_p_ia_3y_at_least"]
        show_cod_timing = (not pre) and det_cod[H - 1] >= cfg["operation_timing"]["show_if_p_op_3y_at_least"]

        parity = {"tolerance_mc_se": PARITY_Z, "metrics": {}, "timing": {}}
        if show_ia_metrics:
            for y in years:
                parity["metrics"][f"p_ia_{y}y"] = _metric_parity(float(ia_cum[4 * y - 1]), float(det_ia[4 * y - 1]), n_paths)
            parity["timing"]["ia"] = _cdf_parity(ia_hist, det_ia, H)
            dq, sq = _quantiles(det_ia[:H]), _qcounts(ia_hist)
            parity["timing"]["ia"].update(deterministic_p10_p50_p90=dq, simulated_p10_p50_p90=sq,
                                          quarter_diff=[s - d for s, d in zip(sq, dq)] if dq and sq else None)
        for y in years:   # operation parity is always checked (internally) even where operation is not displayed
            parity["metrics"][f"p_operation_{y}y"] = _metric_parity(float(cod_cum[4 * y - 1]), float(det_cod[4 * y - 1]), n_paths)
        parity["timing"]["operation"] = _cdf_parity(cod_hist, det_cod, H)
        dq, sq = _quantiles(det_cod[:H]), _qcounts(cod_hist)
        parity["timing"]["operation"].update(deterministic_p10_p50_p90=dq, simulated_p10_p50_p90=sq,
                                             quarter_diff=[s - d for s, d in zip(sq, dq)] if dq and sq else None)
        if v2:
            sim_cum = _v2_cumulative(ia_q, cod_q, wd_q, n_paths, H, stage0)
            for o in ("withdraw_pre_ia", "withdraw_post_ia", "still_waiting"):
                for k in [x for x in (4, 8, 12, 20, 40) if x <= H]:
                    parity["metrics"][f"p_{o}_{k}q"] = _metric_parity(float(sim_cum[o][k - 1]), float(det[o][k - 1]), n_paths)
            for k in [x for x in (20, 40) if x <= H]:
                parity["metrics"][f"p_operation_{k}q"] = _metric_parity(float(cod_cum[k - 1]), float(det_cod[k - 1]), n_paths)
                if show_ia_metrics:
                    parity["metrics"][f"p_ia_{k}q"] = _metric_parity(float(ia_cum[k - 1]), float(det_ia[k - 1]), n_paths)
        ok = all(m["pass"] for m in parity["metrics"].values()) and all(t["pass"] for t in parity["timing"].values())
        parity["status"] = "reconciles" if ok else "failed"
        if not ok:
            bad = [k for k, m in parity["metrics"].items() if not m["pass"]] + [f"timing.{k}" for k, t in parity["timing"].items() if not t["pass"]]
            failures.append(f"{ident['label']}: parity failed ({', '.join(bad)})")
        if pre:   # operation is suppressed for pre-queue projects in the deterministic engine; keep it internal
            parity["timing"].pop("operation")
            parity["metrics"] = {k: v for k, v in parity["metrics"].items() if not k.startswith("p_operation")}
            parity["operation_checked_internally"] = True
        elif not v2:   # numeric operation probabilities are internal in v1: keep the pass/fail and z, drop the values
            for k in [k for k in parity["metrics"] if k.startswith("p_operation")]:
                m = parity["metrics"][k]
                parity["metrics"][k] = {"pass": m["pass"], "diff_in_se": m["diff_in_se"], "displayed_as": "coarse band"}

        out = {**ident, "simulated": True, "simulation_mode": mode, "copy": MODE_COPY[mode], "status": "ok",
               "quarter_axis": {"first_quarter": str(first_q), "labels": [label(k) for k in range(1, H + 1)],
                                "relative_to": st["horizon_anchor"]}}
        if show_ia_metrics:
            dband = {y: {"central": float(det_ia[4 * y - 1]),
                         "lo": float(min(run[(v, env)]["ia"][4 * y - 1] for v in man["variants"])),
                         "hi": float(max(run[(v, env)]["ia"][4 * y - 1] for v in man["variants"]))} for y in years}
            cap = cfg["probability_display_cap"]
            disp = lambda x: f"{cap * 100:.0f}%+" if x >= cap else f"{x * 100:.0f}%"
            out["ia"] = {"p_ia": [{"years": y, "simulated": float(ia_cum[4 * y - 1]), "mc_se": _se(float(ia_cum[4 * y - 1]), n_paths),
                                   "display": disp(float(ia_cum[4 * y - 1])), "deterministic_band": dband[y]} for y in years],
                         "display_basis": "headline" if mode == "forecast_paths" else "scenario only (no single headline probability)",
                         "band_note": "Deterministic band = IA-date data sensitivity across six variants (not path randomness)."}
            hist = [{"quarter_index": k, "quarter": label(k), "count": int(ia_hist[k - 1]), "share": float(ia_hist[k - 1] / n_paths)}
                    for k in range(1, H + 1)]
            if show_ia_timing:
                p10, p50, p90 = _qcounts(ia_hist)
                out["ia_timing"] = {"shown": True, "p10": label(p10), "p50": label(p50), "p90": label(p90), "quarters": [p10, p50, p90],
                                    "event_count": int(ia_hist.sum()), "conditioning": f"paths reaching IA within {H} quarters",
                                    "histogram": hist}
            else:
                out["ia_timing"] = {"shown": False, "reason": f"P(IA within {H} quarters) under 5%"}
        else:
            out["ia"] = None
            out["ia_timing"] = {"shown": False, "reason": "IA already signed"}
        if pre:
            out["operation"] = None
            out["operation_timing"] = {"shown": False, "reason": "suppressed for pre-queue projects"}
        else:
            bands = cfg["operation_bands"]
            out["operation"] = [{"years": y, "band": _coarse(float(cod_cum[4 * y - 1]), bands),
                                 "deterministic_band": _coarse(float(det_cod[4 * y - 1]), bands)} for y in years]
            if show_cod_timing:
                o10, o50, o90 = _qcounts(cod_hist)
                out["operation_timing"] = {"shown": True, "p10": label(o10), "p50": label(o50), "p90": label(o90),
                                           "quarters": [o10, o50, o90], "event_count": int(cod_hist.sum()),
                                           "conditioning": f"paths reaching operation within {H} quarters",
                                           "histogram": [{"quarter_index": k, "quarter": label(k), "count": int(cod_hist[k - 1]),
                                                          "share": float(cod_hist[k - 1] / n_paths)} for k in range(1, H + 1)]}
            else:
                out["operation_timing"] = {"shown": False, "reason": f"P(operation within {H} quarters) under 10%"}
        out["representative_paths"] = representative_paths(ia_q, cod_q, H, label, show_ia_metrics, not pre)
        if v2:
            out["outcomes"] = _v2_outcomes(sim_cum, rec.get("outcomes"), label, H)
            if path_detail != "none":
                out["path_table"] = path_table(ia_q, cod_q, wd_q, stage0, label, H)
            if path_detail == "full":
                exit_type, exit_q = _exits(ia_q, cod_q, wd_q, stage0)
                out["paths"] = {"columns": ["exit_type", "exit_quarter_index", "ia_quarter_index"],
                                "exit_type": exit_type.tolist(), "exit_quarter_index": exit_q.tolist(),
                                "ia_quarter_index": [int(x) if x > 0 else None for x in ia_q]}
        out["parity"] = parity
        out["provenance"] = prov
        projects.append(out)
        internal.append({"ia_q": ia_q, "cod_q": cod_q, "wd_q": wd_q, "terminal_stage": term, "table": T, "det": det,
                         "operation_cum": cod_cum, "det_ia": det_ia, "det_cod": det_cod} if include_internal else None)
        tim["aggregate_ms"] += (time.perf_counter() - c) * 1e3

    status = "withheld" if failures else "passed"
    if failures:   # never show distributions from a run that failed validation
        keep = {"label", "profile_hash", "support", "analytical_basis", "current_stage", "ia_status", "simulated", "simulation_mode",
                "copy", "reason", "status", "invariant_error", "parity", "provenance"}
        projects = [{k: v for k, v in pr.items() if k in keep} for pr in projects]
    sim_id = sha256_bytes("|".join([root.hex(), str(n_paths), str(origin)] + sorted(pr["profile_hash"] for pr in projects)).encode())[:24]
    body = {"simulation_version": SIM_VERSION, "simulation_id": sim_id, "model_version": man["model_version"], "scenario": sc,
            "seed": seed, "n_paths": n_paths, "horizon_quarters": H, "forecast_origin": str(origin),
            "validation": {"status": status, "message": ("Simulation reconciles with deterministic model" if not failures else
                                                         "Simulation validation failed for this run."), "failures": failures,
                           "tolerance_mc_se": PARITY_Z},
            "parameter_uncertainty": "fixed fitted coefficients; process uncertainty only",
            "suppressed": ([] if v2 else ["withdrawal", "probability still unresolved", "5-year outputs", "numeric operation probabilities"]),
            "semantics": "Simulation interprets timing distributions. Pairwise ranking stays with the deterministic comparison.",
            "projects": projects}
    body["output_sha256"] = sha256_bytes(dumps(body).encode())
    if include_internal:
        body["_internal"] = internal
    if profile_timing:
        tim["deterministic_ms"] = (t_det - t0) * 1e3
        tim["total_ms"] = (time.perf_counter() - t0) * 1e3
        body["timings_ms"] = {k: round(v, 2) for k, v in tim.items()}
    return body


if __name__ == "__main__":
    from engine.profile import from_user_form
    demo = [from_user_form(dict(label=f"Solar {mw} MW", technology="Solar", mw=mw, service_type="NRIS", state="VA", zone="Dominion",
                                current_stage="studies", queue_entry_quarter="2019Q3", state_as_of="2025Q4")) for mw in (100, 200)]
    for d, l in zip(demo, ("Solar 100 MW", "Solar 200 MW")):
        d.label = l
    r = simulate_projects(demo, profile_timing=True)
    print(dumps({k: v for k, v in r.items() if k != "projects"}))
    for pr in r["projects"]:
        print(pr["label"], pr["parity"]["status"], [(m, round(v["diff_in_se"], 2)) for m, v in pr["parity"]["metrics"].items()],
              pr["ia_timing"].get("p10"), pr["ia_timing"].get("p50"), pr["ia_timing"].get("p90"))

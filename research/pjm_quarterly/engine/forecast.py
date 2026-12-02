"""forecast_project(): the single canonical PJM forecasting function (forecast_v1 output).

Pure with respect to (profile, artifact, forecast_origin, scenarios, generated_at): no fitting, no data
access beyond the frozen artifact, no dependence on where the profile came from.
"""

import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from engine.common import dumps, q, sha256_bytes
from engine import fastpath, profile as prof_mod, registry, support
from engine.artifact import is_v2, is_v2dp, load_artifact
from engine import v2dp                          # Ticket 13g: pjm_beta_v2dp hooks (inactive for v1 / v2)

from pjmq import simulate                       # noqa: E402  (production simulator, unchanged)
from pjmq import model_v2                       # noqa: E402  (pjm_beta_v2 tables + exact chain)
from pjmq.fitting import predict_ridge          # noqa: E402
from pjmq.model import STAGES                   # noqa: E402

OUTPUT_VERSION = "forecast_v1"
OUTPUT_VERSION_V2 = "forecast_v2"               # forecast_v1 fields + the "outcomes" block
DEFAULT_SCENARIOS = ("long_run", "recent_processing", "baseline_2015_19")
H = 12
H_V2 = 40
# Fast path = same arithmetic with far less pandas (engine/fastpath.py; bit-identity checked by engine.fast_tests).
# PJM_ENGINE_REFERENCE=1 forces the original production-simulator path everywhere.
USE_REFERENCE = os.environ.get("PJM_ENGINE_REFERENCE") == "1"
COPY = {
    "HISTORICAL_ANALOG_ONLY": "How comparable projects progressed historically. Not a forecast of PJM's reformed process.",
    "UNPROCESSED_COHORT": "Scenario outlook if processed like historical cohorts. 2021+ entrants have almost no resolved "
                          "outcomes, so no single forecast is shown.",
    "OUT_OF_SUPPORT": "Outside the historical support of the PJM model: project facts and peer context only.",
    "signed_undated": "IA executed (date unknown): IA probability and IA timing are not applicable; the stage age cannot be determined.",
    "position": "Holding queue position constant at the model reference level (typical 2015-19 studies-stage congestion).",
}


# --- small helpers -------------------------------------------------------------------------------------

def _band(vals, central):
    return {"central": float(central), "lo": float(min(vals)), "hi": float(max(vals))}


def _display(b, cap):
    f = lambda x: f"{x * 100:.0f}%"
    if b["central"] >= cap:
        return f"{cap * 100:.0f}%+"
    return f"{f(b['central'])} ({f(b['lo'])}-{f(b['hi'])})"


def _coarse(p, bands):
    return next(lab for edge, lab in bands if p < edge)


def _quantiles(cum, qs=(0.1, 0.5, 0.9)):
    tot = cum[-1]
    if tot <= 1e-9:
        return None
    return [int(np.argmax(cum >= x * tot) + 1) for x in qs]


def _staleness(data_asof, generated_at):
    gen_q = pd.Timestamp(generated_at).tz_localize(None).to_period("Q")
    s = gen_q.ordinal - q(data_asof).ordinal
    return s, str(gen_q)


# --- core scoring (no fitting) -----------------------------------------------------------------------

def _covariates(p, st, ref):
    return {"type_clean": p.technology, "service": p.service_type, "q_year": float(st["entry_year"]), "mw": float(p.mw),
            "mw_ahead": float(ref["mw_ahead"]), "n_ahead": float(ref["n_ahead"]),
            "stage": st["stage_model"], "quarters_in_stage": int(st["sim_age"])}


def score_once(fits, shift, cov, horizon=H):
    """Cumulative IA / operation paths for one covariate profile under one fit and one environment shift."""
    shifts = {k: np.asarray(v, float) for k, v in shift.items()}
    s = simulate.simulate(pd.DataFrame([cov]), horizon, fits=fits, shifts=shifts)
    return {"ia": s.p_ia.cumsum().to_numpy(), "cod": s.p_cod.cumsum().to_numpy()}


def transition_probabilities(states, variant="base_lag", environment="long_run", model_version="pjm_beta_v1"):
    """Per-state one-quarter transition probabilities (simulation interface; unchanged fitted model).

    states: DataFrame with type_clean, service, q_year, mw, stage ('studies'|'ia'), age_state. Queue position is
    always ref_pos_v1. Returns a DataFrame with one column per outcome of the row's stage
    (studies: stay, withdraw, ia, cod; ia: stay, withdraw, cod).
    """
    return _transition_probabilities(states, variant, environment, model_version, reference=USE_REFERENCE)


def _transition_probabilities(states, variant, environment, model_version, reference):
    A = load_artifact(model_version)
    if is_v2(A):
        return _transition_probabilities_v2(A, states, variant, environment)
    ref = A["ref_pos"]
    rows = states.assign(mw_ahead=float(ref["mw_ahead"]), n_ahead=float(ref["n_ahead"]))
    out = []
    for stage, g in rows.groupby("stage", sort=False):
        fit, shift = A["fits"][variant][stage], np.asarray(A["shifts"][variant][environment][stage], float)
        if reference:
            P = predict_ridge(fit, g, shift)
        else:
            cols = {k: g[k].to_numpy() for k in ("type_clean", "service", "q_year", "mw", "mw_ahead", "n_ahead")}
            P = fastpath.predict(fit, cols, g["age_state"].to_numpy(), shift)
        out.append(pd.DataFrame(P, index=g.index, columns=[f"p_{n}" for n in STAGES[stage]["names"]]))
    return pd.concat(out).reindex(states.index)


def _check_env_v2(A, environment):
    if environment not in A["config"]["scenarios"]:
        raise ValueError(f"environment {environment!r} is not offered for {A['manifest']['model_version']}; "
                         f"expected one of {A['config']['scenarios']}")


def _tables_v2(A, variant, covs):
    """(n, 2, TOP_AGE, 4) v2 tables (observed post-IA withdrawal applied) for covariate dicts."""
    ref = A["ref_pos"]
    frame = pd.DataFrame([{k: c[k] for k in ("type_clean", "service", "q_year", "mw")} for c in covs])
    frame = frame.assign(mw_ahead=float(ref["mw_ahead"]), n_ahead=float(ref["n_ahead"]),
                         tc_group=[c.get("tc_group", "other") for c in covs])
    return model_v2.transition_tables(A["fits"][variant], frame, hazards=A["c_hazards"]["by_tech"])


def _transition_probabilities_v2(A, states, variant, environment):
    _check_env_v2(A, environment)
    keys = ["type_clean", "service", "q_year", "mw"] + (["tc_group"] if "tc_group" in states else [])
    prof = states[keys].drop_duplicates().reset_index(drop=True)
    T = _tables_v2(A, variant, prof.to_dict("records"))
    pos = {tuple(r): i for i, r in enumerate(prof.itertuples(index=False))}
    out = []
    for idx, r in states.iterrows():
        j = pos[tuple(r[k] for k in keys)]
        a = min(int(r["age_state"]), model_v2.TOP_AGE) - 1
        names = STAGES[r["stage"]]["names"]
        row = T[j, 0 if r["stage"] == "studies" else 1, a]
        out.append(pd.Series({f"p_{n}": row[model_v2.S_EV.index(n)] for n in names}, name=idx))
    return pd.DataFrame(out).reindex(states.index)


# --- peers -------------------------------------------------------------------------------------------

def _cif(t, target, upto):
    d, e = t.dur.to_numpy(), t.outcome.to_numpy()
    surv, ci, path = 1.0, 0.0, []
    for k in range(1, upto + 1):
        at = (d >= k).sum()
        if at == 0:
            path.append(ci); continue
        ci += surv * ((d == k) & (e == target)).sum() / at
        surv *= 1 - ((d == k) & (e > 0)).sum() / at
        path.append(ci)
    return path


def _peer_one(table, tech, band, stage_model, rules, era):
    pool = table[table.tech == tech]
    if era:
        pool = pool[pool.q_year.between(*rules["studies_entry_years"])]
    target = 2 if stage_model == "studies" else 3
    cell, level = pool[pool.band == band], "tech x size"
    if len(cell) < rules["min_projects"] or (cell.outcome == target).sum() < rules["min_events"]:
        cell, level = pool, "tech"
    if len(cell) < rules["min_projects"] or (cell.outcome == target).sum() < rules["min_events"]:
        return None
    return cell, level, target


def peers(A, p, st, mode):
    rules = A["config"]["peer_rules"]
    tech, band = support.tech_group(p.technology), support.size_band(p.mw)
    stage_model = st["stage_model"] or ("ia" if p.ia_status == "signed_undated" else "studies")
    era = stage_model == "studies"
    res = {}
    for v, tabs in A["peers"].items():
        r = _peer_one(tabs[stage_model], tech, band, stage_model, rules, era)
        res[v] = r
    c = res[A["manifest"]["central_variant"]]
    event = "an IA" if stage_model == "studies" else "operation"
    group = (f"{'2015-19 PJM entrants' if era else 'PJM projects after IA signing'}, {tech}"
             + (f", {band}" if c and c[1] == "tech x size" else " (all sizes)"))
    if c is None or any(r is None for r in res.values()):
        return {"status": "below_threshold", "reason": f"Peer group below {rules['min_projects']} projects / {rules['min_events']} events"}
    out = {"definition": group, "level_used": c[1], "fallback_used": c[1] == "tech", "n": int(len(c[0])),
           "events": int((c[0].outcome == c[2]).sum()), "event": event}
    if mode in ("progression", "ia_progression"):
        paths = {v: _cif(r[0], r[2], 12) for v, r in res.items()}
        cv = A["manifest"]["central_variant"]
        out["progression"] = [{"quarters": k, **_band([paths[v][k - 1] for v in paths], paths[cv][k - 1])} for k in (4, 8, 12)]
        out["status"] = "shown"
        out["statement"] = (f"Share of {group} that reached {event} within 4, 8 and 12 quarters "
                            f"{'of queue entry' if era else 'of signing'}.")
        return out
    age = st["stage_age_quarters"]
    if age is None or age < rules["min_quarters_in_stage"]:
        return {**out, "status": "too_early", "reason": f"Under {rules['min_quarters_in_stage']} quarters in stage"}
    reached = {v: _cif(r[0], r[2], age)[-1] for v, r in res.items()}
    waited = {v: float((r[0].dur[r[0].outcome == r[2]] < age).mean()) for v, r in res.items()}
    cv = A["manifest"]["central_variant"]
    out.update(status="shown", quarters_in_stage=age, reached_by_age=_band(reached.values(), reached[cv]),
               waited_longer_than=_band(waited.values(), waited[cv]),
               statement=f"Among {group}, a share had reached {event} by {age} quarters in stage; among peers that "
                         f"eventually reached {event}, this project has already waited longer than a share of them.")
    return out


# --- main ----------------------------------------------------------------------------------------------

def _plan(profile, A, origin):
    """Validate and derive everything about a profile that does not need the model."""
    man, ref = A["manifest"], A["ref_pos"]
    if origin < q(man["data_asof"]) and profile.project_source == "user_defined_project":
        raise ValueError("user-defined profiles are scored at or after data_asof")
    p = profile.validate()
    if p.current_stage == "pre_queue" and q(p.expected_queue_entry_quarter) <= origin:
        raise ValueError("pre_queue projects need an expected entry quarter after the forecast origin")
    st = prof_mod.derive_state(p, origin)
    sup = support.check_support(p, st, A["thresholds"])
    model_ok = not (sup["level"] == "OUT_OF_SUPPORT" or p.ia_status == "signed_undated")
    covs = {}
    if model_ok:   # fixed reference position for every variant; the reported position is never used
        for v in man["variants"]:
            st_v = st
            if v.startswith("redated") and p.legacy_redated_entry_quarter and p.current_stage != "pre_queue":
                st_v = prof_mod.derive_state(p, origin, entry_override=p.legacy_redated_entry_quarter)
            covs[v] = _covariates(p, st_v, ref)
            if is_v2(A):
                covs[v]["tc_group"] = str(model_v2.tc_group([p.queue_id or ""])[0])
    plan = {"p": p, "st": st, "sup": sup, "model_ok": model_ok, "covs": covs}
    if is_v2dp(A):
        v2dp.attach(plan, A, origin)
    return plan


def _simulate_many(A, plans, scenarios):
    """Cumulative IA / operation paths per plan, variant and environment (fast path unless USE_REFERENCE)."""
    if is_v2(A):
        return _simulate_many_v2(A, plans, scenarios)
    if USE_REFERENCE:
        return _simulate_many_reference(A, plans, scenarios)
    return fastpath.simulate_many(A, plans, scenarios, H)


def _simulate_many_v2(A, plans, scenarios, horizon=H_V2):
    """v2: exact probability-mass chain over the same one-quarter tables the Monte Carlo layer samples."""
    for env in scenarios:
        _check_env_v2(A, env)
    if is_v2dp(A):
        return v2dp.simulate_many(A, plans, scenarios, horizon)
    idx = [i for i, pl in enumerate(plans) if pl["model_ok"]]
    runs = [dict() for _ in plans]
    for v in A["manifest"]["variants"]:
        if not idx:
            break
        covs = [plans[i]["covs"][v] for i in idx]
        T = _tables_v2(A, v, covs)
        for j, i in enumerate(idx):
            c = covs[j]
            ch = model_v2.exact_chain(T[j], 0 if c["stage"] == "studies" else 1, c["quarters_in_stage"], horizon)
            cum = model_v2.cumulative_outcomes(ch)
            for env in scenarios:
                runs[i][(v, env)] = {**cum, "cod": cum["cod"], "ia": cum["ia"]}
    return runs


def _simulate_many_reference(A, plans, scenarios):
    """Original path: one production-simulator call per (variant, environment) over every plan that needs the model."""
    idx = [i for i, pl in enumerate(plans) if pl["model_ok"]]
    runs = [dict() for _ in plans]
    if not idx:
        return runs
    for v in A["manifest"]["variants"]:
        frame = pd.DataFrame([plans[i]["covs"][v] for i in idx])
        for env in scenarios:
            shifts = {k: np.asarray(s, float) for k, s in A["shifts"][v][env].items()}
            s = simulate.simulate(frame, H, fits=A["fits"][v], shifts=shifts)
            ia = s.p_ia.to_numpy().reshape(len(idx), H).cumsum(1)
            cod = s.p_cod.to_numpy().reshape(len(idx), H).cumsum(1)
            for j, i in enumerate(idx):
                runs[i][(v, env)] = {"ia": ia[j], "cod": cod[j]}
    return runs


def forecast_project(profile, model_version="pjm_beta_v1", forecast_origin=None, scenarios=None, generated_at=None):
    """The canonical single-project forecast. Implemented as a batch of one, so batch and single share all logic."""
    return _forecast_many([profile], model_version, forecast_origin, scenarios, generated_at)[0]


def _forecast_many(profiles, model_version, forecast_origin, scenarios, generated_at):
    A = load_artifact(model_version)
    scenarios = tuple(scenarios) if scenarios is not None else (tuple(A["config"]["scenarios"]) if is_v2(A) else DEFAULT_SCENARIOS)
    origin = q(forecast_origin or A["manifest"]["data_asof"])
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    plans = [_plan(p, A, origin) for p in profiles]
    runs = _simulate_many(A, plans, scenarios)
    return [_assemble(A, pl, r, origin, scenarios, generated_at) for pl, r in zip(plans, runs)]


# --- v2 outcomes block (waste estimator) ------------------------------------------------------------------

OUTCOME_KEYS = ["ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"]
WARN_OUTPUT = {"A_IA": ("ia", "IA"), "B_wd_preIA": ("withdraw_pre_ia", "withdrawal before IA"),
               "D_COD_all": ("cod", "COD"), "D_COD_holders": ("cod", "COD (IA holders)"), "D_COD_signers": ("cod", "COD (new IA signers)")}
SENS_QUARTERS = (4, 8, 12, 20, 40)


def _warn_applies(code, stage_model):
    return code not in ("D_COD_holders", "D_COD_signers") or (code == "D_COD_holders") == (stage_model == "ia")


def outcome_warnings(A, tech_group, stage_model):
    """Warnings from warnings_v2.csv for this technology, grouped per (output, scorecard output), with horizons."""
    rows = [r for r in A.get("warnings", {}).get("rows", []) if r["tech"] == tech_group and _warn_applies(r["output"], stage_model)]
    out = {k: [] for k in OUTCOME_KEYS}
    for code in dict.fromkeys(r["output"] for r in rows):
        g = [r for r in rows if r["output"] == code]
        key, name = WARN_OUTPUT[code]
        lo, hi = min(r["ratio_min"] for r in g), max(r["ratio_max"] for r in g)
        dirs = {r["direction"] for r in g}
        d = dirs.pop() if len(dirs) == 1 else "mixed"
        size = (f"~{hi:.1f}x" if d == "over-predicted" else f"(as low as {lo:.2f}x of observed)" if d == "under-predicted" else f"{lo:.2f}-{hi:.2f}x")
        if d == "over-predicted" and hi - lo >= 0.15:
            size = f"~{lo:.1f}-{hi:.1f}x"
        views = sorted({v.strip() for r in g for v in r["views"].split(";")})
        hz = [r["horizon"] for r in g]
        out[key].append({"source_output": code, "technology": tech_group, "direction": d, "horizons": hz,
                         "horizon_quarters": [int(h[:-1]) * 4 for h in hz], "views": views,
                         "text": f"{tech_group} {name}: model has {d} {size} historically at {', '.join(hz)} ({'; '.join(views)} view)."})
    return out


def outcomes_v2(A, plan, runs, env0):
    """Per-quarter cumulative IA / withdraw before IA / withdraw after IA / COD / still waiting from the origin."""
    if not plan["model_ok"]:
        out = {"available": False, "reason": "not modelled (out of support or IA signed with unknown date)"}
        return v2dp.decorate(A, plan, runs, out) if is_v2dp(A) else out
    cfg, man = A["config"], A["manifest"]
    cv, st, p = man["central_variant"], plan["st"], plan["p"]
    c = runs[(cv, env0)]
    Hq = len(c["ia"])
    first_q = q(st["first_quarter"])
    basis = cfg["output_basis"]
    holder = st["stage_model"] == "ia"
    tg = support.tech_group(p.technology)
    warns = outcome_warnings(A, tg, st["stage_model"])
    cohort = (None if plan["sup"]["level"] != "UNPROCESSED_COHORT" else
              "warn" if cfg.get("unprocessed_cohort_policy") == "warn" else "block")
    if cohort == "warn":
        for o in ("ia", "withdraw_pre_ia"):
            warns[o] = warns[o] + [{"source_output": "cohort_2021", "technology": "all", "direction": "under-predicted" if o != "ia" else "not checked",
                                    "horizons": ["1y", "2y"], "horizon_quarters": [4, 8], "views": ["recent"],
                                    "text": cfg["unprocessed_cohort_warning"]}]
    per_q = []
    for k in range(1, Hq + 1):
        row = {"quarter_index": k, "quarter": str(first_q + (k - 1))}
        row.update({o: float(c[o][k - 1]) for o in OUTCOME_KEYS})
        row["beyond_validated"] = [o for o in OUTCOME_KEYS
                                   if basis[o]["validated_horizon_quarters"] is None or k > basis[o]["validated_horizon_quarters"]]
        per_q.append(row)
    outputs = {}
    for o in OUTCOME_KEYS:
        vh = basis[o]["validated_horizon_quarters"]
        sens = [{"quarters": k, "central": float(c[o][k - 1]),
                 "lo": float(min(runs[(v, env0)][o][k - 1] for v in man["variants"])),
                 "hi": float(max(runs[(v, env0)][o][k - 1] for v in man["variants"]))} for k in SENS_QUARTERS if k <= Hq]
        outputs[o] = {"basis": basis[o]["basis"], "validated_horizon_quarters": vh,
                      "first_quarter_beyond_validated": 1 if vh is None else vh + 1,
                      **({"note": basis[o]["note"]} if basis[o].get("note") else {}),
                      "warnings": warns.get(o, []), "ia_date_sensitivity": sens}
    if holder:
        outputs["ia"]["status"] = "not applicable: IA already signed (cumulative new IA stays 0)"
    out = {"available": True, "origin": str(first_q - 1), "horizon_anchor": st["horizon_anchor"], "horizon_quarters": Hq,
            "analytical_basis": ("historical_analog" if p.current_stage == "pre_queue" else
                                 "scenario_outlook" if cohort == "block" else "forecast"),
            **({"cohort_warning": cfg["unprocessed_cohort_warning"]} if cohort == "warn" else {}),
            "scenario_id": "pjm.v2.default", "variant": cv, "technology_group": tg, "stage_at_origin": st["stage_model"],
            "definitions": {"ia": "cumulative probability of signing an IA (new signings after the origin)",
                            "withdraw_pre_ia": "cumulative probability of withdrawing before signing an IA",
                            "withdraw_post_ia": "cumulative probability of withdrawing after signing an IA",
                            "cod": "cumulative probability of reaching COD (from studies directly or after IA)",
                            "still_waiting": "probability still in studies or holding an IA at the end of the quarter"},
            "identity": "withdraw_pre_ia + withdraw_post_ia + cod + still_waiting = 1 in every quarter",
            "outputs": outputs, "quarters": per_q}
    return v2dp.decorate(A, plan, runs, out) if is_v2dp(A) else out


def _assemble(A, plan, runs, origin, scenarios, generated_at):
    cfg, man, ref = A["config"], A["manifest"], A["ref_pos"]
    p, st, sup, model_ok = plan["p"], plan["st"], plan["sup"], plan["model_ok"]
    cap, upper = cfg["probability_display_cap"], cfg["probability_upper_range_flag_at"]
    level = sup["level"]
    signed_undated = p.ia_status == "signed_undated"
    pre = p.current_stage == "pre_queue"
    unprocessed = level == "UNPROCESSED_COHORT"
    # v2 (Ticket 7b): 2021+ entrants keep the UNPROCESSED_COHORT check but get the forecast plus a warning; v1 still blocks.
    cohort_warn = unprocessed and cfg.get("unprocessed_cohort_policy") == "warn"
    blocked = unprocessed and not cohort_warn
    dl = registry.deadline_state(p, A["registry"])
    legacy = registry.legacy_dating_sensitive(p, A["registry"])
    cv = man["central_variant"]
    env0 = cfg["environment_default"]

    def band(env, kind, k):
        vals = [runs[(v, env)][kind][k - 1] for v in man["variants"]]
        return _band(vals, runs[(cv, env)][kind][k - 1])

    stage_model = st["stage_model"]
    basis = ("not_available" if not model_ok else "historical_analog" if pre else "scenario_outlook" if blocked else "forecast")
    horizon_anchor = st["horizon_anchor"]
    first_q = q(st["first_quarter"])
    qlabel = lambda k: str(first_q + (k - 1))

    forecast = {"basis": basis, "environment": env0, "horizon_origin": horizon_anchor,
                "horizon_note": ("Horizons count quarters from the expected queue-entry quarter (quarter 1 = entry quarter)."
                                 if pre else f"Horizons count quarters after the forecast origin {origin}."),
                "next_quarter": None, "p_ia": None, "operation": None,
                "suppressed": ["withdrawal", "5-year outputs", "probability still unresolved", "queue position"]}
    timing = {"ia": {"shown": False}, "operation": {"shown": False}}
    scen = {"metric": None, "values": {}}

    if model_ok and stage_model == "studies":
        ia_b = {y: band(env0, "ia", 4 * y) for y in (1, 2, 3)}
        op_c = {y: _coarse(runs[(cv, env0)]["cod"][4 * y - 1], cfg["operation_bands"]) for y in (1, 2, 3)}
        scen["metric"] = "p_ia_within_1_2_3_years"
        for env in scenarios:
            scen["values"][env] = {f"p_ia_{y}y": {**band(env, "ia", 4 * y), "display": _display(band(env, "ia", 4 * y), cap)} for y in (1, 2, 3)}
        if basis == "forecast":
            nq = band(env0, "ia", 1)
            forecast["next_quarter"] = {"quarter": qlabel(1), "p_ia": nq,
                                        "operation_band": _coarse(runs[(cv, env0)]["cod"][0], cfg["operation_bands"])}
            forecast["p_ia"] = [{"years": y, **ia_b[y], "capped": ia_b[y]["central"] >= cap, "display": _display(ia_b[y], cap)} for y in (1, 2, 3)]
            forecast["operation"] = [{"years": y, "band": op_c[y]} for y in (1, 2, 3)]
        else:
            forecast["scenario_note"] = COPY["HISTORICAL_ANALOG_ONLY" if pre else "UNPROCESSED_COHORT"]
            if pre:
                forecast["suppressed"] += ["next-quarter probability", "deadline exposure", "stage-age comparisons", "operation timing",
                                           "operation outlook"]
            else:
                forecast["suppressed"] += ["single headline probability", "next-quarter probability"]
                forecast["operation"] = [{"years": y, "band": op_c[y], "basis": "scenario (long-run)"} for y in (1, 2, 3)]
        # IA timing, 3-year conditioned, long-run central variant
        cum = runs[(cv, env0)]["ia"]
        if ia_b[3]["central"] >= cfg["ia_timing"]["show_if_p_ia_3y_at_least"]:
            p10, p50, p90 = _quantiles(cum[:12])
            timing["ia"] = {"shown": True, "p10": qlabel(p10), "p50": qlabel(p50), "p90": qlabel(p90),
                            "quarters": [p10, p50, p90], "relative_to": horizon_anchor,
                            "coverage": "80% range among paths that reach IA within 3 years; realized coverage 89-91% in validation",
                            "basis": basis}
        else:
            timing["ia"] = {"shown": False, "reason": "P(IA within 3 years) under 5%"}
        if not pre:
            cc = runs[(cv, env0)]["cod"]
            if cc[11] >= cfg["operation_timing"]["show_if_p_op_3y_at_least"]:
                o = _quantiles(cc[:12])
                timing["operation"] = {"shown": True, "p10": qlabel(o[0]), "p50": qlabel(o[1]), "p90": qlabel(o[2]),
                                       "relative_to": horizon_anchor, "basis": basis}
            else:
                timing["operation"] = {"shown": False, "reason": "P(operation within 3 years) under 10%"}
        else:
            timing["operation"] = {"shown": False, "reason": "suppressed for pre-queue projects"}
    elif model_ok and stage_model == "ia":
        op_b = {y: band(env0, "cod", 4 * y) for y in (1, 2, 3)}
        forecast["p_ia"] = None
        forecast["p_ia_note"] = "Not applicable: IA already signed."
        forecast["next_quarter"] = {"quarter": qlabel(1),
                                    "operation_band": _coarse(runs[(cv, env0)]["cod"][0], cfg["operation_bands"])}
        forecast["operation"] = [{"years": y, "band": _coarse(op_b[y]["central"], cfg["operation_bands"])} for y in (1, 2, 3)]
        scen["metric"] = "operation_within_3_years_band"
        for env in scenarios:
            scen["values"][env] = {"operation_3y": _coarse(runs[(cv, env)]["cod"][11], cfg["operation_bands"])}
        timing["ia"] = {"shown": False, "reason": "IA already signed"}
        cc = runs[(cv, env0)]["cod"]
        if cc[11] >= cfg["operation_timing"]["show_if_p_op_3y_at_least"]:
            o = _quantiles(cc[:12])
            timing["operation"] = {"shown": True, "p10": qlabel(o[0]), "p50": qlabel(o[1]), "p90": qlabel(o[2]),
                                   "relative_to": horizon_anchor, "basis": basis,
                                   "coverage": "80% range among paths reaching operation within 3 years"}
        else:
            timing["operation"] = {"shown": False, "reason": "P(operation within 3 years) under 10%"}
    else:
        forecast["note"] = COPY["signed_undated"] if signed_undated else COPY["OUT_OF_SUPPORT"]
        timing["ia"] = {"shown": False, "reason": "signed_undated" if signed_undated else "out of support"}
        timing["operation"] = {"shown": False, "reason": "signed_undated" if signed_undated else "out of support"}

    # ---- peers
    if pre:
        pr = peers(A, p, st, "progression")
    elif signed_undated:
        pr = peers(A, p, st, "ia_progression")
    else:
        pr = peers(A, p, st, "by_age")

    # ---- flags and confidence
    flags = []
    w = None
    if forecast.get("p_ia"):
        b3 = forecast["p_ia"][2]
        w = b3["hi"] - b3["lo"]
        if w > 0.10 or (b3["lo"] > 0 and b3["hi"] / b3["lo"] > 1.5): flags.append("IA_data_sensitive")
        if any(x["central"] >= cap for x in forecast["p_ia"]): flags.append("probability_capped")
        if any(x["central"] >= upper for x in forecast["p_ia"]): flags.append("probability_upper_range")
    tg = support.tech_group(p.technology)
    if tg in cfg["weak_technologies"]: flags.append("weak_technology")
    if model_ok and runs[(cv, env0)]["cod"][11] < 0.05 and not pre: flags.append("weak_operation_support")
    if dl["state"] == "exposed": flags.append("deadline_exposure")
    if legacy: flags.append("legacy_dating_sensitive")
    if pr.get("status") != "shown" or pr.get("fallback_used"): flags.append("peer_sample_weak")
    if sup["checks"]["location"].get("sparse_zone"): flags.append("sparse_zone_support")
    if sup["checks"]["mw"]["level"] != "IN_SUPPORT": flags.append("extrapolated_MW")
    if p.service_type == "unknown": flags.append("assumed_service")
    if p.project_source == "user_defined_project": flags.append("hypothetical_input")
    if pre: flags.append("pre_queue_assumption")
    if unprocessed: flags.append("unprocessed_cohort")
    if cohort_warn: forecast["cohort_warning"] = cfg["unprocessed_cohort_warning"]
    if signed_undated: flags.append("signed_undated")
    stale, gen_q = _staleness(man["data_asof"], generated_at)
    sr = cfg["staleness_rules"]
    stale_status = "normal" if stale <= sr["normal_max"] else "warning" if stale <= sr["warning_max"] else "restricted"
    if stale_status != "normal": flags.append(f"stale_data_{stale_status}")

    trace = []
    if level in ("HISTORICAL_ANALOG_ONLY", "OUT_OF_SUPPORT") or signed_undated:
        overall = "NOT_RATED"; trace.append(f"{'signed_undated' if signed_undated else level}: no rated forecast")
    elif unprocessed or sup["limited_reason_count"] >= 2 or (w is not None and w > 0.15):
        overall = "LOW"
        trace += [r for r, c in [("unprocessed_cohort (warning, forecast shown)" if cohort_warn else "unprocessed_cohort", unprocessed), ("2+ limited-support reasons", sup["limited_reason_count"] >= 2),
                                 ("3-year IA band wider than 15 points", w is not None and w > 0.15)] if c]
    else:
        med = [f for f in flags if f in ("IA_data_sensitive", "probability_capped", "probability_upper_range", "weak_technology",
                                         "deadline_exposure", "peer_sample_weak", "hypothetical_input", "legacy_dating_sensitive")]
        if sup["limited_reason_count"] == 1 or med:
            overall = "MEDIUM"; trace += (["1 limited-support reason"] if sup["limited_reason_count"] == 1 else []) + med
        else:
            overall = "HIGH"; trace.append("in support, no medium flags")

    project = {"label": p.label or p.queue_id or "user-defined project", "source": p.project_source, "project_id": p.project_id,
               "queue_id": p.queue_id, "technology": p.technology, "tech_group": tg, "mw": p.mw, "service_type": p.service_type,
               "state": p.state, "zone": p.zone, "current_stage": p.current_stage, "ia_status": p.ia_status,
               "queue_entry_quarter": p.queue_entry_quarter, "expected_queue_entry_quarter": p.expected_queue_entry_quarter,
               "quarters_in_queue": st["queue_age_quarters"], "quarters_in_stage": st["stage_age_quarters"],
               "mode": "pre_queue" if pre else "in_queue" if p.project_source != "historical_project" else "historical",
               "state_as_of": str(origin) if not pre else None}
    drivers = {"integrated_model_traits": ["technology", "mw", "service_type", "cohort (entry year; 2021+ merged into 2016-20)"]
               + ([] if pre or signed_undated else ["quarters in stage"]),
               "scenario_linked": {"processing_environment": list(scenarios)},
               "rules_based": {"deadline": dl},
               "held_constant": {"queue_position": {"ref": "ref_pos_v1", "mw_ahead": ref["mw_ahead"], "n_ahead": ref["n_ahead"],
                                                    "note": COPY["position"],
                                                    "model_level_sensitivity": {"p25": ref["sensitivity_p25"], "p75": ref["sensitivity_p75"]}}},
               "research_only_suppressed": ["queue position (reported)", "policy regime", "CAPEX", "economic variables"]}
    if pre:
        drivers["rules_based"] = {"deadline": dl}
    body = {
        "output_version": OUTPUT_VERSION, "project": project,
        "support": {"level": level, "reasons": sup["reasons"], "checks": sup["checks"],
                    "copy": cfg["unprocessed_cohort_warning"] if cohort_warn else COPY.get(level) if level in COPY else (COPY["signed_undated"] if signed_undated else None)},
        "forecast": forecast, "timing": timing, "peers": pr, "scenarios": scen, "drivers": drivers,
        "confidence": {"overall": overall, "flags": flags, "rule_trace": trace},
        "currency": {"data_asof": man["data_asof"], "forecast_origin": str(origin), "staleness_quarters": stale,
                     "staleness_status": stale_status, "generated_quarter": gen_q,
                     "message": (f"Data as of {man['data_asof']}; {stale} quarters old at generation. "
                                 + ("Restricted: not a current-queue forecast." if stale_status == "restricted" else
                                    "Warning: some project states may have changed." if stale_status == "warning" else ""))},
        "provenance": {"model_version": man["model_version"], "manifest_sha256": A["manifest_hash"],
                       "training_window": [man["training_start"], man["training_end"]], "data_version": man["data_version"],
                       "data_snapshot_sha256": man["data_snapshot_hash"], "data_asof": man["data_asof"], "forecast_origin": str(origin),
                       "project_source": p.project_source, "scenario_default": env0, "scenarios": list(scenarios),
                       "sensitivity_variants": man["variants"], "central_variant": cv, "queue_position": "ref_pos_v1",
                       "cohort_assumption": ("2021+ entrant: forecast from the 2021+ cohort level, with a warning"
                                             if cohort_warn else
                                             "Scenario outlook if processed like historical cohorts (2021+ merged into 2016-20)"
                                             if unprocessed else "pre-queue: historical-analog scoring at entry" if pre else "none"),
                       "legacy_redating_applied_in_band": bool(p.legacy_redated_entry_quarter) and not pre,
                       "user_assumptions": list(p.assumptions), "profile": p.to_dict(), "simulation_seed": None},
    }
    if is_v2(A):
        body["output_version"] = OUTPUT_VERSION_V2
        forecast["suppressed"] = [x for x in forecast["suppressed"] if x not in ("withdrawal", "5-year outputs",
                                                                                 "probability still unresolved")]
        forecast["suppressed_note"] = "v2: withdrawal, still-waiting and horizons to 40 quarters are in the outcomes block."
        drivers["integrated_model_traits"] = [("cohort (entry year; 2021+ its own level)" if x.startswith("cohort") else x)
                                              for x in drivers["integrated_model_traits"]]
        body["outcomes"] = outcomes_v2(A, plan, runs, env0)
        if is_v2dp(A):
            v2dp.patch_record(A, plan, body, forecast, timing, flags)
    blob = dumps(body)
    body["provenance"]["output_sha256"] = sha256_bytes(blob.encode())
    body["provenance"]["generated_at"] = generated_at
    return body


# --- batch + comparison ----------------------------------------------------------------------------------

COMPARE_EXCLUDED = ["withdrawal probability", "queue position", "policy coefficients", "ERCOT coefficients", "NPV", "delay loss",
                    "5-year outputs"]


def _ia3(rec):
    f = rec["forecast"]
    if f.get("p_ia"):
        return f["p_ia"][2], "forecast"
    v = rec["scenarios"]["values"].get(rec["forecast"].get("environment", "long_run"), {})
    if "p_ia_3y" in v:
        return v["p_ia_3y"], rec["forecast"]["basis"]
    return None, rec["forecast"]["basis"]


def flat_row(rec):
    pj, sc = rec["project"], rec["scenarios"]["values"]
    b3, basis = _ia3(rec)
    pia = {y: None for y in (1, 2, 3)}
    if rec["forecast"].get("p_ia"):
        for x in rec["forecast"]["p_ia"]:
            pia[x["years"]] = x
    s3 = lambda env: (sc.get(env, {}).get("p_ia_3y") or {}).get("display") if "p_ia_3y" in sc.get(env, {}) else sc.get(env, {}).get("operation_3y")
    pr = rec["peers"]
    ops = rec["forecast"].get("operation")
    return {
        "label": pj["label"], "project_source": pj["source"], "technology": pj["technology"], "mw": pj["mw"],
        "service": pj["service_type"], "state": pj["state"], "zone": pj["zone"], "stage": pj["current_stage"],
        "ia_status": pj["ia_status"], "quarters_in_queue": pj["quarters_in_queue"], "support_level": rec["support"]["level"],
        "basis": basis,
        **{f"p_ia_{y}y": (pia[y]["display"] if pia[y] else None) for y in (1, 2, 3)},
        "ia3_central": b3["central"] if b3 else None, "ia3_lo": b3["lo"] if b3 else None, "ia3_hi": b3["hi"] if b3 else None,
        "ia_timing_low": rec["timing"]["ia"].get("p10"), "ia_timing_central": rec["timing"]["ia"].get("p50"),
        "ia_timing_high": rec["timing"]["ia"].get("p90"), "timing_relative_to": rec["timing"]["ia"].get("relative_to"),
        "operation_band_3y": ops[2]["band"] if ops else None,
        "peer_benchmark": (f"{pr['reached_by_age']['central']:.0%} of {pr['definition']} (n={pr['n']}) reached {pr['event']} by "
                           f"{pr['quarters_in_stage']} quarters" if pr.get("status") == "shown" and "reached_by_age" in pr else
                           f"{pr['progression'][2]['central']:.0%} of {pr['definition']} (n={pr['n']}) reached {pr['event']} within 12 quarters"
                           if pr.get("status") == "shown" else pr.get("status")),
        "scenario_long_run": s3("long_run"), "scenario_recent": s3("recent_processing"), "scenario_2015_19": s3("baseline_2015_19"),
        "deadline_flag": rec["drivers"]["rules_based"]["deadline"]["state"], "confidence": rec["confidence"]["overall"],
        "data_asof": rec["currency"]["data_asof"], "staleness_status": rec["currency"]["staleness_status"],
        "model_version": rec["provenance"]["model_version"],
    }


def compare(records):
    """Pairwise IA-3y comparison. Overlapping sensitivity bands -> NOT_DISTINGUISHABLE; never ranked."""
    pairs, n = [], len(records)
    for i in range(n):
        for j in range(i + 1, n):
            (a, ba), (b, bb) = _ia3(records[i]), _ia3(records[j])
            la, lb = records[i]["project"]["label"], records[j]["project"]["label"]
            if a is None or b is None:
                status = "NOT_COMPARABLE"
            elif ba != bb:
                status = "DIFFERENT_BASIS"
            elif a["lo"] <= b["hi"] and b["lo"] <= a["hi"]:
                status = "NOT_DISTINGUISHABLE"
            else:
                status = "A_HIGHER" if a["central"] > b["central"] else "B_HIGHER"
            pairs.append({"a": la, "b": lb, "metric": "p_ia_3y", "basis_a": ba, "basis_b": bb, "comparison_status": status})
    return pairs


def forecast_projects(profiles, model_version="pjm_beta_v1", forecast_origin=None, scenarios=None, generated_at=None):
    recs = _forecast_many(profiles, model_version, forecast_origin, scenarios, generated_at)
    pairs = compare(recs)
    rows = [flat_row(r) for r in recs]
    for r in rows:
        mine = [x for x in pairs if r["label"] in (x["a"], x["b"])]
        sep = [x for x in mine if x["comparison_status"] in ("A_HIGHER", "B_HIGHER")]
        r["comparison_status"] = ("NOT_COMPARABLE" if r["ia3_central"] is None else
                                  "DISTINGUISHABLE" if sep else "NOT_DISTINGUISHABLE")
    return {"projects": recs, "comparison": rows, "pairwise": pairs, "excluded_metrics": COMPARE_EXCLUDED}

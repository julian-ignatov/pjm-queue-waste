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
from engine.artifact import load_artifact

from pjmq import simulate                       # noqa: E402  (production simulator, unchanged)
from pjmq.fitting import predict_ridge          # noqa: E402
from pjmq.model import STAGES                   # noqa: E402

OUTPUT_VERSION = "forecast_v1"
DEFAULT_SCENARIOS = ("long_run", "recent_processing", "baseline_2015_19")
H = 12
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
    return {"p": p, "st": st, "sup": sup, "model_ok": model_ok, "covs": covs}


def _simulate_many(A, plans, scenarios):
    """Cumulative IA / operation paths per plan, variant and environment (fast path unless USE_REFERENCE)."""
    if USE_REFERENCE:
        return _simulate_many_reference(A, plans, scenarios)
    return fastpath.simulate_many(A, plans, scenarios, H)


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


def forecast_project(profile, model_version="pjm_beta_v1", forecast_origin=None, scenarios=DEFAULT_SCENARIOS, generated_at=None):
    """The canonical single-project forecast. Implemented as a batch of one, so batch and single share all logic."""
    return _forecast_many([profile], model_version, forecast_origin, scenarios, generated_at)[0]


def _forecast_many(profiles, model_version, forecast_origin, scenarios, generated_at):
    A = load_artifact(model_version)
    origin = q(forecast_origin or A["manifest"]["data_asof"])
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    plans = [_plan(p, A, origin) for p in profiles]
    runs = _simulate_many(A, plans, scenarios)
    return [_assemble(A, pl, r, origin, scenarios, generated_at) for pl, r in zip(plans, runs)]


def _assemble(A, plan, runs, origin, scenarios, generated_at):
    cfg, man, ref = A["config"], A["manifest"], A["ref_pos"]
    p, st, sup, model_ok = plan["p"], plan["st"], plan["sup"], plan["model_ok"]
    cap, upper = cfg["probability_display_cap"], cfg["probability_upper_range_flag_at"]
    level = sup["level"]
    signed_undated = p.ia_status == "signed_undated"
    pre = p.current_stage == "pre_queue"
    unprocessed = level == "UNPROCESSED_COHORT"
    dl = registry.deadline_state(p, A["registry"])
    legacy = registry.legacy_dating_sensitive(p, A["registry"])
    cv = man["central_variant"]

    def band(env, kind, k):
        vals = [runs[(v, env)][kind][k - 1] for v in man["variants"]]
        return _band(vals, runs[(cv, env)][kind][k - 1])

    stage_model = st["stage_model"]
    basis = ("not_available" if not model_ok else "historical_analog" if pre else "scenario_outlook" if unprocessed else "forecast")
    horizon_anchor = st["horizon_anchor"]
    first_q = q(st["first_quarter"])
    qlabel = lambda k: str(first_q + (k - 1))

    forecast = {"basis": basis, "environment": "long_run", "horizon_origin": horizon_anchor,
                "horizon_note": ("Horizons count quarters from the expected queue-entry quarter (quarter 1 = entry quarter)."
                                 if pre else f"Horizons count quarters after the forecast origin {origin}."),
                "next_quarter": None, "p_ia": None, "operation": None,
                "suppressed": ["withdrawal", "5-year outputs", "probability still unresolved", "queue position"]}
    timing = {"ia": {"shown": False}, "operation": {"shown": False}}
    scen = {"metric": None, "values": {}}

    if model_ok and stage_model == "studies":
        ia_b = {y: band("long_run", "ia", 4 * y) for y in (1, 2, 3)}
        op_c = {y: _coarse(runs[(cv, "long_run")]["cod"][4 * y - 1], cfg["operation_bands"]) for y in (1, 2, 3)}
        scen["metric"] = "p_ia_within_1_2_3_years"
        for env in scenarios:
            scen["values"][env] = {f"p_ia_{y}y": {**band(env, "ia", 4 * y), "display": _display(band(env, "ia", 4 * y), cap)} for y in (1, 2, 3)}
        if basis == "forecast":
            nq = band("long_run", "ia", 1)
            forecast["next_quarter"] = {"quarter": qlabel(1), "p_ia": nq,
                                        "operation_band": _coarse(runs[(cv, "long_run")]["cod"][0], cfg["operation_bands"])}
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
        cum = runs[(cv, "long_run")]["ia"]
        if ia_b[3]["central"] >= cfg["ia_timing"]["show_if_p_ia_3y_at_least"]:
            p10, p50, p90 = _quantiles(cum[:12])
            timing["ia"] = {"shown": True, "p10": qlabel(p10), "p50": qlabel(p50), "p90": qlabel(p90),
                            "quarters": [p10, p50, p90], "relative_to": horizon_anchor,
                            "coverage": "80% range among paths that reach IA within 3 years; realized coverage 89-91% in validation",
                            "basis": basis}
        else:
            timing["ia"] = {"shown": False, "reason": "P(IA within 3 years) under 5%"}
        if not pre:
            cc = runs[(cv, "long_run")]["cod"]
            if cc[11] >= cfg["operation_timing"]["show_if_p_op_3y_at_least"]:
                o = _quantiles(cc[:12])
                timing["operation"] = {"shown": True, "p10": qlabel(o[0]), "p50": qlabel(o[1]), "p90": qlabel(o[2]),
                                       "relative_to": horizon_anchor, "basis": basis}
            else:
                timing["operation"] = {"shown": False, "reason": "P(operation within 3 years) under 10%"}
        else:
            timing["operation"] = {"shown": False, "reason": "suppressed for pre-queue projects"}
    elif model_ok and stage_model == "ia":
        op_b = {y: band("long_run", "cod", 4 * y) for y in (1, 2, 3)}
        forecast["p_ia"] = None
        forecast["p_ia_note"] = "Not applicable: IA already signed."
        forecast["next_quarter"] = {"quarter": qlabel(1),
                                    "operation_band": _coarse(runs[(cv, "long_run")]["cod"][0], cfg["operation_bands"])}
        forecast["operation"] = [{"years": y, "band": _coarse(op_b[y]["central"], cfg["operation_bands"])} for y in (1, 2, 3)]
        scen["metric"] = "operation_within_3_years_band"
        for env in scenarios:
            scen["values"][env] = {"operation_3y": _coarse(runs[(cv, env)]["cod"][11], cfg["operation_bands"])}
        timing["ia"] = {"shown": False, "reason": "IA already signed"}
        cc = runs[(cv, "long_run")]["cod"]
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
    if model_ok and runs[(cv, "long_run")]["cod"][11] < 0.05 and not pre: flags.append("weak_operation_support")
    if dl["state"] == "exposed": flags.append("deadline_exposure")
    if legacy: flags.append("legacy_dating_sensitive")
    if pr.get("status") != "shown" or pr.get("fallback_used"): flags.append("peer_sample_weak")
    if sup["checks"]["location"].get("sparse_zone"): flags.append("sparse_zone_support")
    if sup["checks"]["mw"]["level"] != "IN_SUPPORT": flags.append("extrapolated_MW")
    if p.service_type == "unknown": flags.append("assumed_service")
    if p.project_source == "user_defined_project": flags.append("hypothetical_input")
    if pre: flags.append("pre_queue_assumption")
    if unprocessed: flags.append("unprocessed_cohort")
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
        trace += [r for r, c in [("unprocessed_cohort", unprocessed), ("2+ limited-support reasons", sup["limited_reason_count"] >= 2),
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
                    "copy": COPY.get(level) if level in COPY else (COPY["signed_undated"] if signed_undated else None)},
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
                       "project_source": p.project_source, "scenario_default": "long_run", "scenarios": list(scenarios),
                       "sensitivity_variants": man["variants"], "central_variant": cv, "queue_position": "ref_pos_v1",
                       "cohort_assumption": ("Scenario outlook if processed like historical cohorts (2021+ merged into 2016-20)"
                                             if unprocessed else "pre-queue: historical-analog scoring at entry" if pre else "none"),
                       "legacy_redating_applied_in_band": bool(p.legacy_redated_entry_quarter) and not pre,
                       "user_assumptions": list(p.assumptions), "profile": p.to_dict(), "simulation_seed": None},
    }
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
    v = rec["scenarios"]["values"].get("long_run", {})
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


def forecast_projects(profiles, model_version="pjm_beta_v1", forecast_origin=None, scenarios=DEFAULT_SCENARIOS, generated_at=None):
    recs = _forecast_many(profiles, model_version, forecast_origin, scenarios, generated_at)
    pairs = compare(recs)
    rows = [flat_row(r) for r in recs]
    for r in rows:
        mine = [x for x in pairs if r["label"] in (x["a"], x["b"])]
        sep = [x for x in mine if x["comparison_status"] in ("A_HIGHER", "B_HIGHER")]
        r["comparison_status"] = ("NOT_COMPARABLE" if r["ia3_central"] is None else
                                  "DISTINGUISHABLE" if sep else "NOT_DISTINGUISHABLE")
    return {"projects": recs, "comparison": rows, "pairwise": pairs, "excluded_metrics": COMPARE_EXCLUDED}

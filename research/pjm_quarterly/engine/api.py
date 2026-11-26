"""Thin JSON adapter for the web Comparison UI. No analytical logic lives here.

Two transports share the same handlers (``handle``):
  * engine.service: persistent localhost HTTP service (artifact loaded once; used by the site).
  * this module's main(): one JSON request on stdin, one JSON response on stdout (developer fallback).

  {"action": "meta"}                        -> model/data metadata, form options, active-project list
  {"action": "compare", "profiles": [...]}  -> forecast_projects() output, plus pair indices
  {"action": "forecast", "profile": {...}}  -> forecast_project() output for one profile
  {"action": "simulate", "profiles": [...], "scenario", "seed", "n_paths", "horizon_quarters"}
                                            -> simulate_projects() output (Simulation V1)

Profile items:
  {"label": "Virginia Solar", "source": "user", "form": {...from_user_form fields...}}
  {"label": "AG1-021",        "source": "existing", "project_id": "PJM|PJM|AG1-021"}

Run from research/pjm_quarterly:  py -m engine.api < request.json
"""

import json
import sys
from datetime import datetime, timezone
from functools import lru_cache

from engine.artifact import MODEL_VERSION, load_artifact, load_records
from engine.forecast import _staleness, forecast_project, forecast_projects
from engine.profile import from_lbnl_record, from_user_form
from engine import simulate as sim

TECH_OPTIONS = [("Solar", "Solar"), ("Storage", "Battery"), ("Wind", "Wind"), ("Hybrid (solar + storage)", "Solar+Battery"),
                ("Gas", "Gas"), ("Offshore wind", "Offshore Wind")]
PATH_PRESETS = (1_000, 5_000, 10_000, 50_000)
HORIZON_OPTIONS = (4, 8, 12)


class InputError(ValueError):
    def __init__(self, index, message):
        super().__init__(message)
        self.index = index


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@lru_cache(maxsize=2)
def _records(data_version):
    """Records snapshot, read once per process (the persistent service keeps it in memory)."""
    return load_records(data_version).set_index("project_key", drop=False)


@lru_cache(maxsize=2)
def _existing_projects(data_version):
    rec = _records(data_version)
    act = rec[rec.final_event == "censored"]
    return [{"project_id": r.project_key, "queue_id": r.q_id, "technology": r.type_clean, "mw": r.mw,
             "zone": r.utility, "state": r.state, "county": r.county, "queue_entry_quarter": r.entry_q,
             "ia_quarter": r.ia_q or None, "ia_executed": r.IA_phase_clean == "IA Executed", "status": r.q_status}
            for r in act.itertuples()]


def meta():
    A = load_artifact(MODEL_VERSION)
    man, th, cfg = A["manifest"], A["thresholds"], A["config"]
    gen = _now()
    stale, gen_q = _staleness(man["data_asof"], gen)
    sr = cfg["staleness_rules"]
    status = "normal" if stale <= sr["normal_max"] else "warning" if stale <= sr["warning_max"] else "restricted"
    try:
        projects, available = _existing_projects(man["data_version"]), True
    except FileNotFoundError:
        projects, available = [], False
    return {"model_version": man["model_version"], "data_version": man["data_version"], "data_asof": man["data_asof"],
            "staleness_quarters": stale, "staleness_status": status, "generated_quarter": gen_q,
            "training_window": [man["training_start"], man["training_end"]],
            "options": {"technologies": [{"label": a, "value": b} for a, b in TECH_OPTIONS],
                        # form options only: hide LBNL artefacts such as "PSEG; PSEG" and "Unknown"
                        "zones": sorted(z for z in th["zones"] if ";" not in z and z.lower() != "unknown"),
                        "states": sorted(th["states"]),
                        "services": ["NRIS", "ERIS", "unknown"]},
            "existing_projects": {"available": available, "as_of": man["data_asof"], "items": projects},
            "simulation": {"version": sim.SIM_VERSION, "default_scenario": sim.DEFAULT_SCENARIO, "default_seed": sim.DEFAULT_SEED,
                           "default_paths": sim.DEFAULT_PATHS, "path_presets": list(PATH_PRESETS),
                           "max_horizon_quarters": sim.MAX_HORIZON, "horizon_options": list(HORIZON_OPTIONS),
                           "scenarios": [{"scenario_id": k, "display_name": v["display_name"], "environment": v["environment"],
                                          "description": v["description"]} for k, v in sim.SCENARIOS.items()]}}


def build_profiles(items, data_asof, data_version, min_n=2):
    labels = [str(it.get("label") or "").strip() for it in items]
    if not min_n <= len(items) <= 5:
        raise InputError(None, "Compare between 2 and 5 projects." if min_n == 2 else f"Use between {min_n} and 5 projects.")
    if any(not l for l in labels):
        raise InputError(labels.index(""), "Every project needs a label.")
    if len(set(labels)) != len(labels):
        raise InputError(None, "Project labels must be unique.")
    out = []
    for i, (it, label) in enumerate(zip(items, labels)):
        try:
            if it.get("source") == "existing":
                rec = _records(data_version)
                if it.get("project_id") not in rec.index:
                    raise ValueError(f"Unknown project {it.get('project_id')}")
                p = from_lbnl_record(rec.loc[it["project_id"]].to_dict(), data_asof)
            else:
                form = dict(it.get("form") or {})
                if form.get("current_stage") in ("studies", "ia_signed"):
                    form.setdefault("state_as_of", data_asof)
                p = from_user_form(form)
            p.label = label
            out.append(p)
        except (ValueError, KeyError, TypeError) as e:
            raise InputError(i, f"{label}: {e}")
    return out


def compare(req):
    A = load_artifact(MODEL_VERSION)
    man = A["manifest"]
    profiles = build_profiles(req.get("profiles") or [], man["data_asof"], man["data_version"])
    res = forecast_projects(profiles, model_version=MODEL_VERSION, forecast_origin=man["data_asof"], generated_at=_now())
    n = len(profiles)
    order = [(i, j) for i in range(n) for j in range(i + 1, n)]     # same enumeration as engine.forecast.compare
    for pr, (i, j) in zip(res["pairwise"], order):
        pr["a_index"], pr["b_index"] = i, j
    return {"model_version": MODEL_VERSION, "forecast_origin": man["data_asof"], **res}


def forecast(req):
    A = load_artifact(MODEL_VERSION)
    man = A["manifest"]
    p = build_profiles([req.get("profile") or {}], man["data_asof"], man["data_version"], min_n=1)[0]
    return forecast_project(p, model_version=MODEL_VERSION, forecast_origin=man["data_asof"], generated_at=_now())


def _int(req, key, default):
    v = req.get(key, default)
    try:
        if isinstance(v, bool):
            raise ValueError
        f = float(v)
        if f != int(f):
            raise ValueError
    except (TypeError, ValueError):
        raise InputError(None, f"{key} must be an integer")
    return int(f)


def simulate(req):
    """Simulation V1 over the same profiles as Compare. Ranking stays with the deterministic comparison."""
    A = load_artifact(MODEL_VERSION)
    man = A["manifest"]
    profiles = build_profiles(req.get("profiles") or [], man["data_asof"], man["data_version"], min_n=1)
    n_paths = _int(req, "n_paths", sim.DEFAULT_PATHS)
    horizon = _int(req, "horizon_quarters", sim.MAX_HORIZON)
    if n_paths not in PATH_PRESETS:
        raise InputError(None, f"n_paths must be one of {', '.join(f'{x:,}' for x in PATH_PRESETS)}")
    if horizon not in HORIZON_OPTIONS:
        raise InputError(None, f"horizon_quarters must be one of {HORIZON_OPTIONS} (12 is the validated maximum)")
    return sim.simulate_projects(profiles, scenario=str(req.get("scenario") or sim.DEFAULT_SCENARIO), n_paths=n_paths,
                                 horizon_quarters=horizon, seed=_int(req, "seed", sim.DEFAULT_SEED), model_version=MODEL_VERSION,
                                 forecast_origin=man["data_asof"], generated_at=_now(), profile_timing=bool(req.get("timing")))


ACTIONS = {"meta": lambda req: meta(), "compare": compare, "forecast": forecast, "simulate": simulate}


def handle(req):
    """Dispatch one request dict. Returns the envelope {ok: true, result} or {ok: false, error, index}."""
    try:
        action = req.get("action") if isinstance(req, dict) else None
        if action not in ACTIONS:
            raise InputError(None, f"Unknown action {action!r}")
        return {"ok": True, "result": ACTIONS[action](req)}
    except InputError as e:
        return {"ok": False, "error": str(e), "index": e.index}
    except ValueError as e:
        return {"ok": False, "error": str(e), "index": None}


def encode(resp):
    return json.dumps(resp, default=str, allow_nan=False)


def main():
    try:
        req = json.loads(sys.stdin.read() or "{}")
    except ValueError as e:
        sys.stdout.write(encode({"ok": False, "error": f"Invalid JSON: {e}", "index": None}))
        return
    sys.stdout.write(encode(handle(req)))


if __name__ == "__main__":
    main()

"""Build and load the frozen pjm_beta_v1 artifact and the records data snapshot.

All fitting happens here, once. forecast_project() only loads what this module wrote.

    python -m engine.artifact            # (run from research/pjm_quarterly) builds snapshot + artifact
"""

import json
import pickle
import platform
import subprocess
import sys
from datetime import datetime, timezone
from functools import lru_cache

import numpy as np
import pandas as pd

from engine.common import ARTIFACTS, ENGINE_DIR, RESEARCH_DIR, ROOT, SNAPSHOTS, dumps, sha256_file
from engine import registry, support

from pjmq import final_model                                             # noqa: E402
from pjmq import model_v2                                                # noqa: E402
from pjmq.features import tech_group                                     # noqa: E402
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor  # noqa: E402
from pjmq.model import STAGES, outcome_index                             # noqa: E402

MODEL_VERSION = "pjm_beta_v1"
DATA_VERSION = "pjm_lbnl_thru2025_v1"
DATA_ASOF = "2025Q4"
VARIANTS = [("base", "lag"), ("base", "observed"), ("base", "mid"), ("redated", "observed"), ("redated", "lag"), ("redated", "mid")]
CENTRAL = ("base", "lag")
TRAIN = ("2005Q1", DATA_ASOF)
COHORT_COLLAPSE = {"cohort": {"2021+": "2016-20"}}
DEADLINE_QUARTERS = ["2024Q4", "2025Q1"]
ENVIRONMENTS = {
    "long_run": "Trained intercepts, no shift (default)",
    "recent_processing": "Intercepts matched to 2023Q3-2025Q4 counts, excluding deadline quarters 2024Q4 and 2025Q1",
    "baseline_2015_19": "Intercepts matched to 2015-2019 counts",
}
APPROVED_REF = {"mw_ahead_gw": 67.6, "n_ahead": 504}
SOURCE_PKLS = {"variants10.pkl": RESEARCH_DIR / "outputs" / "variants10.pkl", "cache.pkl": RESEARCH_DIR / "outputs" / "cache.pkl"}

CONFIG = {
    "model_version": MODEL_VERSION,
    "model_specification": "production pjmq ridge competing-risks MNL per stage (lambda 3), production features and simulator; "
                           "cohort 2021+ merged into 2016-20 at fit time",
    "training_start": TRAIN[0], "training_end": TRAIN[1], "data_asof": DATA_ASOF,
    "ia_data_method": "central base/lag; band = min-max over 6 plausible variants (observed/lag/mid x base/redated)",
    "legacy_record_method": "base (2025 dates) central; redated TC2 legacy records inside the band; TC2 flagged legacy_dating_sensitive",
    "cohort_method": "merged-cohort fit; entrants 2021+ classified UNPROCESSED_COHORT (scenario outlook only)",
    "queue_position_policy": "fixed reference ref_pos_v1 for every profile; reported positions never used centrally",
    "environment_default": "long_run", "scenarios": list(ENVIRONMENTS),
    "probability_display_cap": 0.40, "probability_upper_range_flag_at": 0.20,
    "ia_timing": {"conditioning_quarters": 12, "quantiles": [0.1, 0.5, 0.9], "show_if_p_ia_3y_at_least": 0.05,
                  "validated_coverage": "89-91% of realized IAs within the nominal 80% range (scratch validation, 2026-11-23)"},
    "operation_timing": {"conditioning_quarters": 12, "show_if_p_op_3y_at_least": 0.10},
    "operation_bands": [[0.05, "under 5%"], [0.15, "5-15%"], [0.30, "15-30%"], [1.01, "30%+"]],
    "peer_rules": {"min_projects": 50, "min_events": 15, "min_quarters_in_stage": 4, "studies_entry_years": [2015, 2019],
                   "grouping": "model tech group x size band (<=50, 50-150, >150 MW), fallback tech group"},
    "weak_technologies": {"Gas/fossil": "Gas IA ranking was weak in validation (3-year AUC about 0.58, BSS negative).",
                          "Hybrid": "Hybrid IA probabilities were over-predicted in validation (about 2-3x).",
                          "Wind": "Wind IA calibration was weak in validation (3-year BSS negative).",
                          "Other": "Other technologies are heterogeneous; IA calibration was weak in validation."},
    "staleness_rules": {"normal_max": 1, "warning_max": 3,
                        "rationale": "share of active projects changing state within k quarters (2015-2023 origins): "
                                     "7% (1q), 15% (2q), 21% (3q), 29% (4q); 40% within 4q in the deadline era"},
    "withdrawal": "internal competing risk only; never output",
    "horizon_quarters": 12,
}


# --- snapshot ---------------------------------------------------------------------------------------

def _load_variants():
    return pickle.load(open(SOURCE_PKLS["variants10.pkl"], "rb"))


def build_snapshot(V):
    """records.csv: one row per kept PJM project, observed + FERC IA dates (no imputation)."""
    pr = V[("base", "observed")]["projects"]
    pr = pr[pr.drop_reason.isna()].copy()
    red = V[("redated", "observed")]["projects"].set_index("project_key")
    red_entry = red.loc[pr.project_key, "entry_q"].astype(str).to_numpy()
    rec = pd.DataFrame({
        "project_key": pr.project_key, "q_id": pr.q_id.astype(str), "type_clean": pr.type_clean.astype(str),
        "mw": pr.mw_1.astype(float), "service": pr.service.astype(str), "state": pr.state.astype(str),
        "utility": pr.utility.astype(str), "county": pr.county.astype(str), "q_status": pr.q_status.astype(str),
        "IA_phase_clean": pr.IA_phase_clean.astype(str), "entry_q": pr.entry_q.astype(str),
        "ia_q": pr.ia_q_panel.map(lambda x: str(x) if pd.notna(x) else ""),
        "end_q": pr.end_q.astype(str), "final_event": pr.final_event.astype(str), "data_asof": DATA_ASOF,
    })
    rec["legacy_redated_entry_q"] = np.where(red_entry != rec.entry_q.to_numpy(), red_entry, "")
    rec = rec.sort_values("project_key").reset_index(drop=True)
    d = SNAPSHOTS / DATA_VERSION
    d.mkdir(parents=True, exist_ok=True)
    rec.to_csv(d / "records.csv", index=False, lineterminator="\n")
    files = {"records.csv": sha256_file(d / "records.csv")}
    man = {"data_version": DATA_VERSION, "data_asof": DATA_ASOF, "n_records": len(rec),
           "n_active": int((rec.final_event == "censored").sum()),
           "source": "LBNL Queued Up (thru 2025) via research/pjm_quarterly cache.pkl / variants10.pkl, "
                     "IA dates observed + FERC patch (data/pjm_ia_patch.csv); no imputation",
           "source_hashes": {k: sha256_file(v) for k, v in SOURCE_PKLS.items()}, "files": files,
           "licence_note": "Project-level LBNL derivative: never commit or publish."}
    (d / "manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
    return man


def load_records(data_version=DATA_VERSION):
    d = SNAPSHOTS / data_version
    return pd.read_csv(d / "records.csv", dtype=str, keep_default_na=False).assign(mw=lambda x: x.mw.astype(float))


# --- artifact ---------------------------------------------------------------------------------------

def _vkey(v):
    return f"{v[0]}_{v[1]}"


def _peer_table(P, stage):
    S = P[P.stage == stage]
    first = S.groupby("project_key").head(1).set_index("project_key")
    last = S.groupby("project_key").tail(1).set_index("project_key")
    t = pd.DataFrame({"tech": tech_group(first.type_clean), "mw": first.mw, "q_year": first.q_year,
                      "dur": last.loc[first.index, "age_state"], "outcome": last.loc[first.index, "outcome"]})
    t["band"] = pd.cut(t.mw, support.SIZE_EDGES, labels=support.SIZE_LABELS).astype(str)
    return t.sort_values(["tech", "band", "q_year", "mw", "dur", "outcome"]).reset_index(drop=True)


def _shifts(fits, P):
    def sh(sel):
        out = {}
        for st, f in fits.items():
            r = sel(P[P.stage == st])
            d, clipped = intercept_shift(linear_predictor(f, r), outcome_index(r, st).to_numpy())
            if clipped:
                raise RuntimeError(f"environment shift clipped for {st}")
            out[st] = [float(x) for x in d]
        return out
    return {"long_run": {st: [0.0] * (len(STAGES[st]["names"]) - 1) for st in fits},
            "recent_processing": sh(lambda S: S[(S.cal_q >= "2023Q3") & ~S.cal_q.isin(DEADLINE_QUARTERS)]),
            "baseline_2015_19": sh(lambda S: S[S.cal_year.between(2015, 2019)])}


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception as e:  # pragma: no cover
        return f"unavailable: {e}"


def build_artifact(V=None):
    V = V or _load_variants()
    snap = build_snapshot(V)
    d = ARTIFACTS / MODEL_VERSION
    d.mkdir(parents=True, exist_ok=True)
    shifts = {}
    for v in VARIANTS:
        P = V[v]["panel"]
        fits = {st: fit_stage_ridge(P, st, TRAIN, lam=final_model.LAM, collapse=COHORT_COLLAPSE) for st in STAGES}
        bad = [st for st, f in fits.items() if not f["converged"]]
        if bad:
            raise RuntimeError(f"{v}: no convergence for {bad}")
        with open(d / f"fits_{_vkey(v)}.pkl", "wb") as fh:
            pickle.dump(fits, fh, protocol=4)
        shifts[_vkey(v)] = _shifts(fits, P)
        for st in STAGES:
            _peer_table(P, st).to_csv(d / f"peers_{_vkey(v)}_{st}.csv", index=False, lineterminator="\n")
        print(f"  fitted {v}: " + "; ".join(f"{st} n={f['n']} collapse={f['collapse']}" for st, f in fits.items()), flush=True)
    (d / "environment_shifts.json").write_text(json.dumps(shifts, indent=2, sort_keys=True) + "\n")

    # ref_pos_v1: pooled 2015-19 studies-stage rows, base/observed panel (observed + FERC dates)
    P0 = V[("base", "observed")]["panel"]
    S = P0[(P0.stage == "studies") & P0.cal_year.between(2015, 2019)]
    ref = {"name": "ref_pos_v1", "definition": "median of mw_ahead and n_ahead over studies-stage project-quarters 2015-2019 "
                                               "(base/observed panel)",
           "mw_ahead": float(S.mw_ahead.median()), "n_ahead": int(S.n_ahead.median()),
           "sensitivity_p25": {"mw_ahead": float(S.mw_ahead.quantile(.25)), "n_ahead": int(S.n_ahead.quantile(.25))},
           "sensitivity_p75": {"mw_ahead": float(S.mw_ahead.quantile(.75)), "n_ahead": int(S.n_ahead.quantile(.75))},
           "n_rows": int(len(S)), "interpretation": "Holding queue position constant at typical 2015-19 studies-stage congestion"}
    assert round(ref["mw_ahead"] / 1000, 1) == APPROVED_REF["mw_ahead_gw"] and ref["n_ahead"] == APPROVED_REF["n_ahead"], ref
    (d / "ref_pos_v1.json").write_text(json.dumps(ref, indent=2, sort_keys=True) + "\n")

    first = P0.groupby("project_key").head(1).copy()
    first["tech"] = tech_group(first.type_clean)
    first["svc"] = first.service.where(first.service.isin(["NRIS", "ERIS"]), "unknown")
    first["got_ia"] = first.project_key.isin(set(P0.loc[P0.outcome == 2, "project_key"]))
    (d / "support_thresholds.json").write_text(json.dumps(support.build_thresholds(first), indent=2, sort_keys=True) + "\n")
    (d / "deadline_registry.json").write_text(json.dumps(registry.REGISTRY, indent=2, sort_keys=True) + "\n")
    (d / "config.json").write_text(json.dumps(CONFIG, indent=2, sort_keys=True) + "\n")

    import scipy, statsmodels
    files = sorted(p.name for p in d.iterdir() if p.is_file() and p.name != "manifest.json")
    manifest = {
        "model_version": MODEL_VERSION, **{k: CONFIG[k] for k in ["model_specification", "training_start", "training_end",
                                                                  "ia_data_method", "legacy_record_method", "cohort_method",
                                                                  "environment_default", "queue_position_policy"]},
        "forecast_origin_default": DATA_ASOF, "data_version": DATA_VERSION, "data_asof": DATA_ASOF,
        "data_snapshot_hash": snap["files"]["records.csv"], "source_data_hashes": snap["source_hashes"],
        "variants": [_vkey(v) for v in VARIANTS], "central_variant": _vkey(CENTRAL),
        "ref_pos_v1": {"mw_ahead": ref["mw_ahead"], "n_ahead": ref["n_ahead"]},
        "deadline_registry_version": registry.REGISTRY_VERSION,
        "dependencies": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
                         "statsmodels": statsmodels.__version__, "scipy": scipy.__version__},
        "dependency_note": "model/requirements.txt pins pandas 2.3.3 / statsmodels 0.14.6; this artifact was built with the versions above",
        "code_commit": _git("rev-parse", "HEAD"),
        "code_commit_note": "engine/ is untracked research code; code_files hashes identify the exact sources",
        "code_files": {str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
                       for p in sorted(list(ENGINE_DIR.glob("*.py")) + list((ROOT / "model" / "pjmq").glob("*.py")))},
        "files": {f: sha256_file(d / f) for f in files},
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (d / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


# --- loading ------------------------------------------------------------------------------------------

# --- pjm_beta_v2 (Ticket 7: final waste-estimator model, pjmq.model_v2) ----------------------------------------

MODEL_VERSION_V2 = "pjm_beta_v2"
CENTRAL_V2 = ("base", "observed")
ENVIRONMENTS_V2 = {"default": "Long-run (trained) intercepts; historical post-IA COD pace; observed 2021+ post-IA withdrawal"}
WARNINGS_CSV = RESEARCH_DIR / "outputs" / "warnings_v2.csv"
MAX_HORIZON_V2 = 40

CONFIG_V2 = {
    **{k: v for k, v in CONFIG.items() if k not in ("withdrawal",)},
    "model_version": MODEL_VERSION_V2,
    "model_specification": "pjmq.model_v2: ridge competing-risks MNL per stage (lambda 3), production features; in-studies + TC1/TC2 "
                           "group indicators + per-group wave-quarter dummies (fit only, 0 in forecasts) + storage x entry-2016+; "
                           "post-IA + storage x entry-2016+, no wave dummies, no recalibration; no cohort collapse; "
                           "post-IA withdrawal replaced by observed 2021+ signer hazards (output C)",
    "ia_data_method": "central base/observed; the other five IA-date variants (base/lag, base/mid, redated x observed/lag/mid) "
                      "are sensitivity only (band), never central",
    "cohort_method": "no cohort collapse in the fit (2021+ is its own cohort level); 2021+ entrants in studies are still "
                     "marked UNPROCESSED_COHORT by the support check, but in v2 this is a warning, not a block (Ticket 7b): "
                     "they get the model forecast with a 2021+ warning",
    "environment_default": "default", "scenarios": list(ENVIRONMENTS_V2),
    "horizon_quarters": MAX_HORIZON_V2,
    "withdrawal": "output in v2: before IA from the in-studies model (no-wave baseline); after IA from observed 2021+ hazards",
    "output_basis": {
        "ia": {"basis": "validated", "validated_horizon_quarters": 12},
        "withdraw_pre_ia": {"basis": "model, no-wave baseline", "validated_horizon_quarters": 4},
        "withdraw_post_ia": {"basis": "observed 2021+ rates", "validated_horizon_quarters": 12,
                             "note": "Observed over the first 3 years after signing; the year-3 quarterly hazard is held after that."},
        "cod": {"basis": "model, historical pace", "validated_horizon_quarters": 12,
                "note": "Recent projects have been slower to reach COD in their first 1-2 years after IA."},
        "still_waiting": {"basis": "remainder (1 - withdrawals - COD)", "validated_horizon_quarters": 4},
    },
    "validated_horizon_note": "validated_horizon_quarters marks how far each output was checked against held-out outcomes "
                              "(Ticket 7b); quarters past it are flagged beyond_validated. The basis field is unchanged.",
    "unprocessed_cohort_policy": "warn",
    "unprocessed_cohort_warning": "Entered 2021 or later: few of these projects have resolved yet. In recent validation (origins "
                                  "2022Q4-2024Q2) the model under-predicted withdrawal before IA for 2021+ entrants: 0.62x of "
                                  "observed at 1 year and 0.46x at 2 years (wave quarters censored), against 0.96x and 0.77x for all "
                                  "projects in studies. Too few 2021+ entrants have signed an IA to check the IA forecast.",
    "adoption_note": "Ticket 6d V1s adopted with a +0.01 tolerance on the other-technology guard rail (Ticket 7).",
}


CHECKS_7B = RESEARCH_DIR / "outputs" / "ticket7b_checks.json"
PINNED_V2 = {"python": "3.9.6", "pandas": "2.3.3", "numpy": "2.0.2", "statsmodels": "0.14.6", "scipy": "1.13.1"}


def _validated_horizons():
    """Chosen horizons and their source (view, ratio, events) from research/pjm_quarterly/22_ticket7b_checks.py."""
    c = json.loads(CHECKS_7B.read_text())
    h = c["horizons"]
    for k, v in h.items():
        assert v["validated_horizon_quarters"] == CONFIG_V2["output_basis"][k]["validated_horizon_quarters"], (k, v)
    return {"source": "research/pjm_quarterly/outputs/ticket7b_checks.json (22_ticket7b_checks.py)",
            "pass_band": [0.8, 1.25], "min_events": 30, "by_output": h,
            "still_waiting": {"validated_horizon_quarters": 4,
                              "source": "not checked on its own: it is 1 - withdrawals - COD, so it takes the shortest "
                                        "horizon of its parts (withdraw_pre_ia, 4 quarters)"}}


def _warnings_records():
    w = pd.read_csv(WARNINGS_CSV)
    return json.loads(w.to_json(orient="records"))


def build_artifact_v2(V=None):
    """pjm_beta_v2 with artifact.py conventions: six IA-date variants (central base/observed), peers, ref_pos_v1,
    support thresholds, deadline registry, config, observed post-IA hazards, warning table, manifest with hashes."""
    V = V or _load_variants()
    snap = build_snapshot(V)
    d = ARTIFACTS / MODEL_VERSION_V2
    d.mkdir(parents=True, exist_ok=True)
    shifts = {}
    for v in VARIANTS:
        P = model_v2.prepare_panel(V[v]["panel"])
        fits = model_v2.fit(P, TRAIN)
        with open(d / f"fits_{_vkey(v)}.pkl", "wb") as fh:
            pickle.dump(fits, fh, protocol=4)
        shifts[_vkey(v)] = {"default": {st: [0.0] * (len(STAGES[st]["names"]) - 1) for st in fits}}
        for st in STAGES:
            _peer_table(P, st).to_csv(d / f"peers_{_vkey(v)}_{st}.csv", index=False, lineterminator="\n")
        print(f"  fitted v2 {v}: " + "; ".join(f"{st} n={f['n']} extra={len(f['extra'])} collapse={f['collapse']}"
                                             for st, f in fits.items()), flush=True)
    (d / "environment_shifts.json").write_text(json.dumps(shifts, indent=2, sort_keys=True) + "\n")

    P0 = V[("base", "observed")]["panel"]
    S = P0[(P0.stage == "studies") & P0.cal_year.between(2015, 2019)]
    ref = {"name": "ref_pos_v1", "definition": "median of mw_ahead and n_ahead over studies-stage project-quarters 2015-2019 "
                                               "(base/observed panel)",
           "mw_ahead": float(S.mw_ahead.median()), "n_ahead": int(S.n_ahead.median()),
           "sensitivity_p25": {"mw_ahead": float(S.mw_ahead.quantile(.25)), "n_ahead": int(S.n_ahead.quantile(.25))},
           "sensitivity_p75": {"mw_ahead": float(S.mw_ahead.quantile(.75)), "n_ahead": int(S.n_ahead.quantile(.75))},
           "n_rows": int(len(S)), "interpretation": "Holding queue position constant at typical 2015-19 studies-stage congestion"}
    assert round(ref["mw_ahead"] / 1000, 1) == APPROVED_REF["mw_ahead_gw"] and ref["n_ahead"] == APPROVED_REF["n_ahead"], ref
    (d / "ref_pos_v1.json").write_text(json.dumps(ref, indent=2, sort_keys=True) + "\n")

    first = P0.groupby("project_key").head(1).copy()
    first["tech"] = tech_group(first.type_clean)
    first["svc"] = first.service.where(first.service.isin(["NRIS", "ERIS"]), "unknown")
    first["got_ia"] = first.project_key.isin(set(P0.loc[P0.outcome == 2, "project_key"]))
    (d / "support_thresholds.json").write_text(json.dumps(support.build_thresholds(first), indent=2, sort_keys=True) + "\n")
    (d / "deadline_registry.json").write_text(json.dumps(registry.REGISTRY, indent=2, sort_keys=True) + "\n")
    (d / "config.json").write_text(json.dumps(CONFIG_V2, indent=2, sort_keys=True) + "\n")
    (d / "c_hazards.json").write_text(json.dumps({"source": model_v2.C_SOURCE, "min_signers": model_v2.C_MIN_SIGNERS,
                                                  "rule": "constant quarterly hazard within each year since signing reproducing "
                                                          "the cumulative rate; year-3 hazard after year 3",
                                                  "by_tech": model_v2.c_hazards()}, indent=2, sort_keys=True) + "\n")
    (d / "warnings.json").write_text(json.dumps({"source": "research/pjm_quarterly/outputs/warnings_v2.csv",
                                                 "rows": _warnings_records()}, indent=2, sort_keys=True) + "\n")

    import scipy, statsmodels
    used = {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
            "statsmodels": statsmodels.__version__, "scipy": scipy.__version__}
    if used != PINNED_V2:
        print(f"  WARNING: build environment {used} differs from the v2 pins {PINNED_V2}", flush=True)
    files = sorted(p.name for p in d.iterdir() if p.is_file() and p.name != "manifest.json")
    manifest = {
        "model_version": MODEL_VERSION_V2, **{k: CONFIG_V2[k] for k in ["model_specification", "training_start", "training_end",
                                                                         "ia_data_method", "cohort_method", "environment_default",
                                                                         "queue_position_policy", "adoption_note"]},
        "legacy_record_method": CONFIG["legacy_record_method"],
        "forecast_origin_default": DATA_ASOF, "data_version": DATA_VERSION, "data_asof": DATA_ASOF,
        "data_snapshot_hash": snap["files"]["records.csv"], "source_data_hashes": snap["source_hashes"],
        "variants": [_vkey(v) for v in VARIANTS], "central_variant": _vkey(CENTRAL_V2),
        "sensitivity_variants_note": "Five non-central IA-date variants are sensitivity only (min-max band); all outputs and "
                                     "simulated paths use the central base_observed variant.",
        "scenarios": ["pjm.v2.default"], "horizon_max_quarters": MAX_HORIZON_V2,
        "validated_horizons": _validated_horizons(),
        "unprocessed_cohort_policy": {"v2": "warn (forecast shown with a 2021+ warning)", "v1": "block (scenario outlook only)",
                                      "evidence": "research/pjm_quarterly/outputs/ticket7b_checks.json gate_rows"},
        "ref_pos_v1": {"mw_ahead": ref["mw_ahead"], "n_ahead": ref["n_ahead"]},
        "deadline_registry_version": registry.REGISTRY_VERSION,
        "dependencies": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
                         "statsmodels": statsmodels.__version__, "scipy": scipy.__version__},
        "pinned_versions": PINNED_V2,
        "dependency_note": "pjm_beta_v2 is pinned to the environment it was built and tested in (model/.venv: Python 3.9.6, "
                           "pandas 2.3.3, numpy 2.0.2, statsmodels 0.14.6, scipy 1.13.1). Python 3.13 was not available on the "
                           "build machine, so it was not rebuilt under engine/requirements.txt (Python 3.13.7, pandas 3.0.5, "
                           "statsmodels 0.15.0, numpy 2.3.4, the pins pjm_beta_v1 was validated with).",
        "code_commit": _git("rev-parse", "HEAD"),
        "code_files": {str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
                       for p in sorted(list(ENGINE_DIR.glob("*.py")) + list((ROOT / "model" / "pjmq").glob("*.py")))},
        "files": {f: sha256_file(d / f) for f in files},
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (d / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


# pjm_beta_v2dp (Ticket 13g, engine/v2dp.py) runs the v2 code paths plus its own hooks.
MODEL_VERSION_V2DP = "pjm_beta_v2dp"


def is_v2(A):
    return A["manifest"]["model_version"] in (MODEL_VERSION_V2, MODEL_VERSION_V2DP)


def is_v2dp(A):
    return A["manifest"]["model_version"] == MODEL_VERSION_V2DP


@lru_cache(maxsize=4)
def load_artifact(model_version=MODEL_VERSION, verify=True):
    d = ARTIFACTS / model_version
    man = json.loads((d / "manifest.json").read_text())
    if verify:
        bad = [f for f, h in man["files"].items() if sha256_file(d / f) != h]
        if bad:
            raise RuntimeError(f"artifact files changed since build: {bad}")
    rd = lambda f: json.loads((d / f).read_text())
    A = {"manifest": man, "config": rd("config.json"), "ref_pos": rd("ref_pos_v1.json"), "shifts": rd("environment_shifts.json"),
         "thresholds": rd("support_thresholds.json"), "registry": rd("deadline_registry.json"),
         "manifest_hash": sha256_file(d / "manifest.json"), "fits": {}, "peers": {}}
    for extra in ("c_hazards.json", "warnings.json"):          # v2 only
        if extra in man["files"]:
            A[extra.split(".")[0]] = rd(extra)
    if man["model_version"] == MODEL_VERSION_V2DP:              # Ticket 13g: DP layer + known-status files
        from engine import v2dp
        A["dp"] = v2dp.load_extras(d)
    for v in man["variants"]:
        A["fits"][v] = pickle.load(open(d / f"fits_{v}.pkl", "rb"))
        A["peers"][v] = {st: pd.read_csv(d / f"peers_{v}_{st}.csv") for st in STAGES}
    return A


if __name__ == "__main__":
    m = build_artifact_v2() if "--v2" in sys.argv else build_artifact()
    print(json.dumps({k: m[k] for k in ["model_version", "data_version", "ref_pos_v1", "dependencies", "code_commit"]}, indent=2))

"""Batch exports: forecast_active_queue() writes JSONL + comparison CSV + manifest. Research only.

    python -m engine.export            # (from research/pjm_quarterly) exports the active queue at data_asof
"""

import json
from datetime import datetime, timezone

import pandas as pd

from engine.artifact import DATA_VERSION, load_artifact, load_records
from engine.common import EXPORTS, dumps, sha256_file
from engine.forecast import COMPARE_EXCLUDED, DEFAULT_SCENARIOS, _forecast_many, flat_row
from engine.profile import from_lbnl_record

RESTRICTED_WARNING = ("RESTRICTED CURRENT USE: project states are as observed at {asof}. This is not a {year} current-queue "
                      "forecast; {stale} quarters have passed and roughly 29-40% of active projects typically change state "
                      "in four quarters.")


def active_profiles(data_version=DATA_VERSION, origin=None):
    rec = load_records(data_version)
    origin = origin or rec.data_asof.iloc[0]
    act = rec[rec.final_event == "censored"]
    return [from_lbnl_record(r, origin) for r in act.to_dict("records")]


def forecast_active_queue(model_version="pjm_beta_v1", data_version=DATA_VERSION, generated_at=None):
    A = load_artifact(model_version)
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    origin = A["manifest"]["data_asof"]
    profiles = active_profiles(data_version, origin)
    recs = _forecast_many(profiles, model_version, origin, DEFAULT_SCENARIOS, generated_at)
    d = EXPORTS / model_version / data_version / origin
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "projects.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for r in recs:
            fh.write(dumps(r) + "\n")
    rows = pd.DataFrame([flat_row(r) for r in recs])
    rows.to_csv(d / "comparison.csv", index=False, lineterminator="\n")
    cur = recs[0]["currency"]
    warning = RESTRICTED_WARNING.format(asof=origin, year=cur["generated_quarter"][:4], stale=cur["staleness_quarters"])
    man = {
        "export": "active_queue", "model_version": model_version, "artifact_manifest_sha256": A["manifest_hash"],
        "data_version": data_version, "data_asof": origin, "forecast_origin": origin, "generated_at": generated_at,
        "staleness_quarters": cur["staleness_quarters"], "staleness_status": cur["staleness_status"],
        "current_use_warning": warning if cur["staleness_status"] == "restricted" else None,
        "n_projects": len(recs),
        "by_support_level": rows.support_level.value_counts().to_dict(),
        "by_confidence": rows.confidence.value_counts().to_dict(),
        "by_stage": rows.stage.value_counts().to_dict(),
        "by_ia_status": rows.ia_status.value_counts().to_dict(),
        "excluded_metrics": COMPARE_EXCLUDED,
        "files": {f: sha256_file(d / f) for f in ["projects.jsonl", "comparison.csv"]},
        "licence_note": "Project-level LBNL derivative: never commit or publish.",
    }
    (d / "manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
    return man, d


if __name__ == "__main__":
    m, d = forecast_active_queue()
    print(d)
    print(json.dumps(m, indent=2))

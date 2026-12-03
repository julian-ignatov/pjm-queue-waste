"""Queue screen data: expected outcomes for PJM's active queue under pjm_beta_v2dp (Ticket 20).

Runs the engine in process over every active 2025Q4 record, on the same path as api.outcomes / Ticket 16
(engine.profile.from_lbnl_record -> engine.forecast._forecast_many), and writes:

  web/data/queue_overview_v2dp.json   aggregates only (counts, GW, sums of probabilities) + provenance. Committable.
  web/data/project_tags_v2dp.json     per-project picker tags (queue ID -> closed queue / not supported / 2026Q3
                                      status / group). LBNL-derived project rows: git-ignored, never committed.

No model math lives here: every number is a sum of the engine's per-project outputs
(outcomes.quarters[k], outcomes.next_dp, project.mw).

Run from the repo root with the pinned env (about 25 s):
  model/.venv/bin/python research/export_queue_overview_v2dp.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ["PJM_ENGINE_MODEL"] = "pjm_beta_v2dp"         # must be set before engine.api is imported
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "pjm_quarterly"))

from engine.artifact import MODEL_VERSION_V2DP, load_artifact, load_records  # noqa: E402
from engine.forecast import _forecast_many  # noqa: E402
from engine.profile import from_lbnl_record  # noqa: E402

OUT = ROOT / "web" / "data"
HORIZONS = (4, 8, 12)
KEYS = ("ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting")
GROUPS = [("TC1", "TC1"), ("TC2 non-RRI", "TC2 (non-RRI)"), ("TC2 RRI", "TC2 RRI"), ("non-cycle", "Non-cycle IA holders")]


def gw(mw):
    return round(float(mw) / 1000.0, 3)


def r1(x):
    return round(float(x), 1)


def outcome_block(recs):
    """Expected number of projects and GW for each outcome at 1/2/3 years (cumulative from the origin)."""
    out = []
    for h in HORIZONS:
        row = {"quarters": h, "years": h // 4, "quarter": recs[0]["outcomes"]["quarters"][h - 1]["quarter"] if recs else None}
        for k in KEYS:
            n = sum(r["outcomes"]["quarters"][h - 1][k] for r in recs)
            mw = sum(r["outcomes"]["quarters"][h - 1][k] * r["project"]["mw"] for r in recs)
            row[k] = {"n": r1(n), "gw": gw(mw)}
        row["beyond_validated"] = sorted({b for r in recs for b in r["outcomes"]["quarters"][h - 1].get("beyond_validated", [])})
        out.append(row)
    return out


def main():
    t0 = time.time()
    mv = MODEL_VERSION_V2DP
    A = load_artifact(mv)
    man = A["manifest"]
    origin = man["data_asof"]
    rec = load_records(man["data_version"])
    act = rec[rec.final_event == "censored"]
    profiles = [from_lbnl_record(r, origin) for r in act.to_dict("records")]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    recs = _forecast_many(profiles, mv, origin, None, generated_at)

    served, closed, unsupported, other = [], [], [], []
    tags = {}
    for r in recs:
        o = r.get("outcomes") or {}
        p = r["project"]
        if o.get("population_flag") == "closed_queue":
            closed.append(r)
            tag = "closed_queue"
        elif o.get("available"):
            served.append(r)
            ks = str(o.get("known_status_2026q3") or "")
            tag = "withdrawn_2026q3" if ks.startswith("withdrawn") else "in_service_2026q3" if ks.startswith("in service") else "forecast"
        elif r["support"]["level"] == "OUT_OF_SUPPORT":
            unsupported.append(r)
            tag = "not_supported"
        else:
            other.append(r)
            tag = "not_forecast"
        tags[p["queue_id"]] = {"tag": tag, "cycle_group": o.get("cycle_group"), "rri": bool(o.get("rri")),
                               "stage": p["current_stage"],
                               "reason": "; ".join(r["support"]["reasons"]) if tag == "not_supported" else None}

    def pop(rs):
        return {"n": len(rs), "gw": gw(sum(r["project"]["mw"] for r in rs))}

    known_wd = [r for r in served if tags[r["project"]["queue_id"]]["tag"] == "withdrawn_2026q3"]
    known_cod = [r for r in served if tags[r["project"]["queue_id"]]["tag"] == "in_service_2026q3"]

    groups = []
    for key, label in GROUPS:
        g = [r for r in served if r["outcomes"]["cycle_group"] == key]
        stages = {}
        for r in g:
            stages[r["project"]["current_stage"]] = stages.get(r["project"]["current_stage"], 0) + 1
        if key == "non-cycle" and stages.get("studies"):
            label = "Non-cycle"                               # keep the label honest if any are still in studies
        groups.append({"key": key, "label": label, **pop(g), "by_stage": stages, "outcomes": outcome_block(g)})

    # next decision point: TC2 DP3 (engine next_dp; p_withdraw_at_dp is unconditional = p_exposed x DP share)
    ndp = {}
    for r in served:
        d = r["outcomes"].get("next_dp")
        if not d:
            continue
        g = r["outcomes"]["cycle_group"]
        e = ndp.setdefault((d["name"], d["quarter"], g), {"name": d["name"], "quarter": d["quarter"], "cycle_group": g,
                                                          "withdrawal_share": d["withdrawal_share"], "projects": 0,
                                                          "exposed": 0.0, "exposed_gw": 0.0, "withdrawals": 0.0, "withdrawals_gw": 0.0})
        e["projects"] += 1
        e["exposed"] += d["p_exposed"]
        e["exposed_gw"] += d["p_exposed"] * r["project"]["mw"] / 1000
        e["withdrawals"] += d["p_withdraw_at_dp"]
        e["withdrawals_gw"] += d["p_withdraw_at_dp"] * r["project"]["mw"] / 1000
    next_dp = []
    for e in sorted(ndp.values(), key=lambda x: (x["quarter"], x["cycle_group"])):
        next_dp.append({**e, "exposed": r1(e["exposed"]), "withdrawals": r1(e["withdrawals"]),
                        "exposed_gw": round(e["exposed_gw"], 3), "withdrawals_gw": round(e["withdrawals_gw"], 3),
                        "withdrawal_share": round(e["withdrawal_share"], 4)})

    overview = {
        "about": "Expected outcomes for PJM's active queue under pjm_beta_v2dp. Aggregates of the engine's per-project "
                 "outputs (outcomes.quarters, next_dp); expected counts are sums of probabilities. No project rows.",
        "provenance": {"model_version": man["model_version"], "data_version": man["data_version"],
                       "artifact_manifest_sha256": A["manifest_hash"], "artifact_built_at": man.get("built_at"),
                       "artifact_code_commit": man.get("code_commit"), "forecast_origin": origin,
                       "known_status_as_of": A["config"].get("as_of"), "generated_at": generated_at,
                       "generator": "research/export_queue_overview_v2dp.py"},
        "population": {"active": pop(recs), "forecast": pop(served), "closed_queue": pop(closed),
                       "not_supported": pop(unsupported), "other_not_forecast": pop(other),
                       "known_withdrawn_2026q3": pop(known_wd), "known_in_service_2026q3": pop(known_cod)},
        "outcomes": outcome_block(served),
        "groups": groups,
        "next_dp": next_dp,
        "warnings": [w["text"] for w in A["dp"]["warnings"]],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "queue_overview_v2dp.json").write_text(json.dumps(overview, indent=1) + "\n")
    (OUT / "project_tags_v2dp.json").write_text(json.dumps(
        {"note": "LBNL-derived per-project tags for the demo picker. Git-ignored; regenerate with "
                 "research/export_queue_overview_v2dp.py.", "model_version": man["model_version"],
         "forecast_origin": origin, "generated_at": generated_at, "projects": tags}) + "\n")

    print(f"{len(recs)} active records -> {len(served)} forecast, {len(closed)} closed queue, {len(unsupported)} not supported, "
          f"{len(other)} other ({time.time() - t0:.1f} s)")
    for row in overview["outcomes"]:
        print(f"  {row['quarters']:>2}q " + "  ".join(f"{k} {row[k]['n']:.1f}" for k in KEYS))
    for g in groups:
        print(f"  {g['label']:<22} n={g['n']:<4} {g['gw']:.2f} GW stages={g['by_stage']}")
    for e in next_dp:
        print(f"  next DP {e['name']} {e['quarter']} [{e['cycle_group']}]: {e['projects']} projects, exposed {e['exposed']}, "
              f"withdrawals {e['withdrawals']}")


if __name__ == "__main__":
    main()

"""Historical replay for Simulation V1.   py -m engine.sim_replay   (from research/pjm_quarterly)

Re-runs the simulation at historical validation origins (the Q4 origins of 04_validation_snapshots.py) on projects that
were active then, and shows that the Monte Carlo probabilities reconcile with the deterministic engine at those origins.
Historical validation is therefore inherited from the deterministic model. The simulation adds no predictive skill:
it re-expresses the same probabilities as distributions of paths.

Note: pjm_beta_v1 is fit on 2005Q1-2025Q4, so the realized-vs-predicted columns are in-sample context, not a new
out-of-sample validation. Writes outputs/engine/sim_replay.json.
"""

import json
import random

import numpy as np

from engine import simulate as S
from engine.artifact import load_records
from engine.common import OUT, q
from engine.profile import from_lbnl_record

ORIGINS = ["2013Q4", "2015Q4", "2017Q4", "2019Q4", "2021Q4", "2023Q4"]
PER_ORIGIN = 80
GEN = "2026-11-23T00:00:00Z"

rec = load_records()
out = {}
for o in ORIGINS:
    O = q(o)
    rows = [r for r in rec.to_dict("records")
            if r["entry_q"] and q(r["entry_q"]) <= O and (r["final_event"] == "censored" or q(r["end_q"]) > O)]
    random.Random(int(o[:4])).shuffle(rows)
    profiles, realized = [], {}
    for r in rows:
        if len(profiles) >= PER_ORIGIN:
            break
        try:
            p = from_lbnl_record(r, O)
        except ValueError:
            continue
        p.label = r["project_key"]
        profiles.append(p)
        ia = q(r["ia_q"]) if r["ia_q"] else None
        realized[p.label] = bool(ia is not None and O < ia <= O + 12)
    res = S.simulate_projects(profiles, n_paths=10_000, seed=2026, forecast_origin=o, generated_at=GEN, include_internal=True)
    sims = [(pr, it) for pr, it in zip(res["projects"], res["_internal"]) if pr.get("simulated") and pr.get("ia")]
    zs = [m["diff_in_se"] for pr in res["projects"] if pr.get("parity") for m in pr["parity"]["metrics"].values()]
    det3 = [float(it["det_ia"][11]) for _, it in sims]
    sim3 = [pr["ia"]["p_ia"][2]["simulated"] for pr, _ in sims]
    follow = O + 12 <= q("2025Q4")
    real = [realized[pr["label"]] for pr, _ in sims]
    out[o] = {"active_sampled": len(profiles), "simulated": sum(1 for p in res["projects"] if p.get("simulated")),
              "not_simulated": sum(1 for p in res["projects"] if not p.get("simulated")),
              "studies_stage_with_ia_metrics": len(sims), "validation": res["validation"]["status"],
              "parity_max_z": round(max(zs), 3) if zs else None, "parity_mean_abs_z": round(float(np.mean(zs)), 3) if zs else None,
              "mean_p_ia_3y_deterministic": round(float(np.mean(det3)), 4) if det3 else None,
              "mean_p_ia_3y_simulated": round(float(np.mean(sim3)), 4) if sim3 else None,
              "realized_ia_within_12q_share": round(float(np.mean(real)), 4) if (sims and follow) else "follow-up incomplete",
              "modes": {m: sum(1 for p in res["projects"] if p.get("simulation_mode") == m) for m in S.MODE_COPY}}
    print(o, json.dumps(out[o]), flush=True)

ok = all(v["validation"] == "passed" for v in out.values())
(OUT / "sim_replay.json").write_text(json.dumps({"origins": out, "all_reconcile": ok,
                                                 "note": "Same probabilities as the deterministic engine; realized shares are "
                                                         "in-sample context for a model fit through 2025Q4."}, indent=2) + "\n")
print("ALL ORIGINS RECONCILE" if ok else "SOME ORIGINS WITHHELD")

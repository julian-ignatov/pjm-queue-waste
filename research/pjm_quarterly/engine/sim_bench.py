"""Simulation V1 benchmarks.   py -m engine.sim_bench   (from research/pjm_quarterly)

In-process timings split into the deterministic engine (cold = first time these projects are seen; warm = deterministic
runs already computed by Compare, the product flow), transition-table build, path simulation and aggregation, plus
peak traced memory. Writes outputs/engine/sim_bench.json. Service round-trip latency is measured separately with curl.
"""

import json
import time
import tracemalloc

from engine import simulate as S
from engine.artifact import load_artifact
from engine.common import OUT
from engine.profile import from_user_form

load_artifact()
TECH = ["Solar", "Battery", "Wind", "Solar", "Gas"]


def profiles(k, tag):
    out = []
    for i in range(k):
        p = from_user_form(dict(technology=TECH[i], mw=60 + 37 * i + tag, service_type="NRIS", current_stage="studies",
                                queue_entry_quarter="2018Q3", state_as_of="2025Q4"))
        p.label = f"P{i}"
        out.append(p)
    return out


def bench(name, k, scenarios, n, tag):
    ps = profiles(k, tag)
    rows = {}
    for phase in ("cold", "warm"):
        tot = {"deterministic_ms": 0, "table_ms": 0, "simulate_ms": 0, "aggregate_ms": 0, "total_ms": 0}
        tracemalloc.start()
        t0 = time.perf_counter()
        for sc in scenarios:
            r = S.simulate_projects(ps, scenario=sc, n_paths=n, profile_timing=True)
            for key in tot:
                tot[key] += r["timings_ms"][key]
        wall = (time.perf_counter() - t0) * 1e3
        peak = tracemalloc.get_traced_memory()[1] / 2 ** 20
        tracemalloc.stop()
        rows[phase] = {**{k_: round(v, 1) for k_, v in tot.items()}, "wall_ms": round(wall, 1), "peak_traced_mb": round(peak, 1),
                       "validation": r["validation"]["status"]}
    print(name, json.dumps(rows), flush=True)
    return rows


res = {
    "1 project x 10k": bench("1 project x 10k", 1, ["pjm.long_run@v1"], 10_000, 1),
    "5 projects x 10k": bench("5 projects x 10k", 5, ["pjm.long_run@v1"], 10_000, 2),
    "5 projects x 3 scenarios x 10k": bench("5 projects x 3 scenarios x 10k", 5, list(S.SCENARIOS), 10_000, 3),
    "5 projects x 50k": bench("5 projects x 50k", 5, ["pjm.long_run@v1"], 50_000, 4),
}
(OUT / "sim_bench.json").write_text(json.dumps(res, indent=2) + "\n")

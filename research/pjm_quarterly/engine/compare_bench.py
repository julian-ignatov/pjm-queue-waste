"""Deterministic Compare benchmark: reference path vs fast path.   py -m engine.compare_bench

Each (path, size) runs in its own fresh process so "cold" really is the first comparison after the artifact load.
Reports wall time and CPU time (untraced pass) and peak traced memory (separate traced pass) for: cold first comparison, a new set of profiles, the same request
repeated, and a duplicated project with one changed field. Writes outputs/engine/compare_bench.json.
"""

import json
import os
import subprocess
import sys
import time
import tracemalloc

CHILD = r'''
import json, os, sys, time, tracemalloc
from engine.artifact import load_artifact
from engine.profile import from_user_form
from engine import forecast as F
F.USE_REFERENCE = os.environ["MODE"] == "reference"
k = int(os.environ["K"])
TECH = ["Solar", "Battery", "Wind", "Gas", "Solar+Battery"]
def profs(tag, k=k):
    out = []
    for i in range(k):
        p = from_user_form(dict(technology=TECH[i], mw=40 + 29 * i + tag, service_type="NRIS", current_stage="studies",
                                queue_entry_quarter="2018Q3", state_as_of="2025Q4"))
        p.label = f"P{i}"; out.append(p)
    return out
t = time.perf_counter(); load_artifact(); load_s = time.perf_counter() - t
def meas(ps):
    w = time.perf_counter(); c = time.process_time()        # timing pass (no tracing: tracemalloc slows pandas ~2-3x)
    F.forecast_projects(ps, generated_at="2026-11-24T00:00:00Z")
    out = {"wall_ms": round((time.perf_counter() - w) * 1e3, 1), "cpu_ms": round((time.process_time() - c) * 1e3, 1)}
    tracemalloc.start()                                     # separate memory pass on the same input
    F.forecast_projects(ps, generated_at="2026-11-24T00:00:00Z")
    out["peak_traced_mb"] = round(tracemalloc.get_traced_memory()[1] / 2**20, 2)
    tracemalloc.stop(); return out
res = {"artifact_load_s": round(load_s, 2)}
res["cold_first"] = meas(profs(0.5))
res["new_profiles"] = meas(profs(1.5))
same = profs(2.5); meas(same); res["repeated"] = meas(same)
a = profs(3.5, 1)[0]; b = profs(3.5, 1)[0]; b.mw = a.mw + 25; b.label = "P1"
res["duplicate_one_field_changed"] = meas([a, b])
print(json.dumps(res))
'''

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = {}
for k in (1, 2, 5):
    for mode in ("reference", "fast"):
        env = {**os.environ, "MODE": mode, "K": str(k)}
        r = subprocess.run([sys.executable, "-c", CHILD], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        out[f"{k} project{'s' if k > 1 else ''} / {mode}"] = json.loads(r.stdout.strip().splitlines()[-1])
        print(k, mode, out[f"{k} project{'s' if k > 1 else ''} / {mode}"], flush=True)
from engine.common import OUT   # noqa: E402
(OUT / "compare_bench.json").write_text(json.dumps(out, indent=2) + "\n")

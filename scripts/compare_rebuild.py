"""After scripts/reproduce.sh rebuilt everything: compare the rebuilt files with the committed ones (Ticket 29).

    .venv/bin/python scripts/compare_rebuild.py            # report; exit 1 if any consumed file really differs
    .venv/bin/python scripts/compare_rebuild.py --restore  # also restore the committed bytes afterwards

"Consumed" files are the ones the engine, the site or the tests read. Each must be byte-identical to the committed
version, or equal in content when only build metadata differs:
  * JSON / JSONL: equal after dropping build metadata keys (timestamps, commit, code hashes and hashes of rebuilt
    manifests; see VOLATILE), and hashes of inputs that are themselves judged equal. The artifact manifests carry these, so a rebuild never
    reproduces them byte for byte.
  * pickle / parquet / CSV: equal as data (DataFrame.equals / exact values) when the bytes differ.
--restore then puts the committed bytes back for every changed tracked file under the rebuilt folders (consumed files
that passed, plus reports and logs), so the Monte Carlo seeds (derived from the manifest SHA-256) stay those of the
committed artifacts. A consumed file that really differs is never restored: the script fails and leaves it in place.
"""
import argparse
import hashlib
import io
import json
import pickle
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RQ = "research/pjm_quarterly/outputs"
ENG = f"{RQ}/engine"
CONSUMED_DIRS = [f"{ENG}/artifacts/pjm_beta_v1", f"{ENG}/artifacts/pjm_beta_v2", f"{ENG}/artifacts/pjm_beta_v2dp",
                 f"{ENG}/data/pjm_lbnl_thru2025_v1", f"{ENG}/data/pjm_v2q_tc1patch_thru2025_v2",
                 f"{ENG}/exports/pjm_beta_v1/pjm_lbnl_thru2025_v1/2025Q4"]
CONSUMED_FILES = [f"{RQ}/cache.pkl", f"{RQ}/panel_ext2026q3.parquet", f"{RQ}/panel_ext2026q3_projects.parquet",
                  f"{RQ}/ticket7b_checks.json",
                  "out/dp/panel_pjm_v2q.parquet", "out/dp/projects_pjm_v2q.pkl", "out/dp/dp_production.json",
                  "out/dp/dp_schedule.json", "out/dp/population.json", "out/dp/ticket13g_tc1_ia_patch.csv",
                  "out/dp/ticket13h_ia_undated_patch.csv", "out/dp/ticket13h_project_status.csv",
                  "out/dp/ticket13h_dp_warnings.json", "out/dp/ticket13h_forecast_2025q4.csv",
                  "out/dp/ticket13c_events_2025q4.csv",
                  "data/realized_waste.json", "data/drivers.json", "data/estimator_lookup.json", "data/forecast.json",
                  "web/data/queue_overview_v2dp.json"]
REBUILT_DIRS = ["research/pjm_quarterly/outputs", "out/dp", "data", "web/data"]
# build metadata: timestamps, the commit and code hashes, and hashes of rebuilt manifests (which differ because they
# carry these timestamps). Every other key, every number in particular, must be equal.
VOLATILE = {"built_at", "generated_at", "code_commit", "code_files", "generated_at_utc", "runtime_s", "seconds",
            "artifact_built_at", "artifact_code_commit", "artifact_manifest_sha256", "manifest_sha256", "output_sha256"}
HASH_KEYS = {"source_hashes", "source_data_hashes", "dp_source_hashes", "data_snapshot_hash", "files"}


def git(*a, text=True):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=text, check=True).stdout


def committed(path):
    return subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, check=True).stdout


def strip(x, drop_hashes):
    if isinstance(x, dict):
        return {k: strip(v, drop_hashes) for k, v in x.items() if k not in VOLATILE and not (drop_hashes and k in HASH_KEYS)}
    if isinstance(x, list):
        return [strip(v, drop_hashes) for v in x]
    return x


def same_frames(a, b):
    if isinstance(a, pd.DataFrame) and isinstance(b, pd.DataFrame):
        return a.equals(b) and list(a.columns) == list(b.columns)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same_frames(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same_frames(x, y) for x, y in zip(a, b))
    try:
        r = a == b
        return bool(r.all()) if hasattr(r, "all") else bool(r)
    except Exception:
        return False


def compare(path, data_equal):
    """-> ('identical' | 'equal content' | 'DIFFERENT', detail)"""
    new = (ROOT / path).read_bytes()
    old = committed(path)
    if new == old:
        return "identical", ""
    suf = Path(path).suffix
    try:
        if suf == ".json":
            a, b = json.loads(new), json.loads(old)
            if strip(a, False) == strip(b, False):
                return "equal content", "build metadata only"
            # input hashes may differ only when the inputs themselves were judged equal in content
            if data_equal and strip(a, True) == strip(b, True):
                return "equal content", "build metadata and hashes of equal-content inputs"
            return "DIFFERENT", "JSON content differs"
        if suf == ".jsonl":
            a = [strip(json.loads(l), False) for l in new.decode().splitlines()]
            b = [strip(json.loads(l), False) for l in old.decode().splitlines()]
            return ("equal content", "JSONL: build metadata only") if a == b else ("DIFFERENT", "JSONL content differs")
        if suf == ".pkl":
            return ("equal content", "pickle bytes differ, data equal") if same_frames(
                pickle.loads(new), pickle.loads(old)) else ("DIFFERENT", "pickled data differs")
        if suf == ".parquet":
            return ("equal content", "parquet bytes differ, data equal") if same_frames(
                pd.read_parquet(io.BytesIO(new)), pd.read_parquet(io.BytesIO(old))) else ("DIFFERENT", "parquet data differs")
        if suf == ".csv":
            a = pd.read_csv(io.BytesIO(new), float_precision="round_trip", dtype=str, keep_default_na=False)
            b = pd.read_csv(io.BytesIO(old), float_precision="round_trip", dtype=str, keep_default_na=False)
            return ("equal content", "CSV bytes differ, values equal") if same_frames(a, b) else ("DIFFERENT", "CSV values differ")
    except Exception as e:  # noqa: BLE001
        return "DIFFERENT", f"could not compare ({type(e).__name__}: {e})"
    return "DIFFERENT", "bytes differ"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--restore", action="store_true")
    a = ap.parse_args()
    tracked = set(git("ls-files").split("\n"))
    consumed = [f for f in CONSUMED_FILES] + sorted(f for f in tracked if any(f.startswith(d + "/") for d in CONSUMED_DIRS))
    missing = [f for f in consumed if f not in tracked]
    if missing:
        sys.exit(f"compare_rebuild: not tracked: {missing}")
    rows, bad = [], []
    non_json = [f for f in consumed if not f.endswith(".json")]
    data_status = {f: compare(f, False) for f in non_json}
    data_equal = all(s != "DIFFERENT" for s, _ in data_status.values())
    for f in consumed:
        s, d = data_status[f] if f in data_status else compare(f, data_equal)
        rows.append((s, f, d))
        if s == "DIFFERENT":
            bad.append(f)
    # variants10.pkl is not tracked (its .xz is): compare its SHA-256 with the committed sidecar
    p = ROOT / RQ / "variants10.pkl"
    want = (ROOT / RQ / "variants10.pkl.sha256").read_text().split()[0]
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got == want:
        rows.append(("identical", f"{RQ}/variants10.pkl", "SHA-256 equals variants10.pkl.sha256"))
    else:
        xz_old = pickle.loads(__import__("lzma").decompress(committed(f"{RQ}/variants10.pkl.xz")))
        eq = same_frames(pickle.loads(p.read_bytes()), xz_old)
        rows.append(("equal content" if eq else "DIFFERENT", f"{RQ}/variants10.pkl", "vs the committed .xz"))
        if not eq:
            bad.append(f"{RQ}/variants10.pkl")
    width = max(len(r[1]) for r in rows)
    order = {"DIFFERENT": 0, "equal content": 1, "identical": 2}
    for s, f, d in sorted(rows, key=lambda r: (order[r[0]], r[1])):
        if s != "identical":
            print(f"  {s:14s} {f:{width}s}  {d}")
    n = {k: sum(r[0] == k for r in rows) for k in order}
    print(f"compare_rebuild: {len(rows)} consumed files: {n['identical']} identical, {n['equal content']} equal content "
          f"(build metadata only), {n['DIFFERENT']} DIFFERENT")
    changed = [l[3:] for l in git("status", "--porcelain", "--", *REBUILT_DIRS).split("\n") if l.startswith(" M ")]
    others = [f for f in changed if f not in consumed]
    if others:
        print(f"compare_rebuild: {len(others)} other tracked files rewritten by the rebuild (reports, logs): "
              + ", ".join(others[:12]) + (" ..." if len(others) > 12 else ""))
    if bad:
        print("compare_rebuild: FAIL: " + ", ".join(bad))
        sys.exit(1)
    if a.restore:
        restore = [f for f in changed if f not in bad]
        if restore:
            git("checkout", "HEAD", "--", *restore)
        print(f"compare_rebuild: restored the committed bytes of {len(restore)} files")
    print("compare_rebuild: PASS")


if __name__ == "__main__":
    main()

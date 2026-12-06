"""Check the active interpreter against Julian's v2 / v2dp pins and, when present, each artifact's manifest.

Read-only: imports packages and reads manifest / data files; never builds, fits or writes anything.
Run with the venv interpreter from the repository root:  .venv-v2dp\\Scripts\\python tools\\v2dp_env\\check_env.py
Exit code 0 = interpreter matches the pins; 1 = a mismatch (listed).
"""
import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "pjm_quarterly"))
sys.path.insert(0, str(ROOT / "model"))

import numpy, pandas, scipy, statsmodels  # noqa: E402,E401
from engine.artifact import PINNED_V2  # noqa: E402  (the pins as Julian's code defines them)
from engine.common import sha256_file as sha256  # noqa: E402  (the same hash load_artifact verifies with)

CRLF, LF = bytes([13, 10]), bytes([10])


def sha256_lf(path):
    """Code-file hash with CRLF normalised to LF: this checkout uses core.autocrlf=true, while the artifact's
    code_files hashes were taken on LF files."""
    return hashlib.sha256(path.read_bytes().replace(CRLF, LF)).hexdigest()


used = {"python": platform.python_version(), "pandas": pandas.__version__, "numpy": numpy.__version__,
        "statsmodels": statsmodels.__version__, "scipy": scipy.__version__}
bad = {k: (used[k], v) for k, v in PINNED_V2.items() if used.get(k) != v}
print("interpreter:", sys.executable)
print("installed:  ", used)
print("PINNED_V2:  ", PINNED_V2)
print("pins:", "MATCH" if not bad else f"MISMATCH {bad}")

art = ROOT / "research" / "pjm_quarterly" / "outputs" / "engine" / "artifacts"
for mv in ("pjm_beta_v2", "pjm_beta_v2dp"):
    m = art / mv / "manifest.json"
    if not m.exists():
        print(f"{mv}: artifact not present ({m.relative_to(ROOT)})")
        continue
    man = json.loads(m.read_text())
    built = man.get("dependencies", {})
    diff = {k: (used.get(k), v) for k, v in built.items() if used.get(k) != v}
    print(f"{mv}: built with {built}; {'same as this interpreter' if not diff else f'differs {diff}'}")
    # files listed in the manifest: present and byte-identical (load_artifact refuses changed files)
    files = man.get("files", {})
    missing = [f for f in files if not (art / mv / f).exists()]
    changed = [f for f, h in files.items() if (art / mv / f).exists() and sha256(art / mv / f) != h]
    print(f"  files: {len(files)} listed, missing {missing or 'none'}, hash-changed {changed or 'none'}")
    # engine / pjmq code the artifact was built with vs this checkout (informational: load_artifact does not check it)
    code = man.get("code_files", {})
    drift = [f for f, h in code.items() if not (ROOT / f).exists() or sha256_lf(ROOT / f) != h]
    print(f"  code_commit {man.get('code_commit', '?')[:12]}; {len(code)} code files, differing here: {drift or 'none'}")
    if mv == "pjm_beta_v2dp":
        snap = ROOT / "research" / "pjm_quarterly" / "outputs" / "engine" / "data" / man["data_version"] / "records.csv"
        ok = snap.exists() and sha256(snap) == man.get("data_snapshot_hash")
        print(f"  snapshot {man['data_version']}/records.csv: {'present, hash matches' if ok else 'MISSING or hash differs'}")
sys.exit(1 if bad else 0)

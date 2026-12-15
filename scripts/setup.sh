#!/bin/bash
# One-time setup from a fresh clone (macOS / Linux):
#   1. .venv at the repo root from requirements-lock.txt (Python 3.9.x; 3.9.6 is the tested version, .python-version)
#   2. research/pjm_quarterly/outputs/variants10.pkl from the committed variants10.pkl.xz (checked against its SHA-256)
#   3. npm ci in web/ (Node 20, .nvmrc)
#   4. checks that every committed engine artifact loads and matches its manifest hashes
#
#   scripts/setup.sh                    # uses python3.9 (or python3) from PATH
#   PYTHON=/path/to/python3.9 scripts/setup.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
die() { echo "setup: $*" >&2; exit 1; }
WANT_PY="$(cat .python-version)"
WANT_NODE="$(cat .nvmrc)"

# --- Python 3.9.x ---
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.9 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
  done
fi
[ -n "$PY" ] || die "Python $WANT_PY not found. Install Python 3.9 (3.9.6 tested) and/or set PYTHON=/path/to/python3.9."
VER="$("$PY" -c 'import platform; print(platform.python_version())')"
case "$VER" in
  3.9.*) ;;
  *) die "Python 3.9.x required (3.9.6 tested; see .python-version), found $VER at $PY. Set PYTHON=/path/to/python3.9." ;;
esac
[ "$VER" = "$WANT_PY" ] || echo "setup: warning: Python $VER (tested: $WANT_PY); the reference checks may differ in the last digit."

# --- Node ---
command -v node >/dev/null 2>&1 || die "Node.js not found. Install Node $WANT_NODE (see .nvmrc)."
command -v npm >/dev/null 2>&1 || die "npm not found (it ships with Node.js)."
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" = "$WANT_NODE" ] || echo "setup: warning: Node $(node -v) (tested: $WANT_NODE.x, .nvmrc)."

# --- .venv ---
if [ -x .venv/bin/python ] && [ "$(.venv/bin/python -c 'import platform; print(platform.python_version())')" != "$VER" ]; then
  echo "setup: .venv was made with another Python; recreating it"; rm -rf .venv
fi
[ -x .venv/bin/python ] || "$PY" -m venv .venv
echo "setup: installing requirements-lock.txt into .venv (Python $VER)"
.venv/bin/python -m pip install --quiet --disable-pip-version-check "pip==25.3"
.venv/bin/python -m pip install --quiet --disable-pip-version-check --only-binary=:all: -r requirements-lock.txt

# --- variants10.pkl (committed compressed: 179 MB -> 1.2 MB) ---
.venv/bin/python - <<'PY'
import hashlib, lzma, shutil
from pathlib import Path
d = Path("research/pjm_quarterly/outputs")
want = (d / "variants10.pkl.sha256").read_text().split()[0]
p = d / "variants10.pkl"
def sha(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
if not p.exists() or sha(p) != want:
    with lzma.open(d / "variants10.pkl.xz") as src, open(p, "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
got = sha(p)
if got != want:
    raise SystemExit(f"setup: variants10.pkl SHA-256 {got} != {want}")
print("setup: variants10.pkl OK")
PY

# --- web ---
echo "setup: npm ci in web/"
(cd web && npm ci --no-audit --no-fund --loglevel=error)

# --- artifacts ---
(cd research/pjm_quarterly && "$ROOT/.venv/bin/python" -c '
import sys; sys.path.insert(0, ".")
from engine.artifact import load_artifact
for mv in ("pjm_beta_v1", "pjm_beta_v2", "pjm_beta_v2dp"):
    load_artifact(mv, verify=True)
print("setup: artifacts pjm_beta_v1, pjm_beta_v2, pjm_beta_v2dp load and match their manifests")')
echo "setup: done. Next: scripts/run_demo.sh"

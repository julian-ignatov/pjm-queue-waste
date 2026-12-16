#!/bin/bash
# Start the 3-screen demo (Queue / Project / Cost) on the committed pjm_beta_v2dp artifact. No rebuild.
#
#   scripts/run_demo.sh                              # engine on 127.0.0.1:8765, site on http://localhost:3000
#   ENGINE_PORT=8766 WEB_PORT=3200 scripts/run_demo.sh
#
# Variables it reads (all optional):
#   ENGINE_PORT   engine port, default 8765 (PJM_ENGINE_PORT is accepted too)
#   WEB_PORT      website port, default 3000
# Variables it sets for the engine and the website:
#   PJM_ENGINE_MODEL=pjm_beta_v2dp, PJM_ENGINE_PORT=<ENGINE_PORT>, PJM_PYTHON=<repo>/.venv/bin/python
# The website also reads PJM_ENGINE_URL (default http://127.0.0.1:<PJM_ENGINE_PORT>) and PJM_ENGINE_FALLBACK
# (default on; "off" disables the spawn fallback), see web/src/lib/pjmEngine.ts.
#
# 1. Checks .venv (scripts/setup.sh) and that the v2dp artifact loads and matches its manifest hashes.
# 2. Starts the engine service (research/pjm_quarterly/engine/service.py) with PJM_ENGINE_MODEL=pjm_beta_v2dp.
# 3. Waits for it and confirms it serves pjm_beta_v2dp (engine /meta).
# 4. Starts `next dev` in web/ with PJM_PYTHON, PJM_ENGINE_PORT and the model exported (the CLI fallback and the
#    Cost calculation use the same python and model).
# 5. Confirms /api/compare/meta reports pjm_beta_v2dp, then prints the URL. Ctrl-C stops both processes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
ENGINE_DIR="$ROOT/research/pjm_quarterly"
ENGINE_PORT="${ENGINE_PORT:-${PJM_ENGINE_PORT:-8765}}"
WEB_PORT="${WEB_PORT:-3000}"
MODEL="pjm_beta_v2dp"

die() { echo "run_demo: $*" >&2; exit 1; }

[ -x "$PY" ] || die ".venv not found. Run scripts/setup.sh first."
[ -d "$ROOT/web/node_modules" ] || die "web/node_modules not found. Run scripts/setup.sh first."
command -v npm >/dev/null || die "npm not found."
command -v curl >/dev/null || die "curl not found."
(cd "$ENGINE_DIR" && "$PY" -c "import sys; sys.path.insert(0, '.'); from engine.artifact import load_artifact; load_artifact('$MODEL', verify=True)") \
  || die "the committed $MODEL artifact does not load or does not match its manifest (see the error above)."

if curl -s -o /dev/null "http://127.0.0.1:$ENGINE_PORT/health"; then
  die "something is already listening on :$ENGINE_PORT. Stop it, or set ENGINE_PORT."
fi
if curl -s -o /dev/null "http://127.0.0.1:$WEB_PORT/"; then
  die "something is already listening on :$WEB_PORT. Stop it, or set WEB_PORT."
fi

export PJM_ENGINE_MODEL="$MODEL"
export PJM_PYTHON="$PY"
export PJM_ENGINE_PORT="$ENGINE_PORT"

ENGINE_PID=""
WEB_PID=""
kill_tree() {  # children first (npm -> node -> next workers), then the process itself
  local pid="$1" child
  for child in $(pgrep -P "$pid" 2>/dev/null); do kill_tree "$child"; done
  kill "$pid" 2>/dev/null || true
}
cleanup() {
  trap - INT TERM EXIT
  echo
  echo "run_demo: stopping..."
  if [ -n "$WEB_PID" ]; then kill_tree "$WEB_PID"; fi
  if [ -n "$ENGINE_PID" ]; then kill_tree "$ENGINE_PID"; fi
  wait 2>/dev/null || true
  echo "run_demo: stopped."
}
trap cleanup EXIT
trap "cleanup; exit 0" INT TERM

echo "run_demo: starting the engine service ($MODEL) on :$ENGINE_PORT"
( cd "$ENGINE_DIR" && exec "$PY" engine/service.py ) &
ENGINE_PID=$!

# the service loads every artifact before it listens (a few seconds)
for _ in $(seq 1 120); do
  kill -0 "$ENGINE_PID" 2>/dev/null || die "the engine service exited during startup (see the output above)."
  curl -s -o /dev/null "http://127.0.0.1:$ENGINE_PORT/health" && break
  sleep 0.5
done
ENGINE_MODEL="$(curl -s "http://127.0.0.1:$ENGINE_PORT/meta" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["result"]["model_version"])')"
[ "$ENGINE_MODEL" = "$MODEL" ] || die "engine reports model $ENGINE_MODEL, expected $MODEL."
echo "run_demo: engine OK, model_version=$ENGINE_MODEL"

echo "run_demo: starting next dev on :$WEB_PORT"
( cd "$ROOT/web" && exec npm run dev -- --port "$WEB_PORT" ) &
WEB_PID=$!

SITE_MODEL=""
for _ in $(seq 1 240); do
  kill -0 "$WEB_PID" 2>/dev/null || die "next dev exited during startup (Next allows one dev server per web/ folder)."
  SITE_MODEL="$(curl -s "http://127.0.0.1:$WEB_PORT/api/compare/meta" 2>/dev/null | "$PY" -c 'import json,sys
try: print(json.load(sys.stdin)["result"]["model_version"])
except Exception: pass' 2>/dev/null || true)"
  [ -n "$SITE_MODEL" ] && break
  sleep 0.5
done
[ "$SITE_MODEL" = "$MODEL" ] || die "/api/compare/meta reports '${SITE_MODEL:-nothing}', expected $MODEL."
echo
echo "run_demo: /api/compare/meta reports model_version=$SITE_MODEL"
echo "run_demo: open http://localhost:$WEB_PORT  (Queue -> Project -> Cost). Ctrl-C to stop."
wait "$WEB_PID"

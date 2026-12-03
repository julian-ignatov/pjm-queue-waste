#!/bin/bash
# Start the 3-screen demo (Queue / Project / Cost) on the v2dp model.
#
#   scripts/demo_v2dp.sh            # engine on :8765, site on :3000
#   WEB_PORT=3100 scripts/demo_v2dp.sh
#
# 1. Checks that the pjm_beta_v2dp artifact exists (stops with the build command if not).
# 2. Starts the engine service with PJM_ENGINE_MODEL=pjm_beta_v2dp, using model/.venv's python.
# 3. Waits for it and confirms the site's model is pjm_beta_v2dp (engine /meta).
# 4. Starts `next dev` in web/ with PJM_PYTHON and the flag exported (so the CLI fallback and the financial layer use
#    the same python and model), and AMPLYTICO_LOCAL_RESEARCH=1 (the Cost screen's PV loss needs local research mode).
# 5. Confirms /api/compare/meta reports pjm_beta_v2dp once next is up.
# Ctrl-C stops both processes.
#
# The engine default in research/pjm_quarterly/engine/api.py is NOT changed; the flag is set here only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/model/.venv/bin/python"
ENGINE_DIR="$ROOT/research/pjm_quarterly"
ARTIFACT="$ENGINE_DIR/outputs/engine/artifacts/pjm_beta_v2dp"
ENGINE_PORT="${PJM_ENGINE_PORT:-8765}"
WEB_PORT="${WEB_PORT:-3000}"
MODEL="pjm_beta_v2dp"

die() { echo "demo_v2dp: $*" >&2; exit 1; }

[ -x "$PY" ] || die "model/.venv python not found at $PY. Create the pinned env first (see model/README)."
if [ ! -f "$ARTIFACT/manifest.json" ] || [ ! -f "$ARTIFACT/fits_base_observed.pkl" ]; then
  cat >&2 <<EOF
demo_v2dp: the v2dp artifact is missing ($ARTIFACT).
Build it first (needs the local out/dp inputs; about a minute):

  cd "$ENGINE_DIR" && "$PY" -m engine.v2dp

EOF
  exit 1
fi
command -v npm >/dev/null || die "npm not found."
command -v curl >/dev/null || die "curl not found."

if curl -s -o /dev/null "http://127.0.0.1:$ENGINE_PORT/health"; then
  die "something is already listening on :$ENGINE_PORT (an engine service started without the flag would serve the wrong model). Stop it, or set PJM_ENGINE_PORT."
fi
if curl -s -o /dev/null "http://127.0.0.1:$WEB_PORT/"; then
  die "something is already listening on :$WEB_PORT. Stop it, or set WEB_PORT."
fi

export PJM_ENGINE_MODEL="$MODEL"
export PJM_PYTHON="$PY"
export PJM_ENGINE_PORT="$ENGINE_PORT"
export AMPLYTICO_LOCAL_RESEARCH=1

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
  echo "demo_v2dp: stopping..."
  if [ -n "$WEB_PID" ]; then kill_tree "$WEB_PID"; fi
  if [ -n "$ENGINE_PID" ]; then kill_tree "$ENGINE_PID"; fi
  wait 2>/dev/null || true
  echo "demo_v2dp: stopped."
}
trap cleanup EXIT
trap "cleanup; exit 0" INT TERM

echo "demo_v2dp: starting engine service ($MODEL) on :$ENGINE_PORT with $PY"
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
echo "demo_v2dp: engine OK, model_version=$ENGINE_MODEL"

echo "demo_v2dp: starting next dev on :$WEB_PORT"
( cd "$ROOT/web" && exec npm run dev -- --port "$WEB_PORT" ) &
WEB_PID=$!

for _ in $(seq 1 240); do
  kill -0 "$WEB_PID" 2>/dev/null || die "next dev exited during startup."
  SITE_MODEL="$(curl -s "http://127.0.0.1:$WEB_PORT/api/compare/meta" 2>/dev/null | "$PY" -c 'import json,sys
try: print(json.load(sys.stdin)["result"]["model_version"])
except Exception: pass' 2>/dev/null || true)"
  [ -n "$SITE_MODEL" ] && break
  sleep 0.5
done
[ "$SITE_MODEL" = "$MODEL" ] || die "/api/compare/meta reports '${SITE_MODEL:-nothing}', expected $MODEL."
echo
echo "demo_v2dp: /api/compare/meta reports model_version=$SITE_MODEL"
echo "demo_v2dp: open http://localhost:$WEB_PORT  (Queue -> Project -> Cost). Ctrl-C to stop."
wait "$WEB_PID"

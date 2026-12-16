#!/bin/bash
# Every check: web lint, build, type-check, unit tests; financial-layer tests; the four engine suites; and the
# reference checks (population, headline, DP shares, 29,440 project-quarter parity, Cost cases) and the
# data/MANIFEST.csv hashes.
# Runs them all, prints one line per check, exits 1 if any failed. Logs: $LOG_DIR (default: a new temp dir).
#   scripts/run_tests.sh
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "run_tests: .venv not found. Run scripts/setup.sh first." >&2; exit 1; }
LOG_DIR="${LOG_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/run_tests.XXXXXX")}"
mkdir -p "$LOG_DIR"
FAILED=0
SUMMARY=""

# run <name> <pass-pattern or -> <dir> <command...>: pass = exit 0 and (if given) the pattern appears in the output
run() {
  local name="$1" pat="$2" dir="$3"; shift 3
  local t0=$SECONDS rc
  (cd "$dir" && "$@") > "$LOG_DIR/$name.log" 2>&1
  rc=$?
  if [ $rc -eq 0 ] && { [ "$pat" = "-" ] || grep -q -E "$pat" "$LOG_DIR/$name.log"; }; then res=PASS; else res=FAIL; FAILED=1; fi
  local line
  line="$(printf '%-16s %s  %4ds  %s' "$name" "$res" $((SECONDS - t0)) "$(grep -E "$pat" "$LOG_DIR/$name.log" 2>/dev/null | tail -1 | cut -c1-90)")"
  echo "$line"
  SUMMARY="$SUMMARY$line"$'\n'
}

echo "run_tests: logs in $LOG_DIR"
run web_lint      -                       "$ROOT/web" npm run lint
run web_build     -                       "$ROOT/web" npm run build
run web_typecheck -                       "$ROOT/web" npx tsc --noEmit
run web_tests     "# fail 0"              "$ROOT/web" npm run test:compare
run fin_tests     "[0-9]+ passed"         "$ROOT/research/financial_layer" "$PY" -m pytest -q tests lmp_ingest/tests pjm_pricing/tests
run eng_fast      "^ALL PASS"             "$ROOT/research/pjm_quarterly" "$PY" -m engine.fast_tests
run eng_v1        "^ALL PASS"             "$ROOT/research/pjm_quarterly" "$PY" -m engine.tests
run eng_sim       "^ALL PASS"             "$ROOT/research/pjm_quarterly" "$PY" -m engine.sim_tests
run eng_v2        "^ALL PASS"             "$ROOT/research/pjm_quarterly" "$PY" -m engine.v2_tests
if [ "${SKIP_REFERENCE:-0}" != "1" ]; then
  run reference     "^ALL PASS"             "$ROOT" "$PY" scripts/check_reference.py
fi
run data_manifest "all match"             "$ROOT" "$PY" scripts/data_manifest.py --check
echo
if [ $FAILED -eq 0 ]; then echo "run_tests: ALL PASS"; else echo "run_tests: FAILED (see $LOG_DIR)"; fi
exit $FAILED

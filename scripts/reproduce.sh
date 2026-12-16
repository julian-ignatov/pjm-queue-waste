#!/bin/bash
# Full rebuild from the raw data in data/raw and data/pjm_live, then every check. Stops at the first broken step and
# prints the time per step. About 25 minutes on a 2019 Intel MacBook.
#
#   scripts/reproduce.sh            # rebuild and prove it matches the commit
#   scripts/reproduce.sh --update   # after replacing an input (new PJM export, new LBNL edition): rebuild, keep the
#                                   # new outputs, rewrite data/MANIFEST.csv, skip the comparison with the commit and
#                                   # the reference checks (differences are expected), then run the other tests.
#                                   # Review the new numbers, then regenerate docs/reference_outputs.json (delete it,
#                                   # then .venv/bin/python scripts/check_reference.py --write) and commit with a reason.
#
#  1 panel + v1 model + site data   model/run.py -> model/out/, data/realized_waste.json (+ drivers, estimator, forecast)
#  2 research cache                 research/pjm_quarterly/00_build_cache.py -> outputs/cache.pkl
#  3 IA-date variants               01_data_variants.py -> outputs/variants10.pkl
#  4 pjm_beta_v1 artifact           engine.artifact -> artifacts/pjm_beta_v1, data/pjm_lbnl_thru2025_v1
#  5 v1 export                      engine.export -> exports/pjm_beta_v1/... (read by engine.tests)
#  6 v2 fit + artifact              engine.artifact --v2 -> artifacts/pjm_beta_v2 (reads the committed ticket7b_checks.json)
#  7 Ticket 7b checks               22_ticket7b_checks.py -> outputs/ticket7b_checks.json (re-derived; compared in step 18)
#  8 PJM live-export panel          17_pjm_live_extend.py -> outputs/panel_ext2026q3*.parquet
#  9-15 decision-point inputs       out/dp/ticket13a, 13b, 13c, 13d, 13f, 13g, 13h -> v2q panel, DP shares, patches,
#                                   project status (13g and 13h also build the v2dp artifact)
#                                   On today's engine, 13g's own report shows 2 of 13 checks failing (13h later moved
#                                   undated executed IAs to the post-IA state, which 13g's research chain predates);
#                                   13h's checks all pass and every file the engine reads reproduces.
# 16 v2dp artifact                  engine.v2dp -> artifacts/pjm_beta_v2dp, data/pjm_v2q_tc1patch_thru2025_v2
# 17 Queue screen data              research/export_queue_overview_v2dp.py -> web/data/queue_overview_v2dp.json
# 18 compare with the commit        scripts/compare_rebuild.py --restore: every consumed file must be identical or
#                                   differ only in build metadata; then the committed bytes are restored
# 19 reference checks               scripts/check_reference.py
# 20 every test suite + web build   scripts/run_tests.sh
#
# Not rebuilt (frozen inputs, see data/MANIFEST.csv): the LBNL workbooks, the PJM exports, the FERC IA repair
# (data/pjm_ia_patch.csv), the GIA PDF dates (out/dp/ticket13d_gia_pdf_dates.csv, read from PDFs online by
# ticket13d_gia_pdfs.py) and the DP calendar (out/dp/dp_schedule.json, edited by hand).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "reproduce: .venv not found. Run scripts/setup.sh first." >&2; exit 1; }
UPDATE=0
[ "${1:-}" = "--update" ] && UPDATE=1
if [ $UPDATE -eq 0 ] && [ -n "$(git status --porcelain --untracked-files=no -- research/pjm_quarterly/outputs out/dp data web/data)" ]; then
  echo "reproduce: uncommitted changes under research/pjm_quarterly/outputs, out/dp, data or web/data:" >&2
  git status --short --untracked-files=no -- research/pjm_quarterly/outputs out/dp data web/data >&2
  echo "reproduce: commit or stash them first (step 18 restores the committed bytes there)." >&2
  exit 1
fi
LOG_DIR="${LOG_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/reproduce.XXXXXX")}"
mkdir -p "$LOG_DIR"
export PJM_ENGINE_MODEL=pjm_beta_v2dp
T_START=$SECONDS
N=0
step() {  # step <title> <dir> <command...>
  local title="$1" dir="$2"; shift 2
  N=$((N + 1))
  local t0=$SECONDS log
  log="$LOG_DIR/$(printf '%02d' $N).log"
  printf 'reproduce: %2d %-30s ' "$N" "$title"
  if (cd "$dir" && "$@") > "$log" 2>&1; then
    printf '%4ds\n' $((SECONDS - t0))
  else
    printf 'FAILED after %ds\n' $((SECONDS - t0))
    echo "---- last lines of $log ----" >&2
    tail -30 "$log" >&2
    echo "reproduce: FAILED at step $N ($title). Full log: $log" >&2
    exit 1
  fi
}
RQ="$ROOT/research/pjm_quarterly"
echo "reproduce: logs in $LOG_DIR"
step "panel + v1 model + site data" "$ROOT" "$PY" model/run.py
step "research cache"               "$RQ"   "$PY" 00_build_cache.py
step "IA-date variants"             "$RQ"   "$PY" 01_data_variants.py
step "pjm_beta_v1 artifact"         "$RQ"   "$PY" -m engine.artifact
step "v1 export"                    "$RQ"   "$PY" -m engine.export
step "v2 fit + artifact"            "$RQ"   "$PY" -m engine.artifact --v2
step "Ticket 7b checks"             "$RQ"   "$PY" 22_ticket7b_checks.py
step "PJM live-export panel"        "$RQ"   "$PY" 17_pjm_live_extend.py
step "DP 13a v2q panel"             "$ROOT" "$PY" out/dp/ticket13a.py
step "DP 13b layer"                 "$ROOT" "$PY" out/dp/ticket13b.py
step "DP 13c backtests"             "$ROOT" "$PY" out/dp/ticket13c.py
step "DP 13d TC1 agreement lag"     "$ROOT" "$PY" out/dp/ticket13d.py
step "DP 13f population + shares"   "$ROOT" "$PY" out/dp/ticket13f.py
step "DP 13g patches + status"      "$ROOT" "$PY" out/dp/ticket13g.py
step "DP 13h start state + status"  "$ROOT" "$PY" out/dp/ticket13h.py
step "v2dp artifact"                "$RQ"   "$PY" -m engine.v2dp
step "Queue screen data"            "$ROOT" "$PY" research/export_queue_overview_v2dp.py
if [ $UPDATE -eq 0 ]; then
  step "compare with the commit"    "$ROOT" "$PY" scripts/compare_rebuild.py --restore
  cat "$LOG_DIR/$(printf '%02d' $N).log"
  step "reference checks"           "$ROOT" "$PY" scripts/check_reference.py
  step "all tests + web build"      "$ROOT" env LOG_DIR="$LOG_DIR/tests" scripts/run_tests.sh
else
  step "data manifest (rewrite)"    "$ROOT" "$PY" scripts/data_manifest.py
  step "tests + web build (no ref)" "$ROOT" env LOG_DIR="$LOG_DIR/tests" SKIP_REFERENCE=1 scripts/run_tests.sh
  echo "reproduce: --update: outputs rebuilt and kept. Review 'git diff --stat', then regenerate docs/reference_outputs.json."
fi
cat "$LOG_DIR/$(printf '%02d' $N).log" | tail -14
echo "reproduce: ALL STEPS PASSED in $(( (SECONDS - T_START) / 60 )) min $(( (SECONDS - T_START) % 60 )) s"

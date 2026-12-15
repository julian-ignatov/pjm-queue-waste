#!/bin/bash
# Kept for old instructions: the demo launcher is now scripts/run_demo.sh (same behaviour, .venv at the repo root).
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/run_demo.sh" "$@"

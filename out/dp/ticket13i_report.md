# Ticket 13i: commit and push model-v2 (v2dp, Tickets 13a-13h)

Branch `model-v2`, pinned env (model/.venv). Two commits, pushed to `origin/model-v2`. main untouched, no merge, no PR,
no force-push. The engine default stays `pjm_beta_v2`.

## 1. Pre-check

- Branch: `model-v2`.
- `research/pjm_quarterly/07_waste_scorecard.py` (+38/-10): Ticket 12 present-view work only. It adds `--view all|present`,
  `PRESENT_START = 2021Q1`, `view_origins(view)`, per-view output names (`scorecard_baseline_present.*`), and the
  "no origin with h quarters of follow-up" line. Nothing unrelated, so it is included.
- `research/pjm_quarterly/24_ticket12_present_view.py` (new): Ticket 12 "present" scorecard view. It scores v1, v2,
  v2-modelC and a trailing-8q baseline at the 2021Q4-2024Q4 origins, with log loss and waste-dollar error. Included.
- Secrets: none in the staged files (no .env, keys or tokens). Largest staged file: out/dp/ticket13g.py, 50 KB (limit 5 MB).
- Private path: `out/dp/ticket13a.py` had a hard-coded default `EDITIONS_DIR` under the local home directory. It now
  resolves the same directory relative to the repo (`ROOT.parent / "amplytico/data/raw/lbnl/editions"`), so the
  behaviour is unchanged and no username is committed.
- Project-ID scan of the 4 JSONs: one hit in dp_production.json, a false positive (the "Q3-2025" in "2023Q3-2025Q4").
- Not staged: out/inventory, out/scorecard, every out/dp CSV/report/pickle/parquet, the patches, the status files and
  the artifact.

## 2-3. Commits

| commit | message | files changed |
|---|---|---|
| `87d053c` | research: decision-point analysis and backtests (Tickets 11-13f) | 7: 07_waste_scorecard.py, 24_ticket12_present_view.py, out/dp/ticket13a, 13b, 13c, 13d, 13f.py |
| `88bf950` | engine: v2dp model behind PJM_ENGINE_MODEL=pjm_beta_v2dp (13g-13h) | 11: engine/v2dp.py, api.py, artifact.py, forecast.py, simulate.py; out/dp/dp_production.json, dp_schedule.json, population.json, ticket13h_dp_warnings.json; out/dp/ticket13g.py, ticket13h.py |

The manifest lists 38 committable files. The other 20 are already tracked and unchanged (engine/__init__, common,
fastpath, profile, registry, support; model/pjmq/*; 12_/13_waste_scorecard_ticket*.py; _paths.py), so they are
already in the repo at their manifest hashes.

## 4. Artifact rebuild and checks

- `pjm_beta_v2dp` rebuilt by `out/dp/ticket13h.py`: manifest `code_commit` = `88bf950a86`, data version
  `pjm_v2q_tc1patch_thru2025_v2`. The fit is identical to 13g/13h, and no tracked file changed during the rebuild.
- The artifact is git-ignored (`research/pjm_quarterly/outputs/engine/.gitignore: *`), so it stays local and there is
  no third commit.
- Flag set: 18/18 checks pass (`out/dp/ticket13h_tests.csv`).
- Flag unset, all suites run (none skipped; 278 s in total): v2_tests 10/10, v1 tests 8/8, fast_tests 6/6, sim_tests
  11/11, web `test:compare` 32/32 (8, 8, 9, 7). Suite outputs and exports are byte-identical to the pre-13g engine,
  apart from wall-clock fields. The direct check of original vs committed engine code on the same inputs (20 items)
  is identical. models_available is [pjm_beta_v1, pjm_beta_v2] and the default is pjm_beta_v2.

## Stayed local (67 untracked paths in `git status`, plus the git-ignored data and artifacts)

- Project-level LBNL/PJM derivatives: the TC1 IA patch, undated-IA patch, status patch and project status files, the
  v2q panel parquet and projects pickle, and every per-project CSV/JSON output in out/dp and out/scorecard (including
  ticket12_records.pkl).
- Generated artifacts: pjm_beta_v2dp (18 files) and the pjm_beta_v2 files it reads (git-ignored engine outputs).
- Reports (out/dp/ticket13*_report.md, out/inventory/ticket11_report.md): they quote project-level rows.
- Code not on the ticket's staging list, left for you to decide: `out/inventory/ticket11_inventory.py` (Ticket 11
  inventory) and `out/dp/ticket13d_gia_pdfs.py` (fetches the GIA PDFs whose dates feed the TC1 IA patch). Commit (a)'s
  title says "inventory", but step 1 said to keep out/inventory unstaged, so neither is committed.
- Not this work: research/delay_* and research/pjm_quarterly/outputs/scorecard_baseline_present.*.

## 5. Push

`git push -u origin model-v2` created a new remote branch. model-v2 was not on GitHub before this push, so the
remote now has all 10 commits ahead of main, including the earlier v2 work (Tickets 1-7b), not only 13a-13h.

- Branch: https://github.com/julian-ignatov/pjm-queue-waste/tree/model-v2
- Compare (model-v2 vs main): https://github.com/julian-ignatov/pjm-queue-waste/compare/main...model-v2

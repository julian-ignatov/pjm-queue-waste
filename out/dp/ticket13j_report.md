# Ticket 13j: everything onto main

Repo julian-ignatov/pjm-queue-waste. Merge commits only: no force-push, no history rewrite, no squash, and no branch
deleted. The engine default stays `pjm_beta_v2`. The working folder is left on `main`, and the untracked local data
(out/dp panels, patches, status files, artifacts) is still in place.

## 0. Follow-up commit on model-v2

`dde0360` research: add inventory and GIA PDF date scripts (Tickets 11, 13d). 2 files:
out/inventory/ticket11_inventory.py and out/dp/ticket13d_gia_pdfs.py. Pushed to model-v2.
- Checks: no secrets, no email. The only project IDs are two format examples in report text ("C01-1012", "AH1-563").
- The inventory script's two hardcoded home-folder defaults (EDITIONS_DIR, LBNL_XLSX) now resolve the same files
  relative to the repo. The env-var overrides are kept.

## 1. Discovery (before any merge)

Remote branches, after `git fetch --all --prune` and before any merge:

| branch | last commit | author | ahead of main | behind main |
|---|---|---|---|---|
| origin/main | 2026-12-01 | Emig-123 | 0 | 0 |
| origin/model-v2 | 2026-12-01 | Julian Ignatov | 11 | 6 |
| origin/pjm-beta-engine-compare-financial | 2026-12-01 | Emig-123 | 0 | 1 |
| origin/project-outlook-beta | 2026-11-12 | Emig-123 | 0 | 20 |

PRs (`gh pr list --state all`): only #1, "PJM beta engine, Compare/Simulation UI and financial research layer (draft,
do not merge)", branch pjm-beta-engine-compare-financial, by Emig-123. It was already MERGED by Emig-123 on 2026-12-01
(`6195b6c`) and was not a draft.

- Teammate branches ahead of main: none. Both of Emig-123's branches are fully in main (0 ahead), so step 2 had
  nothing to merge and the stop rules had no branch to apply to. PR #1's title says "do not merge", but it was merged
  before this ticket. I didn't merge it.
- What main had that model-v2 did not: 6 commits by Emig-123 since the merge base `8c905d9` (2026-11-27):
  - Gas Phases 1, 2, 3 and 3.5: regional gas prices and PJM combined-cycle spark spreads
    (research/financial_layer/gas_spread), a dispatch validation pilot against EPA CAMPD hourly data (gas_dispatch),
    an annual combined-cycle cash-flow model with constant-dollar baseline, escalation, capacity and valuation adapter
    (gas_cashflow), and tests.
  - Combined-cycle gas in the local Waste Estimator (research mode).
  - The PR #1 merge.
  - 46 files: 41 new under research/financial_layer plus web/src/app/compare/GasFinancialPanel.tsx; modified
    FinancialImpactPanel.tsx, financialModel.ts, financialModel.test.ts and WasteEstimatorApp.tsx.
- Overlap with model-v2 since the merge base: **none**. No file is changed on both sides.
- Auto-deploy: **none found**. There is no vercel.json, no .github/workflows, no Vercel or other deploy config in the
  tree, no GitHub deployments, no commit statuses or check runs on main's head, no repo webhooks and no homepage.
  Merging to main did not deploy anything, so there is no live-site check (step 5).

## 2. Teammate branch merges

None needed (see above).

## 3. main into model-v2

`94435be` "Merge origin/main into model-v2 (gas financial layer, Emig-123)". **No conflicts:** 41 files added and 5
modified, all from main. Pushed to model-v2.

Tests on the merged model-v2 (`94435be`):
- Flag unset: v2_tests 10/10, v1 tests 8/8, fast_tests 6/6, sim_tests 11/11, web `test:compare` 34/34 (8, 10, 9, 7).
  It is 34, not 32, because Emig-123's financialModel tests went from 8 to 10.
- Engine outputs did not change: every suite output and the v1 export are byte-identical to the pre-13g engine
  (apart from wall-clock fields). The 20-item original-vs-current code check is identical, and models_available is
  [v1, v2] with default pjm_beta_v2. The merged changes touch no engine file, so nothing in the engine was expected
  to change.
- Emig-123's financial-layer tests (pytest 8.3.3 from a scratch folder; the pinned env is unchanged): 90 passed,
  14 skipped. All 14 skips are older tests waiting on local data caches (EIA extracts, frozen 07 outputs, PJM prices).
  No gas test was skipped.
- Flag set: pjm_beta_v2dp rebuilt (code_commit 94435be), 18/18 checks pass.

## 4. PR model-v2 -> main

PR #2 https://github.com/julian-ignatov/pjm-queue-waste/pull/2, "pjm_beta_v2 + v2dp decision-point layer (Tickets
1-13h); default stays pjm_beta_v2". 12 commits; it was MERGEABLE/CLEAN when merged. The description covers what's in
it, how to turn on v2dp (build the artifact locally, then PJM_ENGINE_MODEL=pjm_beta_v2dp), the new API fields and
statuses, and the three validation lines.

The three validation figures were checked against the reports:
- 109%: 13c, TC2 DP2 (74.3 predicted vs 68 observed).
- 104%: 13c, 2025Q4 origin, AH2-AJ1 excluded (136 vs 131).
- +20%: 13d, 2024Q4, 4q, 5-way state, +20.9% log-loss skill vs trailing-8q (significant).

Merged with `gh pr merge 2 --merge`: **merge commit `b06f67b`**.

## 5. Post-merge check on main

`git checkout main && git pull --ff-only` gave main at `b06f67b`, 0 ahead / 0 behind origin/main. The untracked local
files are still in place.
- Flag unset: v2_tests 10/10, v1 tests 8/8, fast_tests 6/6, sim_tests 11/11, web `test:compare` 34/34. Outputs are
  identical to the pre-13g engine as above, and the default is pjm_beta_v2.
- Financial-layer pytest: 90 passed, 14 skipped (same data-cache skips).
- pjm_beta_v2dp rebuilt on main (manifest code_commit `b06f67b410`): 18/18 flag-set checks pass. No tracked file
  changed.
- Deploy check: not applicable (no auto-deploy).

## 6. Final state

- `main` = `origin/main` = `b06f67b` "Merge pull request #2 from julian-ignatov/model-v2", ahead 0 / behind 0.
- The working folder is on main.
- Branches kept: model-v2, pjm-beta-engine-compare-financial, project-outlook-beta (none deleted).
- The pjm_beta_v2dp artifact on disk is built at b06f67b. It is git-ignored and stays local.
- Run time: the test runs took about 5 min on the branch and 11 min on main. The whole ticket took a little over
  30 min.

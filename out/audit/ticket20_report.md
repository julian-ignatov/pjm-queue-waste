# Ticket 20: 3-screen v2dp demo (branch `demo-simplify`)

## Start the demo

```
cd ~/Projects/year-5/pjm-queue-waste && git checkout demo-simplify && scripts/demo_v2dp.sh
```

Open http://localhost:3000. It lands on Queue. Ctrl-C stops both processes.

The script does the following:
- Checks that the v2dp artifact exists. If not, it prints `cd research/pjm_quarterly && model/.venv/bin/python -m engine.v2dp` and stops.
- Starts `engine/service.py` with `PJM_ENGINE_MODEL=pjm_beta_v2dp`, using `model/.venv/bin/python`. That python is also exported as `PJM_PYTHON`.
- Sets `AMPLYTICO_LOCAL_RESEARCH=1`, which the Cost screen's PV loss needs.
- Starts `next dev`, then confirms that `/api/compare/meta` reports `pjm_beta_v2dp`.
- Refuses to start if port 8765 or 3000 is already taken, because an engine started without the flag would serve the wrong model.

Run on 2026-12-03 from `main` @ b06f67b. There are 11 commits on `demo-simplify` (8 code commits, then 3 for these docs). **Nothing was pushed or merged.** The engine default (`engine/api.py:43`) is unchanged: `engine.v2_tests` V10 still passes, with the default `pjm_beta_v2`.

## Commits on demo-simplify

| Commit | What |
|---|---|
| 98a3f69 | `scripts/demo_v2dp.sh` (step 1) |
| 2c76d0f | `research/export_queue_overview_v2dp.py` + aggregates-only `web/data/queue_overview_v2dp.json` (step 3 data) |
| 407c5c5 | Nav: Queue / Project / Cost only; `/` → `/queue`; banner on hidden pages (step 2) |
| 77694fb | Queue screen `/queue` (step 3) |
| c6c28c0 | Project screen `/projects` + Monte Carlo section; `TIMING_REASON.queue_closed` (step 4) |
| 43c96ff | Financial: clean "PJM price data isn't on this machine" + 1 pytest (step 5) |
| e8b4793 | Cost screen: `?queue_id=`, no-forecast message, own-price default, header copy (step 5) |
| 5c91a94 | Copy fixes: `api.py` outcomes error text, `outcomes/route.ts`, `pjmEngine.ts` header (step 6) |
| 0233589 | `out/audit/ticket20_report.md`, `out/audit/demo_walkthrough.md` (steps 8 and report) |

## Files changed

28 files, +1,769 / −73 in the code commits.

**New**
- `scripts/demo_v2dp.sh`
- `research/export_queue_overview_v2dp.py`
- `web/data/queue_overview_v2dp.json`
- `web/src/app/queue/page.tsx`
- `web/src/app/projects/ProjectScreen.tsx`
- `web/src/components/outcomes/OutcomeBars.tsx`
- `web/src/components/LegacyBanner.tsx`
- `web/src/lib/queueOverview.ts`

**Changed, web**
- `web/src/app/projects/page.tsx` renders `ProjectScreen`. `ProjectsApp.tsx` is kept but no longer rendered.
- `web/src/app/waste-estimator/{page,WasteEstimatorApp}.tsx`
- `web/src/app/compare/{SimulationPanel.tsx,Results.tsx,types.ts,simulationCache.ts}`. All changes there are additive. `SimulationPanel` gains `variant="project"`, and Compare behaves as before.
- `web/src/components/Sidebar.tsx`, `web/src/app/layout.tsx`, `web/next.config.ts`, `web/src/app/globals.css`
- `web/src/lib/{financialImpact,pjmEngine}.ts`
- `web/src/app/api/compare/{financial,outcomes}/route.ts`

**Changed, research and repo**
- `research/financial_layer/financial_impact/{__main__,benchmark}.py`
- `research/financial_layer/tests/test_financial_impact.py`
- `research/pjm_quarterly/engine/api.py` (error string only)
- `.gitignore`

**Data policy**
- `web/data/queue_overview_v2dp.json` is **committed**. It holds aggregates only: counts, GW, sums of probabilities and provenance. I checked it: no queue IDs, no `PJM|` keys.
- The picker tags (`web/data/project_tags_v2dp.json`: queue ID → closed / not supported / 2026Q3 status / group) are LBNL-derived per-project rows. That file is **git-ignored** and rebuilt by the same script. Without it, the picker simply shows no tags.

## Hidden pages

These are removed from the nav. Files and routes are kept, and each page shows "Earlier version, not part of the current demo."
- `/compare`
- `/forecast`
- `/drivers`
- `/projects/example`
- `/methodology`
- `/estimator`
- `/history`

All 7 return HTTP 200 with the banner and the 3-item nav (Playwright check below).

To undo: put the `LEGACY_NAV` sections back into `NAV` (`Sidebar.tsx`), empty `LEGACY_PATHS` (`LegacyBanner.tsx`), and render `<ProjectsApp />` in `projects/page.tsx`.

## Queue numbers vs Ticket 16

Engine, v2dp, the 736 forecast projects, expected number of projects cumulative from 2025Q4. The export script runs `from_lbnl_record` → `forecast._forecast_many` over the 1,259 active records, the same path as `api.outcomes` and Ticket 16. It took 17.7 s.

| Output | h | Ticket 16 engine | Ticket 20 export | Diff |
|---|---|---|---|---|
| WD before IA | 4 / 8 / 12 | 80.4 / 125.3 / 125.3 | 80.4 / 125.3 / 125.3 | 0 |
| IA | 4 / 8 / 12 | 43.4 / 148.4 / 148.4 | 43.4 / 148.4 / 148.4 | 0 |
| WD after IA | 4 / 8 / 12 | 66.3 / 113.6 / 155.7 | 66.3 / 113.6 / 155.7 | 0 |
| COD | 4 / 8 / 12 | 65.9 / 108.1 / 147.0 | 65.9 / 108.1 / 147.0 | 0 |
| Still waiting | 4 / 8 / 12 | 523.4 / 389.0 / 308.0 | 523.4 / 389.0 / 308.0 | 0 |
| Population | | 736 / 509 / 14 | 736 / 509 / 14 (78.0 / 54.7 / 8.5 GW) | 0 |
| TC2 DP3 2027Q1, non-RRI | exposed / WD | 128.3 / 42.4 | 128.3 / 42.4 | 0 |
| TC2 DP3 2027Q1, RRI | exposed / WD | 21.6 / 2.2 | 21.6 / 2.2 | 0 |

Groups: TC1 84, TC2 non-RRI 201, TC2 RRI 23, and non-cycle 428, all of which are IA holders. The full by-group numbers are in `demo_walkthrough.md`.

## Check results

| Check | Result |
|---|---|
| `npm run test:compare` | **34/34 pass** (4 files: 8 + 10 + 9 + 7) |
| `engine.v2_tests` (no flag) | **ALL PASS 10/10**, 23 s. V10: default is `pjm_beta_v2`. |
| `engine.sim_tests` (no flag) | **ALL PASS 11/11**, 15 s |
| Financial pytest (`research/financial_layer/tests` + `pjm_pricing/tests`, `model/.venv`, pytest from a scratchpad install) | **99 passed, 22 skipped**: Ticket 16's 98 plus the new `test_missing_local_price_copy_gives_clean_message`. Same 22 skips (no local PJM prices / EIA caches). |
| `tsc --noEmit` | Clean in source. The only errors are the 2 known ones in stale `web/.next/types/validator.ts`, ignored. |
| eslint (changed files) | Clean |
| `engine.fast_tests` / `engine.tests` | Not run, per the ticket |

The engine suites rewrite git-ignored result files in `research/pjm_quarterly/outputs/engine/`. I backed them up first and restored the one that changed (`v2_examples_outcomes.json`).

## Demo walk (Playwright, headless local Chrome)

Screenshots are in `out/audit/ticket20_screens/` (12 PNGs, not committed). I installed `playwright-core` in the session scratchpad, not in the project.

1. **Queue** (`01_queue.png`). `/` redirects to `/queue`.
   - Shows the four population tiles (1,259 / 736 / 509 / 14 with GW), stacked bars at 1, 2 and 3 years, and the signed-IA line 43 / 148 / 148.
   - Four group cards follow, then the DP3 card: 150 exposed, 45 expected withdrawals.
2. **Project AG2-411** (`02_…`), found through the picker search.
   - Card: Solar · 63 MW · PENELEC / PA · TC2 non-RRI · In studies · 20 quarters.
   - Bars: 1y 3% / 0% / 0% / 97%; 2y 35% / 2% / 2% / 61%; 3y 35% / 7% / 5% / 54%.
   - **Chance of signing an IA 0% / 65% / 65%** (as expected, about 65% at 2–3 years, no 40%+ cap).
   - **Next decision point: TC2 DP3, 2027 Q1: chance this project withdraws there 32%.**
   - IA timing most likely 2027 Q2 (2027 Q1 – 2027 Q3), plus the one-cycle lag note.
3. **Monte Carlo opened and run** (`03_…`; 10,000 paths, 40 q, seed 12345, 0.8 s).
   - Parity ✓.
   - Reach IA within 40q **65%** (whole number, no cap). Operation within 40q **19%**.
   - IA histogram and the 20 representative paths.
4. **Cost** (`04_…`, `05_…`) via "See the cost for this project" → `/waste-estimator?queue_id=AG2-411`.
   - The Monte Carlo run is reused ("reused from the Project screen's Monte Carlo run").
   - Inputs: own price $40/MWh, CF 22%, margin 60%, rate 8%, reference COD 2027Q1.
   - Results: annual cash flow **$2.91M**, PV at reference **$28.80M**, **expected PV loss $7.00M** over 1,911 of 10,000 paths, $549k per quarter of delay. This **equals Ticket 16** ($7.00M; p10 / p50 / p90 $1.62M / $6.80M / $12.32M).
5. **AC2-186** (`06_…`, non-cycle IA holder).
   - Bars: COD 21% / 36% / 47%, WD after IA 2% / 8% / 13%.
   - IA line reads "already signed". No DP line. Non-cycle under-prediction note.
6. **AH2-010** (`07_…`): "Queue closed (moved to Cycle 1). Not forecast." No bars, Monte Carlo or cost button.
7. **AC1-164** (`08_…`): "Outside model support". Reason: 320 MW is outside the 1st–99th percentile of PJM Solar (1–305.3 MW).
8. **AC1-043**, withdrawn by 2026Q3 (`09_…`): badge plus the note "withdrawal with probability 1 in 2026Q1". Bars show 100% withdraw after IA.
9. **Cost, fresh browser, AC2-186** (`10_…`).
   - "My own price" is selected by default because this machine has no `data/raw/pjm_lmp`.
   - Choosing "PJM zonal price" shows "PJM price data isn't on this machine. Use your own price." instead of the old FileNotFoundError.
10. **Cost for AH2-010 / AC1-164** (`11_…`): "Queue closed (moved to Cycle 1). No forecast, so there is no cost of delay to compute." and the "Outside model support" equivalent. No revenue is computed.
11. **Hidden pages** (`12_…`): see above.

No browser console errors on any page. `scripts/demo_v2dp.sh` started cleanly, `/api/compare/meta` reported `pjm_beta_v2dp`, and Ctrl-C (SIGINT) stopped both processes with ports 8765 and 3000 freed.

## Things to know, and what was skipped or changed from the ticket

- **`/usr/local/bin/bash` on this Mac is an empty 0-byte file (dated 2021).** Any `#!/usr/bin/env bash` script silently does nothing. The demo script uses `#!/bin/bash` (macOS bash 3.2, and it is compatible). Deleting that stray file would fix other scripts too; I didn't touch it.
- **Dev-server reload loop (fixed).** Under `next dev`, every page reloaded several times a second ("Compiled in 1 ms" followed by a server-component refresh, on every page including the old ones).
  - Cause: Next 16 turns on its dev MCP server by default. That makes `next dev` write `web/.next/dev/logs/next-development.log` on every request, and each write set off a recompile and refresh, so the next request wrote again.
  - Fix: `experimental: { mcpServer: false }` in `web/next.config.ts`. Measured from a cold start: `/queue` went from 169 navigations in 20 s to 1 page load in 25 s, with 0 recompiles. `/projects`, `/waste-estimator`, `/methodology` and `/` each load once.
  - The earlier explanation (orphan headless Chromes) was wrong: restarting only hid the loop sometimes. Pinning `turbopack.root` to `web/` did not fix it either.
  - **If a page keeps flashing during the demo, Ctrl-C and rerun the script.**
- **No project names.** The records snapshot has no name column, so the picker searches queue ID, zone, state and county, and the card shows the queue ID.
- **Operation band.** The Monte Carlo summary and the Cost chip used to show the coarse v1 operation band ("under 5%") under a "within 40q" label. That band is the 12-quarter value, while 19% of AG2-411's paths reach COD by 40 quarters. On the Project screen's Monte Carlo and on Cost I now show the simulated share (COD paths ÷ paths). Compare (hidden) is unchanged.
- **My Projects list.** Saved projects are still selectable on Cost (shown as "(saved)"). The page that manages them (`ProjectsApp`: create, edit, delete, hand-entry form) is no longer rendered anywhere. The code is kept.
- **Cost uses a transient PJM project.** Cost takes `?queue_id=` as a transient PJM-record project; it is not added to My Projects. Its engine payload (`label` = queue ID) matches the Project screen's, so the Monte Carlo run is reused. Assumptions are remembered per queue ID (`pjm:<id>`).
- **v2dp manifest hash.** The v2dp artifact manifest records a SHA-256 of `engine/api.py`. After the text-only change in 5c91a94 that hash no longer matches. The loader doesn't check it, so loading and results are unaffected. I did not rebuild the artifact; a rebuild would refresh the hash.
- **Representative-paths grid.** It still shows only IA and COD markers, no withdrawal marker. This is the existing panel, with "same settings" as the ticket asks.
- **Queue order.** The Queue screen follows the ticket's order: population, outcomes, groups, then the next DP.
- **Not done:** the hidden pages were not reworked; they are only bannered.

## Docs

- `out/audit/demo_walkthrough.md`: every number on the three screens, in order. For each: what it means, where it comes from, how the model makes it, and the AG2-411 value. It also has the Cost formula worked with AG2-411's inputs, and "Monte Carlo vs exact outcomes" at 4 / 8 / 12 / 40 quarters.
- This report.

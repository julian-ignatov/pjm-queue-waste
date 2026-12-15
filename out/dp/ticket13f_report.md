# Ticket 13f: population fix (closed queues) + production fit of v2dp-B

Branch model-v2, pinned env. Run: `model/.venv/bin/python out/dp/ticket13f.py` (31s). No engine, model_v2 or dp_schedule.json change. New files only.

## In plain words

- Closed queues: the export rule flags AH2, AI1, AI2, AJ1 (the four expected). No other prefix is borderline.
- Population at 2025Q4: 1259 active projects, 750 to forecast (86.4 GW) and 509 in closed queues (54.7 GW) kept in the file but not forecast. TC2 projects to forecast: 231 (matches 13d's 231).
- Production DP shares: DP0 0.183, DP1 0.369, DP2 0.349, DP3 0.331; RRI 9/90 = 0.100; IA floor 0.0006 per quarter; lag after the final DP = 13d's measured lag.
- Origin check: of the 750 forecast projects, the export already shows 131.0 withdrawn by 2026Q3; v2dp-B from 2025Q4 expects 126 (v2q 68). These production rates include TC2 DP2, so this is in-sample for TC2.
- Production forecast (v2dp-B, forecast population): expected withdrawals before IA 99 / 148 / 152 at 4 / 8 / 12 quarters; still waiting 558 / 418 / 333.
- Format: `ticket13f_forecast_2025q4.csv` is the engine's v2 per-quarter outcomes table, flattened; it cannot be dropped in as-is (the engine computes outcomes per request from its artifact and has no loader for precomputed paths). See section 5.
- Consistency: 13c's closed-queues-excluded backtest has the same project counts as this forecast population: yes.
- Population flags: forecast project withdrawn in the export with no date (open queue): 9; TC1 'in studies' at 2025Q4 but agreement effective by 2025-12-31 per 13d's PDFs (stale origin stage): 9.

## 1. Closed queues

Per queue prefix with projects active at 2025Q4 (panel), status in the PJM export at 2026Q3 (Ticket 6b extension + raw export status for unknowns). 'gone' = not active at 2026Q3.

| prefix | n_active_2025Q4 | n_in_studies | gw | n_active_2026Q3 | n_withdrawn_dated | n_withdrawn_undated | n_cod | n_missing_from_export | n_other_unresolved | share_gone | share_withdrawals_undated | share_dated_on_top_day | top_day | flag |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AA1 | 1 | 0 | 0.08 | 1 | 0 | 0 | 0 | 0 | 0 | 0% |  |  |  |  |
| AA2 | 1 | 0 | 0.55 | 1 | 0 | 0 | 0 | 0 | 0 | 0% |  |  |  |  |
| AB1 | 6 | 3 | 2.38 | 5 | 0 | 0 | 1 | 0 | 0 | 17% |  |  |  |  |
| AB2 | 6 | 2 | 0.50 | 4 | 0 | 0 | 2 | 0 | 0 | 33% |  |  |  |  |
| AC1 | 25 | 8 | 1.74 | 22 | 2 | 0 | 1 | 0 | 0 | 12% | 0% | 50% | 2026-02-23 |  |
| AC2 | 21 | 3 | 1.60 | 20 | 0 | 0 | 1 | 0 | 0 | 5% |  |  |  |  |
| AD1 | 19 | 7 | 2.82 | 12 | 4 | 0 | 3 | 0 | 0 | 37% | 0% | 25% | 2026-05-08 |  |
| AD2 | 28 | 6 | 2.69 | 24 | 4 | 0 | 0 | 0 | 0 | 14% | 0% | 25% | 2026-01-27 |  |
| AE1 | 40 | 7 | 7.55 | 32 | 6 | 0 | 2 | 0 | 0 | 20% | 0% | 17% | 2026-04-09 |  |
| AE2 | 82 | 22 | 7.30 | 69 | 9 | 0 | 4 | 0 | 0 | 16% | 0% | 11% | 2026-04-27 |  |
| AF1 | 89 | 28 | 10.63 | 78 | 9 | 1 | 1 | 0 | 0 | 12% | 10% | 22% | 2026-09-15 |  |
| AF2 | 104 | 36 | 9.67 | 89 | 15 | 0 | 0 | 0 | 0 | 14% | 0% | 20% | 2026-04-03 |  |
| AG1 | 97 | 36 | 8.95 | 82 | 11 | 1 | 3 | 0 | 0 | 15% | 8% | 18% | 2026-09-11 |  |
| AG2 | 112 | 112 | 13.69 | 75 | 37 | 0 | 0 | 0 | 0 | 33% | 0% | 100% | 2026-09-30 |  |
| AH1 | 119 | 119 | 16.29 | 87 | 32 | 0 | 0 | 0 | 0 | 27% | 0% | 97% | 2026-09-30 |  |
| AH2 | 224 | 224 | 22.13 | 0 | 25 | 199 | 0 | 0 | 0 | 100% | 89% | 28% | 2026-04-08 | closed |
| AI1 | 111 | 111 | 17.02 | 0 | 10 | 101 | 0 | 0 | 0 | 100% | 91% | 50% | 2026-04-03 | closed |
| AI2 | 156 | 156 | 11.47 | 0 | 110 | 46 | 0 | 0 | 0 | 100% | 29% | 59% | 2026-03-11 | closed |
| AJ1 | 18 | 18 | 4.11 | 0 | 2 | 16 | 0 | 0 | 0 | 100% | 89% | 50% | 2026-01-06 | closed |

Rule (in population.json): closed if >= 5 projects active at 2025Q4, >= 95% of them not active in the export at 2026Q3, and >= 50% of their withdrawals undated or >= 40% of the dated ones on a single day (bulk withdrawal); borderline if >= 80% gone or gone but failing the size/undated test. Flagged closed: **AH2, AI1, AI2, AJ1**. AH2/AI1/AI2/AJ1 flagged: yes. No other prefix flagged closed. None borderline.

**Is the closure stated anywhere?** Not in the export: no status or remarks value says 'closed' or 'moved to Cycle 1' for these queues. What the Serial export does show for the closed prefixes:

| prefix | serial_rows | with_c01_match | serial_status | withdrawn_remarks_filled | moved_to_tag |
|---|---|---|---|---|---|
| AH2 | 417 | 11 | Withdrawn 417 | 0 | 0 |
| AI1 | 205 | 5 | Withdrawn 204; Confirmed 1 | 0 | 0 |
| AI2 | 479 | 27 | Withdrawn 479 | 0 | 0 |
| AJ1 | 36 | 1 | Withdrawn 36 | 0 | 0 |

`with_c01_match` = Serial rows with a C01 row in the Cycle export (829 C01 rows) at the same POI name, state and fuel and MW within 10%. It is an approximate re-application count, not a link PJM publishes.

Repo docs/notes:

| file | line | text |
|---|---|---|
| docs/methodology.md | 10 | - **Administrative deadlines.** A rules-based flag for projects in a group facing a documented PJM decision point (Transition Cycle 1: AE1–AG1; Transition Cycle 2: AG2/AH1). Historical deadline quarte |
| research/pjm_quarterly/beta_generator.py | 27 | # (FERC ER22-2110, Nov 2022): AE1-AG1 -> Transition Cycle 1, AG2/AH1 -> Transition Cycle 2. |
| research/pjm_quarterly/engine/registry.py | 12 | "TC1": {"prefixes": ["AE1", "AE2", "AF1", "AF2", "AG1"], "process": "Transition Cycle 1", |
| research/pjm_quarterly/engine/registry.py | 13 | "source": "PJM transition rules, FERC ER22-2110 (Nov 2022)", "upcoming": []}, |
| research/pjm_quarterly/engine/registry.py | 15 | "source": "PJM transition rules, FERC ER22-2110 (Nov 2022)", |
| research/pjm_quarterly/outputs/pjm_live_extend.txt | 7 | Serial GI rows 8253 (913 carry ' - moved to TC1/TC2'); Cycle GI rows 1775 (TC1/TC2 959, C01 816). |
| research/pjm_quarterly/outputs/pjm_live_extend.txt | 8 | Export records used: 8308 (TC1/TC2 from the Cycle file, the rest from Serial). C01 entrants (816) are new 2026 requests and are left out. |
| research/pjm_quarterly/outputs/pjm_live_extend.txt | 12 | C01 IDs found in the panel: 1 |
| research/pjm_quarterly/outputs/pjm_live_extend.txt | 101 | should not be used to fit IA timing. mw_ahead/n_ahead in 2026 omit C01 entrants and unknown-status projects. |

None states the AH2-AJ1 closure. Reason recorded in population.json: **inferred from export pattern** (consistent with the ER22-2110 transition mapping, which assigns only AE1-AG1 and AG2/AH1 to transition cycles).

## 2. Population

`ticket13f_population.csv`: 1259 rows (every project active at 2025Q4). Counts and GW:

| population_flag | cycle_group | stage_2025Q4 | n | gw |
|---|---|---|---|---|
| closed_queue | non-cycle | in studies | 509 | 54.73 |
| forecast | TC1 | IA held | 4 | 1.15 |
| forecast | TC1 | in studies | 83 | 13.71 |
| forecast | TC2 RRI | in studies | 26 | 8.10 |
| forecast | TC2 non-RRI | in studies | 205 | 21.89 |
| forecast | non-cycle | IA held | 357 | 35.03 |
| forecast | non-cycle | in studies | 75 | 6.57 |

TC2 projects to forecast: 231 in studies (13d: 231); TC2 holding an IA: 0.

Checks (anything that looks wrong):

| check | n |
|---|---|
| forecast project with no stage | 0 |
| forecast project with missing / zero MW | 0 |
| forecast project with no export row | 0 |
| forecast project withdrawn in the export with no date (open queue) | 9 |
| closed-queue prefix but active in the export (kept as forecast) | 0 |
| TC2 project holding an IA at 2025Q4 | 0 |
| entry quarter after 2025Q4 or missing | 0 |
| quarters in queue <= 0 | 0 |
| duplicate queue ID | 0 |
| tech gas/other | 0 |
| TC1 'in studies' at 2025Q4 but agreement effective by 2025-12-31 per 13d's PDFs (stale origin stage) | 9 |

Forecast projects withdrawn in the export with no date, by prefix (open queues; they count as withdrawn in the origin check): AD1 3, AG1 2, AE1 2, AB2 1, AF1 1.

## 3. Production fit of v2dp-B (all data)

Not leak-free on purpose. Written to `out/dp/dp_production.json`; 13b/13c/13d keys and files untouched.

| rate_for | share | withdrawn | n | events |
|---|---|---|---|---|
| DP0 | 0.183 | 287 | 1565 | TC1 DP0 158/1063; TC2 DP0 129/502 |
| DP1 | 0.369 | 263 | 713 | TC1 DP1 99/312; TC2 DP1 164/401 |
| DP2 | 0.349 | 157 | 450 | TC1 DP2 83/213; TC2 DP2 74/237 |
| DP3 | 0.331 | 43 | 130 | TC1 DP3 43/130 |
| RRI (all DPs) | 0.100 | 9 | 90 | RRI DP1 8/49; RRI DP2 1/41 |

RRI: 9/90 from RRI DP1 + DP2 (dp_table.csv). The ticket expected about 10/131; 131 = 90 + 41 and 10 = 9 + 1 would count TC2 DP2's RRI events (1/41) twice, so 9/90 is used.

Method as 13c: pooled counts per DP index (no per-tech split, so no shrinkage applies); RRI pooled over all RRI DP events with no shrinkage toward non-RRI. DP0 is used only in backtests (its windows are before 2025Q4).

- IA floor before the final DP: 4 IAs in 7027 project-quarters = 0.00057 (IAs per project-quarter, TC1/TC2 projects in studies, 2023Q3-2025Q4 (all panel quarters), at or before their cycle's final DP). The export has no 2026 IA dates, so the floor cannot use 2026.
- Lag after the final DP: 13d's measured lag (main variant, GIAs filed unexecuted count as IA): weights 0.129, 0.753, 0.118, 0.000, 0.000 for k = 0..4, then the floor.

## 4. Forecast origin check (report only)

Forecast population, 2025Q4 -> 2026Q3: the export vs v2dp-B and v2q from 2025Q4 (production rates, so TC2 DP2 is in the fit).

| group | n | export_withdrawn | export_withdrawn_dated | export_withdrawn_undated | export_active | export_cod | export_unresolved | v2q_withdrawn | v2q_active | v2q_cod | v2dp_B_withdrawn | v2dp_B_active | v2dp_B_cod |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TC1 | 87 | 8 | 8 | 0 | 79 | 0 | 0 | 8.9 | 76.9 | 1.2 | 4.2 | 79.6 | 3.2 |
| TC2 non-RRI | 205 | 68 | 68 | 0 | 137 | 0 | 0 | 18.4 | 186.4 | 0.3 | 79.5 | 125.3 | 0.2 |
| TC2 RRI | 26 | 1 | 1 | 0 | 25 | 0 | 0 | 1.3 | 24.6 | 0.0 | 3.5 | 22.5 | 0.0 |
| non-cycle | 432 | 54 | 52 | 2 | 360 | 18 | 0 | 38.9 | 359.3 | 33.8 | 38.9 | 359.3 | 33.8 |
| all | 750 | 131 | 129 | 2 | 601 | 18 | 0 | 67.6 | 647.2 | 35.2 | 126.2 | 586.7 | 37.1 |

**Options.** (a) *Keep the origin at 2025Q4* and overlay what the export already shows: for 2026Q1-Q3, mark projects the export shows withdrawn (dated, or undated as 'by 2026Q3') or in service as 'already happened', and keep the model path for the rest. It needs only the export join already built here and a display rule. Risk: the model's 2026 quarters and the overlay disagree (the forecast still carries probability mass for projects known to be gone, and undated withdrawals cannot be placed in a quarter), and IA in 2026 stays model-only for every non-TC1 project. (b) *Move the origin to 2026Q3*: rebuild the start state from export withdrawals plus 13d's TC1 IA dates, with IA status unknown in 2026 for non-TC1 projects (treated as still in studies unless dated). It needs a 2026Q3 panel row per project (stage, quarters in stage), a decision for undated withdrawals (assign to a quarter or drop), and a refit or a check that 2025Q4 tables still apply. Risk: non-TC1 projects that signed an IA in 2026 would be forecast as in studies (IA and still-waiting biased), and TC2's DP2 then sits before the origin, so the DP layer only has DP3 left to act on.

## 5. Production forecast from 2025Q4 (forecast population)

Expected counts (sum of probabilities). ia = cumulative new IAs; still_waiting = in studies + holding an IA.

| model | group | horizon_q | quarter | n | withdraw_pre_ia | ia | withdraw_post_ia | cod | still_waiting | in_studies |
|---|---|---|---|---|---|---|---|---|---|---|
| v2q | TC1 | 4 | 2026Q4 | 87 | 10.7 | 13.3 | 0.8 | 1.7 | 73.8 | 58.0 |
| v2q | TC1 | 8 | 2027Q4 | 87 | 18.1 | 22.2 | 2.7 | 3.6 | 62.6 | 40.9 |
| v2q | TC1 | 12 | 2028Q4 | 87 | 23.3 | 28.4 | 5.2 | 5.8 | 52.7 | 29.1 |
| v2q | TC2 non-RRI | 4 | 2026Q4 | 205 | 23.9 | 3.5 | 0.1 | 0.4 | 180.6 | 177.3 |
| v2q | TC2 non-RRI | 8 | 2027Q4 | 205 | 44.4 | 6.6 | 0.5 | 0.8 | 159.2 | 153.5 |
| v2q | TC2 non-RRI | 12 | 2028Q4 | 205 | 62.1 | 9.2 | 1.2 | 1.4 | 140.3 | 133.0 |
| v2q | TC2 RRI | 4 | 2026Q4 | 26 | 1.7 | 0.0 | 0.0 | 0.0 | 24.3 | 24.3 |
| v2q | TC2 RRI | 8 | 2027Q4 | 26 | 2.8 | 0.1 | 0.0 | 0.0 | 23.2 | 23.2 |
| v2q | TC2 RRI | 12 | 2028Q4 | 26 | 4.0 | 0.1 | 0.0 | 0.0 | 22.0 | 21.9 |
| v2q | non-cycle | 4 | 2026Q4 | 432 | 10.9 | 13.5 | 39.5 | 44.0 | 337.6 | 46.6 |
| v2q | non-cycle | 8 | 2027Q4 | 432 | 17.7 | 21.7 | 71.4 | 81.4 | 261.5 | 29.3 |
| v2q | non-cycle | 12 | 2028Q4 | 432 | 22.0 | 26.7 | 95.8 | 111.3 | 203.0 | 18.7 |
| v2q | all | 4 | 2026Q4 | 750 | 47.2 | 30.4 | 40.4 | 46.0 | 616.3 | 306.2 |
| v2q | all | 8 | 2027Q4 | 750 | 83.0 | 50.6 | 74.6 | 85.8 | 506.6 | 246.9 |
| v2q | all | 12 | 2028Q4 | 750 | 111.3 | 64.3 | 102.3 | 118.5 | 417.9 | 202.8 |
| v2dp_B (production) | TC1 | 4 | 2026Q4 | 87 | 0.4 | 82.5 | 5.7 | 4.5 | 76.5 | 0.0 |
| v2dp_B (production) | TC1 | 8 | 2027Q4 | 87 | 0.4 | 82.5 | 13.9 | 9.1 | 63.6 | 0.0 |
| v2dp_B (production) | TC1 | 12 | 2028Q4 | 87 | 0.4 | 82.5 | 21.0 | 14.5 | 51.0 | 0.0 |
| v2dp_B (production) | TC2 non-RRI | 4 | 2026Q4 | 205 | 83.4 | 0.4 | 0.0 | 0.2 | 121.4 | 121.0 |
| v2dp_B (production) | TC2 non-RRI | 8 | 2027Q4 | 205 | 123.7 | 81.1 | 4.1 | 2.2 | 75.0 | 0.0 |
| v2dp_B (production) | TC2 non-RRI | 12 | 2028Q4 | 205 | 123.7 | 81.1 | 12.2 | 5.1 | 63.9 | 0.0 |
| v2dp_B (production) | TC2 RRI | 4 | 2026Q4 | 26 | 3.8 | 0.1 | 0.0 | 0.0 | 22.2 | 22.1 |
| v2dp_B (production) | TC2 RRI | 8 | 2027Q4 | 26 | 6.0 | 19.9 | 0.9 | 0.6 | 18.4 | 0.0 |
| v2dp_B (production) | TC2 RRI | 12 | 2028Q4 | 26 | 6.0 | 19.9 | 2.9 | 1.6 | 15.5 | 0.0 |
| v2dp_B (production) | non-cycle | 4 | 2026Q4 | 432 | 10.9 | 13.5 | 39.5 | 44.0 | 337.6 | 46.6 |
| v2dp_B (production) | non-cycle | 8 | 2027Q4 | 432 | 17.7 | 21.7 | 71.4 | 81.4 | 261.5 | 29.3 |
| v2dp_B (production) | non-cycle | 12 | 2028Q4 | 432 | 22.0 | 26.7 | 95.8 | 111.3 | 203.0 | 18.7 |
| v2dp_B (production) | all | 4 | 2026Q4 | 750 | 98.5 | 96.5 | 45.1 | 48.7 | 557.6 | 189.8 |
| v2dp_B (production) | all | 8 | 2027Q4 | 750 | 147.9 | 205.2 | 90.3 | 93.4 | 418.5 | 29.3 |
| v2dp_B (production) | all | 12 | 2028Q4 | 750 | 152.1 | 210.2 | 131.9 | 132.5 | 333.5 | 18.7 |

Share still in studies at 2027Q4:

| group | n | v2q | v2dp_B |
|---|---|---|---|
| TC1 | 87 | 47.0% | 0.0% |
| TC2 non-RRI | 205 | 74.9% | 0.0% |
| TC2 RRI | 26 | 89.1% | 0.0% |
| non-cycle | 432 | 6.8% | 6.8% |

TC2 DP3 (2027Q1), event view (exposed = expected in studies at the start of the quarter):

| group | model | n_projects | expected_exposed | expected_withdrawals_2027Q1 | share |
|---|---|---|---|---|---|
| TC2 non-RRI | v2q | 205 | 177.29 | 5.40 | 0.03 |
| TC2 non-RRI | v2dp_B (production) | 205 | 121.04 | 40.04 | 0.33 |
| TC2 RRI | v2q | 26 | 24.25 | 0.36 | 0.01 |
| TC2 RRI | v2dp_B (production) | 26 | 22.13 | 2.21 | 0.10 |

### Format check against the engine

Engine (read-only): `engine/forecast.py` `outcomes_v2` returns, per project, `outcomes.quarters`: one entry per quarter k = 1..40 with `quarter_index`, `quarter` (origin + k), cumulative `ia`, `withdraw_pre_ia`, `withdraw_post_ia`, `cod`, `still_waiting` (in studies + holding IA) and `beyond_validated`; plus record-level `origin`, `stage_at_origin`, `scenario_id`, `variant`. It is JSON inside `forecast_v2` records; the engine has no flat per-quarter export.

`ticket13f_forecast_2025q4.csv` columns: queue_id, project_key, model_version, scenario_id, origin, stage_at_origin, cycle_group, quarter_index, quarter, ia, withdraw_pre_ia, withdraw_post_ia, cod, still_waiting, beyond_validated. 60,000 rows (750 projects x 40 quarters x 2 models). Identity withdraw_pre + withdraw_post + cod + still_waiting = 1: max error 6.9e-15. IA holders' `ia` is 0 (new signings only), as in the engine. `beyond_validated` uses the engine's validated horizons {'ia': 12, 'withdraw_pre_ia': 4, 'withdraw_post_ia': 12, 'cod': 12, 'still_waiting': 4}.

Drop-in: **no, it needs engine-side changes.** (1) The engine computes outcomes on request from an artifact (transition tables + exact chain); nothing reads precomputed paths, so it needs either a pjm_beta_v2dp model version that applies the DP layer inside `_simulate_many_v2` (reading dp_schedule.json, dp_production.json, population.json) or a loader keyed on queue_id. (2) The tables here are fitted on the v2q panel (TC2 dates fixed), not the shipped pjm_beta_v2 panel, so even v2q rows differ from the engine's v2. (3) The engine's `ia_date_sensitivity` lo/hi come from several IA-date variants; this file has the central run only. (4) The engine needs the cycle group and RRI flag per profile and the population flag. Column names and the cumulative definitions already match.

## 6. Consistency with 13c (no refit)

13c's 2025Q4 backtest, truth view 'AH2-AJ1 queues excluded', from `ticket13c_backtest_2025q4.csv`:

| outcome | group | model | n | observed | predicted | ratio | skill | significant |
|---|---|---|---|---|---|---|---|---|
| withdrawn by 2026Q3 | all | trailing_8q | 750 | 131 | 132.720 | 1.013 |  | False |
| withdrawn by 2026Q3 | all | pjm_beta_v1 | 750 | 131 | 136.820 | 1.044 | -0.024 | False |
| withdrawn by 2026Q3 | all | v2q | 750 | 131 | 67.550 | 0.516 | -0.106 | True |
| withdrawn by 2026Q3 | all | v2dp_A | 750 | 131 | 139.710 | 1.067 | 0.013 | False |
| withdrawn by 2026Q3 | all | v2dp_B | 750 | 131 | 136.080 | 1.039 | 0.010 | False |
| withdrawn by 2026Q3 | TC1 | trailing_8q | 87 | 8 | 21.108 | 2.639 |  | False |
| withdrawn by 2026Q3 | TC1 | pjm_beta_v1 | 87 | 8 | 20.777 | 2.597 | -0.036 | False |
| withdrawn by 2026Q3 | TC1 | v2q | 87 | 8 | 8.898 | 1.112 | 0.214 | False |
| withdrawn by 2026Q3 | TC1 | v2dp_A | 87 | 8 | 8.898 | 1.112 | 0.214 | False |
| withdrawn by 2026Q3 | TC1 | v2dp_B | 87 | 8 | 4.714 | 0.589 | 0.190 | False |
| withdrawn by 2026Q3 | TC2 non-RRI | trailing_8q | 205 | 68 | 51.646 | 0.759 |  | False |
| withdrawn by 2026Q3 | TC2 non-RRI | pjm_beta_v1 | 205 | 68 | 62.053 | 0.913 | 0.021 | False |
| withdrawn by 2026Q3 | TC2 non-RRI | v2q | 205 | 68 | 18.375 | 0.270 | -0.323 | False |
| withdrawn by 2026Q3 | TC2 non-RRI | v2dp_A | 205 | 68 | 86.821 | 1.277 | 0.001 | False |
| withdrawn by 2026Q3 | TC2 non-RRI | v2dp_B | 205 | 68 | 87.377 | 1.285 | -0.001 | False |
| withdrawn by 2026Q3 | TC2 RRI | trailing_8q | 26 | 1 | 3.971 | 3.971 |  | False |
| withdrawn by 2026Q3 | TC2 RRI | pjm_beta_v1 | 26 | 1 | 2.690 | 2.690 | 0.224 | False |
| withdrawn by 2026Q3 | TC2 RRI | v2q | 26 | 1 | 1.346 | 1.346 | 0.334 | False |
| withdrawn by 2026Q3 | TC2 RRI | v2dp_A | 26 | 1 | 5.059 | 5.059 | -0.113 | False |
| withdrawn by 2026Q3 | TC2 RRI | v2dp_B | 26 | 1 | 5.057 | 5.057 | -0.113 | False |
| withdrawn by 2026Q3 | non-cycle | trailing_8q | 432 | 54 | 55.991 | 1.037 |  | False |
| withdrawn by 2026Q3 | non-cycle | pjm_beta_v1 | 432 | 54 | 51.301 | 0.950 | -0.066 | False |
| withdrawn by 2026Q3 | non-cycle | v2q | 432 | 54 | 38.931 | 0.721 | -0.014 | False |
| withdrawn by 2026Q3 | non-cycle | v2dp_A | 432 | 54 | 38.931 | 0.721 | -0.014 | False |
| withdrawn by 2026Q3 | non-cycle | v2dp_B | 432 | 54 | 38.931 | 0.721 | -0.014 | False |
| still active at 2026Q3 | all | trailing_8q | 750 | 601 | 585.540 | 0.974 |  | False |
| still active at 2026Q3 | all | pjm_beta_v1 | 750 | 601 | 585.060 | 0.973 | -0.006 | False |
| still active at 2026Q3 | all | v2q | 750 | 601 | 647.210 | 1.077 | -0.094 | True |
| still active at 2026Q3 | all | v2dp_A | 750 | 601 | 575.070 | 0.957 | 0.014 | False |
| still active at 2026Q3 | all | v2dp_B | 750 | 601 | 577.140 | 0.960 | 0.014 | False |
| still active at 2026Q3 | TC1 | trailing_8q | 87 | 79 | 65.190 | 0.825 |  | False |
| still active at 2026Q3 | TC1 | pjm_beta_v1 | 87 | 79 | 65.733 | 0.832 | -0.013 | False |
| still active at 2026Q3 | TC1 | v2q | 87 | 79 | 76.902 | 0.973 | 0.224 | False |
| still active at 2026Q3 | TC1 | v2dp_A | 87 | 79 | 76.902 | 0.973 | 0.224 | False |
| still active at 2026Q3 | TC1 | v2dp_B | 87 | 79 | 79.482 | 1.006 | 0.239 | False |
| still active at 2026Q3 | TC2 non-RRI | trailing_8q | 205 | 137 | 152.360 | 1.112 |  | False |
| still active at 2026Q3 | TC2 non-RRI | pjm_beta_v1 | 205 | 137 | 142.480 | 1.040 | 0.018 | False |
| still active at 2026Q3 | TC2 non-RRI | v2q | 205 | 137 | 186.370 | 1.360 | -0.323 | False |
| still active at 2026Q3 | TC2 non-RRI | v2dp_A | 205 | 137 | 117.950 | 0.861 | -0.004 | False |
| still active at 2026Q3 | TC2 non-RRI | v2dp_B | 205 | 137 | 117.430 | 0.857 | -0.006 | False |
| still active at 2026Q3 | TC2 RRI | trailing_8q | 26 | 25 | 21.687 | 0.867 |  | False |
| still active at 2026Q3 | TC2 RRI | pjm_beta_v1 | 26 | 25 | 23.278 | 0.931 | 0.249 | False |
| still active at 2026Q3 | TC2 RRI | v2q | 26 | 25 | 24.648 | 0.986 | 0.358 | False |
| still active at 2026Q3 | TC2 RRI | v2dp_A | 26 | 25 | 20.935 | 0.837 | -0.075 | False |
| still active at 2026Q3 | TC2 RRI | v2dp_B | 26 | 25 | 20.937 | 0.837 | -0.075 | False |
| still active at 2026Q3 | non-cycle | trailing_8q | 432 | 360 | 346.300 | 0.962 |  | False |
| still active at 2026Q3 | non-cycle | pjm_beta_v1 | 432 | 360 | 353.570 | 0.982 | -0.029 | False |
| still active at 2026Q3 | non-cycle | v2q | 432 | 360 | 359.290 | 0.998 | -0.008 | False |
| still active at 2026Q3 | non-cycle | v2dp_A | 432 | 360 | 359.290 | 0.998 | -0.008 | False |
| still active at 2026Q3 | non-cycle | v2dp_B | 432 | 360 | 359.290 | 0.998 | -0.008 | False |

Counts vs step 2's forecast population:

| group | n_13c_excluded_view | n_13f_forecast | match |
|---|---|---|---|
| TC1 | 87 | 87 | True |
| TC2 non-RRI | 205 | 205 | True |
| TC2 RRI | 26 | 26 | True |
| non-cycle | 432 | 432 | True |
| all | 750 | 750 | True |

13c excluded every project in the four prefixes; step 2 excludes those not active at 2026Q3. They coincide because no closed-queue project is active at 2026Q3.

## Notes

- population.json and dp_production.json are inputs for the engine-wiring ticket; nothing reads them yet.
- The production DP2 share includes TC2 DP2 (2026Q3), so the origin check in section 4 is in-sample for TC2.
- Closed-queue projects keep their rows: their waste so far is real; only the forecast skips them.

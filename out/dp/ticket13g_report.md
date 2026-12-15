# Ticket 13g: v2dp-B in the engine behind PJM_ENGINE_MODEL=pjm_beta_v2dp

Branch model-v2, pinned env (model/.venv, Python 3.9.6 / pandas 2.3.3). No commits. Engine default stays pjm_beta_v2. Script: `out/dp/ticket13g.py`. Artifact `pjm_beta_v2dp` (data version `pjm_v2q_tc1patch_thru2025_v1`, git-ignored under research/pjm_quarterly/outputs/engine).

## Summary

- Flag set: 13/13 v2dp checks pass.
- Flag unset: suite results and byte-identity are under Tests (from the runner logs).
- Reproduction (before conditioning): the engine matches 13f within 0.02 projects on every group total at 4/8/12q, once 13f is adjusted for the 9 TC1 projects. TC2 DP3 matches within 0.0005.
- After the 2026Q3 known-status update, the 750 forecast projects are expected to have 93.2, 146.4, 150.6 withdrawals before IA at 4/8/12q, with 553.1, 412.3, 328.7 still waiting.
- TC2 DP3 (2027Q1), after conditioning: non-RRI 43.7 expected withdrawals out of 132.2 exposed; RRI 2.46 out of 24.6.
- **Correction to the ticket:** of the 9 open-queue projects 13f counted as 'withdrawn with no date', only 2 are Withdrawn in the export. The other 7 are 'In Service' with no date: 13f's check counted every 'unknown: censored at 2025Q4' row, and its label was wrong. The 2 became known_withdrawn_by_2026q3 with no quarter. The in-service ones get known_status 'in service by 2026Q3' and no conditioning, because the ticket defines none for in-service projects. This is a decision for you.

## 1. Patches

`out/dp/ticket13g_tc1_ia_patch.csv` (83 rows) holds every dated TC1 agreement from 13d (FERC effective dates in ticket13d_gia_pdf_dates.csv, with 13d's date rules as in ticket13d_survivors.csv). 9 change the 2025Q4-origin panel. The rest are kept for reference with the reason in `note`:

| note | n |
|---|---|
| IA date after 2025Q4: future information for the 2025Q4 origin (kept for reference) | 70 |
| already holding an IA in the v2q panel | 4 |
| in studies at 2025Q4 in the v2q panel; agreement effective in 2025Q4 -> IA in 2025Q4 | 9 |

The patch is applied in `engine/v2dp.patched_panel()` when the artifact is built. Each patched row's 2025Q4 studies row gets outcome = IA (ia_source = ticket13g_tc1_pdf), and the records snapshot gets ia_q = 2025Q4. out/dp/panel_pjm_v2q.parquet is not modified.

The 9 flagged TC1 projects now hold an IA at 2025Q4:


| q_id | stage_2025Q4_before | stage_2025Q4_after | quarters_in_stage_after | ia_q |
|---|---|---|---|---|
| AF1-123 | in studies | IA held | 1 | 2025Q4 |
| AF1-124 | in studies | IA held | 1 | 2025Q4 |
| AF1-125 | in studies | IA held | 1 | 2025Q4 |
| AF1-128 | in studies | IA held | 1 | 2025Q4 |
| AF2-120 | in studies | IA held | 1 | 2025Q4 |
| AF2-222 | in studies | IA held | 1 | 2025Q4 |
| AG1-135 | in studies | IA held | 1 | 2025Q4 |
| AG1-153 | in studies | IA held | 1 | 2025Q4 |
| AG1-536 | in studies | IA held | 1 | 2025Q4 |

TC1 forecast projects by stage at 2025Q4:


| stage_2025Q4 | before (13f) | after (13g patch) |
|---|---|---|
| in studies | 83 | 74 |
| IA held | 4 | 13 |

`out/dp/ticket13g_status_patch.csv` lists the open-queue projects whose export status has no date:


| q_id | cycle_group | stage_2025Q4 | export_raw_status | known_status_2026q3 |
|---|---|---|---|---|
| AB2-136 | non-cycle | IA held | In Service | in service by 2026Q3 (PJM export, no date) |
| AD1-025 | non-cycle | IA held | In Service | in service by 2026Q3 (PJM export, no date) |
| AD1-039 | non-cycle | in studies | In Service | in service by 2026Q3 (PJM export, no date) |
| AD1-128 | non-cycle | in studies | In Service | in service by 2026Q3 (PJM export, no date) |
| AE1-074 | non-cycle | IA held | In Service | in service by 2026Q3 (PJM export, no date) |
| AE1-243 | non-cycle | IA held | In Service | in service by 2026Q3 (PJM export, no date) |
| AF1-268 | non-cycle | IA held | Withdrawn | withdrawn by 2026Q3 (PJM export, no date) |
| AG1-191 | non-cycle | IA held | In Service | in service by 2026Q3 (PJM export, no date) |
| AG1-368 | non-cycle | IA held | Withdrawn | withdrawn by 2026Q3 (PJM export, no date) |

Known status of the 750 forecast projects (`ticket13g_project_status.csv`, copied into the artifact): active 601, in_service 18, withdrawn 131. The 509 closed-queue projects are `closed`.

## 2. Model version pjm_beta_v2dp

- Base: model_v2 refit on the v2q panel plus the patch (train 2005Q1-2025Q4), using v2q's in-studies and post-IA hazards (observed 2021+ post-IA withdrawal, as in v2). Max abs difference from 13f's fit in the coefficients used in forecasts, by stage: studies 0.019 (('tech_Wind', 'ia')), ia 0.000 (-). The fit-only wave dummies differ by up to studies 0.066 (('wave_TC1_2025Q4', 'ia')), ia 0.000 (-). The differences are not exactly 0 because the 9 new 2025Q4 IAs are training events. The TC1 2025Q4 wave dummy absorbs most of the change, and it is 0 in forecasts.
- DP layer: variant B. The artifact carries copies of dp_production.json, dp_schedule.json and population.json, plus project_status.csv and dp_extras.json. These are hashed in the manifest and read at load time. engine/v2dp.py contains no rates or dates.
- Registration: `PJM_ENGINE_MODEL=pjm_beta_v2dp` makes v2dp the default and adds it to models_available. With the variable unset, the API offers exactly v1 and v2, as before. Build: `python -m engine.v2dp`, run from research/pjm_quarterly. It follows build_artifact_v2: fits pickle, peers, ref_pos_v1 (copied from v2; v2dp uses it only for user-defined profiles), support thresholds, registry, config, c_hazards, warnings and a manifest with file and code hashes.
- IA-date variants: base_observed only. Every output's basis block carries `ia_date_sensitivity_note: "not available for v2dp ..."`. The `ia_date_sensitivity` rows keep `central`, with `lo`/`hi` set to null.
- **Queue position (decision for you):** v1 and v2 hold every profile at ref_pos_v1. v2dp uses each 2025Q4 queue project's actual mw_ahead/n_ahead at the origin instead (v2q panel), because those are the covariates the model is fit on and that 13f's production forecast used. ref_pos_v1 stays for user-defined profiles. This is recorded in config.queue_position_policy, provenance.queue_position (`actual_2025Q4` / `ref_pos_v1`), drivers.held_constant.queue_position.v2dp and outcomes.queue_position. With ref_pos_v1 instead, the 13f reproduction fails: group totals move by up to 2.4 projects for withdrawals before IA, and by up to 27.9 on any output (non-cycle COD at 12q falls from about 111 to 83). See the reproduction table.

- Support check: 17 of the 750 fail the engine's existing support check, which v2 applies too (`ticket13g_out_of_support.csv`). These are MW outside the 1st-99th percentile for the technology (14) or more than 40 quarters in stage (3). They return `outcomes.available = false` as in v2. By group: non-cycle 7, TC2 non-RRI 4, TC1 3, TC2 RRI 3. 13f forecast them. To keep the 750-project totals and the reproduction like-for-like, the script adds them with the same v2dp arithmetic (actual 2025Q4 position, as v2dp) outside the engine.
- 'IA Executed' with no date: 98 forecast projects have this LBNL phase but no IA date. v2 does not model them (signed_undated). v2dp follows the v2q panel (and 13f) and forecasts them from studies; each one's outcomes carry `ia_undated_note`. **This is a decision for you:** it keeps 13f's population, but it differs from v2's rule.

## 3. Known status as of 2026Q3 (origin stays 2025Q4)

- closed_queue: `outcomes.available = false` and `status = "queue closed (moved to Cycle 1)"`. These projects get no forecast and no simulation (reason `queue_closed`). The project block (MW, quarters in queue, quarters in stage) is filled as before.
- Withdrawn by 2026Q3: degenerate quarter tables, with stay = 1 until the withdrawal quarter and withdrawal = 1 in it. A project in studies at origin withdraws before IA, and one holding an IA withdraws after IA. The quarter comes from the export date; undated withdrawals use quarter 3 (2026Q3) and are labelled 'by 2026Q3'.
- Active at 2026Q3: exact conditioning on no withdrawal in 2026Q1-Q3. This is an h-transform of the quarter tables (withdrawal set to 0, with the remaining transitions reweighted by the probability of no withdrawal through 2026Q3). The paths without withdrawal keep their relative weights, which renormalises them exactly. IA is not conditioned. The deterministic chain and the Monte Carlo use the same conditioned tables.
- `as_of = "2026Q3 (withdrawals from PJM export)"` is set on the outcomes block, on each output's basis and on config.output_basis (meta).

## 4. API (/api/compare/outcomes, v2dp only, additive)

Each project in the response now carries `cycle_group`, `rri`, `population_flag`, `known_status_2026q3` and `next_dp` {name, quarter, withdrawal_share, n_exposed, p_exposed, p_withdraw_at_dp, n_exposed_note}. n_exposed is the expected number of the project's cycle group in studies at the start of the DP quarter (forecast population, after conditioning), and p_exposed is this project's own probability. The same fields are in `outcomes`, along with `as_of`, `known_status_note` and `dp_warnings`. The response gets a top-level `warnings` list with one line each:

- TC1: small sample. 87 TC1 projects are forecast from 2025Q4 (74 in studies, 13 holding an IA, after the Ticket 13g TC1 IA patch), so TC1 shares rest on few projects.
- Non-cycle: withdrawals are under-predicted. Backtests: 53% of observed withdrawals before IA at origin 2024Q4 (68 vs 127, Ticket 13c) and 72% of the export's withdrawals 2026Q1-Q3 (38.9 vs 54.0, Ticket 13f). The DP layer does not change non-cycle projects.
- Agreement lag measured on one cycle: the final-DP -> signed-agreement lag comes from TC1 only (85 final-DP survivors, Ticket 13d); TC2's lag may differ.

All existing fields are kept with the same meaning. The only value changes are `scenario_id` = "pjm.v2dp.default" and the null lo/hi above. A pjm_beta_v2 request gets the v2 response unchanged.

## 5. Tests

Flag unset (base = before any engine edit, after = with the 13g changes). The ticket's 'web compare 7/7' is the fourth file of `npm run test:compare`, which runs 4 test files:


| run | suite | passed | failed | result |
|---|---|---|---|---|
| base | v2_tests | 10 | 0 | ALL PASS |
| base | tests | 8 | 0 | ALL PASS |
| base | fast_tests | 6 | 0 | ALL PASS |
| base | sim_tests | 11 | 0 | ALL PASS |
| base | web npm run test:compare (8/8, 8/8, 9/9, 7/7) | 32 | 0 | ALL PASS |
| after | v2_tests | 10 | 0 | ALL PASS |
| after | tests | 8 | 0 | ALL PASS |
| after | fast_tests | 6 | 0 | ALL PASS |
| after | sim_tests | 11 | 0 | ALL PASS |
| after | web npm run test:compare (8/8, 8/8, 9/9, 7/7) | 32 | 0 | ALL PASS |

Byte identity of the flag-unset outputs:

```
Flag unset. Base = suites on the engine before any 13g edit; after = with the 13g edits.
Suite output files (research/pjm_quarterly/outputs/engine):
  test_results.json, sim_test_results.json, v2_test_results.json: byte-identical
  fast_test_results.json: identical after masking wall-clock fields (generated_at, *_s timings): True
  v2_examples_outcomes.json: identical after masking wall-clock fields (generated_at, *_s timings): True
  exports/ (v1 export, 3 files): byte-identical
  (the masked fields also differ between two runs of unchanged code: wall-clock time)
Direct check (original engine code vs 13g engine code, same inputs, fixed generated_at): 20 items, identical = True
  v1 + v2: forecasts for all 1,259 active records, compare of 3 user profiles, 41-profile simulation, meta (minus clock fields);
  v2 outcomes API (2 projects, 40q) outcomes + simulation blocks; error messages for v1 outcomes and for model_version=pjm_beta_v2dp
  default model pjm_beta_v2; models_available ['pjm_beta_v1', 'pjm_beta_v2']; v2dp request -> 'model_version must be one of pjm_beta_v1, pjm_beta_v2'
```

Flag set (`PJM_ENGINE_MODEL=pjm_beta_v2dp`):


| test | pass | detail |
|---|---|---|
| outcomes sum to 1 per project-quarter (withdraw pre + post + COD + still waiting) | True | 29,320 project-quarters checked, 0 violations |
| closed-queue projects return no forecast | True | 509 closed-queue projects: outcomes available False, status 'queue closed (moved to Cycle 1)', p_ia None; 0 violations |
| known-withdrawn projects return withdrawal = 1 (in the right stage and quarter) | True | 131 served projects; 0 violations |
| still-active projects have 0 withdrawal mass in 2026Q1-Q3 | True | 584 served projects; 0 violations |
| engine stage / quarters-in-stage == 13g panel profiles (forecast population) | True | 733 served projects |
| engine chain == research chain (13d run_13d) on the same tables, before conditioning | True | max abs diff 1.1e-16 |
| refit on the patched panel: forecast coefficients vs 13f's fit (~0; wave dummies are fit-only, reported separately) | True | max abs diff studies 1.92e-02 (('tech_Wind', 'ia')), ia 0.00e+00 (-); wave dummies studies 6.59e-02 (('wave_TC1_2025Q4', 'ia')), ia 0.00e+00 (-) |
| Monte Carlo == exact chain on the v2dp quarter tables (parity gate, 10,000 paths, 40 quarters) | True | status passed; max /z/ by project {'TC2 non-RRI in studies (AG2-014)': 1.82, 'TC1 in studies (AE1-092)': 1.79, 'non-cycle holding an IA (AA1-038)': 1.46, 'withdrawn, dated (studies) (AD1-106)': 0.0, 'withdrawn, no date (IA held) (AF1-268)': 0.0, 'TC2 RRI in studies (AH1-679)': 2.14} |
| closed-queue project is not simulated | True | reason queue_closed |
| simulation reproducible (same request -> same output_sha256) | True | be9248a82dfaedd9 |
| API meta with the flag set: default model pjm_beta_v2dp, v2 and v1 still offered | True | models_available ['pjm_beta_v1', 'pjm_beta_v2', 'pjm_beta_v2dp']; scenarios ['pjm.v2dp.default'] |
| API outcomes (v2dp): additive fields present, existing fields unchanged in name | True | 3 projects; warnings 3; validation passed |
| API outcomes with model_version=pjm_beta_v2 under the flag: no v2dp fields | True | v2 response keys unchanged |

### Reproduction of 13f (before conditioning)

Withdrawals before IA and still waiting, all 750 forecast projects:


| view | wd_pre_4q | wd_pre_8q | wd_pre_12q | still_4q | still_8q | still_12q |
|---|---|---|---|---|---|---|
| 13f published (ticket13f_forecast_2025q4.csv) | 98.53 | 147.89 | 152.15 | 557.62 | 418.47 | 333.48 |
| 13f with the 9 TC1 projects replaced by the engine's rows (= the adjustment) | 98.49 | 147.84 | 152.11 | 557.29 | 418.15 | 333.17 |
| research chain, 13g fit, actual queue position (as 13f) | 98.50 | 147.86 | 152.13 | 557.28 | 418.14 | 333.16 |
| research chain, 13g fit, ref_pos_v1 (v1/v2 policy; not used by v2dp) | 100.91 | 149.75 | 154.30 | 567.53 | 436.01 | 354.20 |
| engine pjm_beta_v2dp, before conditioning | 98.50 | 147.86 | 152.13 | 557.28 | 418.14 | 333.16 |

**Adjustment for the 9 TC1 changes:** 13f had these 9 projects in studies. Its layer let them sign at the measured lag (k = 1: 86% conditional, k = 2: the rest), with withdrawals only through the model in-studies rate. They now hold an IA from 2025Q4 and follow v2's post-IA hazards. The adjustment replaces 13f's rows for the 9 with the engine's rows. Its effect on TC1 group totals (adjusted minus published):


| horizon_q | withdraw_pre_ia | ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|
| 4 | -0.04 | -8.95 | 0.21 | 0.17 | -0.34 |
| 8 | -0.04 | -8.95 | 0.23 | 0.13 | -0.32 |
| 12 | -0.04 | -8.95 | 0.17 | 0.17 | -0.30 |

Engine before conditioning vs 13f adjusted: max |diff| over every group x {4,8,12}q x output = 0.023 projects (tolerance 0.5). The remaining gap is the refit (the 9 new IA events are training data). On identical tables, the engine chain equals the research chain to 1e-16.

TC2 DP3, before conditioning (13f: non-RRI exposed 121.04 / withdrawals 40.04; RRI 22.13 / 2.21):


| group | n_projects | quarter | expected_exposed | expected_withdrawals | share | 13f_exposed | 13f_withdrawals |
|---|---|---|---|---|---|---|---|
| TC2 non-RRI | 205 | 2027Q1 | 121.04 | 40.04 | 0.33 | 121.04 | 40.04 |
| TC2 RRI | 26 | 2027Q1 | 22.13 | 2.21 | 0.10 | 22.13 | 2.21 |

### After conditioning (known status 2026Q3)

All 750 forecast projects. The 17 out-of-support projects use the same v2dp arithmetic, computed by the script; the engine does not serve them:


| n | horizon_q | quarter | ia | withdraw_pre_ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|---|
| 750 | 4 | 2026Q4 | 79.92 | 93.20 | 56.80 | 46.88 | 553.12 |
| 750 | 8 | 2027Q4 | 197.82 | 146.38 | 101.63 | 89.74 | 412.25 |
| 750 | 12 | 2028Q4 | 202.58 | 150.60 | 143.33 | 127.41 | 328.66 |

Served by the engine only (n = 733):


| n | horizon_q | quarter | ia | withdraw_pre_ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|---|
| 733 | 4 | 2026Q4 | 78.69 | 92.95 | 56.64 | 45.88 | 537.53 |
| 733 | 8 | 2027Q4 | 191.23 | 144.21 | 100.47 | 87.86 | 400.46 |
| 733 | 12 | 2028Q4 | 195.90 | 148.21 | 141.00 | 124.73 | 319.06 |

By group:


| group | n | horizon_q | quarter | ia | withdraw_pre_ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|---|---|
| TC1 | 87 | 4 | 2026Q4 | 66.96 | 7.00 | 2.77 | 4.39 | 72.84 |
| TC1 | 87 | 8 | 2027Q4 | 66.96 | 7.00 | 10.73 | 8.73 | 60.54 |
| TC1 | 87 | 12 | 2028Q4 | 66.96 | 7.00 | 17.68 | 13.86 | 48.47 |
| TC2 non-RRI | 205 | 4 | 2026Q4 | 0.40 | 72.17 | 0.01 | 0.26 | 132.56 |
| TC2 non-RRI | 205 | 8 | 2027Q4 | 88.51 | 116.21 | 4.44 | 2.47 | 81.88 |
| TC2 non-RRI | 205 | 12 | 2028Q4 | 88.51 | 116.21 | 13.20 | 5.68 | 69.91 |
| TC2 RRI | 26 | 4 | 2026Q4 | 0.06 | 1.37 | 0.00 | 0.01 | 24.62 |
| TC2 RRI | 26 | 8 | 2027Q4 | 22.14 | 3.85 | 1.04 | 0.71 | 20.40 |
| TC2 RRI | 26 | 12 | 2028Q4 | 22.14 | 3.85 | 3.20 | 1.73 | 17.22 |
| non-cycle | 432 | 4 | 2026Q4 | 12.49 | 12.66 | 54.02 | 42.22 | 323.09 |
| non-cycle | 432 | 8 | 2027Q4 | 20.21 | 19.32 | 85.41 | 77.83 | 249.44 |
| non-cycle | 432 | 12 | 2028Q4 | 24.97 | 23.53 | 109.25 | 106.15 | 193.07 |

TC2 DP3 expected withdrawals after conditioning:


| group | n_projects | quarter | expected_exposed | expected_withdrawals | share |
|---|---|---|---|---|---|
| TC2 non-RRI | 205 | 2027Q1 | 132.18 | 43.72 | 0.33 |
| TC2 RRI | 26 | 2027Q1 | 24.56 | 2.46 | 0.10 |

### Worked API examples (`ticket13g_api_examples.json`)

**TC2 non-RRI in studies (AG2-014)**: cycle_group TC2 non-RRI, rri False, population_flag forecast, known_status_2026q3 'active at 2026Q3 (PJM export)', stage at origin studies.
- next_dp: {"name": "TC2 DP3", "quarter": "2027Q1", "withdrawal_share": 0.3308, "n_exposed": 132.1777, "p_exposed": 0.9665, "p_withdraw_at_dp": 0.3197}

| quarter | k | ia | withdraw_pre_ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|
| 2026Q1 | 1 | 0.001 | 0.000 | 0.000 | 0.000 | 1.000 |
| 2026Q3 | 3 | 0.002 | 0.000 | 0.000 | 0.001 | 0.999 |
| 2026Q4 | 4 | 0.003 | 0.030 | 0.000 | 0.001 | 0.969 |
| 2027Q1 | 5 | 0.087 | 0.350 | 0.000 | 0.001 | 0.649 |
| 2027Q4 | 8 | 0.647 | 0.352 | 0.053 | 0.016 | 0.579 |
| 2028Q4 | 12 | 0.647 | 0.352 | 0.133 | 0.038 | 0.477 |
| 2030Q4 | 20 | 0.647 | 0.352 | 0.246 | 0.085 | 0.317 |
| 2035Q4 | 40 | 0.647 | 0.352 | 0.390 | 0.149 | 0.108 |
- dp_warnings: ['agreement_lag_one_cycle']; simulation parity: reconciles

**TC1 in studies (AE1-092)**: cycle_group TC1, rri False, population_flag forecast, known_status_2026q3 'active at 2026Q3 (PJM export)', stage at origin studies.
- next_dp: none (no DP after 2026Q3 for this project)

| quarter | k | ia | withdraw_pre_ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|
| 2026Q1 | 1 | 0.868 | 0.000 | 0.000 | 0.001 | 0.999 |
| 2026Q3 | 3 | 0.999 | 0.000 | 0.000 | 0.048 | 0.952 |
| 2026Q4 | 4 | 0.999 | 0.000 | 0.014 | 0.068 | 0.918 |
| 2027Q1 | 5 | 0.999 | 0.000 | 0.028 | 0.088 | 0.885 |
| 2027Q4 | 8 | 0.999 | 0.000 | 0.092 | 0.140 | 0.768 |
| 2028Q4 | 12 | 0.999 | 0.000 | 0.161 | 0.223 | 0.616 |
| 2030Q4 | 20 | 0.999 | 0.000 | 0.256 | 0.364 | 0.380 |
| 2035Q4 | 40 | 0.999 | 0.000 | 0.364 | 0.519 | 0.117 |
- dp_warnings: ['tc1_small_sample', 'agreement_lag_one_cycle']; simulation parity: reconciles

**non-cycle holding an IA (AA1-038)**: cycle_group non-cycle, rri False, population_flag forecast, known_status_2026q3 'active at 2026Q3 (PJM export)', stage at origin ia.
- next_dp: none (no DP after 2026Q3 for this project)

| quarter | k | ia | withdraw_pre_ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|
| 2026Q1 | 1 | 0.000 | 0.000 | 0.000 | 0.075 | 0.925 |
| 2026Q3 | 3 | 0.000 | 0.000 | 0.000 | 0.205 | 0.795 |
| 2026Q4 | 4 | 0.000 | 0.000 | 0.022 | 0.260 | 0.718 |
| 2027Q1 | 5 | 0.000 | 0.000 | 0.041 | 0.310 | 0.648 |
| 2027Q4 | 8 | 0.000 | 0.000 | 0.089 | 0.433 | 0.477 |
| 2028Q4 | 12 | 0.000 | 0.000 | 0.134 | 0.548 | 0.317 |
| 2030Q4 | 20 | 0.000 | 0.000 | 0.184 | 0.676 | 0.140 |
| 2035Q4 | 40 | 0.000 | 0.000 | 0.218 | 0.764 | 0.018 |
- dp_warnings: ['noncycle_under_prediction']; simulation parity: reconciles

## 6. Engine files changed

- `research/pjm_quarterly/engine/v2dp.py`: new: the pjm_beta_v2dp model version (DP layer B, known-status layer, actual-2025Q4 queue position, time-varying chain + Monte Carlo runner, artifact build/load)
- `research/pjm_quarterly/engine/artifact.py`: register MODEL_VERSION_V2DP; is_v2() also true for v2dp (same v2 code paths), is_v2dp(); load_artifact() loads the v2dp extras
- `research/pjm_quarterly/engine/forecast.py`: v2dp hooks (gated on is_v2dp): known status in _plan, v2dp chain in _simulate_many_v2, additive outcome fields, _assemble hook (queue-position provenance, closed-queue copy)
- `research/pjm_quarterly/engine/simulate.py`: v2dp scenario/horizon entries; time-varying path runner for v2dp; 'queue_closed' not-simulated reason
- `research/pjm_quarterly/engine/api.py`: v2dp offered only when PJM_ENGINE_MODEL=pjm_beta_v2dp; outcomes accepts v2dp and adds the additive fields and warnings

No UI/web code, model/pjmq code or source data was changed. New out/dp files: ticket13g.py, ticket13g_tc1_ia_patch.csv, ticket13g_status_patch.csv, ticket13g_project_status.csv, ticket13g_dp_warnings.json, ticket13g_totals.csv, ticket13g_tc2_dp3.csv, ticket13g_tc1_nine.csv, ticket13g_tests.csv, ticket13g_forecast_2025q4.csv, ticket13g_api_examples.json and ticket13g_report.md. The project-level CSVs and JSON are LBNL/PJM derivatives: do not commit them.


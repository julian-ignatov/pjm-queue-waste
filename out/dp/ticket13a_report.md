# Ticket 13a: TC2 queue dates, cycle field, decision-point survival table

Branch model-v2, pinned env (model/.venv, Python 3.9.6). Nothing committed; engine default, shipped panel and artifacts unchanged. Script: `out/dp/ticket13a.py`.

## Part 1. Panel variant v2q

- `cycle` kept from LBNL `cluster`: none 6774, TC2 581, TC1 311 (projects in the panel).
- `is_rri` (Ticket 11 rule, from the PJM Cycle export): 77 panel projects. 31 RRI projects carry a 2025 LBNL date and were left unchanged.
- Queue dates restored for 356 TC2 projects: LBNL edition 349, PJM Submitted Date 7. Restored entry years: 2018 1, 2019 2, 2020 17, 2021 336; median shift 3.86 years.

### Step 3. Active projects whose age changes

| origin | active_base | active_v2q | in_both | newly_active | dropped | age_changed | mean age change, changed (q) | mean age change, all in both (q) | cohort_moves | moves_detail | mean age of newly active (q) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024Q4 | 1525 | 1881 | 1525 | 356 | 0 | 0 | 0.00 | 0.00 | 0 |  | 15.27 |
| 2025Q4 | 1259 | 1259 | 1259 | 0 | 0 | 203 | 15.42 | 2.49 | 15 | 2021+->2016-20: 15 |  |

`newly_active` = active in v2q but not in the shipped panel (TC2 projects that, with their 2025 LBNL date, had not yet entered). Cohort groups use q_year: 2016-20 vs 2021+.

### Step 4. v2 refit on v2q, Ticket 12 harness, present view, 4q (pooled)

| outcome | model | n | events | obs | pred | ratio | baseline_ratio | ll_skill | skill_sig |
|---|---|---|---|---|---|---|---|---|---|
| withdraw_pre_ia | v2 (shipped panel) | 7379 | 1471 | 0.199 | 0.098 | 0.492 | 0.575 | -0.113 | True |
| withdraw_pre_ia | v2q (date fix) | 8803 | 1624 | 0.184 | 0.085 | 0.459 | 0.561 | -0.161 | True |
| still_waiting | v2 (shipped panel) | 8835 | 6950 | 0.787 | 0.875 | 1.112 | 1.098 | -0.082 | True |
| still_waiting | v2q (date fix) | 10259 | 8221 | 0.801 | 0.890 | 1.111 | 1.093 | -0.123 | True |
| withdraw_pre_ia_waves_censored | v2 (shipped panel) | 7379 | 569 | 0.080 | 0.098 | 1.233 | 1.439 |  | None |
| withdraw_pre_ia_waves_censored | v2q (date fix) | 8803 | 569 | 0.066 | 0.085 | 1.277 | 1.560 |  | None |

Both rows are re-fit at each origin (2021Q4-2024Q4) on their own panel and scored on their own panel's truth (so the v2q population includes the TC2 projects with restored dates). ll_skill = 1 - LL(v2)/LL(trailing 8q baseline on the same panel). TC2 date-fixed projects in the v2q 4q population: 2021Q4: 356 of 2662; 2022Q4: 356 of 2956; 2023Q4: 356 of 2760; 2024Q4: 356 of 1881.

## Part 2. Decision-point survival table (RRI excluded)

| tech | TC1 DP1 | TC1 DP2 | TC1 DP3 | TC2 DP1 | TC2 DP2 |
|---|---|---|---|---|---|
| solar | 43/170 = 0.25 | 44/127 = 0.35 | 31/83 = 0.37 | 101/252 = 0.40 | 45/151 = 0.30 |
| storage | 38/77 = 0.49 | 14/39 = 0.36 | 7/25 = 0.28 | 46/103 = 0.45 | 17/57 = 0.30 |
| hybrid | 10/37 = 0.27 | 20/27 = 0.74 | 2/7 = 0.29 | 13/33 = 0.39 | 10/20 = 0.50 |
| wind | 8/26 = 0.31 | 4/18 = 0.22 | 3/14 = 0.21 | 3/6 = 0.50 | 0/3 = 0.00 |
| gas/other | 0/2 = 0.00 | 1/2 = 0.50 | 0/1 = 0.00 | 1/7 = 0.14 | 2/6 = 0.33 |
| pooled | 99/312 = 0.32 | 83/213 = 0.39 | 43/130 = 0.33 | 164/401 = 0.41 | 74/237 = 0.31 |

Cells: withdrawn at DP / entering DP = share. TC1 DP exits by date window (+/-45 days) or DP stage; TC2 by stage.

**RRI (TC2, reported separately):** DP1 8/49 = 0.16; DP2 1/41 = 0.02 (95 RRI rows; 46 withdrew at application review).

### Shrunk DP rates (m = 20), pooled over cycles per DP index

| tech | DP1 | DP2 | DP3 |
|---|---|---|---|
| solar | 0.342 | 0.322 | 0.365 |
| storage | 0.457 | 0.327 | 0.303 |
| hybrid | 0.338 | 0.552 | 0.319 |
| wind | 0.353 | 0.268 | 0.283 |
| gas/other | 0.289 | 0.356 | 0.315 |
| pooled | 0.369 | 0.349 | 0.331 |

DP3 is TC1 only.

### Step 6. Within-phase withdrawal rate per quarter (outside DP exits, RRI excluded)

| tech | TC1 rate/q | TC2 rate/q | TC1 withdrawals / project-quarters | TC2 withdrawals / project-quarters |
|---|---|---|---|---|
| solar | 0.000 | 0.043 | 0/800 | 69/1611 |
| storage | 0.000 | 0.074 | 0/271 | 51/693 |
| hybrid | 0.000 | 0.094 | 0/139 | 22/233 |
| wind | 0.000 | 0.114 | 0/122 | 5/44 |
| gas/other | 0.000 | 0.058 | 0/11 | 3/52 |
| pooled | 0.000 | 0.057 | 0/1343 | 150/2633 |

Exposure quarters: TC1 2024Q2-2025Q4, TC2 2025Q1-2026Q3. Per-quarter series in `within_phase.csv`. Pooled per quarter:

| quarter | TC1 within / rate | TC1 DP exits | TC2 within / rate | TC2 DP exits |
|---|---|---|---|---|
| 2024Q2 | 0 / 0.000 | 97 |  | 0 |
| 2024Q3 | 0 / 0.000 | 2 |  | 0 |
| 2024Q4 | 0 / 0.000 | 0 |  | 0 |
| 2025Q1 | 0 / 0.000 | 83 | 50 / 0.091 | 0 |
| 2025Q2 | 0 / 0.000 | 0 | 32 / 0.064 | 0 |
| 2025Q3 | 0 / 0.000 | 0 | 68 / 0.145 | 0 |
| 2025Q4 | 0 / 0.000 | 41 | 0 / 0.000 | 164 |
| 2026Q1 |  | 0 | 0 / 0.000 | 0 |
| 2026Q2 |  | 0 | 0 / 0.000 | 0 |
| 2026Q3 |  | 0 | 0 / 0.000 | 74 |

### Step 8. Leave-one-DP-out check

| event | basis | tech | n_entering | observed | predicted | constant |
|---|---|---|---|---|---|---|
| TC1 DP1 | DP1 of other cycle | solar | 170 | 0.253 | 0.401 | 0.371 |
| TC1 DP1 | DP1 of other cycle | storage | 77 | 0.494 | 0.440 | 0.371 |
| TC1 DP1 | DP1 of other cycle | hybrid | 37 | 0.270 | 0.400 | 0.371 |
| TC1 DP1 | DP1 of other cycle | wind | 26 | 0.308 | 0.430 | 0.371 |
| TC1 DP1 | DP1 of other cycle | gas/other | 2 | 0.000 | 0.340 | 0.371 |
| TC1 DP1 | DP1 of other cycle | pooled | 312 | 0.317 | 0.409 | 0.371 |
| TC1 DP2 | DP2 of other cycle | solar | 127 | 0.346 | 0.300 | 0.352 |
| TC1 DP2 | DP2 of other cycle | storage | 39 | 0.359 | 0.302 | 0.352 |
| TC1 DP2 | DP2 of other cycle | hybrid | 27 | 0.741 | 0.406 | 0.352 |
| TC1 DP2 | DP2 of other cycle | wind | 18 | 0.222 | 0.272 | 0.352 |
| TC1 DP2 | DP2 of other cycle | gas/other | 2 | 0.500 | 0.317 | 0.352 |
| TC1 DP2 | DP2 of other cycle | pooled | 213 | 0.390 | 0.312 | 0.352 |
| TC1 DP3 | pooled across other DPs | solar | 83 | 0.373 | 0.334 | 0.361 |
| TC1 DP3 | pooled across other DPs | storage | 25 | 0.280 | 0.413 | 0.361 |
| TC1 DP3 | pooled across other DPs | hybrid | 7 | 0.286 | 0.440 | 0.361 |
| TC1 DP3 | pooled across other DPs | wind | 14 | 0.214 | 0.304 | 0.361 |
| TC1 DP3 | pooled across other DPs | gas/other | 1 | 0.000 | 0.303 | 0.361 |
| TC1 DP3 | pooled across other DPs | pooled | 130 | 0.331 | 0.361 | 0.361 |
| TC2 DP1 | DP1 of other cycle | solar | 252 | 0.401 | 0.260 | 0.335 |
| TC2 DP1 | DP1 of other cycle | storage | 103 | 0.447 | 0.457 | 0.335 |
| TC2 DP1 | DP1 of other cycle | hybrid | 33 | 0.394 | 0.287 | 0.335 |
| TC2 DP1 | DP1 of other cycle | wind | 6 | 0.500 | 0.312 | 0.335 |
| TC2 DP1 | DP1 of other cycle | gas/other | 7 | 0.143 | 0.288 | 0.335 |
| TC2 DP1 | DP1 of other cycle | pooled | 401 | 0.409 | 0.317 | 0.335 |
| TC2 DP2 | DP2 of other cycle | solar | 151 | 0.298 | 0.352 | 0.368 |
| TC2 DP2 | DP2 of other cycle | storage | 57 | 0.298 | 0.369 | 0.368 |
| TC2 DP2 | DP2 of other cycle | hybrid | 20 | 0.500 | 0.591 | 0.368 |
| TC2 DP2 | DP2 of other cycle | wind | 3 | 0.000 | 0.310 | 0.368 |
| TC2 DP2 | DP2 of other cycle | gas/other | 6 | 0.333 | 0.400 | 0.368 |
| TC2 DP2 | DP2 of other cycle | pooled | 237 | 0.312 | 0.390 | 0.368 |

| level | cells | mae_model | mae_constant | weighted_mae_model | weighted_mae_constant |
|---|---|---|---|---|---|
| by tech (cells with n >= 1) | 25 | 0.135 | 0.136 | 0.095 | 0.082 |
| by tech, n >= 20 | 15 | 0.103 | 0.094 | 0.094 | 0.079 |
| pooled share per event | 5 | 0.074 | 0.050 | 0.081 | 0.055 |

Model = same-DP-index rate from the other cycle (shrunk by tech, m = 20), else pooled across the other DPs (TC1 DP3). Constant = pooled share across all other DP events, no tech.

## Verdict

1. Pooled DP shares sit in a narrow band (0.31-0.41, SD 0.04: TC1 DP1 0.32, TC1 DP2 0.39, TC1 DP3 0.33, TC2 DP1 0.41, TC2 DP2 0.31), but the tech / same-DP-index structure does not carry over between events: LOO MAE by tech 0.135 vs 0.136 for the constant (n-weighted 0.095 vs 0.082), pooled per event 0.074 vs 0.050. The model beats the constant on 0 of 6 measures.
2. DP3 forecast: use the constant pooled share (~0.36; it predicted TC1 DP3 at 0.36 vs 0.33 observed), not tech-specific rates. There is one DP3 event, so its own stability cannot be tested.
3. The date fix barely moves the 4q ratios (withdraw before IA 0.49 -> 0.46, still waiting 1.11 -> 1.11) and makes log-loss skill worse (-11.3% -> -16.1%; -8.2% -> -12.3%): the 356 restored TC2 projects join the population and their wave withdrawals favour the trailing baseline.

Runtime 112s.

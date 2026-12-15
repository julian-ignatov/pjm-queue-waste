# Ticket 13b: decision-point layer (v2dp) for TC1/TC2 + backtest

Branch model-v2, pinned env (model/.venv). Nothing committed; engine default unchanged (research function in `out/dp/ticket13b.py`, DP dates in `out/dp/dp_schedule.json`).

**Evidence base: one backtest origin (2024Q4, 4 quarters) plus Ticket 13a's leave-one-DP-out check. Treat every pass/fail below as indicative, not validated.**

## Rates

- DP0 (application screen), TC1 window 2023-06-21 - 2024-01-21: queue-prefix TC1 (AE1-AG1) 158/1063 = 0.149 (used). LBNL cluster TC1 only: 0/304 (the cluster flag marks projects that entered the cycle, so it excludes those that left before transition).
- TC2 observed in its pre-Phase-1 window (2025-01-06 - 2025-07-06): cluster TC2 non-RRI 128/501 = 0.255; prefix AG2/AH1 129/502 = 0.257.
- Backtest (leak-free, events before 2024Q4): DP0 0.149; DP1 = TC1 DP1 99/312 = 0.317; DP2, DP3 and RRI use the DP1 share as stand-in. No RRI project is active at 2024Q4 (all RRI carry 2025 queue dates).
- Forecast (13a, all events): DP1 0.369, DP2 0.349, DP3 0.331 (pooled shrunk, non-RRI); RRI (9 + 20 x 0.358) / (90 + 20) = 0.147.
- Variant B lag: share of final-DP survivors signing IA 1 and 2 quarters after the final DP. Assumption: TC1's DP3 -> agreement lag is not observable (28 TC1 'IA Executed' in LBNL, 4 with dates, LBNL ends at DP3's quarter 2025Q4), so the ticket's 1-2 quarters is split evenly.

## Step 3. Backtest events, origin 2024Q4, 2025Q1-Q4 (LBNL truth, v2q population)

| event | quarter | dp_hazard | n_exposed_obs | observed_wd | observed_share | pred_wd_v2q | pred_wd_v2dp_A | pred_wd_v2dp_B | pred_exposed_v2dp_A |
|---|---|---|---|---|---|---|---|---|---|
| TC1 DP2 | 2025Q1 | 0.317 | 205 | 83 | 0.405 | 6.719 | 65.048 | 65.048 | 205.000 |
| TC1 DP3 | 2025Q4 | 0.317 | 120 | 35 | 0.292 | 5.759 | 35.791 | 41.083 | 112.795 |
| TC2 DP0 | 2025Q1 | 0.072 | 501 | 46 | 0.092 | 6.239 | 36.272 | 36.272 | 501.000 |
| TC2 DP0 | 2025Q2 | 0.077 | 455 | 31 | 0.068 | 6.138 | 35.839 | 35.922 | 463.600 |
| TC2 DP0 | 2025Q3 | 0.005 | 424 | 66 | 0.156 | 6.059 | 2.258 | 2.268 | 426.725 |
| TC2 DP1 | 2025Q4 | 0.317 | 358 | 153 | 0.427 | 6.052 | 134.356 | 135.298 | 423.425 |

n_exposed_obs = cycle projects in studies at the start of the quarter (observed). pred_wd_* = expected pre-IA withdrawals in that quarter among the cycle's projects in studies at the origin. DP0 is spread over the window's quarters by days.

## Step 4. Present-view harness, origin 2024Q4, 4q, all models on the same v2q population

| outcome | n | events | obs | pjm_beta_v1 | pjm_beta_v2 | v2q | v2dp_A | v2dp_B | trailing_8q |
|---|---|---|---|---|---|---|---|---|---|
| withdraw_pre_ia | 1518.000 | 541.000 | 0.356 | 0.65 / +13.3%* | 0.23 / -32.9%* | 0.22 / -40.8%* | 0.71 / +19.5%* | 0.73 / +19.6%* | 0.52 / LL 0.7307 |
| still_waiting | 1881.000 | 1233.000 | 0.656 | 1.16 / +10.2%* | 1.35 / -26.7%* | 1.36 / -33.2%* | 1.14 / +15.6%* | 1.14 / +15.6%* | 1.21 / LL 0.7079 |
| ia | 1518.000 | 96.000 | 0.063 | 1.45 / +22.5%* | 0.83 / +32.1%* | 0.83 / +32.1%* | 0.70 / +35.3%* | 0.44 / +30.6%* | 0.59 / LL 0.2442 |
| cod | 1881.000 | 47.000 | 0.025 | 0.83 / +8.7%* | 1.09 / +12.8%* | 1.08 / +12.7%* | 1.06 / +13.2%* | 1.05 / +13.6%* | 1.05 / LL 0.0906 |
| withdraw_post_ia | 1881.000 | 60.000 | 0.032 | 0.96 / -7.8% | 0.67 / +4.1% | 0.67 / +4.0% | 0.67 / +4.2% | 0.65 / +4.7% | 0.88 / LL 0.1068 |
| state (5-way) |  |  |  | +14.1%* | -12.1%* | -17.1%* | +20.1%* | +19.1%* | LL 0.9501 |

Cells: pred/obs ratio / log-loss skill vs the trailing-8q baseline (* = project-clustered bootstrap 95% interval excludes 0). Baseline column: ratio / its log loss. v1 = engine v1 (base_lag fit, cohort collapse); v2 = shipped v2 fit (shipped panel); v2q = v2 refit on the date-fixed panel; all scored on the v2q population.

### Cycle split, withdraw before IA, 4q (projects in studies at 2024Q4)

| group | n | events | obs | pjm_beta_v1 ratio | pjm_beta_v1 skill | pjm_beta_v2 ratio | pjm_beta_v2 skill | v2q ratio | v2q skill | v2dp_A ratio | v2dp_A skill | v2dp_B ratio | v2dp_B skill | trailing_8q ratio |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TC1 | 205 | 118.000 | 0.576 | 0.470 | 0.170 | 0.215 | -0.205 | 0.212 | -0.207 | 0.929 | 0.347 | 0.980 | 0.352 | 0.326 |
| TC2 non-RRI | 501 | 296.000 | 0.591 | 0.500 | 0.191 | 0.116 | -0.526 | 0.083 | -0.703 | 0.705 | 0.315 | 0.709 | 0.316 | 0.317 |
| TC2 RRI | 0 |  |  |  |  |  |  |  |  |  |  |  |  |  |
| non-cycle | 812 | 127.000 | 0.156 | 1.159 | 0.022 | 0.494 | -0.105 | 0.532 | -0.081 | 0.532 | -0.081 | 0.532 | -0.081 | 1.186 |
| all | 1518 | 541.000 | 0.356 | 0.648 | 0.133 | 0.226 | -0.329 | 0.216 | -0.408 | 0.713 | 0.195 | 0.726 | 0.196 | 0.523 |

### IA by cycle group, 4q (projects in studies at 2024Q4): observed vs expected count

| group | n | observed_ia | expected pjm_beta_v1 | expected pjm_beta_v2 | expected v2q | expected v2dp_A | expected v2dp_B | expected trailing_8q |
|---|---|---|---|---|---|---|---|---|
| TC1 | 205 | 4 | 45.4 | 32.4 | 32.3 | 21.3 | 0.0 | 8.3 |
| TC2 non-RRI | 501 | 0 | 21.1 | 5.5 | 4.6 | 3.8 | 0.0 | 18.5 |
| non-cycle | 812 | 92 | 72.5 | 41.7 | 42.6 | 42.6 | 42.6 | 29.6 |
| all | 1518 | 96 | 139.0 | 79.6 | 79.5 | 67.6 | 42.6 | 56.4 |

v2q's pooled IA ratio (0.83) is two errors that cancel: cycle projects over-predicted, non-cycle under-predicted about 2x. The DP layer only changes cycle projects, so the pooled IA ratio falls when their over-prediction is removed. LBNL dates only 4 of TC1's 28 'IA Executed' projects, so observed cycle IA is a lower bound.

## Step 5. Sanity forecast from 2025Q4, active TC2 projects (no scoring)

| quarter | TC2 RRI v2dp_A | TC2 RRI v2dp_B | TC2 RRI v2q | TC2 non-RRI v2dp_A | TC2 non-RRI v2dp_B | TC2 non-RRI v2q |
|---|---|---|---|---|---|---|
| 2026Q1 | 0.6 | 0.6 | 0.6 | 6.4 | 6.4 | 6.4 |
| 2026Q2 | 0.4 | 0.4 | 0.4 | 6.1 | 6.1 | 6.1 |
| 2026Q3 | 3.7 | 3.7 | 0.4 | 66.6 | 67.1 | 5.9 |
| 2026Q4 | 0.3 | 0.3 | 0.4 | 3.8 | 3.8 | 5.7 |
| 2027Q1 | 3.1 | 3.1 | 0.4 | 39.5 | 40.1 | 5.5 |
| 2027Q2 | 0.2 | 0.1 | 0.2 | 2.5 | 1.2 | 5.3 |
| 2027Q3 | 0.2 | 0.2 | 0.2 | 2.4 | 1.0 | 5.1 |
| 2027Q4 | 0.2 | 0.4 | 0.2 | 2.3 | 2.0 | 5.0 |

Expected withdrawals per quarter (pre- and post-IA). At 2027Q4:

| model | group | n | share_in_studies_2027Q4 | share_withdrawn_2027Q4 | share_ia_or_cod_2027Q4 |
|---|---|---|---|---|---|
| v2q | TC2 non-RRI | 205 | 0.749 | 0.219 | 0.032 |
| v2q | TC2 RRI | 26 | 0.891 | 0.107 | 0.002 |
| v2dp_A | TC2 non-RRI | 205 | 0.347 | 0.632 | 0.021 |
| v2dp_A | TC2 RRI | 26 | 0.668 | 0.330 | 0.002 |
| v2dp_B | TC2 non-RRI | 205 | 0.000 | 0.624 | 0.376 |
| v2dp_B | TC2 RRI | 26 | 0.000 | 0.337 | 0.663 |

- TC2 non-RRI DP2 (2026Q3): observed 74/237 = 0.312 in the PJM export. Predicted share at the DP v2q 0.031 (5.9 of 190.6 expected in studies), v2dp_A 0.349 (66.6 of 190.6 expected in studies), v2dp_B 0.349 (67.1 of 192.4 expected in studies).
- TC2 RRI DP2 (2026Q3): observed 1/41 = 0.024 in the PJM export. Predicted share at the DP v2q 0.015 (0.4 of 25.0 expected in studies), v2dp_A 0.147 (3.7 of 25.0 expected in studies), v2dp_B 0.147 (3.7 of 25.0 expected in studies).
- This is in sample for the DP2 rate (13a's DP2 rate includes TC2 DP2), so it is a check, not a test. The LBNL panel holds 205 active non-RRI TC2 projects at 2025Q4 vs 237 entering DP2 in the PJM export (some TC2 projects are missing from the LBNL panel; see 13a).

## Step 6. Pass criteria (origin 2024Q4, 4q)

| model | criterion | result | detail |
|---|---|---|---|
| v2dp_A | withdraw before IA 4q: ratio 0.80-1.25 AND beats baseline on log loss | FAIL | ratio 0.71, skill +19.5% (sig) |
| v2dp_A | still waiting 4q: beats baseline on log loss | PASS | skill +15.6% (sig) |
| v2dp_A | IA 12q ratio in band | n/a at 2024Q4 | only 4 quarters of follow-up from 2024Q4 |
| v2dp_A | ia 4q ratio stays in band | FAIL | v2q 0.83 -> 0.70 (96 events) |
| v2dp_A | cod 4q ratio stays in band | PASS | v2q 1.08 -> 1.06 (47 events) |
| v2dp_A | withdraw_post_ia 4q ratio stays in band | n/a (v2q not in band or < 30 events) | v2q 0.67 -> 0.67 (60 events) |
| v2dp_B | withdraw before IA 4q: ratio 0.80-1.25 AND beats baseline on log loss | FAIL | ratio 0.73, skill +19.6% (sig) |
| v2dp_B | still waiting 4q: beats baseline on log loss | PASS | skill +15.6% (sig) |
| v2dp_B | IA 12q ratio in band | n/a at 2024Q4 | only 4 quarters of follow-up from 2024Q4 |
| v2dp_B | ia 4q ratio stays in band | FAIL | v2q 0.83 -> 0.44 (96 events) |
| v2dp_B | cod 4q ratio stays in band | PASS | v2q 1.08 -> 1.05 (47 events) |
| v2dp_B | withdraw_post_ia 4q ratio stays in band | n/a (v2q not in band or < 30 events) | v2q 0.67 -> 0.65 (60 events) |

## A vs B

**Recommendation: B**, with a small non-zero IA floor before the final DP. Reason: cycle projects almost never sign IA before their final DP (4 dated IAs among 706 TC1/TC2 projects in studies in 2025); B predicts 0, A predicts about 25. B's log-loss deficit (IA skill +30.6% vs A +35.3%; 5-state +19.1% vs +20.1%) comes entirely from assigning exactly zero to those 4 IAs. Caveat: B's release of all final-DP survivors into IA within 1-2 quarters is an untested assumption (the lag is not observable), and it drives the 2027 TC2 forecast (0% still in studies at 2027Q4 under B vs 35% under A). The pooled IA ratio (A 0.70, B 0.44) is out of band for both because non-cycle IA is under-predicted, which the layer does not touch.

Runtime 27s.

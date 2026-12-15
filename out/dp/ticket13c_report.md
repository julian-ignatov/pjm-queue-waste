# Ticket 13c: v2dp cleanups, second leak-free backtest (origin 2025Q4), non-cycle count

Branch model-v2, pinned env (model/.venv, Python 3.9.6 / pandas 2.3.3). Nothing committed; engine default unchanged; 13b outputs untouched. Script `out/dp/ticket13c.py`; schedule and variant-B lag in `out/dp/dp_schedule.json`.

Ratios are written as 'predicts X% of observed'. The 0.80-1.25 band (80%-125%) is shown for reference only. Log-loss skill is relative to the trailing-8-quarter baseline (positive = better; * = 95% interval excludes 0).

## 1. Cleanups

- **a. RRI share:** old 0.147 (9/90 shrunk toward the non-RRI pooled share) -> new 0.100 (9/90, RRI only, no shrinkage). Leak-free at 2025Q4: 8/49 = 0.163 (RRI DP1; RRI DP2 is 2026Q3). No RRI project is active at 2024Q4, so the 2024Q4 rerun is unaffected.
- **b. Variant B IA floor** (cycle projects in studies, cycle era 2023Q3 on, at or before the final DP): at 2024Q4 0 IAs / 4630 project-quarters = 0.0000 per quarter; at 2025Q4 4 / 7027 = 0.0006.
- **c. Variant B lag** now in dp_schedule.json `ia_lag_after_final_dp`: default 50/50 at 1-2 quarters; lag_sensitivity uniform 2-4 quarters. Ticket 13d replaces it with a measured lag.

### Origin 2024Q4, 4q, LBNL truth (same footing as 13b step 4), one row per model

| model | withdraw_pre_ia | still_waiting | ia | cod | withdraw_post_ia | state (5-way) |
|---|---|---|---|---|---|---|
| trailing_8q | 0.52 / base | 1.21 / base | 0.59 / base | 1.05 / base | 0.88 / base | base |
| pjm_beta_v1 | 0.65 / +13.3%* | 1.16 / +10.2%* | 1.45 / +22.5%* | 0.83 / +8.7%* | 0.96 / -7.8% | +14.1%* |
| pjm_beta_v2 | 0.23 / -32.9%* | 1.35 / -26.7%* | 0.83 / +32.1%* | 1.09 / +12.8%* | 0.67 / +4.1% | -12.1%* |
| v2q | 0.22 / -40.8%* | 1.36 / -33.2%* | 0.83 / +32.1%* | 1.08 / +12.7%* | 0.67 / +4.0% | -17.1%* |
| v2dp_A (13b) | 0.71 / +19.5%* | 1.14 / +15.6%* | 0.70 / +35.3%* | 1.06 / +13.2%* | 0.67 / +4.2% | +20.1%* |
| v2dp_B (13b) | 0.73 / +19.6%* | 1.14 / +15.6%* | 0.44 / +30.6%* | 1.05 / +13.6%* | 0.65 / +4.7% | +19.1%* |
| v2dp_A (13c) | 0.71 / +19.5%* | 1.14 / +15.6%* | 0.70 / +35.3%* | 1.06 / +13.2%* | 0.67 / +4.2% | +20.1%* |
| v2dp_B (13c) | 0.73 / +19.6%* | 1.14 / +15.6%* | 0.44 / +30.6%* | 1.05 / +13.6%* | 0.65 / +4.7% | +19.1%* |
| v2dp_B lag 2-4q (13c) | 0.73 / +19.6%* | 1.14 / +15.6%* | 0.44 / +30.6%* | 1.05 / +13.6%* | 0.65 / +4.7% | +19.1%* |

Cells: ratio / log-loss skill. The 13c layer changes only variant B at this origin (floor and lag); RRI does not apply. Plain language:
- v2dp_A (13c): predicts 71% of observed withdrawals before IA and 70% of observed IAs; beats the baseline on withdrawal (+19.5%) and on IA (+35.3%).
- v2dp_B (13c): predicts 73% of observed withdrawals before IA and 44% of observed IAs; beats the baseline on withdrawal (+19.6%) and on IA (+30.6%).
- v2dp_B lag 2-4q (13c): predicts 73% of observed withdrawals before IA and 44% of observed IAs; beats the baseline on withdrawal (+19.6%) and on IA (+30.6%).
- B's IA skill is +30.6% (13b) and +30.6% (13c): unchanged, because the leak-free floor at 2024Q4 is 0 (no cycle-project IA before 2025) and the lag only acts after TC1's final DP (2025Q4), the last quarter of this window. The cleanups are tested at 2025Q4 instead.

## 2. Second backtest: origin 2025Q4, 2026Q1-Q3, PJM-export truth

**Out of sample for TC2 DP2:** every DP rate below uses only events dated on or before 2025-12-31; TC2 DP2 (2026Q3) is not in any fit. IA is not scored here (the exports have no IA dates).

Rates used (per DP index, with counts):

| dp | share | withdrawn | entering | events |
|---|---|---|---|---|
| DP0 | 0.183 | 287 | 1565 | TC1 + TC2 DP0 (queue prefix) |
| DP1 | 0.369 | 263 | 713 | TC1 DP1 + TC2 DP1 |
| DP2 | 0.390 | 83 | 213 | TC1 DP2 |
| DP3 | 0.331 | 43 | 130 | TC1 DP3 |
| RRI (all DPs) | 0.163 | 8 | 49 | RRI DP1 |

DP0 is backtest-only and does not fall in the window. In the window only TC2 DP2 (2026Q3) is scheduled; TC1's last DP (DP3, 2025Q4) is behind the origin.

Truth (Ticket 6b extension, matched by project key): 1259 projects active at 2025Q4; active at 2026Q3 601, unknown: censored at 2025Q4 371, withdrew 2026Q1-Q3 276, in service 2026Q1-Q3 11. Of the unknown-status ones, 364 are 'Withdrawn' in the export with no date (counted as withdrawn by 2026Q3 in the main run), 7 in service, 0 unresolved (counted as neither withdrawn nor active).

**Main driver:** 509 projects active at 2025Q4 are in the post-TC2 serial queues AH2, AI1, AI2 and AJ1 (all non-cycle, in studies). 509 of them are no longer active at 2026Q3 (362 'Withdrawn' with no date, the rest dated withdrawals): these queues closed at the move to Cycle 1 (C01 requests carry new IDs, so a project that re-applied shows as withdrawn here). No model in this ticket has that event, so the third table scores everyone else.

### Main truth (undated export withdrawals counted as withdrawn)

| model | withdrawn by 2026Q3: predicted / observed | withdrawn by 2026Q3: skill | still active at 2026Q3: predicted / observed | still active at 2026Q3: skill |
|---|---|---|---|---|
| trailing_8q | 261 / 640 (41%) | base | 964 / 601 (160%) | base |
| pjm_beta_v1 | 278 / 640 (43%) | +3.2%* | 953 / 601 (159%) | +3.0%* |
| v2q | 129 / 640 (20%) | -40.1%* | 1094 / 601 (182%) | -39.8%* |
| v2dp_A | 202 / 640 (31%) | -36.2%* | 1022 / 601 (170%) | -36.0%* |
| v2dp_B | 198 / 640 (31%) | -36.3%* | 1024 / 601 (170%) | -36.0%* |
| v2dp_B lag 2-4q | 200 / 640 (31%) | -36.3%* | 1023 / 601 (170%) | -36.0%* |

### Sensitivity (all unknown-status projects dropped)

| model | withdrawn by 2026Q3: predicted / observed | withdrawn by 2026Q3: skill | still active at 2026Q3: predicted / observed | still active at 2026Q3: skill |
|---|---|---|---|---|
| trailing_8q | 169 / 276 (61%) | base | 687 / 601 (114%) | base |
| pjm_beta_v1 | 177 / 276 (64%) | +1.8% | 683 / 601 (114%) | +2.2%* |
| v2q | 83 / 276 (30%) | -28.5%* | 770 / 601 (128%) | -27.9%* |
| v2dp_A | 156 / 276 (56%) | -21.0%* | 698 / 601 (116%) | -20.7%* |
| v2dp_B | 152 / 276 (55%) | -21.2%* | 700 / 601 (116%) | -20.6%* |
| v2dp_B lag 2-4q | 154 / 276 (56%) | -21.0%* | 699 / 601 (116%) | -20.6%* |

### Main truth, AH2-AJ1 queues excluded

| model | withdrawn by 2026Q3: predicted / observed | withdrawn by 2026Q3: skill | still active at 2026Q3: predicted / observed | still active at 2026Q3: skill |
|---|---|---|---|---|
| trailing_8q | 133 / 131 (101%) | base | 586 / 601 (97%) | base |
| pjm_beta_v1 | 137 / 131 (104%) | -2.4% | 585 / 601 (97%) | -0.6% |
| v2q | 68 / 131 (52%) | -10.6%* | 647 / 601 (108%) | -9.4%* |
| v2dp_A | 140 / 131 (107%) | +1.3% | 575 / 601 (96%) | +1.4% |
| v2dp_B | 136 / 131 (104%) | +1.0% | 577 / 601 (96%) | +1.4% |
| v2dp_B lag 2-4q | 138 / 131 (106%) | +1.3% | 576 / 601 (96%) | +1.4% |

Plain language (main truth):
- pjm_beta_v1 predicts 43% of observed withdrawals and 159% of projects still active; beats the baseline on withdrawal (+3.2%).
- v2q predicts 20% of observed withdrawals and 182% of projects still active; loses to the baseline on withdrawal (-40.1%).
- v2dp_A predicts 31% of observed withdrawals and 170% of projects still active; loses to the baseline on withdrawal (-36.2%).
- v2dp_B predicts 31% of observed withdrawals and 170% of projects still active; loses to the baseline on withdrawal (-36.3%).
- v2dp_B lag 2-4q predicts 31% of observed withdrawals and 170% of projects still active; loses to the baseline on withdrawal (-36.3%).
- The trailing-8q baseline predicts 41% of observed withdrawals.
Plain language (AH2-AJ1 excluded):
- trailing_8q predicts 101% of 131 observed withdrawals.
- pjm_beta_v1 predicts 104% of 131 observed withdrawals; loses to the baseline (-2.4%).
- v2q predicts 52% of 131 observed withdrawals; loses to the baseline (-10.6%*).
- v2dp_A predicts 107% of 131 observed withdrawals; beats the baseline (+1.3%).
- v2dp_B predicts 104% of 131 observed withdrawals; beats the baseline (+1.0%).
- v2dp_B lag 2-4q predicts 106% of 131 observed withdrawals; beats the baseline (+1.3%).

### Event table, 2026Q1-Q3 (dated export withdrawals; pre-IA predictions)

| group | quarter | event | dp_share | n_exposed_obs | observed_wd_dated | undated_wd_in_group | pred_wd_pre v2q | pred_wd_pre v2dp_A | pred_wd_pre v2dp_B |
|---|---|---|---|---|---|---|---|---|---|
| TC2 non-RRI | 2026Q1 | - |  | 205 | 0 | 0.00 | 6.36 | 6.36 | 6.36 |
| TC2 non-RRI | 2026Q2 | - |  | 205 | 0 |  | 6.12 | 6.12 | 6.15 |
| TC2 non-RRI | 2026Q3 | TC2 DP2 | 0.39 | 205 | 68 |  | 5.84 | 74.28 | 74.87 |
| TC2 RRI | 2026Q1 | - |  | 26 | 1 | 0.00 | 0.60 | 0.60 | 0.60 |
| TC2 RRI | 2026Q2 | - |  | 25 | 0 |  | 0.38 | 0.38 | 0.38 |
| TC2 RRI | 2026Q3 | TC2 DP2 | 0.16 | 25 | 0 |  | 0.37 | 4.08 | 4.08 |
| TC1 | 2026Q1 | - |  | 87 | 5 | 0.00 | 3.05 | 3.05 | 1.60 |
| TC1 | 2026Q2 | - |  | 82 | 1 |  | 2.78 | 2.78 | 0.00 |
| TC1 | 2026Q3 | - |  | 81 | 2 |  | 2.53 | 2.53 | 0.00 |
| non-cycle | 2026Q1 | - |  | 577 | 146 | 364.00 | 24.74 | 24.74 | 24.74 |
| non-cycle | 2026Q2 | - |  | 425 | 36 |  | 23.48 | 23.48 | 23.48 |
| non-cycle | 2026Q3 | - |  | 386 | 17 |  | 22.13 | 22.13 | 22.13 |

- TC2 DP2 (non-RRI, panel population): 68 of 205 exposed withdrew in 2026Q3 (33%); the export's full TC2 list (13a) gives 74/237 = 31%. v2dp predicts 74.3 withdrawals before IA (109% of observed) using the leak-free DP2 share 0.390; v2q predicts 5.8.

### Cycle split, withdrawn by 2026Q3 (main truth)

| group | n | observed | trailing_8q | pjm_beta_v1 | v2q | v2dp_A | v2dp_B | v2dp_B lag 2-4q |
|---|---|---|---|---|---|---|---|---|
| TC1 | 87 | 8 | 264% | 260% / -3.6% | 111% / +21.4% | 111% / +21.4% | 59% / +19.0% | 87% / +22.0% |
| TC2 non-RRI | 205 | 68 | 76% | 91% / +2.1% | 27% / -32.3% | 128% / +0.1% | 128% / -0.1% | 128% / -0.1% |
| TC2 RRI | 26 | 1 | 397% | 269% / +22.4% | 135% / +33.4% | 506% / -11.3% | 506% / -11.3% | 506% / -11.3% |
| non-cycle | 941 | 563 | 33% | 34% / +3.5% | 18% / -44.3% | 18% / -44.3% | 18% / -44.3% | 18% / -44.3% |

Cells: predicted as % of observed withdrawals / log-loss skill vs baseline.
- TC1: v2dp-A predicts 111% of 8 observed withdrawals (+21.4% vs baseline).
- TC2 non-RRI: v2dp-A predicts 128% of 68 observed withdrawals (+0.1% vs baseline).
- TC2 RRI: v2dp-A predicts 506% of 1 observed withdrawals (-11.3% vs baseline).
- non-cycle: v2dp-A predicts 18% of 563 observed withdrawals (-44.3% vs baseline).

## 3. Non-cycle projects active at 2025Q4

| stage | n | mw | share_of_all_active | share_of_stage |
|---|---|---|---|---|
| studies | 584 | 61306.332 | 0.464 | 0.650 |
| ia | 357 | 35025.285 | 0.284 | 0.989 |

Non-cycle projects are 65% of active projects in studies (584 of 898).

By technology:

| stage | tech | n | mw |
|---|---|---|---|
| ia | Gas/fossil | 7 | 2578 |
| ia | Hybrid | 25 | 1979 |
| ia | Solar | 266 | 22484 |
| ia | Storage | 36 | 2734 |
| ia | Wind | 23 | 5250 |
| studies | Gas/fossil | 17 | 3117 |
| studies | Hybrid | 99 | 9091 |
| studies | Other | 7 | 140 |
| studies | Solar | 290 | 18211 |
| studies | Storage | 145 | 19068 |
| studies | Wind | 26 | 11679 |

Ratios: at 2024Q4 (4q, in studies) v2q predicts 53% of observed withdrawals before IA (68 vs 127) and 46% of observed IAs (43 vs 92); at 2025Q4 (3q, all active, main truth) 18% of observed withdrawals (101 vs 563). The v2dp layer does not change non-cycle projects.

Non-cycle projects are over 10% of active in-studies projects, so here is who they are (prefix, stage, entry years, median age, 2026 status from the export):

| prefix | stage | n | mw | q_year_min | q_year_max | median_age_q | withdrew_2026_dated | withdrawn_undated | active_2026Q3 |
|---|---|---|---|---|---|---|---|---|---|
| AA1 | ia | 1 | 78 | 2014 | 2014 | 46 | 0 | 0 | 1 |
| AA2 | ia | 1 | 550 | 2015 | 2015 | 43 | 0 | 0 | 1 |
| AB1 | ia | 3 | 1192 | 2015 | 2015 | 41 | 0 | 0 | 2 |
| AB2 | ia | 4 | 401 | 2016 | 2016 | 40 | 0 | 1 | 2 |
| AC1 | ia | 17 | 1357 | 2016 | 2016 | 37 | 2 | 0 | 14 |
| AC2 | ia | 18 | 1317 | 2016 | 2017 | 36 | 0 | 0 | 17 |
| AD1 | ia | 12 | 2096 | 2017 | 2017 | 34 | 2 | 1 | 9 |
| AD2 | ia | 22 | 2031 | 2017 | 2018 | 32 | 3 | 0 | 19 |
| AE1 | ia | 33 | 5533 | 2018 | 2018 | 30 | 4 | 2 | 27 |
| AE2 | ia | 60 | 5432 | 2018 | 2019 | 28 | 7 | 0 | 50 |
| AF1 | ia | 61 | 5567 | 2019 | 2019 | 26 | 7 | 1 | 52 |
| AF2 | ia | 66 | 4916 | 2019 | 2020 | 24 | 7 | 0 | 59 |
| AG1 | ia | 59 | 4556 | 2020 | 2020 | 22 | 10 | 2 | 46 |
| AB1 | studies | 3 | 1186 | 2015 | 2015 | 41 | 0 | 0 | 3 |
| AB2 | studies | 2 | 95 | 2016 | 2016 | 39 | 0 | 0 | 2 |
| AC1 | studies | 8 | 379 | 2016 | 2016 | 37 | 0 | 0 | 8 |
| AC2 | studies | 3 | 280 | 2017 | 2017 | 36 | 0 | 0 | 3 |
| AD1 | studies | 7 | 728 | 2017 | 2017 | 34 | 2 | 2 | 3 |
| AD2 | studies | 6 | 654 | 2017 | 2018 | 32 | 1 | 0 | 5 |
| AE1 | studies | 4 | 1406 | 2018 | 2018 | 30 | 1 | 0 | 3 |
| AE2 | studies | 13 | 807 | 2018 | 2019 | 28 | 1 | 0 | 11 |
| AF1 | studies | 15 | 627 | 2019 | 2019 | 26 | 2 | 0 | 13 |
| AF2 | studies | 7 | 179 | 2019 | 2020 | 24 | 3 | 0 | 4 |
| AG1 | studies | 7 | 231 | 2020 | 2020 | 22 | 0 | 0 | 6 |
| AH2 | studies | 224 | 22125 | 2021 | 2022 | 16 | 25 | 199 | 0 |
| AI1 | studies | 111 | 17022 | 2022 | 2022 | 14 | 10 | 101 | 0 |
| AI2 | studies | 156 | 11473 | 2022 | 2023 | 12 | 110 | 46 | 0 |
| AJ1 | studies | 18 | 4113 | 2023 | 2023 | 11 | 2 | 16 | 0 |

## A vs B

**Recommendation: B (unchanged from 13b).** Reason: the only IA evidence (2024Q4, LBNL) shows cycle projects almost never sign IA before their final DP, which B encodes and A does not; nothing in 13c separates them on withdrawals (2025Q4: A predicts 31%, B 31%, B lag 2-4q 31% of observed withdrawals; skill -36.2% / -36.3% / -36.3%), and IA cannot be scored at 2025Q4. On 2024Q4 log loss A still scores better on IA (+35.3% vs +30.6%) because B's leak-free floor there is 0. The lag choice (1-2 vs 2-4 quarters) moves nothing scored here; 13d's measured lag is the next real test.

**Evidence base:** two leak-free origins (2024Q4 with 4 quarters of LBNL truth; 2025Q4 with 3 quarters of PJM-export truth, out of sample for TC2 DP2) plus Ticket 13a's leave-one-DP-out check.

Runtime 71s.

# Ticket 13h: v2dp start-state fixes (undated executed IAs, in service) and freeze check

Branch model-v2, pinned env (model/.venv, Python 3.9.6 / pandas 2.3.3). No commits. Builds on 13g. Script: `out/dp/ticket13h.py`. Artifact `pjm_beta_v2dp` rebuilt with data version `pjm_v2q_tc1patch_thru2025_v2` (was `..._v1`). Only `engine/v2dp.py` changed in the engine (plus the 13g driver's warnings writer, which gained an output-path argument).

## Summary

- Flag set: 18/18 checks pass (13g's 13, plus 5 new ones for 13h).
- Flag unset: suites and byte identity are under Tests.
- Fix 1 (98 undated executed IAs start post-IA): withdrawals before IA fall by 12.7/19.3/23.5 at 4/8/12q and IA by 35.5/43.2/48.0; withdrawals after IA rise by 11.2/16.0/18.4.
- Fix 2 (18 in service by 2026Q3: 7 undated, 11 dated): COD rises by 15.2/13.2/11.6 at 4/8/12q.
- 13h totals for the 750 at 4/8/12q: withdrawals before IA 80.5/127.1/127.1, still waiting 536.7/399.2/316.4.
- TC2 DP3 (2027Q1): non-RRI 43.72 of 132.18 exposed; RRI 2.46 of 24.56 (13g: 43.72 of 132.18; 2.46 of 24.56). No undated executed IA is in TC2, so the change is fix 2 only.
- Non-cycle: all 75 non-cycle projects in studies at 2025Q4 were undated executed IAs. After fix 1, no non-cycle project is in studies, so non-cycle withdrawals before IA are 0. The non-cycle warning, which says withdrawals are under-predicted, now applies to withdrawals after IA. Its backtest numbers (13c, 13f) were measured with these projects in studies.
- **Scope note:** the ticket says 7 in-service projects. The export has 18 forecast projects in service by 2026Q3: the 7 with no date and 11 dated ones, which 13g also left unconditioned. Fix 2 covers all 18, as 'quarter if dated' implies.
- Freeze: 67 files listed in `out/dp/ticket13h_freeze_manifest.csv`; 38 can be committed. The rest are project-level data or generated artifacts (section 4).

## 1. Executed IAs with no date: start post-IA at 2025Q4

`out/dp/ticket13h_ia_undated_patch.csv` lists the 98 active projects LBNL marks 'IA Executed' with no IA date (98 in the forecast population, 0 in closed queues). `engine/v2dp.build_records` reads it and gives each record ia_q = 2025Q4 with `ia_q_source = assumed_2025Q4_ticket13h`, so the engine's own profile builder starts the project in the IA stage with time since IA = 0. That is the same start state as the 9 TC1 projects patched in 13g. The training panel is unchanged, so the fit is identical to 13g's. Outcomes carry `ia_undated_note: "IA executed; date unknown, time since IA assumed 0"` and `next_dp` is null (no DP applies after IA). 13g modelled these projects from studies.

Who they are (forecast population):


| queue_prefix | TC1 | non-cycle | total |
|---|---|---|---|
| AB1 | 0 | 3 | 3 |
| AB2 | 0 | 2 | 2 |
| AC1 | 0 | 8 | 8 |
| AC2 | 0 | 3 | 3 |
| AD1 | 0 | 7 | 7 |
| AD2 | 0 | 6 | 6 |
| AE1 | 0 | 4 | 4 |
| AE2 | 3 | 13 | 16 |
| AF1 | 3 | 15 | 18 |
| AF2 | 5 | 7 | 12 |
| AG1 | 12 | 7 | 19 |
| total | 23 | 75 | 98 |


| tech | TC1 | non-cycle | total |
|---|---|---|---|
| Gas/fossil | 0 | 10 | 10 |
| Hybrid | 3 | 1 | 4 |
| Other | 0 | 2 | 2 |
| Solar | 15 | 51 | 66 |
| Storage | 3 | 8 | 11 |
| Wind | 2 | 3 | 5 |
| total | 23 | 75 | 98 |


| known_kind | TC1 | non-cycle | total |
|---|---|---|---|
| active | 23 | 61 | 84 |
| in_service | 0 | 4 | 4 |
| withdrawn | 0 | 10 | 10 |
| total | 23 | 75 | 98 |

Quarters in studies at 2025Q4 before the fix: median 28 (range 22-42).

<details><summary>All 98 projects</summary>

| q_id | cycle_group | queue_prefix | type_clean | mw | known_status_2026q3 | quarters_in_studies_2025Q4_before |
|---|---|---|---|---|---|---|
| AB1-087 | non-cycle | AB1 | Gas | 575 | active at 2026Q3 (PJM export) | 42 |
| AB1-088 | non-cycle | AB1 | Gas | 575 | active at 2026Q3 (PJM export) | 42 |
| AB1-109 | non-cycle | AB1 | Coal | 36 | active at 2026Q3 (PJM export) | 42 |
| AB2-092 | non-cycle | AB2 | Gas | 51 | active at 2026Q3 (PJM export) | 40 |
| AB2-175 | non-cycle | AB2 | Nuclear | 44 | active at 2026Q3 (PJM export) | 40 |
| AC1-092 | non-cycle | AC1 | Solar | 20 | active at 2026Q3 (PJM export) | 38 |
| AC1-093 | non-cycle | AC1 | Solar | 19 | active at 2026Q3 (PJM export) | 38 |
| AC1-094 | non-cycle | AC1 | Solar | 16 | active at 2026Q3 (PJM export) | 38 |
| AC1-101 | non-cycle | AC1 | Solar | 50 | active at 2026Q3 (PJM export) | 38 |
| AC1-102 | non-cycle | AC1 | Solar | 50 | active at 2026Q3 (PJM export) | 38 |
| AC1-167 | non-cycle | AC1 | Solar | 50 | active at 2026Q3 (PJM export) | 38 |
| AC1-190 | non-cycle | AC1 | Solar | 50 | active at 2026Q3 (PJM export) | 38 |
| AC1-194 | non-cycle | AC1 | Solar | 125 | active at 2026Q3 (PJM export) | 38 |
| AC2-044 | non-cycle | AC2 | Solar | 20 | active at 2026Q3 (PJM export) | 37 |
| AC2-141 | non-cycle | AC2 | Solar | 240 | active at 2026Q3 (PJM export) | 37 |
| AC2-185 | non-cycle | AC2 | Solar | 20 | active at 2026Q3 (PJM export) | 36 |
| AD1-022 | non-cycle | AD1 | Solar | 80 | active at 2026Q3 (PJM export) | 36 |
| AD1-039 | non-cycle | AD1 | Gas | 103 | in service by 2026Q3 (PJM export, no date) | 35 |
| AD1-070 | non-cycle | AD1 | Solar | 205 | active at 2026Q3 (PJM export) | 35 |
| AD1-088 | non-cycle | AD1 | Solar | 80 | active at 2026Q3 (PJM export) | 35 |
| AD1-106 | non-cycle | AD1 | Solar | 60 | withdrawn 2026Q2 (PJM export) | 35 |
| AD1-115 | non-cycle | AD1 | Solar | 50 | withdrawn 2026Q1 (PJM export) | 35 |
| AD1-128 | non-cycle | AD1 | Solar | 150 | in service by 2026Q3 (PJM export, no date) | 35 |
| AD2-014 | non-cycle | AD2 | Solar | 50 | active at 2026Q3 (PJM export) | 34 |
| AD2-020 | non-cycle | AD2 | Solar | 100 | active at 2026Q3 (PJM export) | 34 |
| AD2-071 | non-cycle | AD2 | Solar | 100 | withdrawn 2026Q3 (PJM export) | 33 |
| AD2-093 | non-cycle | AD2 | Solar | 240 | active at 2026Q3 (PJM export) | 33 |
| AD2-192 | non-cycle | AD2 | Gas | 45 | active at 2026Q3 (PJM export) | 33 |
| AD2-194 | non-cycle | AD2 | Gas | 120 | active at 2026Q3 (PJM export) | 33 |
| AE1-004 | non-cycle | AE1 | Solar | 20 | active at 2026Q3 (PJM export) | 32 |
| AE1-102 | non-cycle | AE1 | Solar | 26 | active at 2026Q3 (PJM export) | 31 |
| AE1-105 | non-cycle | AE1 | Gas | 1270 | active at 2026Q3 (PJM export) | 31 |
| AE1-212 | non-cycle | AE1 | Solar | 90 | withdrawn 2026Q3 (PJM export) | 31 |
| AE2-005 | non-cycle | AE2 | Solar | 20 | active at 2026Q3 (PJM export) | 30 |
| AE2-019 | non-cycle | AE2 | Battery | 120 | active at 2026Q3 (PJM export) | 30 |
| AE2-027 | non-cycle | AE2 | Solar | 120 | active at 2026Q3 (PJM export) | 30 |
| AE2-034 | non-cycle | AE2 | Solar | 60 | active at 2026Q3 (PJM export) | 29 |
| AE2-112 | non-cycle | AE2 | Solar | 17 | withdrawn 2026Q1 (PJM export) | 29 |
| AE2-160 | non-cycle | AE2 | Hydro | 51 | active at 2026Q3 (PJM export) | 29 |
| AE2-175 | non-cycle | AE2 | Solar | 80 | in service 2026Q1 (PJM export) | 29 |
| AE2-185 | TC1 | AE2 | Solar | 60 | active at 2026Q3 (PJM export) | 29 |
| AE2-247 | non-cycle | AE2 | Solar | 20 | active at 2026Q3 (PJM export) | 29 |
| AE2-267 | non-cycle | AE2 | Solar | 49 | active at 2026Q3 (PJM export) | 29 |
| AE2-283 | TC1 | AE2 | Solar | 53 | active at 2026Q3 (PJM export) | 29 |
| AE2-289 | non-cycle | AE2 | Wind | 80 | active at 2026Q3 (PJM export) | 29 |
| AE2-291 | TC1 | AE2 | Solar | 102 | active at 2026Q3 (PJM export) | 29 |
| AE2-306 | non-cycle | AE2 | Solar | 30 | active at 2026Q3 (PJM export) | 29 |
| AE2-318 | non-cycle | AE2 | Solar | 100 | active at 2026Q3 (PJM export) | 29 |
| AE2-322 | non-cycle | AE2 | Solar | 60 | active at 2026Q3 (PJM export) | 29 |
| AF1-007 | non-cycle | AF1 | Offshore Wind | 7 | active at 2026Q3 (PJM export) | 28 |
| AF1-014 | non-cycle | AF1 | Solar | 20 | active at 2026Q3 (PJM export) | 28 |
| AF1-017 | non-cycle | AF1 | Solar | 20 | active at 2026Q3 (PJM export) | 28 |
| AF1-036 | non-cycle | AF1 | Solar | 20 | withdrawn 2026Q1 (PJM export) | 28 |
| AF1-040 | non-cycle | AF1 | Battery | 20 | active at 2026Q3 (PJM export) | 28 |
| AF1-045 | non-cycle | AF1 | Battery | 52 | active at 2026Q3 (PJM export) | 28 |
| AF1-161 | TC1 | AF1 | Battery | 50 | active at 2026Q3 (PJM export) | 27 |
| AF1-206 | non-cycle | AF1 | Solar | 199 | active at 2026Q3 (PJM export) | 27 |
| AF1-233 | TC1 | AF1 | Solar | 188 | active at 2026Q3 (PJM export) | 27 |
| AF1-238 | TC1 | AF1 | Battery | 50 | active at 2026Q3 (PJM export) | 27 |
| AF1-271A | non-cycle | AF1 | Solar | 17 | withdrawn 2026Q3 (PJM export) | 27 |
| AF1-275 | non-cycle | AF1 | Solar | 50 | active at 2026Q3 (PJM export) | 27 |
| AF1-285 | non-cycle | AF1 | Solar+Battery | 100 | active at 2026Q3 (PJM export) | 26 |
| AF1-302 | non-cycle | AF1 | Solar | 42 | active at 2026Q3 (PJM export) | 27 |
| AF1-331 | non-cycle | AF1 | Solar | 20 | active at 2026Q3 (PJM export) | 27 |
| AF1-337 | non-cycle | AF1 | Solar | 20 | active at 2026Q3 (PJM export) | 27 |
| AF1-338 | non-cycle | AF1 | Solar | 20 | active at 2026Q3 (PJM export) | 27 |
| AF1-339 | non-cycle | AF1 | Solar | 20 | active at 2026Q3 (PJM export) | 27 |
| AF2-005 | non-cycle | AF2 | Gas | 8 | active at 2026Q3 (PJM export) | 26 |
| AF2-030 | non-cycle | AF2 | Battery | 20 | withdrawn 2026Q2 (PJM export) | 26 |
| AF2-081 | TC1 | AF2 | Solar | 80 | active at 2026Q3 (PJM export) | 25 |
| AF2-110 | non-cycle | AF2 | Solar | 20 | withdrawn 2026Q2 (PJM export) | 25 |
| AF2-111 | TC1 | AF2 | Solar | 250 | active at 2026Q3 (PJM export) | 25 |
| AF2-126 | TC1 | AF2 | Solar | 12 | active at 2026Q3 (PJM export) | 25 |
| AF2-252 | non-cycle | AF2 | Battery | 50 | active at 2026Q3 (PJM export) | 25 |
| AF2-296 | TC1 | AF2 | Solar | 20 | active at 2026Q3 (PJM export) | 25 |
| AF2-352 | non-cycle | AF2 | Battery | 50 | active at 2026Q3 (PJM export) | 25 |
| AF2-354 | non-cycle | AF2 | Solar | 11 | active at 2026Q3 (PJM export) | 25 |
| AF2-388 | TC1 | AF2 | Wind | 200 | active at 2026Q3 (PJM export) | 25 |
| AF2-445A | non-cycle | AF2 | Solar | 20 | withdrawn 2026Q1 (PJM export) | 24 |
| AG1-017 | non-cycle | AG1 | Wind | 13 | in service 2026Q1 (PJM export) | 24 |
| AG1-038 | non-cycle | AG1 | Solar | 45 | active at 2026Q3 (PJM export) | 24 |
| AG1-039 | non-cycle | AG1 | Solar | 56 | active at 2026Q3 (PJM export) | 24 |
| AG1-076 | non-cycle | AG1 | Solar | 46 | active at 2026Q3 (PJM export) | 23 |
| AG1-090 | TC1 | AG1 | Solar+Battery | 95 | active at 2026Q3 (PJM export) | 23 |
| AG1-105 | TC1 | AG1 | Solar | 90 | active at 2026Q3 (PJM export) | 23 |
| AG1-109 | TC1 | AG1 | Battery | 25 | active at 2026Q3 (PJM export) | 23 |
| AG1-221 | non-cycle | AG1 | Battery | 50 | active at 2026Q3 (PJM export) | 23 |
| AG1-320 | TC1 | AG1 | Solar | 82 | active at 2026Q3 (PJM export) | 23 |
| AG1-341 | TC1 | AG1 | Solar+Battery | 106 | active at 2026Q3 (PJM export) | 23 |
| AG1-342 | TC1 | AG1 | Solar | 36 | active at 2026Q3 (PJM export) | 23 |
| AG1-354 | TC1 | AG1 | Solar | 150 | active at 2026Q3 (PJM export) | 23 |
| AG1-377 | TC1 | AG1 | Solar | 20 | active at 2026Q3 (PJM export) | 23 |
| AG1-378 | TC1 | AG1 | Solar | 20 | active at 2026Q3 (PJM export) | 23 |
| AG1-433 | TC1 | AG1 | Wind | 100 | active at 2026Q3 (PJM export) | 23 |
| AG1-471 | TC1 | AG1 | Solar | 54 | active at 2026Q3 (PJM export) | 23 |
| AG1-501 | non-cycle | AG1 | Gas | 11 | active at 2026Q3 (PJM export) | 23 |
| AG1-513 | non-cycle | AG1 | Battery | 10 | active at 2026Q3 (PJM export) | 22 |
| AG1-548 | TC1 | AG1 | Solar+Battery | 150 | active at 2026Q3 (PJM export) | 23 |

</details>

## 2. In service by 2026Q3: COD = 1

Handled like the known withdrawals: degenerate quarter tables with stay = 1 until the quarter and COD = 1 in it. A project in studies at origin reaches COD from studies; one holding an IA reaches it from the IA stage. `known_status_note` says which quarter was used. The deterministic chain and the Monte Carlo use the same tables.


| q_id | cycle_group | type_clean | mw | stage_2025Q4 | export_raw_status | known_quarter | quarter_used | ia_undated |
|---|---|---|---|---|---|---|---|---|
| AB1-105 | non-cycle | Gas | 940 | IA held | In Service | 2026Q2 | 2026Q2 | False |
| AB2-133 | non-cycle | Solar | 56 | IA held | In Service | 2026Q3 | 2026Q3 | False |
| AB2-136 | non-cycle | Solar | 51 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | False |
| AC1-010 | non-cycle | Solar | 6 | IA held | In Service | 2026Q2 | 2026Q2 | False |
| AC2-136 | non-cycle | Solar | 12 | IA held | In Service | 2026Q1 | 2026Q1 | False |
| AD1-025 | non-cycle | Solar | 150 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | False |
| AD1-039 | non-cycle | Gas | 103 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | True |
| AD1-128 | non-cycle | Solar | 150 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | True |
| AE1-074 | non-cycle | Solar | 20 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | False |
| AE1-243 | non-cycle | Battery | 20 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | False |
| AE2-040 | non-cycle | Battery | 16 | IA held | In Service | 2026Q1 | 2026Q1 | False |
| AE2-074 | non-cycle | Solar | 35 | IA held | In Service | 2026Q3 | 2026Q3 | False |
| AE2-175 | non-cycle | Solar | 80 | IA held | In Service | 2026Q1 | 2026Q1 | True |
| AE2-323 | non-cycle | Solar | 100 | IA held | In Service | 2026Q1 | 2026Q1 | False |
| AF1-254 | non-cycle | Solar | 20 | IA held | In Service | 2026Q2 | 2026Q2 | False |
| AG1-017 | non-cycle | Wind | 13 | IA held | In Service | 2026Q1 | 2026Q1 | True |
| AG1-191 | non-cycle | Solar | 15 | IA held | In Service |  | 2026Q3 (by 2026Q3, no date) | False |
| AG1-198 | non-cycle | Solar | 12 | IA held | In Service | 2026Q1 | 2026Q1 | False |

**Out of support:** the 14 projects outside the engine's support check stay excluded. Their outcomes now return `status` and `reason` = "not supported (MW out of range or >40 quarters in stage)", and the API item carries the same value in `status` (null for forecast projects). The 750-project totals still include them through the same arithmetic run by the script. The count changed from 17 to 14: fix 1 moved some out of the >40-quarters-in-studies rule.


| q_id | cycle_group | technology | mw | stage_2025Q4 | reasons |
|---|---|---|---|---|---|
| AC1-164 | non-cycle | Solar | 320 | IA held | 320 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW) |
| AE1-173 | non-cycle | Solar | 800 | IA held | 800 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW) |
| AF2-042 | TC1 | Solar | 500 | IA held | 500 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW) |
| AG1-125 | non-cycle | Solar | 400 | IA held | 400 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW) |
| AG1-126 | non-cycle | Solar | 400 | IA held | 400 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW) |
| AG1-226 | TC1 | Solar | 450 | in studies | 450 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW) |
| AG1-483 | TC1 | Battery | 500 | IA held | 500 MW is outside the 1st-99th percentile of PJM Storage projects (0.005-424 MW); Sparse history for Storage x NRIS x >150 MW (114 projects, 8 IA events); Zone PEPCO has sparse history (14 IA events) |
| AG2-436 | TC2 non-RRI | Solar | 350 | in studies | 350 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW); Entered 2021: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |
| AG2-570 | TC2 non-RRI | Solar | 400 | in studies | 400 MW is outside the 1st-99th percentile of PJM Solar projects (1-305.308 MW); Entered 2021: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |
| AG2-582 | TC2 non-RRI | Gas | 2100 | in studies | 2100 MW is outside the 1st-99th percentile of PJM Gas/fossil projects (0.21-1544.88 MW); Entered 2021: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |
| AH1-552 | TC2 non-RRI | Solar+Battery | 670 | in studies | 670.2 MW is outside the 1st-99th percentile of PJM Hybrid projects (1.17-500 MW); Sparse history for Hybrid x NRIS x >150 MW (64 projects, 5 IA events); Zone PEPCO has sparse history (14 IA events); Entered 2021: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |
| AH1-716 | TC2 RRI | Battery | 650 | in studies | 650 MW is outside the 1st-99th percentile of PJM Storage projects (0.005-424 MW); Sparse history for Storage x NRIS x >150 MW (114 projects, 8 IA events); Entered 2025: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |
| AH1-725 | TC2 RRI | Battery | 500 | in studies | 500 MW is outside the 1st-99th percentile of PJM Storage projects (0.005-424 MW); Sparse history for Storage x NRIS x >150 MW (114 projects, 8 IA events); Entered 2025: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |
| AH1-727 | TC2 RRI | Battery | 425 | in studies | 425 MW is outside the 1st-99th percentile of PJM Storage projects (0.005-424 MW); Sparse history for Storage x NRIS x >150 MW (114 projects, 8 IA events); Entered 2025: 2021+ entrants have almost no resolved outcomes (12 IAs among 1,905 entrants through 2025Q4) |

## 3. Checks and totals

Flag unset (base = before any 13g engine edit; h13 = with the 13g and 13h edits):


| run | suite | passed | failed | result |
|---|---|---|---|---|
| base | v2_tests | 10 | 0 | ALL PASS |
| base | tests | 8 | 0 | ALL PASS |
| base | fast_tests | 6 | 0 | ALL PASS |
| base | sim_tests | 11 | 0 | ALL PASS |
| base | web npm run test:compare (8/8, 8/8, 9/9, 7/7) | 32 | 0 | ALL PASS |
| h13 | v2_tests | 10 | 0 | ALL PASS |
| h13 | tests | 8 | 0 | ALL PASS |
| h13 | fast_tests | 6 | 0 | ALL PASS |
| h13 | sim_tests | 11 | 0 | ALL PASS |
| h13 | web npm run test:compare (8/8, 8/8, 9/9, 7/7) | 32 | 0 | ALL PASS |

```
Flag unset. Base = suites on the engine before any 13g edit; h13 = with the 13g + 13h edits.
Suite output files (research/pjm_quarterly/outputs/engine):
  sim_test_results.json, test_results.json, v2_test_results.json: byte-identical
  fast_test_results.json: identical after masking wall-clock fields (generated_at, *_s timings): True
  v2_examples_outcomes.json: identical after masking wall-clock fields (generated_at, *_s timings): True
  exports/ (v1 export, 3 files): byte-identical
  (the masked fields also differ between two runs of unchanged code: wall-clock time)
Direct check (original engine code vs 13h engine code, same inputs, fixed generated_at): 20 items, identical = True
  models_available ['pjm_beta_v1', 'pjm_beta_v2']; default model pjm_beta_v2
OVERALL: identical
```

Flag set (`PJM_ENGINE_MODEL=pjm_beta_v2dp`):


| test | pass | detail |
|---|---|---|
| outcomes sum to 1 per project-quarter (withdraw pre + post + COD + still waiting) | True | 29,440 project-quarters checked, 0 violations |
| closed-queue projects return no forecast | True | 509 closed-queue projects; 0 violations |
| known-withdrawn projects return withdrawal = 1 (in the right stage and quarter) | True | 131 served projects; 0 violations |
| still-active projects have 0 withdrawal mass in 2026Q1-Q3 | True | 587 served projects; 0 violations |
| engine stage / quarters-in-stage == 13h start states (panel profiles; undated IAs post-IA, quarters_in_stage 1) | True | 736 served projects |
| engine chain == research chain (13d run_13d) on the same tables, before conditioning | True | max abs diff 5.6e-17 |
| refit: forecast coefficients vs 13f's fit (~0; wave dummies are fit-only); fit identical to 13g's | True | max abs diff studies 1.92e-02 (('tech_Wind', 'ia')), ia 0.00e+00 (-); wave dummies studies 6.59e-02 (('wave_TC1_2025Q4', 'ia')), ia 0.00e+00 (-); identical to the 13g artifact's fit: True |
| Monte Carlo == exact chain on the v2dp quarter tables (parity gate, 10,000 paths, 40 quarters) | True | status passed; max /z/ by project {'TC2 non-RRI in studies (AG2-014)': 3.04, 'TC1 in studies (AE1-092)': 2.28, 'non-cycle holding an IA (AA1-038)': 1.75, 'IA executed, no date (TC1, active) (AE2-185)': 0.86, 'in service, dated (AB1-105)': 0.0, 'in service, no date (AB2-136)': 0.0, 'withdrawn, dated (studies) (AE1-172)': 0.0, 'TC2 RRI in studies (AH1-679)': 2.24} |
| closed-queue project is not simulated (and the not-supported one is not either) | True | not simulated: {'closed queue (AH2-001)': 'queue_closed', 'not supported (AC1-164)': 'OUT_OF_SUPPORT'} |
| simulation reproducible (same request -> same output_sha256) | True | 3181bcf92e3337e8 |
| API meta with the flag set: default model pjm_beta_v2dp, v2 and v1 still offered | True | models_available ['pjm_beta_v1', 'pjm_beta_v2', 'pjm_beta_v2dp']; scenarios ['pjm.v2dp.default'] |
| API outcomes (v2dp): additive fields present, existing fields unchanged in name | True | 9 projects; warnings 3; validation passed/passed |
| API outcomes with model_version=pjm_beta_v2 under the flag: no v2dp fields | True | v2 response keys unchanged |
| 13h: undated executed IAs start post-IA at 2025Q4 (quarters_in_stage 1): no withdrawal before IA, no new IA, note set | True | 98 served of 98 forecast; 0 violations; note 'IA executed; date unknown, time since IA assumed 0' |
| 13h: in service by 2026Q3: COD = 1 in its quarter (undated: 2026Q3), no withdrawal | True | 18 served projects; 0 violations |
| 13h: out-of-support projects return outcomes.status/reason 'not supported (MW out of range or >40 quarters in stage)' | True | 14 projects; 0 violations; API status field: ['not supported (MW out of range or >40 quarters in stage)'] |
| 13h: engine == script arithmetic per project (served), so the 13g -> fix 1 -> fix 2 split adds up | True | max abs diff 5.6e-17 |
| 13h: script arithmetic with 13g's start states and status rules == 13g's published totals | True | max abs diff 2.8e-14 |

### Totals after the 2026Q3 update (750 forecast projects)

Expected number of projects, cumulative from 2025Q4. The 14 out-of-support projects are included through the script, as in 13g.


| n | horizon_q | quarter | withdraw_pre_ia | ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|---|
| 750 | 4 | 2026Q4 | 80.54 | 44.44 | 66.42 | 66.38 | 536.66 |
| 750 | 8 | 2027Q4 | 127.06 | 154.62 | 114.73 | 109.03 | 399.18 |
| 750 | 12 | 2028Q4 | 127.06 | 154.62 | 157.94 | 148.57 | 316.43 |

By cycle group:


| group | n | horizon_q | quarter | withdraw_pre_ia | ia | withdraw_post_ia | cod | still_waiting |
|---|---|---|---|---|---|---|---|---|
| TC1 | 87 | 4 | 2026Q4 | 7.00 | 43.98 | 2.76 | 4.81 | 72.43 |
| TC1 | 87 | 8 | 2027Q4 | 7.00 | 43.98 | 10.89 | 9.09 | 60.02 |
| TC1 | 87 | 12 | 2028Q4 | 7.00 | 43.98 | 17.79 | 14.35 | 47.87 |
| TC2 non-RRI | 205 | 4 | 2026Q4 | 72.17 | 0.40 | 0.01 | 0.26 | 132.56 |
| TC2 non-RRI | 205 | 8 | 2027Q4 | 116.21 | 88.51 | 4.44 | 2.47 | 81.88 |
| TC2 non-RRI | 205 | 12 | 2028Q4 | 116.21 | 88.51 | 13.20 | 5.68 | 69.91 |
| TC2 RRI | 26 | 4 | 2026Q4 | 1.37 | 0.06 | 0.00 | 0.01 | 24.62 |
| TC2 RRI | 26 | 8 | 2027Q4 | 3.85 | 22.14 | 1.04 | 0.71 | 20.40 |
| TC2 RRI | 26 | 12 | 2028Q4 | 3.85 | 22.14 | 3.20 | 1.73 | 17.22 |
| non-cycle | 432 | 4 | 2026Q4 | 0.00 | 0.00 | 63.65 | 61.31 | 307.05 |
| non-cycle | 432 | 8 | 2027Q4 | 0.00 | 0.00 | 98.35 | 96.76 | 236.89 |
| non-cycle | 432 | 12 | 2028Q4 | 0.00 | 0.00 | 123.75 | 126.81 | 181.44 |

Move from 13g, all 750 (fix 1 = undated executed IAs start post-IA; fix 2 = in service COD = 1):


| horizon_q | output | v13g | fix1_undated_ia | fix2_in_service | v13h |
|---|---|---|---|---|---|
| 4 | withdraw_pre_ia | 93.20 | -12.66 | 0.00 | 80.54 |
| 4 | ia | 79.92 | -35.48 | 0.00 | 44.44 |
| 4 | withdraw_post_ia | 56.80 | 11.17 | -1.55 | 66.42 |
| 4 | cod | 46.88 | 4.27 | 15.23 | 66.38 |
| 4 | still_waiting | 553.12 | -2.78 | -13.68 | 536.66 |
| 8 | withdraw_pre_ia | 146.38 | -19.32 | 0.00 | 127.06 |
| 8 | ia | 197.82 | -43.20 | 0.00 | 154.62 |
| 8 | withdraw_post_ia | 101.63 | 15.96 | -2.86 | 114.73 |
| 8 | cod | 89.74 | 6.06 | 13.23 | 109.03 |
| 8 | still_waiting | 412.25 | -2.70 | -10.38 | 399.18 |
| 12 | withdraw_pre_ia | 150.60 | -23.53 | 0.00 | 127.06 |
| 12 | ia | 202.58 | -47.95 | 0.00 | 154.62 |
| 12 | withdraw_post_ia | 143.33 | 18.42 | -3.81 | 157.94 |
| 12 | cod | 127.41 | 9.54 | 11.61 | 148.57 |
| 12 | still_waiting | 328.66 | -4.43 | -7.81 | 316.43 |

Move by group at 12q:


| group | output | v13g | fix1_undated_ia | fix2_in_service | v13h |
|---|---|---|---|---|---|
| TC1 | withdraw_pre_ia | 7.00 | 0.00 | 0.00 | 7.00 |
| TC1 | ia | 66.96 | -22.99 | 0.00 | 43.98 |
| TC1 | withdraw_post_ia | 17.68 | 0.11 | 0.00 | 17.79 |
| TC1 | cod | 13.86 | 0.49 | 0.00 | 14.35 |
| TC1 | still_waiting | 48.47 | -0.60 | 0.00 | 47.87 |
| TC2 non-RRI | withdraw_pre_ia | 116.21 | 0.00 | 0.00 | 116.21 |
| TC2 non-RRI | ia | 88.51 | 0.00 | 0.00 | 88.51 |
| TC2 non-RRI | withdraw_post_ia | 13.20 | 0.00 | 0.00 | 13.20 |
| TC2 non-RRI | cod | 5.68 | 0.00 | 0.00 | 5.68 |
| TC2 non-RRI | still_waiting | 69.91 | 0.00 | 0.00 | 69.91 |
| TC2 RRI | withdraw_pre_ia | 3.85 | 0.00 | 0.00 | 3.85 |
| TC2 RRI | ia | 22.14 | 0.00 | 0.00 | 22.14 |
| TC2 RRI | withdraw_post_ia | 3.20 | 0.00 | 0.00 | 3.20 |
| TC2 RRI | cod | 1.73 | 0.00 | 0.00 | 1.73 |
| TC2 RRI | still_waiting | 17.22 | 0.00 | 0.00 | 17.22 |
| non-cycle | withdraw_pre_ia | 23.53 | -23.53 | 0.00 | 0.00 |
| non-cycle | ia | 24.97 | -24.97 | 0.00 | 0.00 |
| non-cycle | withdraw_post_ia | 109.25 | 18.31 | -3.81 | 123.75 |
| non-cycle | cod | 106.15 | 9.05 | 11.61 | 126.81 |
| non-cycle | still_waiting | 193.07 | -3.83 | -7.81 | 181.44 |

TC2 DP3 after the 2026Q3 update:


| group | n_projects | quarter | expected_exposed | expected_withdrawals | share |
|---|---|---|---|---|---|
| TC2 non-RRI | 205 | 2027Q1 | 132.18 | 43.72 | 0.33 |
| TC2 RRI | 26 | 2027Q1 | 24.56 | 2.46 | 0.10 |

## 4. Freeze check: files pjm_beta_v2dp depends on

Every file below is either code the engine imports when it serves or builds v2dp (traced in a fresh process), a config or patch the build reads, source data, a generated artifact file, or a script in the out/dp chain that writes the patch/status files. `commit` applies the standing rules: project-level LBNL/PJM derivatives and engine outputs are never committed. Hashes are the first 16 hex digits of SHA-256.

Committable as one unit:


| group | path | git | sha256 |
|---|---|---|---|
| 1 engine code (runtime) | research/pjm_quarterly/engine/__init__.py | tracked, clean | 26f05c8315e87434 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/api.py | tracked, clean | ce60415a59409bf5 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/artifact.py | tracked, clean | 2e712cb184defc7f |
| 1 engine code (runtime) | research/pjm_quarterly/engine/common.py | tracked, clean | f54899e4fb64dcf4 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/fastpath.py | tracked, clean | 5219a3c8451e2437 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/forecast.py | tracked, clean | d3a9abfd3e10682e |
| 1 engine code (runtime) | research/pjm_quarterly/engine/profile.py | tracked, clean | a14cd66328ac23c6 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/registry.py | tracked, clean | 367a464186b5e672 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/simulate.py | tracked, clean | 425c865f69c49c97 |
| 1 engine code (runtime) | research/pjm_quarterly/engine/support.py | tracked, clean | 022550ee0c67521a |
| 1 engine code (runtime) | research/pjm_quarterly/engine/v2dp.py | tracked, clean | b41eb0b410fc6bd5 |
| 2 model code (runtime) | model/pjmq/__init__.py | tracked, clean | e3b0c44298fc1c14 |
| 2 model code (runtime) | model/pjmq/features.py | tracked, clean | 158d141e7ab327b0 |
| 2 model code (runtime) | model/pjmq/final_model.py | tracked, clean | 911fdee796db0c34 |
| 2 model code (runtime) | model/pjmq/fitting.py | tracked, clean | 79a822002dc75533 |
| 2 model code (runtime) | model/pjmq/model.py | tracked, clean | b3b52b9bc7f60239 |
| 2 model code (runtime) | model/pjmq/model_v2.py | tracked, clean | 477c71d913ff0602 |
| 2 model code (runtime) | model/pjmq/simulate.py | tracked, clean | 23ac5b0a3794a6b3 |
| 3 DP configs | out/dp/dp_production.json | tracked, clean | 06996b36c1e3be5f |
| 3 DP configs | out/dp/dp_schedule.json | tracked, clean | 83376888b46c1a49 |
| 3 DP configs | out/dp/population.json | tracked, clean | 19b883a32e000ef7 |
| 4 patches + status | out/dp/ticket13h_dp_warnings.json | tracked, clean | ca01e08210d50cce |
| 7 build + report scripts | model/pjmq/build_panel.py | tracked, clean | 585d8328a34ec3c3 |
| 7 build + report scripts | model/pjmq/common.py | tracked, clean | 6cecd91f5dd54443 |
| 7 build + report scripts | model/pjmq/paths.py | tracked, clean | 4d775e3f954e0f8a |
| 7 build + report scripts | model/pjmq/qid_map.py | tracked, clean | 887fc1a0506ce7fe |
| 7 build + report scripts | out/dp/ticket13a.py | tracked, clean | 2a3fe7b7b7517157 |
| 7 build + report scripts | out/dp/ticket13b.py | tracked, clean | 93a19ddca1ccabb5 |
| 7 build + report scripts | out/dp/ticket13c.py | tracked, clean | 7c3effea3cb17647 |
| 7 build + report scripts | out/dp/ticket13d.py | tracked, clean | 314852422f80704b |
| 7 build + report scripts | out/dp/ticket13f.py | tracked, clean | 5c46ffd8cd4e944a |
| 7 build + report scripts | out/dp/ticket13g.py | tracked, clean | 82077e3ccb144004 |
| 7 build + report scripts | out/dp/ticket13h.py | tracked, clean | cfa4808419e8edfe |
| 7 build + report scripts | research/pjm_quarterly/07_waste_scorecard.py | tracked, clean | 463854546e17f2f8 |
| 7 build + report scripts | research/pjm_quarterly/12_waste_scorecard_ticket2.py | tracked, clean | 5856e9f38a85eb75 |
| 7 build + report scripts | research/pjm_quarterly/13_waste_scorecard_ticket3.py | tracked, clean | 1714ee2336c66b01 |
| 7 build + report scripts | research/pjm_quarterly/24_ticket12_present_view.py | tracked, clean | 12652660d23d928b |
| 7 build + report scripts | research/pjm_quarterly/_paths.py | tracked, clean | 45defc4192e9ad02 |

Not committable (keep locally; the artifact is rebuilt with `python -m engine.v2dp` from research/pjm_quarterly and pinned by its manifest):


| group | path | git | sha256 | commit |
|---|---|---|---|---|
| 4 patches + status | out/dp/ticket13g_status_patch.csv | untracked | f7b87af0b73a4161 | no: project-level LBNL/PJM derivative |
| 4 patches + status | out/dp/ticket13g_tc1_ia_patch.csv | untracked | 9576a2883c1c982c | no: project-level LBNL/PJM derivative |
| 4 patches + status | out/dp/ticket13h_ia_undated_patch.csv | untracked | 4a173ee3c3850a64 | no: project-level LBNL/PJM derivative |
| 4 patches + status | out/dp/ticket13h_project_status.csv | untracked | 9c38991f45b7e3f7 | no: project-level LBNL/PJM derivative |
| 5 source data (build) | out/dp/panel_pjm_v2q.parquet | untracked, git-ignored | fa47199ec9798c64 | no: project-level LBNL/PJM derivative |
| 5 source data (build) | out/dp/projects_pjm_v2q.pkl | untracked, git-ignored | c60dad3f72da4925 | no: project-level LBNL/PJM derivative |
| 5 source data (build) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/c_hazards.json | untracked, git-ignored | 49be3aff22bc6738 | no: pjm_beta_v2 artifact (generated); pin by its manifest hash |
| 5 source data (build) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/config.json | untracked, git-ignored | 39f89571418114c5 | no: pjm_beta_v2 artifact (generated); pin by its manifest hash |
| 5 source data (build) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/manifest.json | untracked, git-ignored | cb078ea220ce696a | no: pjm_beta_v2 artifact (generated); pin by its manifest hash |
| 5 source data (build) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/ref_pos_v1.json | untracked, git-ignored | a824c30e95d70cc1 | no: pjm_beta_v2 artifact (generated); pin by its manifest hash |
| 5 source data (build) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/warnings.json | untracked, git-ignored | dfd83714bf887244 | no: pjm_beta_v2 artifact (generated); pin by its manifest hash |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/c_hazards.json | untracked, git-ignored | 49be3aff22bc6738 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/config.json | untracked, git-ignored | f2e3dc2eda7ccf34 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/deadline_registry.json | untracked, git-ignored | 17e323bd3182e510 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/dp_extras.json | untracked, git-ignored | ab7536d6c8c0d00a | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/dp_production.json | untracked, git-ignored | 06996b36c1e3be5f | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/dp_schedule.json | untracked, git-ignored | 83376888b46c1a49 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/environment_shifts.json | untracked, git-ignored | 2ec8d5d69e648cfc | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/fits_base_observed.pkl | untracked, git-ignored | 3aa1ca098fa0463b | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/manifest.json | untracked, git-ignored | f884dbdccd5811bc | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/peers_base_observed_ia.csv | untracked, git-ignored | 1733d80497f208a9 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/peers_base_observed_studies.csv | untracked, git-ignored | cde543cde5a74120 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/population.json | untracked, git-ignored | 19b883a32e000ef7 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/project_status.csv | untracked, git-ignored | 9c38991f45b7e3f7 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/ref_pos_v1.json | untracked, git-ignored | d03ceb3f220b6f7a | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/support_thresholds.json | untracked, git-ignored | cb118cb7441104c6 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/warnings.json | untracked, git-ignored | dfd83714bf887244 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/data/pjm_v2q_tc1patch_thru2025_v2/manifest.json | untracked, git-ignored | fd8024ec7b528473 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |
| 6 artifact (generated) | research/pjm_quarterly/outputs/engine/data/pjm_v2q_tc1patch_thru2025_v2/records.csv | untracked, git-ignored | 5140bd9192e6c4e2 | no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed |

Artifact manifest: `research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/manifest.json`. It records the hashes of the source data, DP configs and patch/status files, plus code_files for engine/*.py and model/pjmq/*.py. Its code_commit is b06f67b410, which does not include the uncommitted v2dp code. Rebuild after the commit so code_commit and the code hashes point at it. The project-level patch and status files cannot be committed, so a fresh checkout can rebuild only with them supplied out of band. The manifest hashes let you verify them.

Notes on the unit:

- `out/` is untracked but not git-ignored. `git add out/` would pick up the project-level CSVs, pickles and parquet files, so add the committable paths by name.
- The engine does not import `research/pjm_quarterly/07_waste_scorecard.py`, but the driver chain (13a-13c) does, together with `24_ticket12_present_view.py` (untracked). 07_waste_scorecard.py already had uncommitted changes before 13g that are not mine. Its working-tree hash is in the table. Decide whether those changes belong in the unit, or check that the chain gives the same patch/status files with the committed version, before committing. The research/delay_* files are not used.
- After 13h, `out/dp/ticket13g.py` is superseded as a build driver: v2dp now reads the 13h status, patch and warnings files. Re-running 13g would rebuild the artifact with 13h's inputs.

## 5. Files changed in 13h

- `research/pjm_quarterly/engine/v2dp.py`: undated-IA start state (patch file), in-service known status (COD = 1), not-supported status, API `status` field, 13h input paths, data version v2.
- `out/dp/ticket13g.py`: `warnings_json` takes an optional output path (default unchanged).
- New in out/dp: ticket13h.py, ticket13h_ia_undated_patch.csv, ticket13h_project_status.csv, ticket13h_dp_warnings.json, ticket13h_in_service.csv, ticket13h_out_of_support.csv, ticket13h_totals.csv, ticket13h_totals_move.csv, ticket13h_tc2_dp3.csv, ticket13h_tests.csv, ticket13h_forecast_2025q4.csv, ticket13h_api_examples.json, ticket13h_freeze_manifest.csv, ticket13h_report.md.

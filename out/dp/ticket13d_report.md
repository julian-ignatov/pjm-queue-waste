# Ticket 13d: TC1 final-DP -> signed agreement lag, plugged into v2dp-B

Branch model-v2, pinned env. Run: `model/.venv/bin/python out/dp/ticket13d.py` (61s). No engine change; v2dp stays a research function. 13b/13c outputs untouched.

## In plain words

- 87 TC1 projects got through the final decision point (DP3, 2025Q4). The PJM export has no agreement-date column, but the agreement PDF it links for each project opens with the FERC acceptance order, which gives the agreement's effective date. That dates 83 of the 87 survivors (95%); the rest have no agreement (they withdrew).
- PJM tendered the TC1 agreements on 2025-12-17. Most were signed within weeks: 13% of survivors signed in DP3's own quarter (late Dec 2025), 88% by 1 quarter after DP3 (2026Q1), 100% by the last observed quarter. 0% were still unsigned at the export (2026-11-23).
- Old guess vs measured, share of final-DP survivors signed by k quarters after the final DP: k = 0: 0% vs 13%; k = 1: 50% vs 88%; k = 2: 100% vs 100%; k = 3: 100% vs 100%.
- 2027Q4 sanity forecast for TC2 (n = 231 in studies at 2025Q4): the measured lag moves the share still in studies from 0.0% to 0.0%, the share holding an agreement (or in service) from 38.5% to 38.5%, and expected withdrawals from 142 to 142: essentially no change, because both lags finish within 2 quarters and 2027Q4 is 3 quarters after TC2's final DP. The 13c 2-4q sensitivity was the one too slow (12.4% still in studies). Counting the 5 unexecuted GIAs as unsigned leaves 3.6% in studies.
- TC1 gives at most about 4 quarters of follow-up after DP3 (2025Q4 to the export, the last quarter partial), so anything beyond k = 4 is not measured.

## 1. TC1 projects that passed DP3

Export view (PJM Cycle export, 13a's DP rules): 312 TC1 GI requests, 130 reached DP3, 43 withdrew at DP3, **87 survivors**. 13b's 120 exposed / 35 withdrew (85 survivors) is the 2024Q4-backtest population: LBNL TC1 cluster projects active at 2024Q4, LBNL truth. 86 of the 87 are in LBNL's TC1 cluster.

Status in the Cycle export (through 2026-11-23):

| status | n |
|---|---|
| EP | 68 |
| Withdrawn | 7 |
| UC | 6 |
| UC-ISP | 5 |
| Pending Termination | 1 |

Full list (also `ticket13d_survivors.csv`; executed date = see section 3):

| q_id | name | tech | mw | poi | Status | executed_date | lag_q | date_basis |
|---|---|---|---|---|---|---|---|---|
| AE1-172 | Livingston Wind | wind | 255 | Loretto-Wilton Center | Withdrawn |  |  |  |
| AE2-325 | Southwest Michigan Energy Center | storage | 52 | Valley 138 kV | Withdrawn |  |  |  |
| AF2-080 | Brookfield Pitt Solar | solar | 70 | Chinquapin-Everetts 230 kV | Withdrawn |  |  |  |
| AF2-407 | Liberty II Storage | storage | 300 | Fall Creek 345 kV | Withdrawn |  |  |  |
| AF2-025 | Missouri Avenue Battery Storage Project | storage | 20 | Ontario 69 kV | Withdrawn | 2025-03-19 | -3 | FERC patch (linked PDF is a cancellation, original date not stated) |
| AG1-483 | Fourth Quarter | storage | 500 | Dickerson 230 kV | EP | 2025-04-04 | -2 | FERC accepted effective date |
| AF1-123 | CVOW 1, OSS 1 - T1L11 | wind | 833 | Harper 230 kV | UC | 2025-12-19 | 0 | FERC accepted effective date |
| AF1-124 | CVOW 2, OSS 2 – T2G07 | wind | 836 | Harper 230 kV | UC-ISP | 2025-12-19 | 0 | FERC accepted effective date |
| AF1-125 | CVOW 3, OSS 3 – T3G15 | wind | 820 | Harper 230 kV | UC-ISP | 2025-12-19 | 0 | FERC accepted effective date |
| AF1-128 | Chesterfield CT Units 1 and 2 | gas/other | 569 | Chesterfield 230 kV | UC | 2025-12-19 | 0 | FERC accepted effective date |
| AF2-042 | Randolph Solar  | solar | 500 | Clover-Rawlings 500 kV | UC | 2025-12-19 | 0 | FERC accepted effective date |
| AF2-120 | Cerulean Solar and Mulberry BESS | solar | 62 | Garner-Northern Neck 115 kV | UC-ISP | 2025-12-19 | 0 | FERC accepted effective date |
| AG1-285 | Quarter Horse Solar | solar | 125 | Chase City-Central 115 kV | EP | 2025-12-19 | 0 | FERC accepted effective date |
| AG1-536 | Cerulean Solar and Mulberry BESS | storage | 75 | Garner-Northern Neck 115 kV | EP | 2025-12-19 | 0 | FERC accepted effective date |
| AF2-222 | Courthouse Solar | solar | 167 | Madisonville DP-Twitty's Creek 115 kV | EP | 2025-12-23 | 0 | FERC accepted effective date |
| AG1-135 | Moon Corner Solar | solar | 60 | Garner-Lancaster 115 kV | UC-ISP | 2025-12-23 | 0 | FERC accepted effective date |
| AG1-153 | Brunswick Battery Storage | storage | 75 | Heritage 500 kV | UC | 2025-12-23 | 0 | FERC accepted effective date |
| AE2-185 | Pigeon Run Solar and Storage | solar | 60 | Gladys DP-Stonemill Switching Station 69 kV | EP | 2026-01-05 | 1 | FERC accepted effective date |
| AE2-283 | Gladys Solar | solar | 53 | Gladys-Stone Mill 69 kV | EP | 2026-01-05 | 1 | FERC accepted effective date |
| AF2-404 | Pigeon Run Solar and Storage | storage | 0 | Gladys DP-Stonemill 69 kV | EP | 2026-01-05 | 1 | FERC accepted effective date |
| AG1-105 | Clover Creek Solar | solar | 90 | Mount Laurel-Barnes Junction 115 kV | UC | 2026-01-05 | 1 | FERC accepted effective date |
| AF1-238 | South Orchard | storage | 50 | Sherman Ave - West Vineland 69 kV | EP | 2026-01-07 | 1 | requested |
| AF2-126 | Juliet Energy | solar | 12 | Weston 69 kV II | UC-ISP | 2026-01-07 | 1 | original agreement's effective date (linked PDF is a amendment) |
| AF2-296 | CL- Belsena Solar | solar | 20 | Madera 34.5 kV | EP | 2026-01-07 | 1 | FERC accepted effective date |
| AG1-354 | Exie Solar | solar | 150 | Summershade-Green County 161 kV | EP | 2026-01-08 | 1 | FERC accepted effective date |
| AG1-433 | Prairie Creek Wind Phase 2 | wind | 100 | Keystone-DeSoto 345 kV | UC | 2026-01-09 | 1 | FERC accepted effective date |
| AF1-233 | Fleming Solar | solar | 188 | Flemingsburg ‚Äì Spurlock 138kV | EP | 2026-01-12 | 1 | FERC accepted effective date |
| AF2-111 | Goldfinch Solar | solar | 250 | North Clark-Spurlock 345 kV | EP | 2026-01-12 | 1 | FERC accepted effective date |
| AG1-341 | Summer Shade Solar | hybrid | 106 | Summer Shade 161 kV | EP | 2026-01-12 | 1 | original agreement's effective date (linked PDF is a amendment) |
| AG1-471 | Barrelhead | solar | 54 | Up Church-Wayne County 69 kV | EP | 2026-01-12 | 1 | FERC accepted effective date |
| AE2-291 | Hillandale Solar | solar | 102 | Grit DP-Perth 115 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AF1-161 | Decatur Battery Storage | storage | 50 | Valley 138 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AF2-081 | Currituck Solar | solar | 80 | Moyock 230 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AF2-388 | Prairie Creek Wind | wind | 200 | Keystone-Desoto 345 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AG1-090 | Black Moshannon Solar | hybrid | 95 | Philipsburg 115 kV | EP | 2026-01-14 | 1 | FERC errata: corrected effective date |
| AG1-109 | Decatur Battery Storage | storage | 0 | Valley 138 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AG1-320 | Stonecrop Solar | solar | 82 | Hodgenville-Stephensburg 69 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AG1-342 | Staunton Solar | solar | 36 | Dryburg 115 kV | EP | 2026-01-14 | 1 | FERC accepted effective date |
| AG1-377 | Black Moshannon Solar | solar | 20 | Philipsburg 115 kV | EP | 2026-01-14 | 1 | FERC errata: corrected effective date |
| AG1-378 | Black Moshannon Solar | solar | 20 | Philipsburg 115 kV | EP | 2026-01-14 | 1 | FERC errata: corrected effective date |
| AG1-548 | French Creek Solar and BESS | hybrid | 150 | Erie South-Union City 115 kV | EP | 2026-01-15 | 1 | FERC accepted effective date |
| AF2-396 | Cass County Solar | hybrid | 200 | Stinger 138 kV | EP | 2026-01-20 | 1 | original agreement's effective date (linked PDF is a amendment) |
| AE2-308 | Madison Solar | solar | 100 | Three Forks-Dale 138 kV | EP | 2026-01-21 | 1 | FERC accepted effective date |
| AF1-176 | Three Lakes Solar | hybrid | 300 | Corey 138 kV | EP | 2026-01-21 | 1 | FERC accepted effective date |
| AF2-050 | Maple Hill-Fiddlers 1 SP (Bear Rock)  | solar | 50 | Bear Rock-Johnstown 230 kV | EP | 2026-01-26 | 1 | FERC accepted effective date |
| AG1-226 | Dolphin Solar | solar | 450 | Dequine-Eugene 345 kV | EP | 2026-01-26 | 1 | FERC accepted effective date |
| AE2-223 | Bright Stalk Generating Facility | wind | 150 | McLean 345 kV | EP | 2026-01-28 | 1 | FERC accepted effective date |
| AF2-041 | Steward Creek Solar | solar | 300 | Nelson-Electric Junction 345 kV | EP | 2026-01-28 | 1 | FERC accepted effective date |
| AF2-199 | Steward Creek Solar | solar | 100 | Nelson-Electric Junction 345 kV | EP | 2026-01-28 | 1 | FERC accepted effective date |
| AF2-200 | Steward Creek Solar | solar | 200 | Nelson-Electric Junction 345 kV | EP | 2026-01-28 | 1 | FERC accepted effective date |
| AF2-225 | Bright Stalk Generating Facility | solar | 150 | McLean 345 kV | EP | 2026-01-28 | 1 | FERC accepted effective date |
| AF2-177 | Teays River Wind Farm | wind | 200 | Sorenson-DeSoto #2 345 kV | EP | 2026-01-30 | 1 | FERC accepted effective date |
| AG1-124 | Wild Rose Solar Project | solar | 90 | Gladstone 138 kV | EP | 2026-01-30 | 1 | FERC accepted effective date |
| AG1-127 | Red Maple Solar | solar | 95 | Crego Rd 138 kV | EP | 2026-01-30 | 1 | FERC accepted effective date |
| AG1-410 | Butterfly Meadows | solar | 300 | Maddox Creek-RP Mone 345 kV | EP | 2026-01-30 | 1 | original agreement's effective date (linked PDF is a amendment) |
| AG1-411 | Butterfly Meadows | storage | 100 | Maddox Creek-RP Mone 345 kV | EP | 2026-01-30 | 1 | original agreement's effective date (linked PDF is a amendment) |
| AG1-436 | Bluestem Solar | solar | 125 | Olive-University Park 345 kV | EP | 2026-01-30 | 1 | FERC accepted effective date |
| AG1-447 | Bluestem Solar | storage | 55 | Olive-University Park 345 kV | EP | 2026-01-30 | 1 | FERC accepted effective date |
| AE2-156 | Yadkins Energy Center | storage | 100 | Yadkin 115 kV | EP | 2026-02-02 | 1 | FERC accepted effective date |
| AF1-296 | Gipper Wind Farm | wind | 191 | Garden Plain 138 kV | EP | 2026-02-02 | 1 | FERC accepted effective date |
| AF2-349 | Pleasant Grove Solar | solar | 300 | SILVER LAKE- CHERRY VALLEY 345 KV | EP | 2026-02-02 | 1 | FERC accepted effective date |
| AG1-374 | Dawson Solar | solar | 300 | Blue Mound 345 kV | Pending Termination | 2026-02-02 | 1 | FERC accepted effective date |
| AF1-280 | South Dixon Solar | solar | 200 | Nelson-Lee County | EP | 2026-02-04 | 1 | FERC accepted effective date |
| AF2-182 | South Dixon Solar | solar | 300 | Nelson-Lee County 345 kV II | EP | 2026-02-04 | 1 | FERC accepted effective date |
| AF2-441 | Riverbank Energy | storage | 200 | Burnham 138kV | EP | 2026-02-04 | 1 | FERC accepted effective date |
| AG1-462 | Gipper Solar Farm | solar | 255 | Cordova 345 kV | EP | 2026-02-04 | 1 | FERC accepted effective date |
| AE2-261 | Black Diamond Solar | solar | 299 | Kincaid-Pana 345 kV | EP | 2026-02-06 | 1 | FERC accepted effective date |
| AF2-226 | Top Crop Generating Facility | storage | 50 | Katydid Road 345 kV | EP | 2026-02-06 | 1 | FERC accepted effective date |
| AF2-319 | Top Crop Generating Facility | storage | 50 | Katydid Road 345 kV | EP | 2026-02-06 | 1 | FERC accepted effective date |
| AF2-350 | Grand Marsh Solar | solar | 100 | Kensington 138 kV | Withdrawn | 2026-02-06 | 1 | FERC accepted effective date |
| AG1-460 | Black Diamond Solar | storage | 30 | Kincaid-Pana 345 kV | EP | 2026-02-06 | 1 | FERC accepted effective date |
| AG1-553 | Beacon Solar | solar | 260 | Cordova 345 kV | EP | 2026-02-06 | 1 | original agreement's effective date (linked PDF is a amendment) |
| AE1-114 | Leaf River Wind | wind | 150 | Maryland-Lancaster 138 kV | EP | 2026-02-10 | 1 | FERC accepted effective date |
| AE1-092 | Fountain Point Solar | solar | 207 | Blue Jacket-Kirby 138 kV | EP | 2026-02-11 | 1 | FERC accepted effective date |
| AF1-204 | Vermilion Grove Wind | wind | 255 | Eugene 345 kV | EP | 2026-02-17 | 1 | FERC accepted effective date |
| AF2-376 | Timber Road II WF | storage | 50 | Timber Switch 138 kV | EP | 2026-02-17 | 1 | FERC accepted effective date |
| AF2-095 | Kankakee Solar | solar | 144 | Davis Creek 138 kV | EP | 2026-02-20 | 1 | FERC accepted effective date |
| AF2-142 | Otter Creek Solar | solar | 150 | Nevada 345 kV | EP | 2026-02-20 | 1 | FERC accepted effective date |
| AF2-143 | Osagrove Flats Solar | solar | 150 | Powerton-Nevada 345 kV | EP | 2026-02-20 | 1 | FERC accepted effective date |
| AE2-341 | Plano Skies Energy Center | solar | 150 | Sandwich-Plano 138 kV | EP | 2026-03-12 | 1 | FERC accepted effective date |
| AF1-030 | Plano Skies Energy Center | solar | 100 | Sandwich-Plano 138 kV | EP | 2026-03-12 | 1 | FERC accepted effective date |
| AF1-294 | Amelia Energy Facility | solar | 41 | Jetersville-Ponton 115 kV | EP | 2026-04-11 | 2 | FERC accepted effective date |
| AF2-115 | Amelia Energy Facility | solar | 25 | Jetersville-Ponton 115 kV | EP | 2026-04-11 | 2 | FERC accepted effective date |
| AG1-021 | Amelia Energy Facility | solar | 20 | Jetersville-Ponton 115 kV | EP | 2026-04-11 | 2 | FERC accepted effective date |
| AF2-068 | Rosegold Solar | solar | 150 | Jay 138 kV | EP | 2026-04-14 | 2 | FERC accepted effective date |
| AG1-118 | Burr Oak Solar | solar | 300 | Sugar Grove-Waterman 138kV | EP | 2026-04-15 | 2 | FERC accepted effective date |
| AF2-299 | Jarratt Energy Facility 2 | solar | 18 | Fields 34.5 kV | Withdrawn | 2026-04-21 | 2 | upper bound |

## 2. Field check: what dates the agreement

The Cycle export has no executed / tendered / status-change date for the agreement. 'EPA/GIA/WMPA Report' is a link to a PDF and 'EPA/GIA/WMPA Report Status' is Posted / Not Started; 'Last Updated' is a record-edit date that moves for any change (its quarters spread evenly over 2026), so it is not usable. The Serial export has 0 rows for these projects. LBNL itself dates none of the TC1 agreements.

The linked PDFs: each opens with the FERC acceptance order or PJM's filing letter. The FERC effective date is the date requested by PJM, normally the date the last party signed. For some projects the link points to a later filing (an amendment, a cancellation or an errata notice); for those the script takes the original agreement's effective date stated in that filing, or the FERC patch date, and flags the row. Downloaded to scratch only (not in the repo); `ticket13d_gia_pdfs.py` reads them.

| source | field | fill | n | examples |
|---|---|---|---|---|
| PJM Cycle export | Stage | 100% | 87 | FINAL AGREEMENT / PHASE 2 / PHASE 1 |
| PJM Cycle export | Status | 100% | 87 | EP / Withdrawn / Pending Termination / UC / UC-ISP |
| PJM Cycle export | Submitted Date | 100% | 87 | 9/30/2020 / 3/28/2019 / 3/31/2020 / 8/31/2020 / 2/13/2020 |
| PJM Cycle export | Requested In-Service Date | 100% | 87 | 12/15/2030 / 5/31/2030 / 5/31/2028 / 3/21/2030 / 3/31/2031 |
| PJM Cycle export | Actual In-Service Date | 0% | 0 |  |
| PJM Cycle export | Commercial Operation Milestone | 93% | 81 | 12/15/2030 / 5/31/2030 / 5/31/2028 / 3/21/2030 / 3/31/2031 |
| PJM Cycle export | Backfeed Date | 86% | 75 | 10/15/2030 / 2/28/2030 / 11/8/2027 / 12/31/2029 / 12/31/2030 |
| PJM Cycle export | Test Energy Date | 90% | 78 | 10/29/2030 / 4/30/2030 / 11/22/2027 / 2/11/2030 / 1/14/2031 |
| PJM Cycle export | Last Updated | 100% | 87 | 5/5/2026 / 2/6/2026 / 10/7/2026 / 9/14/2026 / 2/23/2026 |
| PJM Cycle export | Withdrawn Date | 8% | 7 | 9/9/2026 / 2/9/2026 / 1/15/2026 / 8/11/2026 / 6/22/2026 |
| PJM Cycle export | Withdrawn Remarks | 13% | 11 | Customer Milestone Not Met / Customer Initiated Withdrawal |
| PJM Cycle export | Phase 1 SIS Report | 95% | 83 | https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... |
| PJM Cycle export | Phase 1 SIS Report Status | 100% | 87 | Posted / Not Applicable |
| PJM Cycle export | Phase 2 SIS Report | 97% | 84 | https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... |
| PJM Cycle export | Phase 2 SIS Report Status | 100% | 87 | Posted / Not Applicable |
| PJM Cycle export | Phase 3 SIS Report | 98% | 85 | https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/PHASE... |
| PJM Cycle export | Phase 3 SIS Report Status | 100% | 87 | Posted / Not Required |
| PJM Cycle export | Final SIS Report | 98% | 85 | https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/FINAL... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/FINAL... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/FINAL... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/FINAL... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/TC1/FINAL... |
| PJM Cycle export | Final SIS Report Status | 100% | 87 | Posted / Not Required |
| PJM Cycle export | EPA/GIA/WMPA Report | 97% | 84 | https://www.pjm.com//pjmfiles/pub/planning/project-queues/gia/ag1_4... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/gia/ae2_2... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/gia/af2_4... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/gia/ag1_1... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/gia/ag1_1... |
| PJM Cycle export | EPA/GIA/WMPA Report Status | 100% | 87 | Posted / Not Started |
| PJM Cycle export | CSA/USCA Report | 22% | 19 | https://www.pjm.com//pjmfiles/pub/planning/project-queues/csa/ag1_4... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/csa/af2_1... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/csa/af2_3... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/csa/ag1_2... / https://www.pjm.com//pjmfiles/pub/planning/project-queues/csa/ag1_4... |
| PJM Cycle export | CSA/USCA Report Status | 100% | 87 | Not Started / Posted |
| PJM Cycle export | TSR ID | 0% | 0 |  |
| PJM Cycle export | TSR Start Date | 0% | 0 |  |
| PJM Cycle export | TSR End Date | 0% | 0 |  |
| PJM Serial export | Interim/Interconnection Service/Generation Interconnection Agreement | 0% | 0 | 0 survivor rows in the Serial export |
| PJM Serial export | Interim/Interconnection Service/Generation Interconnection Agreement Status | 0% | 0 | 0 survivor rows in the Serial export |
| PJM Serial export | Wholesale Market Participation Agreement | 0% | 0 | 0 survivor rows in the Serial export |
| PJM Serial export | Construction Service Agreement Status | 0% | 0 | 0 survivor rows in the Serial export |
| LBNL / v2q panel | LBNL IA_phase_clean | 99% | 86 | System Impact Study / IA Executed / IA Pending / Feasibility Study |
| LBNL / v2q panel | LBNL ia_date | 0% | 0 |  |
| LBNL / v2q panel | v2q panel ia_date_used (LBNL + FERC patch) | 29% | 25 | 2026-01-05 / 2026-01-14 / 2026-01-12 / 2025-03-19 / 2025-12-19 |
| data/pjm_ia_patch.csv (FERC eLibrary) | ia_date_filled | 29% | 25 | 2026-01-05 ER26-1255-000 / 2026-01-05 ER26-1256-000 / 2026-01-14 ER26-1371-000 / 2026-01-14 ER26-1387-000 / 2026-01-12 ER26-1335-000 |
| linked agreement PDF (FERC order / filing letter) | doc_type | 97% | 84 | original / unexecuted GIA / cancellation / amendment / E&P agreement |
| linked agreement PDF (FERC order / filing letter) | ferc_docket | 95% | 83 | ER26-1681-000 / ER26-1630-000 / ER26-1580-000 / ER26-1400-002 / ER26-1885-000 |
| linked agreement PDF (FERC order / filing letter) | effective_date | 97% | 84 | 2026-02-06 / 2026-02-04 / 2026-01-30 / 2026-04-15 / 2026-02-20 |
| linked agreement PDF (FERC order / filing letter) | original_effective_date | 11% | 10 | 2026-02-06 / 2026-01-20 / 2026-01-30 / 2026-01-07 / 2026-01-14 |
| linked agreement PDF (FERC order / filing letter) | filed_date | 76% | 66 | 2026-03-09 / 2026-03-05 / 2026-03-02 / 2026-03-23 / 2026-02-20 |
| linked agreement PDF (FERC order / filing letter) | tendered_date | 13% | 11 | 2025-12-17 |
| linked agreement PDF (FERC order / filing letter) | order_issued | 93% | 81 | 2026-05-08 / 2026-04-30 / 2026-04-24 / 2026-05-18 / 2026-05-07 |

**The 4 TC1 IAs dated in the v2q panel (on or before 2025Q4).** They come from the FERC patch (data/pjm_ia_patch.csv), not from LBNL's own ia_date. Against the export and the PDFs:

| q_id | ia_date_used | ia_source | Status | executed_date | date_basis | agree |
|---|---|---|---|---|---|---|
| AF2-025 | 2025-03-19 | ferc_elibrary | Withdrawn | 2025-03-19 | FERC patch (linked PDF is a cancellation, original date not stated) | True |
| AF2-042 | 2025-12-19 | ferc_elibrary | UC | 2025-12-19 | FERC accepted effective date | True |
| AG1-285 | 2025-12-19 | ferc_elibrary | EP | 2025-12-19 | FERC accepted effective date | True |
| AG1-483 | 2025-04-04 | ferc_elibrary | EP | 2025-04-04 | FERC accepted effective date | True |

Over all 25 survivors in the FERC patch, the date used here equals the patch date for 25.

## 3. Lag from DP3 to signed agreement (step 3a)

Dates usable for 83 of 87 survivors (95%), so step 3a. `tc1_gia_lookup.csv` is written anyway, pre-filled (executed date, source URL, basis/notes) as the audit trail; 0 rows still have an agreement but no date. Editing it and rerunning with `--lookup out/dp/tc1_gia_lookup.csv` overrides the dates.

k = quarters after DP3's quarter (2025Q4); k = 0 is DP3's own quarter. Signed before 2025Q4: 2 (already holding an agreement, not at risk). Withdrawal before signing censors in its quarter. Unsigned at the export censors at the last quarter.

| k | quarter | n_at_risk | signed | withdrew_unsigned | censored_unsigned_at_export | hazard | share_signed_by_k | share_unsigned | partial_quarter |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2025Q4 | 85 | 11 | 0 | 0 | 0.129 | 0.129 | 0.871 | False |
| 1 | 2026Q1 | 74 | 64 | 4 | 0 | 0.865 | 0.882 | 0.118 | False |
| 2 | 2026Q2 | 6 | 6 | 0 | 0 | 1.000 | 1.000 | 0.000 | False |
| 3 | 2026Q3 | 0 | 0 | 0 | 0 | 0.000 | 1.000 | 0.000 | False |
| 4 | 2026Q4 | 0 | 0 | 0 | 0 | 0.000 | 1.000 | 0.000 | True |

Sensitivity, the 5 GIAs filed unexecuted at the developer's request counted as unsigned:

| k | quarter | n_at_risk | signed | hazard | share_signed_by_k | share_unsigned |
|---|---|---|---|---|---|---|
| 0 | 2025Q4 | 85 | 11 | 0.129 | 0.129 | 0.871 |
| 1 | 2026Q1 | 74 | 64 | 0.865 | 0.882 | 0.118 |
| 2 | 2026Q2 | 6 | 1 | 0.167 | 0.902 | 0.098 |
| 3 | 2026Q3 | 5 | 0 | 0.000 | 0.902 | 0.098 |
| 4 | 2026Q4 | 5 | 0 | 0.000 | 0.902 | 0.098 |

Days from the TC1 tender (2025-12-17) to the effective date, for the 81 signed on or after it: median 42, 25-75% 26-51, max 125.

**Signed at k >= 2 (6):** AG1-118 (unexecuted GIA, 2026-04-15); AF2-068 (unexecuted GIA, 2026-04-14); AG1-021 (unexecuted GIA, 2026-04-11); AF1-294 (unexecuted GIA, 2026-04-11); AF2-115 (unexecuted GIA, 2026-04-11); AF2-299 (upper bound, 2026-04-21). Every executed agreement with a stated date took effect by k = 1 (2026Q1).

**Signed before DP3's quarter** (not in the at-risk set):

| q_id | name | Status | executed_date | date_basis | notes |
|---|---|---|---|---|---|
| AG1-483 | Fourth Quarter | EP | 2025-04-04 | FERC accepted effective date |  |
| AF2-025 | Missouri Avenue Battery Storage Project | Withdrawn | 2025-03-19 | FERC patch (linked PDF is a cancellation, original date not stated) |  |

**Withdrew after DP3 before signing** (censored in the table above):

| q_id | name | tech | mw | Status | wd | Withdrawn Remarks | notes |
|---|---|---|---|---|---|---|---|
| AE1-172 | Livingston Wind | wind | 255 | Withdrawn | 2026-02-09 | Customer Initiated Withdrawal | linked PDF is an Engineering & Procurement agreement (effective 2025-09-02), not a GIA |
| AF2-407 | Liberty II Storage | storage | 300 | Withdrawn | 2026-01-15 | Customer Milestone Not Met | no agreement linked (EPA/GIA/WMPA status: Not Started) |
| AE2-325 | Southwest Michigan Energy Center | storage | 52 | Withdrawn | 2026-01-15 | Customer Milestone Not Met | no agreement linked (EPA/GIA/WMPA status: Not Started) |
| AF2-080 | Brookfield Pitt Solar | solar | 70 | Withdrawn | 2026-01-15 | Customer Milestone Not Met | no agreement linked (EPA/GIA/WMPA status: Not Started) |

**Signed, then withdrew or cancelled** (post-agreement exits, not part of the lag):

| q_id | name | Status | executed_date | wd | doc_type | date_basis |
|---|---|---|---|---|---|---|
| AF2-350 | Grand Marsh Solar | Withdrawn | 2026-02-06 | 2026-09-09 | cancellation | FERC accepted effective date |
| AF2-025 | Missouri Avenue Battery Storage Project | Withdrawn | 2025-03-19 | 2026-08-11 | cancellation | FERC patch (linked PDF is a cancellation, original date not stated) |
| AF2-299 | Jarratt Energy Facility 2 | Withdrawn | 2026-04-21 | 2026-06-22 | cancellation | upper bound |

**Unsigned and still active at the export:** 0.

## 4. v2dp-B with the measured lag

`dp_schedule.json`: `ia_lag_after_final_dp` now holds the measured distribution (`default` = main, `unexecuted_as_unsigned` = sensitivity); 13c's block moved to `ia_lag_after_final_dp_13c` (ticket13c.py reads it, one-line change) and 13b's `variant_B_ia_lag_weights` is unchanged. Weights (k = 0..):

- main: 0.129, 0.753, 0.118, 0.000, 0.000 (sum 1.000; unsigned 0.000)
- unexecuted = unsigned: 0.129, 0.753, 0.020, 0.000, 0.000 (sum 0.902)

Not forcing signatures: after the last measured quarter the pre-final-DP IA floor applies (0.0006 per quarter at 2025Q4), so the unsigned share stays in studies (and keeps the model's withdrawal hazard). When k = 0 coincides with a DP quarter, the DP share applies first and signing applies to DP survivors (wd = s, IA = (1 - s) h).

### 2024Q4 origin (13c step 1 table), 4-quarter horizon

ratio / log-loss skill vs trailing-8q (* = 95% interval excludes 0). 13b and 13c rows recomputed from the schedule: identical to `ticket13c_backtest_2024q4.csv`: **yes**. The 13d chain also reproduces 13c's chain exactly under 13c's lags (asserted).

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
| v2dp_B measured lag (13d) | 0.73 / +19.6%* | 1.14 / +15.6%* | 0.56 / +39.3%* | 1.05 / +13.6%* | 0.65 / +4.7% | +20.9%* |
| v2dp_B measured, unexecuted = unsigned (13d) | 0.73 / +19.6%* | 1.14 / +15.6%* | 0.56 / +39.3%* | 1.05 / +13.6%* | 0.65 / +4.7% | +20.9%* |

Only TC1 is affected at this origin (its DP3 is 2025Q4, the window's last quarter, k = 0). Predicted TC1 IAs in 2025Q4 among the 205 TC1 projects active at 2024Q4: old guess 0.0, measured 11.4; the v2q panel records 2. The panel's truth undercounts 2025Q4 signings: it has only the FERC-patch dates, while the PDFs date 11 survivors in 2025Q4.

### Sanity forecast: 2025Q4 -> 2027Q4, active TC2 projects (in studies at 2025Q4, AH2/AI1/AI2/AJ1 excluded)

Rates as 13c's 2025Q4 backtest (leak-free at 2025-12-31); IA floor 0.0006. TC2's final DP (DP3) is 2027Q1, so 2027Q4 is k = 3 quarters after it. 0 TC2 projects already held an IA at 2025Q4 and are not included.

| lag | group | n | mw | share_in_studies | share_holding_ia | share_cod | share_signed_ever | share_withdrawn | exp_withdrawals | exp_in_studies | exp_ia_or_cod |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v2q (no DP layer) | TC2 non-RRI | 205 | 21890 | 74.9% | 2.8% | 0.4% | 3.2% | 21.9% | 45 | 154 | 7 |
| v2q (no DP layer) | TC2 RRI | 26 | 8096 | 89.1% | 0.2% | 0.1% | 0.2% | 10.7% | 3 | 23 | 0 |
| v2q (no DP layer) | TC2 all | 231 | 29986 | 76.5% | 2.5% | 0.4% | 2.9% | 20.7% | 48 | 177 | 7 |
| v2dp-A | TC2 non-RRI | 205 | 21890 | 32.5% | 1.7% | 0.3% | 2.1% | 65.5% | 134 | 67 | 4 |
| v2dp-A | TC2 RRI | 26 | 8096 | 64.2% | 0.1% | 0.1% | 0.2% | 35.6% | 9 | 17 | 0 |
| v2dp-A | TC2 all | 231 | 29986 | 36.1% | 1.5% | 0.3% | 1.8% | 62.1% | 143 | 83 | 4 |
| v2dp-B old guess 1-2q | TC2 non-RRI | 205 | 21890 | 0.0% | 34.5% | 0.9% | 36.6% | 64.7% | 133 | 0 | 72 |
| v2dp-B old guess 1-2q | TC2 RRI | 26 | 8096 | 0.0% | 62.0% | 1.7% | 66.1% | 36.2% | 9 | 0 | 17 |
| v2dp-B old guess 1-2q | TC2 all | 231 | 29986 | 0.0% | 37.6% | 1.0% | 39.9% | 61.5% | 142 | 0 | 89 |
| v2dp-B 2-4q (13c sensitivity) | TC2 non-RRI | 205 | 21890 | 11.2% | 23.2% | 0.3% | 23.7% | 65.2% | 134 | 23 | 48 |
| v2dp-B 2-4q (13c sensitivity) | TC2 RRI | 26 | 8096 | 21.4% | 42.7% | 0.5% | 43.7% | 35.4% | 9 | 6 | 11 |
| v2dp-B 2-4q (13c sensitivity) | TC2 all | 231 | 29986 | 12.4% | 25.4% | 0.4% | 26.0% | 61.9% | 143 | 29 | 60 |
| v2dp-B measured lag | TC2 non-RRI | 205 | 21890 | 0.0% | 34.3% | 1.0% | 37.1% | 64.7% | 133 | 0 | 72 |
| v2dp-B measured lag | TC2 RRI | 26 | 8096 | 0.0% | 61.1% | 2.1% | 66.3% | 36.7% | 10 | 0 | 16 |
| v2dp-B measured lag | TC2 all | 231 | 29986 | 0.0% | 37.3% | 1.2% | 40.4% | 61.5% | 142 | 0 | 89 |
| v2dp-B measured, unexecuted = unsigned | TC2 non-RRI | 205 | 21890 | 3.3% | 30.9% | 1.0% | 33.6% | 64.8% | 133 | 7 | 65 |
| v2dp-B measured, unexecuted = unsigned | TC2 RRI | 26 | 8096 | 6.3% | 55.0% | 2.0% | 59.9% | 36.7% | 10 | 2 | 15 |
| v2dp-B measured, unexecuted = unsigned | TC2 all | 231 | 29986 | 3.6% | 33.6% | 1.1% | 36.5% | 61.6% | 142 | 8 | 80 |

**How much 2027Q4 moved (old 1-2q guess -> measured, all TC2):** still in studies 0.0% -> 0.0% (+0.0 pp), holding an agreement or in service 38.5% -> 38.5% (-0.1 pp), expected withdrawals 142.0 -> 142.2.

Quarter by quarter around TC2's final DP (all TC2 in the forecast; share in studies / share holding an agreement or in service):

| lag | 2027Q1 | 2027Q2 | 2027Q3 | 2027Q4 |
|---|---|---|---|---|
| v2dp-B 2-4q (13c sensitivity) | 40.3% / 0.3% | 39.2% / 0.3% | 25.4% / 13.4% | 12.4% / 25.8% |
| v2dp-B measured lag | 35.1% / 5.5% | 4.6% / 35.7% | 0.0% / 39.4% | 0.0% / 38.5% |
| v2dp-B measured, unexecuted = unsigned | 35.1% / 5.5% | 4.6% / 35.7% | 3.7% / 35.6% | 3.6% / 34.7% |
| v2dp-B old guess 1-2q | 40.3% / 0.3% | 19.6% / 20.5% | 0.0% / 39.5% | 0.0% / 38.5% |

The two lags differ only in the quarters right after the final DP: largest gap in the share still in studies is 15 pp in 2027Q2. By 2027Q4 (k = 3) both have everyone who stays signed.

## Notes

- Follow-up: TC1's DP3 is 2025Q4 and the export is 2026-11-23, so at most about 4 quarters after DP3 are observed and the last is partial. TC2 at 2027Q4 is 3 quarters after its final DP, inside that range.
- One cycle, one DP3: the lag comes from 85 projects whose agreements PJM tendered together. TC2's agreements may be tendered on a different timetable relative to its DP3.
- The FERC effective date is used as the execution date. For conforming agreements PJM requests the date of the last signature; for the few filed late or amended the stated original date is used.
- Agreement PDFs were downloaded from pjm.com to scratch only; `ticket13d_gia_pdf_dates.csv` keeps the extracted fields (docket, dates, first 300 characters) and the links.

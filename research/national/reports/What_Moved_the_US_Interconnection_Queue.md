# What Moved the U.S. Interconnection Queue?

**Technology composition of new U.S. transmission interconnection requests, 2019–2025**

Prepared for Amplytico · Research draft · 22 September 2026

Primary data: Lawrence Berkeley National Laboratory / Interconnection.fyi, *Queued Up* interconnection queue data file through year-end 2025 (19,794 requests, nine regions, 55 balancing-authority entities). Cost expectations: NREL Annual Technology Baseline vintages 2019–2025.

---

## 1. Executive summary

Between 2019 and 2025 the composition of new U.S. interconnection requests changed more than at any point in the queue's recorded history. Solar fell from **52% to 28%** of requests; standalone battery storage rose from **18% to a 2023 peak of 31%**; and standalone gas went from **53 requests and 14 GW in 2021 to 309 requests and 156 GW in 2025** — more requested capacity than standalone solar or standalone battery in the same year. Requests containing a storage component went from one in three to nearly three in five, then receded.

**Five findings carry the report.**

**1. Most of what looks like national demand is administrative timing.** Seven of nine markets batch their intake into cluster windows, and four closed their general application window outright during the study period. CAISO has accepted no new cluster applications since **April 2023** — its next window (Cluster 16) opens **1 October 2026**, after the data ends. PJM stopped general intake on **10 July 2023**; its next cycle deadline is **27 April 2026**. NYISO's transition-cluster window ran **1 August – 14 October 2024** and nothing since. ISO-NE transitioned on **3 May 2025** and its next window opens **October 2026**. In those markets a zero is a closed door, not a measurement. ERCOT is the only market with no application window at all: its filings are spread across 10–11 of 12 months in every year, against an effective **1.00–1.05 months per year for CAISO**. *(Figures 1–2.)*

**2. The technology shift is real anyway.** It appears in ERCOT, where window timing cannot produce it: solar 48% → 17%, storage-inclusive requests 16% → 69% (2024) → 62%, gas 7% → 9% of requests. Across regions, **standalone battery gained share in 9 of 9 markets** and **solar lost share in 8 of 9**. Gas gained share in 6 of 9, concentrated in the **Southeast (+9.2 points)** and **MISO (+6.3 points)**. *(Figures 4, 7.)*

**3. Gas is a capacity story, not a count story — and the unit size is the signal.** Gas is still only 13% of 2025 requests but **29% of 2025 requested capacity**. Median gas request size rose from **99 MW (2021) to 408 MW (2025)**, and requests of 500 MW or more went from 26 to 127. That is consistent with externally documented large-load and reliability-driven procurement — turbine order books are sold out into 2029–2030 and lead times have stretched from 2–3 years to 5–7 — but the queue data cannot by itself attribute a request to a data centre. *(Figure 5, Figure 12.)*

**4. ATB cost expectations do not explain the shift, and for gas the sign is backwards.** Every technology's expected 2030 capital cost rose together after 2022 (Solar +50%, Wind +72%, Battery +57%, Gas +50% from the 2021 vintage to the 2025 vintage), which leaves an ATB cost series in a national panel close to collinear with time. Correlating each technology's ATB CAPEX against its share of requests filed under that vintage gives **gas r = +0.81 on n = 6** — gas gained share as its expected cost rose fastest in absolute dollars. No correlation at this sample size is distinguishable from zero. Separately, the ATB LCOE series contains a **definitional break at the 2023 vintage**: from ATB 2023 the Market case carries the IRA tax credits and the R&D case does not, so wind's Market-case expected LCOE falls 57% and its R&D-case LCOE rises 12% across the same vintage change. Neither series measures the same thing before and after 2022. *(Figures 8–10.)*

**5. A request is not a project, and the conversion rate differs by technology by an order of magnitude.** Of 2019–2022 requests, **24.3% of gas requests are now operational against 4.4% of solar and 2.5% of battery**. Withdrawal rates run 44% (gas) to 67% (solar). Any read of "the pipeline" that treats queue MW as prospective capacity will systematically over-weight solar and storage and under-weight gas. *(Figure 11.)*

**Strength of the evidence.** Findings 1, 2, 3 and 5 are calculated directly from the source data, reconcile exactly against LBNL's own published annual totals, and are supported for finding 1 by primary ISO/RTO and FERC documentation. Finding 4 is a negative result and is strongly supported: the identification problem (six annual observations, common cost shock, no regional variation in ATB) is structural, not a sample-size accident. Nothing here identifies a causal effect of cost on queue composition, and we do not claim one.

**One material data defect found in the supplied package.** The pipeline's `LBNL_raw.rds` imported the hybrid component-capacity fields `mw_2` and `mw_3` as *logical* columns, destroying 238,195 MW and 20,097 MW of reported capacity respectively. The underlying workbook is intact; the loss is at the import step. This report re-imports the source with explicit type handling. Separately, **PJM records dated 2025 are not new 2025 applications** — all 388 carry legacy AG2/AH1 queue identifiers and Transition Cycle 2 cluster labels, with proposed online years as early as 2020. See Section 4 and the Limitations register.

---

## 2. Research question and industry relevance

**Question.** What explains changes in the technology composition of new U.S. interconnection requests between 2019 and 2025, how do those changes differ across markets, and what can utilities, developers and analysts learn from them?

The interconnection queue is the earliest public, project-level signal of where the generation fleet is heading. It is also the most misread. Queue capacity is quoted as though it were a pipeline of prospective plants; in practice it is a record of *applications*, produced by administrative processes that differ across markets and that changed profoundly during the study window under FERC Order No. 2023. Getting the difference right changes conclusions about transmission planning, resource adequacy and technology demand.

Three distinct quantities are conflated routinely and are kept separate throughout this report:

| Stage | What it measures | Where it is observable here |
|---|---|---|
| **Request** | A developer filed an application in a given market in a given month | `q_date`, `region`, `entity` |
| **Interconnection progress** | The request advanced through study phases or executed an agreement | `IA_phase_clean`, `ia_date` |
| **Completed capacity** | The plant is operating | `q_status = operational`, `on_date` |

Only the first is the subject of this report. Section 10 sets out what the other two do and do not permit.

---

## 3. Data sources and methodology

### 3.1 Primary data

**Interconnection requests.** LBNL / Interconnection.fyi *Queued Up* data file through year-end 2025, sheet `03. Complete Queue Data`, located at `Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx`. The full workbook holds 38,201 project records from 1995 to 2025. The research sample is the **19,794 records with a valid request date between 1 January 2019 and 31 December 2025**.

Coverage, per LBNL's own methods sheet: 7 ISOs/RTOs and 50 non-ISO balancing areas, together roughly **98% of currently installed U.S. generating capacity**; transmission-connected projects only, no distribution or behind-the-meter; no load interconnection.

**Cost expectations.** NREL Annual Technology Baseline electricity data files, vintages 2019 through 2025, held in `Confounding Variables Stage/`. Values are extracted at **forecast year 2030, Moderate (2019: Mid) scenario, R&D case, 30-year cost-recovery period**, for four representative configurations: Class 5 utility PV, Class 4 land-based wind, 4-hour utility-scale battery, F-frame combined-cycle gas.

### 3.2 What the ATB variable actually is

The ATB panel is **not** a record of what projects cost. It is a record of what NREL expected a 2030-vintage plant to cost, as of each publication year. Its analytical role here is as a measure of *published cost expectations available to a developer at the moment of filing*, aligned point-in-time: a request filed in month *m* is matched to the newest ATB vintage published on or before the first day of month *m*.

### 3.3 Technology classification

Six groups, built from LBNL's `type_clean` field with no reallocation:

| Group | Definition | 2019–2025 requests |
|---|---|---|
| Solar | `type_clean == "Solar"` | 7,175 |
| Wind | `type_clean == "Wind"` | 1,263 |
| Battery | `type_clean == "Battery"` | 5,155 |
| Gas | `type_clean == "Gas"` | 946 |
| Hybrid | any request with `type_2` populated (91% Solar+Battery) | 4,350 |
| Other Technology | everything else (hydro, nuclear, geothermal, coal, oil, offshore wind, …) | 905 |

**Hybrids are not split.** Splitting a Solar+Battery request into a solar component and a battery component requires component-level capacity, which the source reports for only **19.4% of hybrid requests** and with catastrophically uneven regional coverage (Section 4.4). No defensible component-level split is available, so hybrids are reported as their own class and the report says so wherever it matters.

### 3.4 Independent verification performed

Every claim in the supplied package that this report relies on was re-derived from source rather than accepted:

- The LBNL workbook was **re-imported with explicit type handling** and compared row-by-row to the pipeline's stored import.
- The 19,794-record sample and its annual capacity were reconciled against **LBNL's own published annual totals** (workbook sheet `05. Annual Requests`).
- The ATB panel was **independently re-extracted** from the seven raw NREL files and compared value-by-value to `ATB_combined_2019_2025.csv`: **47 of 47** overlapping non-missing values match to within 1×10⁻⁴; zero disagreements.
- Every claimed application-window closure was checked against primary ISO/RTO or FERC documentation.

Scripts are in `national_research/analysis/` (`A01`–`A19` audit, `B00`–`B06` exhibits); raw execution logs are in `national_research/analysis/output/`. No authoritative dataset in `national_research/` was modified.

---

## 4. Data coverage and limitations

### 4.1 Reconciliation: the sample is correct

| Request year | LBNL published requests | This study | Difference | LBNL published GW | GW from `mw_1` alone | Gap |
|---|---|---|---|---|---|---|
| 2019 | 2,329 | 2,329 | 0 | 364.25 | 340.84 | −23.41 (6.4%) |
| 2020 | 2,569 | 2,569 | 0 | 380.01 | 353.54 | −26.47 (7.0%) |
| 2021 | 3,135 | 3,135 | 0 | 577.74 | 512.16 | −65.58 (11.4%) |
| 2022 | 3,435 | 3,435 | 0 | 681.90 | 649.35 | −32.55 (4.8%) |
| 2023 | 3,400 | 3,400 | 0 | 860.94 | 799.85 | −61.09 (7.1%) |
| 2024 | 2,603 | 2,603 | 0 | 536.73 | 530.09 | −6.64 (1.2%) |
| 2025 | 2,323 | 2,323 | 0 | 549.99 | 542.21 | −7.78 (1.4%) |
| **Total** | **19,794** | **19,794** | **0** | | | |

Counts match exactly in every year. Adding the observed `mw_2` and `mw_3` values closes the capacity gap to **within 0.08 GW in every year** — which proves that LBNL's published capacity is `mw_1 + mw_2 + mw_3`, and that **summing `mw_1` alone understates national requested capacity by 1.2% to 11.4% per year**, entirely through hybrids.

Full table: `exhibits/E18_reconciliation.csv`.

### 4.2 The `mw_2` / `mw_3` import defect

The supplied `LBNL_raw.rds` stores `mw_2` and `mw_3` as **logical** vectors. Re-importing the same sheet with `guess_max` raised recovers numeric values: 1,096 non-missing `mw_2` records totalling **238,195 MW** and 45 `mw_3` records totalling **20,097 MW**. This is the classic `readxl` type-inference failure — the first 1,000 rows of those columns are empty, so the column is typed from nothing.

The defect does not affect any downstream figure in the supplied pipeline, because the pipeline only ever used `mw_1`. It does mean the package as delivered cannot be used to investigate hybrid capacity at all. This report uses the corrected re-import throughout.

### 4.3 Identifier structure

`q_id` alone is **not** unique (30,299 distinct values across 38,201 rows). The LBNL codebook is explicit: *"Combine with `entity` to form a unique identifier across the full dataset."* Within the 2019–2025 research sample, `q_id + entity` is **perfectly unique (19,794 of 19,794)**. The 135 duplicated `q_id + entity` pairs in the full workbook are all pre-2019 Southeast records (Duke, TVA, 1997 request dates) appearing twice, once with and once without county/state.

### 4.4 Hybrid capacity is not measurable in most of the country

LBNL's codebook states plainly that *"The full report includes imputed storage capacity for hybrid and co-located generators where `mw_2` and `mw_3` values are missing. Those imputed values are excluded from the data reported here."*

The consequence is severe and **regionally structured**:

| Region | Hybrid requests | With reported `mw_2` | Share |
|---|---|---|---|
| CAISO | 526 | 525 | **99.8%** |
| West (non-ISO) | 1,612 | 317 | 19.7% |
| ERCOT | 532 | 0 | **0%** |
| PJM | 486 | 0 | 0% |
| MISO | 466 | 0 | 0% |
| Southeast | 301 | 0 | 0% |
| SPP | 180 | 0 | 0% |
| ISO-NE | 147 | 0 | 0% |
| NYISO | 100 | 0 | 0% |

Coverage also collapses over time: 38.8% of 2023 hybrids report `mw_2`, against 4.0% in 2024 and 4.5% in 2025.

**Consequence for this report.** Hybrid capacity is never compared across regions or over time. Where requested MW is reported, it is reported on the `mw_1` basis with the understatement disclosed. *(Figure 13.)*

### 4.5 Application-window status by market

This is the central methodological issue. The table below records what is **verified** from primary sources, what is **inferred from the data pattern**, and what is **unknown**.

| Market | Intake structure | Verified closure | Evidence |
|---|---|---|---|
| **CAISO** | Annual cluster window, historically each April | **Closed since 17 April 2023.** No Cluster 16 window in 2024 (FERC accepted the postponement 29 March 2024); Cluster 16 opens 1 Oct – 15 Oct **2026**, after the data ends. Cluster 15 window ran 3–17 April 2023 and drew ~347 GW. | CAISO Cluster 15 notice; CAISO Cluster 16 decision memo (Feb 2024); FERC ER24-1213 order |
| **PJM** | Semi-annual windows (peaks each March and September) to mid-2023, then cycle-based | **Closed to general intake from 10 July 2023.** First post-transition Cycle No. 1 deadline is 27 April **2026**. A one-off Reliability Resource Initiative window ran 28 Feb – 14 Mar 2025 (94 applications; 51 selected). | PJM Inside Lines transition notice; PJM interconnection process reform page; FERC ER25-712 |
| **NYISO** | Serial to 2024, then cluster | **Transition-cluster window 1 Aug – 14 Oct 2024** (75 days). Nothing since; next dedicated Cluster Request Window expected 2026. | NYISO Technical Bulletin 262; NYISO Order 2023 compliance filings |
| **ISO-NE** | Serial to 2025, then cluster | Order 2023 compliance tariff **effective 3 May 2025**. Transitional Cluster Study drew 26 qualifying requests; next new-request window expected 5 Oct – 19 Nov **2026**. | ISO-NE Order No. 2023 Key Project; ISO Newswire (Apr and Oct 2025) |
| **MISO** | Annual DPP cycle window | **Applications halted June 2023** pending FERC approval of queue reform; the "2023 cycle" window opened and closed in **April 2024** — which is exactly where the 544-request April 2024 spike sits. FERC approved most reforms 19 Jan 2024 but rejected the MW cap. | MISO generator-interconnection materials; DOE MISO queue-reform policy note; trade reporting |
| **SPP** | Annual DISIS cluster window, dates shifted repeatedly | Windows moved; 2025 DISIS opening deferred from 1 Dec 2024. Never closed for a full year. ERAS-2025-001 fast-track adds 36 identifiable records. | SPP FERC filings ER24-2860, ER25-2476; SPP study schedule |
| **ERCOT** | **Continuous — no application window** | Never closed. 84 of 84 months carry requests. | LBNL data; ERCOT process |
| **West (non-ISO)** | 35 balancing authorities, several with their own windows | Region never empty, but individual entities batch heavily (BPA: 225 requests in 2023, 12 in 2024). | LBNL entity field |
| **Southeast (non-ISO)** | 12 balancing authorities | Region never empty; entity-level batching present (FPL: 123 in 2023, 19 in 2024, 0 in 2025). | LBNL entity field |

Figure 1 renders this month by month. Figure 2 reduces it to a single statistic — the effective number of filing months per year — which runs **9.8–11.4 for ERCOT** and **1.00–1.05 for CAISO**.

**Rule applied throughout this report: an absent observation is treated as missing, not as zero, unless the window is demonstrably open.**

### 4.6 PJM 2025 request dates do not mean what they appear to mean

PJM shows 2 requests in 2024 and 388 in 2025, concentrated in February (201) and March (106). Investigation of the records themselves:

- **All 388 carry `AG2-` or `AH1-` queue identifiers** — the same prefixes that appear on PJM records dated 2020 and 2021.
- The identifier *numbers* interleave: `AG2-005` is dated 2025 while `AG2-075` through `AG2-691` are dated 2021.
- **All 388 are labelled cluster `TC2`** (Transition Cycle 2), and all are at "System Impact Study" phase.
- Proposed online years run from **2020**: 26 requests propose 2022, 88 propose 2023, 145 propose 2024.

These are legacy PJM requests whose `q_date` reflects Transition Cycle 2 processing, not a 2025 application. The RRI window (94 applications) cannot account for 388 records, and RRI projects are largely uprates, which would appear as `project_type = Upgrade` — all 388 are `Generation`.

**Effect.** The national 2025 total of 2,323 is overstated by roughly 388 records, and the 2020–2021 PJM totals are correspondingly understated. This report's Figure 14 discloses the bias in both directions. It is listed as an unresolved issue that could materially shift the 2025 level (not the composition direction, which holds in ERCOT independently).

### 4.7 Other quality items

- **Negative and zero capacity.** Three 2019–2025 requests carry negative `mw_1` (ERCOT solar, ERCOT wind, Southeast battery) and one carries zero. These are set to missing, not to zero, and flagged.
- **Missing request dates.** 665 workbook records (all years) have no `q_date` and are excluded by construction. They skew to the Southeast (330) and ERCOT (149) and to withdrawn/operational status — i.e. older records. This is a known LBNL limitation, not a processing artefact.
- **Sample revision.** LBNL warns that *"The full data sample can vary somewhat year-over-year – particularly as missing records or data fields are filled in over time."* The most recent year is therefore the least settled, and 2025 is likely to be revised **upward**.
- **`project_type`.** 96.9% of the sample is `Generation`. Surplus (99), Replacement (21) and Upgrade (19) requests are retained; 475 records have no `project_type`, of which 348 are 2023 records.

---

## 5. National technology trends

### 5.1 The headline composition shift

| Share of requests | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Solar | **52.2%** | 48.0% | 38.3% | 34.7% | 26.4% | 30.6% | **27.6%** |
| Battery (standalone) | 17.8% | 17.6% | 27.9% | 26.6% | **31.3%** | 33.5% | 24.4% |
| Hybrid | 14.5% | 20.4% | 23.2% | 27.2% | 27.4% | 17.4% | 19.0% |
| Wind | 6.0% | 4.7% | 4.5% | 5.6% | 7.8% | 8.0% | 8.5% |
| Gas | 4.3% | 4.4% | **1.7%** | 2.2% | 3.3% | 7.1% | **13.3%** |
| Other technology | 5.2% | 4.9% | 4.4% | 3.8% | 3.8% | 3.5% | 7.2% |
| *Requests* | *2,329* | *2,569* | *3,135* | *3,435* | *3,400* | *2,603* | *2,323* |

*(Figure 3; `exhibits/E03_national_tech_mix.csv`.)*

Solar's share **halved**. Gas fell to a 2021 trough of 1.7% and then rose eightfold to 13.3%. Battery peaked in 2023.

### 5.2 Volume: is the post-2023 fall real?

Partly. Figure 14 indexes four populations to their own 2019 total:

| Index (2019 = 100) | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| All nine regions | 100 | 110 | 135 | 147 | 146 | 112 | 100 |
| Excluding documented closed region-years | 100 | 110 | 135 | 147 | 145 | 112 | 82 |
| Four never-closed regions | 100 | 96 | 129 | 176 | **246** | 147 | 154 |
| ERCOT only | 100 | 96 | 134 | 154 | 192 | **200** | 158 |

Two things follow. First, **the national count badly understates how much the open markets grew**: markets that never closed a window grew 2.5× to 2023 while the national count grew 1.5×. Second, **the post-2023 decline is not purely administrative** — it appears in the never-closed set and (a year later) in ERCOT. ERCOT peaks in 2024 and falls 21% in 2025.

Both directions of bias apply to 2025: the PJM re-dating inflates the national figure, while LBNL's sample-completion lag deflates it.

### 5.3 Storage: standalone and co-located diverged

Requests containing any battery component: **32.0% (2019) → 58.5% (2023) → 43.3% (2025)**.

The two storage routes did not move together:

| | 2019 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|
| Standalone battery | 415 | 874 | 912 | **1,065** | 871 | 566 |
| Solar + battery | 314 | 671 | **846** | 831 | 400 | 403 |

Solar+battery peaked in **2022**; standalone battery peaked in **2023** and remained the larger of the two from 2021 onward. Standalone storage overtook co-located storage as the dominant route into the queue and stayed there. *(Figure 6.)*

Caution: the 2023 national storage peak is amplified by CAISO, whose April 2023 Cluster 15 intake was ~90% storage-inclusive (297 standalone battery plus 238 hybrid out of 594) and which then contributed nothing in 2024–2025. In ERCOT — free of that effect — storage-inclusive requests peak a year later, in 2024, at 69%.

### 5.4 Gas: small in count, large in capacity, and getting much larger per unit

| Gas (standalone) | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Requests | 101 | 113 | **53** | 75 | 111 | 184 | **309** |
| Requested GW (`mw_1`) | 29.3 | 24.5 | **14.1** | 18.7 | 31.7 | 77.9 | **156.1** |
| Median request (MW) | 88.9 | 60.0 | 99.0 | 160.0 | 228.0 | 261.7 | **408.2** |
| Requests ≥ 500 MW | 26 | 17 | 10 | 12 | 20 | 59 | **127** |

In 2025 gas requested **156.1 GW** against standalone battery's 104.4 GW and standalone solar's 96.5 GW. Gas is 13.3% of requests and 28.8% of requested capacity.

The median-size series is the more informative one. A fleet of 99 MW peakers becoming a fleet of 408 MW combined-cycle units is a different kind of investment decision, and it is the single clearest queue-side signature of large-load-driven procurement. *(Figures 5, 12.)*

### 5.5 Everything got bigger

Median requested MW per request, 2019 → 2025: Battery **56 → 175**, Solar **80 → 127**, Gas **89 → 408**, Wind **203 → 250**. Rising interconnection cost and study cost per application, and rising per-project transmission upgrade allocations, all push in the direction of fewer, larger applications — but this report does not test that mechanism.

---

## 6. Regional and market-specific findings

### 6.1 Direction of change by region

Comparing each region's 2019–2021 composition to its 2023–2025 composition (Figure 7; `exhibits/E07_regional_change.csv`):

| Technology | Regions where share rose | Regions where share fell | Largest movers |
|---|---|---|---|
| **Battery** | **9 of 9** | 0 | ISO-NE +46.7pp, ERCOT +19.6pp, NYISO +9.1pp |
| **Solar** | 1 (CAISO, from 2.0% to 5.9%) | **8 of 9** | ISO-NE −28.9pp, ERCOT −21.2pp, MISO −18.0pp |
| **Wind** | 8 of 9 | 1 (Southeast, −0.2pp) | SPP +5.5pp, NYISO +3.5pp |
| **Gas** | 6 of 9 | 3 (SPP, ISO-NE, CAISO) | **Southeast +9.2pp, MISO +6.3pp**, West +2.8pp |
| **Hybrid** | 5 of 9 | 4 of 9 | ERCOT +12.7pp; ISO-NE −12.3pp, Southeast −11.0pp |

**Standalone storage is the only genuinely universal movement.** It rose in every market, under every intake structure, in every interconnection regime. That is the strongest cross-sectional evidence in the report.

The gas story is regionally concentrated, not national. Southeast gas requests went from 24 (2019) to 101 (2025) and MISO's from 13 to 67, while SPP's *share* actually fell.

### 6.2 "West" and "Southeast" are not markets

The two non-ISO regions aggregate **35 and 12 balancing authorities** respectively. Treating either as a ninth ISO is a category error, and the entity data shows why:

| West entity | 2019 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|
| BPA | 24 | 54 | 114 | **225** | 12 | 14 |
| PacifiCorp | 120 | 63 | 255 | 219 | 182 | 105 |
| NV Energy | 32 | 59 | 67 | 82 | 13 | 47 |

| Southeast entity | 2019 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|
| Duke | 46 | 32 | 123 | 144 | 167 | 123 |
| FPL | 18 | 11 | 71 | **123** | 19 | **0** |
| Southern Co. | 63 | 56 | 79 | 106 | 45 | 103 |

BPA's 2023→2024 collapse (225 → 12) and FPL's 2023→2025 collapse (123 → 0) are entity-level cluster timing inside a region that looks continuous in aggregate. **Regional aggregation hides this; analysis of West or Southeast trends should be done at entity level.**

### 6.3 What each market's data can support

| Market | Monthly analysis | Annual analysis | Notes |
|---|---|---|---|
| ERCOT | **Yes** | Yes | The only clean monthly series |
| Southeast | No | Yes, at entity level | Regional aggregate masks entity windows |
| West | No | Yes, at entity level | 35 entities; BPA and PacifiCorp dominate |
| SPP | No | With care | Annual DISIS; window dates moved repeatedly |
| MISO | No | Cycle-aligned only | 2023 cycle filed in April 2024 |
| NYISO | No | 2019–2023 only | Cluster transition from Aug 2024 |
| ISO-NE | No | 2019–2024 only | 2025 is one record |
| PJM | No | 2019–2022 only | Request dates unreliable from 2023 |
| CAISO | **No** | Cluster-event only | Three usable events: Apr 2019/2020/2021, Apr 2023 |

Where monthly comparison is inappropriate the alternative is **filing-cycle alignment** — treat each cluster window as the unit of observation. That makes CAISO a five-observation series and PJM roughly a ten-observation series over seven years, which is honest but not enough for time-series inference. This is the fundamental reason that a national monthly model of the queue cannot be built.

---

## 7. ATB economics and cost expectations

### 7.1 What the panel contains

Expected 2030 CAPEX, $/kW nominal, Moderate/Mid scenario, R&D case, 30-year CRP:

| Vintage | Solar | Wind | Battery | Gas |
|---|---|---|---|---|
| 2019 | 861.7 ᵃ | 1,252.3 ᵃ | 810.3 ᵇ | 852.0 |
| 2020 | 836.4 | *1,226.7* ᶜ | 817.2 | 983.2 |
| 2021 | 775.9 | 950.0 | 784.1 | 998.9 |
| 2022 | 751.6 | 950.0 ᵈ | 894.7 | 988.5 |
| 2023 | 1,038.4 | 1,150.0 | **unavailable** ᵉ | 1,161.4 |
| 2024 | 1,193.5 | 1,408.0 | 1,451.3 | 1,403.3 |
| 2025 | 1,164.2 | 1,630.9 | 1,228.6 | 1,493.9 |
| **2021 → 2025** | **+50%** | **+72%** | **+57%** | **+50%** |

ᵃ 2019 solar and wind CAPEX do not vary by resource class or location — a structural break against later vintages, which are class-specific.
ᵇ ATB 2019 battery `techdetail` is `*`; duration is genuinely unspecified.
ᶜ Unresolved in the supplied panel because five LTRG resource classes carry different CAPEX. **Resolved here** as LTRG4 = 1,226.72, the analogue of later Class 4, documented as a sensitivity only; the authoritative panel is unchanged.
ᵈ ATB 2022 carried forward the 2021 Class 4 wind values exactly (CAPEX, CF and LCOE identical to 13 significant figures). This is an NREL carry-forward, verified in the source file, not a pipeline error.
ᵉ ATB 2023 publishes **OCC (1,203.85) and Fixed O&M only** for 4-hour utility-scale battery — no CAPEX, for any scenario, case or CRP, while other technologies do have CAPEX. OCC excludes grid-connection cost and construction financing and is **not** a substitute. The supplied panel was right to leave it blank.

### 7.2 Why this panel cannot identify a cost response

Four structural problems, any one of which would be disqualifying:

1. **Six annual observations per technology.** CAPEX has 6 usable points for solar, wind and gas, and 5 for battery. No inference procedure recovers a cost elasticity from six points.
2. **The cost shock is common.** All four technologies rose 50–72% from the 2021 vintage to the 2025 vintage (Figure 8). A variable that moves the same way for every technology at the same time cannot separate technologies.
3. **ATB has no regional variation.** The same vintage applies to every region in a given month. In a region × technology × month panel, ATB is **perfectly collinear with any time effect**. Add month or year fixed effects and the ATB coefficient is not identified; omit them and the coefficient absorbs the national trend.
4. **Comparability breaks.** Battery capacity factor changes definition between the 2020 vintage (0.85) and the 2021 vintage (0.167 = 4 h ÷ 24 h). Gas configuration labelling changes three times. LCOE breaks in 2023 (Section 7.4). Dollar years change; from ATB 2024 a grid-connection cost is separated out.

### 7.3 What the descriptive association actually shows

Correlating each technology's ATB CAPEX against its share of national requests filed under that vintage:

| Technology | n | Pearson r | Spearman ρ | Reading |
|---|---|---|---|---|
| **Gas** | 6 | **+0.81** | +0.49 | Share rose as expected cost rose — **wrong sign for a cost story** |
| Battery | 5 | +0.39 | +0.60 | Wrong sign, weak |
| Wind | 6 | +0.25 | +0.14 | Wrong sign, negligible |
| Solar | 6 | −0.40 | −0.26 | Right sign, weak, and the 2019 point dominates |

No p-values are reported because at n = 5–6 none would be informative. *(Figure 9; `exhibits/E10_atb_queue_correlations.csv`.)*

Gas is the decisive case. Its expected 2030 CAPEX rose **50%** from the 2021 vintage to the 2025 vintage, and in the same period its share of requests rose from 1.7% to 13.3% and its requested capacity rose elevenfold. Externally documented turbine prices have roughly tripled since 2019 and delivery lead times have stretched from 2–3 years to 5–7 years. **Gas requests surged while gas got materially more expensive and harder to procure.** Whatever is driving the gas decision, published capital-cost expectations are not it.

### 7.4 A definitional break that invalidates naive LCOE comparison

The ATB LCOE series is not continuous across the 2022/2023 vintage boundary. From ATB 2023 the **Market case carries the IRA tax credits and the R&D case does not**; in ATB 2021–2022 the two cases were near-identical. The same vintage change therefore produces opposite-signed movements depending on which case is read:

| Expected 2030 LCOE, $/MWh | ATB 2022 | ATB 2023 | Change |
|---|---|---|---|
| Wind — Market case | 21.77 | 9.31 | **−57%** |
| Wind — R&D case | 20.77 | 23.26 | **+12%** |
| Solar — Market case | 20.69 | 18.85 | −9% |
| Solar — R&D case | 20.59 | 32.20 | **+56%** |

*(Figure 10; `exhibits/E11_atb_lcoe_case_break.csv`.)*

The supplied panel uses the R&D case throughout, which is the right choice for a tax-credit-free cost series, but the series is still discontinuous. CAPEX is not affected — it is identical across the two cases in the 2021, 2023 and 2024 vintages and differs by 0.4% in 2022 — which makes **CAPEX the only ATB measure in this panel that supports even a descriptive cross-vintage comparison**.

ATB 2025 compounds this: it drops the Market case for an `Exp` case that is *not* its successor (Exp and R&D CAPEX differ in 2025, whereas Market and R&D CAPEX were identical in 2021/2023/2024) and adds explicit `+ TC` variants.

### 7.5 Method chosen, and why not more

No regression is reported. That is a deliberate choice, not an omission. A panel regression of request counts on ATB CAPEX with region and technology effects would run, would produce coefficients, and would be meaningless: ATB varies only over time, the dependent variable's time variation is dominated by administrative windows, and the cost shock is common across technologies. Transparent descriptive association plus an explicit statement of the identification failure is the defensible result here. Manufacturing a significant coefficient from six annual points would be the error.

---

## 8. Policy, market structure and alternative explanations

### 8.1 Interconnection reform is the largest single force on the observable data

**FERC Order No. 2023** was issued **28 July 2023**, took effect **6 November 2023**, and compliance filings were due **3 April 2024** (extended from 5 December 2023). It replaced first-come-first-served serial study with first-ready-first-served cluster study, and it is the proximate cause of the 2024–2025 window closures in NYISO and ISO-NE and a contributing cause in MISO and SPP. CAISO and PJM were already reforming.

The effect on the *data* is first-order and on developer behaviour is second-order: the 2024–2025 dip in national request counts is substantially a record of ISOs not accepting applications.

### 8.2 The Inflation Reduction Act

Enacted **16 August 2022**. Distinguish the dates carefully: the IRA's investment and production credits were available from enactment; Treasury guidance followed over 2023–2024; and the ATB first incorporated them in its **2023** vintage (published 28 June 2023) — that is, the *record* of the policy lags the policy by ten months.

The timing is suggestive rather than probative. Standalone storage became independently ITC-eligible under the IRA, and standalone battery requests rose from 874 (2021) to 1,065 (2023). But standalone battery had already risen 111% between 2020 and 2021, before the IRA existed. **Attributing the storage shift to the IRA on timing alone is not supported by this data.** The cross-regional universality of the storage shift (9 of 9 markets) is consistent with a federal cause, which is the strongest thing that can be said.

### 8.3 The One Big Beautiful Bill Act

Signed **4 July 2025**. It accelerates the phase-out of wind and solar credits for projects beginning construction after **5 July 2026**, with a placed-in-service deadline of end-2027 for those; technologies other than wind and solar — including storage, nuclear and geothermal — retain credits for construction starts through 2033.

**This is a forward-looking risk, not an established driver of anything in this dataset.** Most 2025 filing activity occurred before enactment: PJM's RRI window closed 14 March, SPP's largest 2025 month was March, and MISO's cycle opened in January. The asymmetry it creates — storage keeps its credit, wind and solar lose theirs — is the single most important thing to watch in the 2026 and 2027 queue vintages, and it is testable when they publish.

### 8.4 Reliability-driven fast-track processes

Three expedited processes are identifiable in the data and are gas-heavy:

| Process | Records in data | Gas records |
|---|---|---|
| SPP ERAS-2025-001 | 36 | 19 |
| MISO ERAS Study Cycles 1–2 | 25 | not separately tagged |
| PJM RRI (Feb–Mar 2025 window) | 94 applications, 51 selected | half of the 12 new-build projects |

LBNL's own published breakout gives MISO ERAS 21.67 GW of standalone gas and SPP ERAS 8.98 GW. These processes exist because ISOs judged that the ordinary cluster process could not deliver dispatchable capacity fast enough — which is itself evidence about what the gas surge is for.

### 8.5 Load growth and the gas supply chain

Externally documented and directly relevant:

- Gas turbine order books at GE Vernova, Siemens Energy and Mitsubishi extend to **2029–2030**; GE Vernova's backlog reached roughly 100 GW, with about a third tied to AI and hyperscaler demand.
- Delivery lead times have gone from **2–3 years to 5–7 years**; turbine prices have roughly **tripled since 2019**.
- BloombergNEF projects data-centre consumption more than tripling by 2035, accounting for nearly half of total U.S. demand growth to 2030.

This explains the *direction* of the gas surge and its *unit size* far better than any cost variable does. It is external evidence, not derived from the queue, and the queue data contains no field that identifies a data-centre-serving project. The link is an **externally supported interpretation, not a measured association**.

### 8.6 Texas Energy Fund

Created by Texas voters on **7 November 2023**; $5bn appropriated for FY2025–26 plus $4bn for FY2027–28; the In-ERCOT Generation Loan Program funds new dispatchable capacity of at least 100 MW. ERCOT gas requests rose from 16 (2023) to 31 (2024) to 35 (2025) — a real increase, but ERCOT is **not** where the national gas surge is: the Southeast (101 requests in 2025) and MISO (67) are. The TEF is at best a partial explanation of a small part of the total.

### 8.7 Explanations evaluated and set aside

- **Interconnection cost and delay as a driver of composition.** Plausible, and would predict exactly the shift to fewer, larger requests that Figure 12 shows. Not testable here: the LBNL extract has no network-upgrade cost field.
- **Transmission constraint.** No transmission capacity data in the package; `poi_name` and `fips_code` would support a spatial analysis but that is a separate project.
- **Storage saturation.** The prior ERCOT work hypothesised that ancillary-service saturation slowed standalone battery requests. ERCOT's standalone battery requests did fall from 210 (2023) to 124 (2025). But so did every other market that had an open window in both years: SPP 125 → 105, West 163 → 71, Southeast 62 → 48. (The remaining regions cannot be compared across those two years because one of them was a closed-window year: CAISO, ISO-NE and NYISO in 2025, MISO in 2023.) A mechanism specific to ERCOT's ancillary-service market does not explain a decline that appears in four differently-designed markets at once.
- **Wholesale price levels.** The prior ERCOT stages found that no price-to-queue relationship survived excluding calendar 2021 at p < 0.05. Not re-tested nationally: no national price panel is present in the package.

---

## 9. Comparison with earlier ERCOT findings

The project's prior stages produced four claims relevant here. Each was re-tested against the national data.

**Claim 1 — "ATB cost relationships are sensitive to model specification."** **Confirmed and strengthened.** The national evidence shows the problem is not specification sensitivity but non-identification: ATB has no regional variation, so it is collinear with time in any panel that includes a time effect. The earlier Stage 1 work reached the structurally identical conclusion about ERCOT capacity ("`total_capacity_mw` has R² = 0.967 against a linear time trend … the sign of the renewable-penetration effect is not identified"). The same failure mode recurs with a different variable.

**Claim 2 — "Battery saturation may help explain changes in standalone Battery requests."** **Not supported as a general explanation.** Standalone battery requests fell from 2023 to 2025 in *all four* markets that had an open application window in both years — ERCOT 210 → 124, SPP 125 → 105, West 163 → 71, Southeast 62 → 48 — under entirely different market designs, only one of which has an ERCOT-style ancillary-service structure. (The other five regions cannot be compared across those years because one of them was a closed-window year.) The hypothesis is not refuted *for ERCOT*, which this analysis does not test, but it does not generalise and should not be quoted as a national explanation.

**Claim 3 — "Policy timing corresponded with shifts in Wind and Gas requests."** **Partly consistent, with one correction.** Wind's share rose in 8 of 9 regions after 2022, so the direction generalises. Gas does **not** generalise as a share story: it rose in 6 of 9 regions and fell in 3, and it is a Southeast/MISO phenomenon by magnitude, not an ERCOT one. ERCOT gas requests roughly doubled (17 → 35) while Southeast's quadrupled (24 → 101).

**Claim 4 — "Within the renewable pair, the queue tracks relative LCOE, not relative CAPEX" (r = 0.82, n = 5, ERCOT).** **Direction replicates; the result does not survive scrutiny.** Nationally the same construction gives r = +0.68 (n = 4); ERCOT on the national vintage alignment gives +0.55; non-ERCOT +0.72. But the ATB Solar/Wind R&D-case LCOE ratio takes only **two distinct values** across the usable vintages — approximately 0.99 in 2021–2022 and approximately 1.35 in 2023–2024. The correlation is therefore a two-group before/after comparison, not a dose-response relationship, and the jump in the ratio is **largely definitional**: it arises from NREL's 2023 restructuring of the Market and R&D cases around the IRA tax credits (Section 7.4), not from a revision to underlying cost expectations. The prior result should be restated as "wind's share rose after 2022, and so did the ATB Solar/Wind R&D LCOE ratio," which is a much weaker claim than a correlation of 0.82 implies.

**Do not extrapolate ERCOT coefficients.** ERCOT is the only market in the country with continuous intake, a single-state footprint, an energy-only market and no capacity market. Every quantitative relationship estimated on ERCOT monthly data is estimated on a process that does not exist anywhere else.

---

## 10. Implications for industry users

### 10.1 For everyone: three stages, three different numbers

Of 2019–2022 requests (at least three years of maturity):

| Technology | Requests | Withdrawn | Still in queue | **Operational** |
|---|---|---|---|---|
| Gas | 342 | 44.4% | 31.3% | **24.3%** |
| Wind | 593 | 57.5% | 36.8% | 5.7% |
| Solar | 4,840 | 66.9% | 28.6% | 4.4% |
| Battery | 2,653 | 64.4% | 33.1% | 2.5% |
| Hybrid | 2,523 | 60.6% | 37.7% | 1.6% |

The ranking is stable within each single cohort year (2019 cohort: gas 33%, wind 12%, solar 10%, battery 6%, hybrid 6%), so it is not an artefact of pooling cohorts of different ages. *(Figure 11.)*

**A technology's share of requests is not its share of the pipeline.** Weighted by the 2019-cohort completion rate, gas's 13.3% of 2025 requests is worth roughly as much prospective capacity as a far larger solar share. Any queue-derived forecast that omits differential conversion will over-forecast solar and storage and under-forecast gas.

Note the caveat that runs the other way: withdrawal is not project failure. Under cluster reform a withdrawn project may be resubmitted in a later window — LBNL explicitly counts CAISO Cluster 15 requests not resubmitted in 2024 as withdrawn. Withdrawal rates after 2023 mix genuine cancellation with process churn.

### 10.2 For utilities and transmission planners

- **Cluster windows create lumpy, predictable planning load.** CAISO's Cluster 16 window (1–15 October 2026) and PJM's Cycle No. 1 deadline (27 April 2026) will both land inside a single quarter. The queue-driven study workload is now a calendar problem as much as a volume problem.
- **Plan for larger, dispatchable, faster-requested units.** The median gas request is now 408 MW and 127 gas requests in 2025 exceeded 500 MW. Point-of-interconnection and network-upgrade planning built around a fleet of 100–200 MW renewable projects is sized for the wrong distribution.
- **Storage is now the default component, not an add-on.** It gained share in every one of nine markets. Interconnection service elections, ride-through requirements and charging-energy treatment apply to a majority of new requests, not a minority.

### 10.3 For developers

- **Know which clock you are on.** Four of nine markets had a fully closed general window at some point in 2023–2025. Regional "queue congestion" statistics compiled across markets with different intake calendars are not comparable.
- **Competition within a window is the thing to measure, not annual totals.** CAISO's Cluster 15 drew approximately 347 GW in a fourteen-day window. A market's annual request count says nothing about how contested a specific window will be.
- **The withdrawal rate is your real prior.** Two-thirds of 2019–2022 solar requests were withdrawn. Portfolio planning against queue position should assume that base rate, not the headline queue volume.

### 10.4 For analysts and regulators

- **Never quote queue capacity as a pipeline.** State the request count, the requested capacity, the coverage basis, and the completion rate separately.
- **Requested MW from this extract understates the truth by 1–11% per year** through hybrids, and the understatement is regionally structured. Any cross-regional capacity comparison involving hybrids from this file is invalid.
- **For regulators: the reform worked as designed on intake and has not yet been observed on throughput.** The reforms closed windows to clear backlogs. Whether they shorten study duration is answerable from `q_date` to `ia_date` durations — which this report has not analysed and which is the highest-value next question.

### 10.5 On early-warning indicators

The obvious candidate is to use **ERCOT as a leading indicator**: it is the only continuously-open market, so it could in principle register a demand shift before cluster markets have a window in which to record one.

**We tested it and it does not work.** Correlating ERCOT's technology share in year *t* against the always-open regions' share in year *t* and in year *t+1*:

| Technology | Contemporaneous r (n=7) | Lagged r (n=6) |
|---|---|---|
| Battery | 0.74 | **0.89** |
| Solar | 0.75 | 0.54 |
| Gas | 0.79 | **0.19** |
| Wind | 0.26 | −0.50 |
| Hybrid | −0.25 | −0.73 |

The lagged correlation exceeds the contemporaneous one for **one technology out of six**. For gas — the most consequential case — the lag destroys the relationship. There is no consistent leading relationship, and with six annual points there would be no way to establish one even if there were.

**This indicator is not validated and should not be described as predictive.** What ERCOT genuinely provides is a *contemporaneous control*: a read on national composition that is uncontaminated by window timing, useful for deciding whether a national move is real. That is a real and useful function, and it is not forecasting.

---

## 11. Conclusions and research priorities

### 11.1 Conclusions

1. **The technology composition of new U.S. interconnection requests changed substantially and in a consistent direction**: away from standalone solar, toward standalone storage, and — in capacity terms and in specific regions — toward large gas.
2. **The single largest determinant of the observable monthly and annual pattern is administrative**: cluster-window timing and the FERC Order No. 2023 transition. Four of nine markets closed their general application window during 2023–2025 and had not reopened by the data cutoff.
3. **The composition shift survives the administrative correction.** It is visible in ERCOT, which has no window, and standalone storage gained share in all nine markets.
4. **Published cost expectations do not explain it.** The ATB panel is structurally incapable of identifying a cost response in a national panel, and the one technology with the clearest queue movement — gas — moves in the wrong direction against its own expected capital cost.
5. **Queue share is a poor proxy for pipeline share.** Completion rates differ tenfold across technologies.

### 11.2 Research priorities, in order of value

1. **Study-duration and throughput analysis** (`q_date` → `ia_date` → `on_date`). Already present in the data, not yet used, and it is the question regulators are actually asking about Order No. 2023.
2. **Filing-cycle-aligned panel.** Rebuild the analytical unit as *cluster window* rather than *month*. This is the only construction that makes cross-market comparison valid, and it is achievable from the existing `cluster` and `entity` fields plus a hand-built window calendar.
3. **Resolve the PJM date provenance** by matching `AG2`/`AH1` identifiers against PJM's published queue. This determines whether the 2025 national total is overstated by 17%.
4. **Recover hybrid component capacity** from the full LBNL *Queued Up* report or ISO sources, which would unlock the storage-capacity question the current extract cannot answer.
5. **Spatial analysis of the gas surge** using `county`/`fips_code`, tested against published data-centre siting. This is the most commercially valuable open question and the data supports it.
6. **Entity-level rather than regional analysis of West and Southeast**, which together hold 31% of the sample and 47 of the 55 entities.

---

## 12. Sources and technical appendix

### 12.1 Primary data

- Lawrence Berkeley National Laboratory / Interconnection.fyi, *Queued Up* interconnection queue data file through year-end 2025. `Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx`, sheets `00. Background + Methods`, `01. Balancing Areas`, `02. Data Sample by Region`, `03. Complete Queue Data`, `04. Data Codebook`, `05. Annual Requests`, `14. Hybrid Capacity`, `20. ERAS and RRI Requests`.
- NREL Annual Technology Baseline, electricity data files, vintages 2019–2025. `Confounding Variables Stage/ATBe2019.csv` … `ATBe2025.csv`.

### 12.2 External documentation cited

**Interconnection process**
- CAISO, *Cluster 15 Generation Interconnection Request Window for New Applications Open 4/3/23 through 4/17/23* — https://www.caiso.com/Documents/cluster-15-generation-interconnection-request-window-new-applications-open-4323-41723.html
- CAISO, *Decision on Postponement of Cluster 16 Interconnection Request Application Window*, February 2024 — https://www.caiso.com/Documents/DecisiononPostponementofCluster16InterconnectionRequestApplicationWindow-Memo-Feb2024.pdf
- FERC, order accepting CAISO Cluster 16 postponement, 186 FERC ¶ 61,241, 29 March 2024 (ER24-1213) — https://www.caiso.com/documents/mar29-2024-orderacceptingtariffrevisions-interconnectionprocessenhancements-postponementcluster16-er24-1213.pdf
- CAISO, *GRIP portal now available for Interconnection Customers to apply for Cluster 16* — https://www.caiso.com/notices/grip-portal-now-available-for-interconnection-customers-to-apply-for-cluster-16-user-guide-updated
- PJM, *Transition to New Interconnection Process Begins July 10* — https://insidelines.pjm.com/transition-to-new-interconnection-process-begins-july-10/
- PJM, *Interconnection Process Reform* — https://www.pjm.com/planning/service-requests/interconnection-process-reform
- PJM, *Announces Application Deadline for First Cycle of New Interconnection Process* (27 April 2026) — https://insidelines.pjm.com/pjm-announces-application-deadline-for-first-cycle-of-new-interconnection-process/
- PJM, *Reliability Resource Initiative Draws 94 Applications* — https://insidelines.pjm.com/reliability-resource-initiative-draws-94-applications/
- PJM, *PJM Chooses 51 Generation Resource Projects To Address Near-Term Electricity Demand Growth* — https://insidelines.pjm.com/pjm-chooses-51-generation-resource-projects-to-address-near-term-electricity-demand-growth/
- FERC, Commissioner concurrence regarding PJM's Reliability Resource Initiative (ER25-712-000) — https://www.ferc.gov/news-events/news/commissioner-phillips-and-commissioner-rosner-concurrence-regarding-pjms
- NYISO, *Technical Bulletin 262: Transition Cluster Study Process*, 31 July 2024 — https://www.nysrc.org/wp-content/uploads/2025/03/B.5-R1-2024-Jul-TB262-TransitionClusterStudy.pdf
- Foley Hoag, *NYISO Pushes Back Anticipated Compliance, Cluster Study Dates After FERC Order No. 2023-A*, April 2024 — https://foleyhoag.com/news-and-insights/blogs/energy-and-climate-counsel/2024/april/nyiso-pushes-back-anticipated-compliance-cluster-study-dates-after-ferc-order-no-2023-a/
- ISO-NE, *Order No. 2023 Key Project* — https://www.iso-ne.com/committees/key-projects/order-no-2023-key-project
- ISO Newswire, *FERC accepts ISO-NE's interconnection process changes*, 9 April 2025 — https://isonewswire.com/2025/04/09/ferc-accepts-iso-nes-interconnection-process-changes/
- ISO Newswire, *ISO-NE begins interconnection Transitional Cluster Study*, 20 October 2025 — https://isonewswire.com/2025/10/20/iso-ne-begins-interconnection-transitional-cluster-study/
- MISO, *Generator Interconnection* — https://www.misoenergy.org/planning/resource-utilization/generator-interconnection/
- U.S. DOE, *MISO interconnection queue reform and progress update*, July 2024 — https://www.energy.gov/sites/default/files/2024-08/0724_MISO_IQ_reform_and_2023_cycle_policy_note_draft_FINAL.pdf
- POWER Magazine, *FERC Approves MISO Interconnection Queue Reforms, Rejects Overall Queue Cap* — https://www.powermag.com/ferc-approves-miso-interconnection-queue-reforms-rejects-overall-queue-cap/
- SPP, interconnection window waiver filing and FERC order, ER24-2860 — https://www.spp.org/documents/72628/20241030_order%20-%20spp%20interconnection%20window%20waiver_er24-2860.pdf
- SPP, *Generator Interconnection* — https://www.spp.org/engineering/generator-interconnection/

**FERC rulemaking**
- FERC, *Explainer on the Interconnection Final Rule* (Order No. 2023, issued 28 July 2023; effective 6 November 2023) — https://www.ferc.gov/explainer-interconnection-final-rule
- FERC, *Explainer on the Interconnection Final Rule Requests for Rehearing and Clarification* (Order No. 2023-A) — https://www.ferc.gov/explainer-interconnection-final-rule-2023-A
- FERC, *FERC Affirms Generator Interconnection Rule, Acts on Compliance Filings* — https://www.ferc.gov/news-events/news/ferc-affirms-generator-interconnection-rule-acts-compliance-filings

**Federal tax policy**
- McGuireWoods, *Tax Bill Enacted on July 4, 2025 Contains Scaled-back Renewable Energy Provisions* — https://www.mcguirewoods.com/client-resources/alerts/2025/7/tax-bill-enacted-on-july-4-2025-contains-scaled-back-renewable-energy-provisions/
- Latham & Watkins, *One Big Beautiful Bill: New Law Disrupts Clean Energy Investment* — https://www.lw.com/en/insights/one-big-beautiful-bill-new-law-disrupts-clean-energy-investment
- Kirkland & Ellis, *"One Big Beautiful Bill Act" Brings Big Changes to Green Energy Tax Credits* — https://www.kirkland.com/publications/kirkland-alert/2025/08/one-big-beautiful-bill-act-brings-big-changes-to-green-energy-tax-credits

**State policy**
- Public Utility Commission of Texas, *The Texas Energy Fund* — https://www.puc.texas.gov/industry/electric/business/texas-energy-fund/Default.aspx
- Texas Energy Fund, *In-ERCOT Generation Loan Program* — https://www.txenergyfund.texas.gov/In-ERCOT-Loans

**Load growth and gas supply chain**
- Power Engineering, *Data centers drive record surge in GE Vernova power equipment orders as turbine slots tighten through 2030* — https://www.power-eng.com/gas/turbines/data-centers-drive-record-surge-in-ge-vernova-power-equipment-orders-as-turbine-slots-tighten-through-2030/
- Bloomberg, *Siemens Energy, Mitsubishi Struggle to Keep Up With AI-Driven Demand For Gas Turbines* — https://www.bloomberg.com/features/2025-bottlenecks-gas-turbines/
- Utility Dive, *Gas turbine manufacturers expand capacity, but order backlog could prove stubborn* — https://www.utilitydive.com/news/mitsubishi-gas-turbine-manufacturing-capacity-expansion-supply-demand/759371/

**Prior project work (internal)**
- `Stage 1/CLAUDEanalysis/EXECUTIVE_SUMMARY.md` — ERCOT price modelling and identification
- `Stage 2.5/analysis/output/tables/master_ladder.csv` — ERCOT price-to-queue specification ladder
- `Confounding Variables Stage/atb_insight/EXECUTIVE_SUMMARY.md` — ATB expectations and ERCOT queue composition

### 12.3 Companion deliverables

| File | Contents |
|---|---|
| `Findings_Register.md` | Each material finding with evidence class, supporting exhibit, limitations and confidence |
| `Technical_Appendix.md` | Dataset grains, join keys, classification rules, ATB alignment, reconciliation and validation |
| `Limitations_and_Outstanding_Data.md` | Unresolved issues ranked by capacity to reverse a finding |
| `figures/` | 14 publication-quality exhibits (PNG) |
| `exhibits/` | 20 machine-readable tables (CSV) underlying every figure |
| `../analysis/` | Audit scripts `A01`–`A19` and exhibit scripts `B00`–`B06` |
| `../analysis/output/` | Raw execution logs for every audit step |

### 12.4 Figure index

| # | File | Finding it supports |
|---|---|---|
| 1 | `F01_filing_windows.png` | Monthly requests are set by administrative windows |
| 2 | `F02_filing_concentration.png` | Only ERCOT files continuously |
| 3 | `F03_national_tech_mix.png` | National composition shift |
| 4 | `F04_ercot_tech_mix.png` | The shift survives window control |
| 5 | `F05_gas.png` | Gas: count, capacity and unit size |
| 6 | `F06_storage_participation.png` | Storage participation, national vs ERCOT |
| 7 | `F07_regional_change.png` | Regional direction of change |
| 8 | `F08_atb_capex.png` | Cost expectations move together |
| 9 | `F09_atb_vs_queue.png` | ATB does not explain composition |
| 10 | `F10_atb_lcoe_break.png` | The 2023 LCOE definitional break |
| 11 | `F11_attrition.png` | Requests are not completed capacity |
| 12 | `F12_request_size.png` | Request size shift |
| 13 | `F13_hybrid_coverage.png` | Hybrid capacity is not measurable |
| 14 | `F14_coverage_adjusted.png` | Coverage-adjusted volume trend |

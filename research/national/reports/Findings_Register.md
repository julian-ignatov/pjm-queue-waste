# Findings Register

**Companion to:** *What Moved the U.S. Interconnection Queue?* · 22 September 2026

Every material finding in the report, with its evidence class, supporting exhibit, limitations and confidence rationale.

## Evidence classes

| Class | Meaning |
|---|---|
| **D — Descriptive evidence** | Calculated directly from the supplied datasets. No inference beyond arithmetic. |
| **S — Statistical association** | A correlation or comparison between series. Not causal. Sample size stated. |
| **X — Externally supported explanation** | Combines the data with documented external evidence (ISO filings, FERC orders, statute, industry reporting). |
| **H — Unresolved hypothesis** | Plausible, consistent with the data, not established by it. |

## Confidence scale

**High** — would require an error in the source file to overturn. **Medium** — robust to the checks run, but sensitive to a documented open issue. **Low** — directionally indicated, not established.

---

## F1 — The 2019–2025 sample is correct and reconciles exactly with LBNL's published totals

**Class:** D · **Confidence:** High · **Exhibit:** `E18_reconciliation.csv`

19,794 requests with a valid request date in 2019–2025. Annual counts match LBNL's own published annual request totals (workbook sheet `05. Annual Requests`) in **all seven years with zero difference**. Requested capacity computed as `mw_1 + mw_2 + mw_3` matches LBNL's published annual GW to within **0.08 GW in every year**.

**Why it matters.** This establishes both that the research panel is complete and that LBNL's published capacity basis is the three-field sum — which in turn proves finding F3.

**Limitations.** LBNL states the sample varies year-over-year as records are filled in, so the most recent year is least settled.

---

## F2 — The supplied pipeline destroyed the hybrid component-capacity fields at import

**Class:** D · **Confidence:** High · **Exhibit:** `../analysis/output/A02_reimport_check.txt`

`national_research/LBNL_raw.rds` stores `mw_2` and `mw_3` as **logical** vectors (all non-missing values read as `TRUE`). Re-importing the same sheet with `guess_max` raised recovers 1,096 numeric `mw_2` values totalling **238,195 MW** and 45 `mw_3` values totalling **20,097 MW**. `mw_1` and `q_id` are byte-identical between the two imports, so the defect is confined to the two hybrid fields.

**Why it matters.** The package as delivered cannot be used to study hybrid capacity at all. No downstream figure in the supplied pipeline is wrong, because the pipeline only used `mw_1`.

**Remedy applied.** All analysis in this report uses the corrected re-import (`analysis/output/LBNL_raw_fixed.rds`). The authoritative datasets in `national_research/` were not modified.

---

## F3 — Summing `mw_1` understates national requested capacity by 1.2%–11.4% per year, and the shortfall is regionally structured

**Class:** D · **Confidence:** High · **Exhibits:** `F13_hybrid_coverage.png`, `E14_hybrid_coverage.csv`, `E18_reconciliation.csv`

For a hybrid request, `mw_1` is only the first-listed technology's capacity. The gap against LBNL's published total runs from **6.64 GW (2024, 1.2%)** to **65.58 GW (2021, 11.4%)**.

The gap cannot be closed from this file, because LBNL deliberately excludes its imputed hybrid storage capacity from the public extract (codebook, field `mw_2`). Observed coverage is extreme:

| Region | Hybrid requests | With `mw_2` |
|---|---|---|
| CAISO | 526 | 99.8% |
| West | 1,612 | 19.7% |
| ERCOT, PJM, MISO, Southeast, SPP, ISO-NE, NYISO | 2,212 | **0%** |

Coverage also falls over time: 38.8% (2023) → 4.0% (2024) → 4.5% (2025).

**Why it matters.** Any cross-regional or cross-year comparison of hybrid capacity from this extract is invalid. Treating missing `mw_2` as zero — the natural default — biases storage capacity downward by an amount that differs by region.

---

## F4 — Monthly request counts are governed by administrative windows, not developer demand

**Class:** D + X · **Confidence:** High · **Exhibits:** `F01_filing_windows.png`, `F02_filing_concentration.png`, `E01`, `E02`

Effective filing months per year (inverse Herfindahl of monthly counts, 12 = uniform):

| Market | Range 2019–2025 |
|---|---|
| ERCOT | 9.8 – 11.4 |
| Southeast | 5.3 – 10.7 |
| West | 3.9 – 9.8 |
| NYISO | 8.2 – 11.2 (2019–2023); 2.8 in 2024; 1.0 in 2025 |
| ISO-NE | 5.8 – 9.7 (2019–2024); 1.0 in 2025 |
| PJM | 3.5 – 4.5 (2019–2022); 2.1 in 2023; 1.0 in 2024 |
| MISO | 1.0 – 7.6 |
| SPP | 1.2 – 4.3 |
| **CAISO** | **1.00 – 1.05** |

CAISO filed 137 of 139 (2019), 149 of 153 (2020), 357 of 361 (2021) and 590 of 594 (2023) requests in a single April each year. MISO filed 852 of 1,002 requests in September 2022 and 544 of 701 in April 2024.

**External verification of each closure** (full citations in report Section 12.2):
- **CAISO** — Cluster 15 window 3–17 April 2023; Cluster 16 postponed, FERC accepted 29 March 2024; Cluster 16 opens 1–15 October **2026**.
- **PJM** — transition began 10 July 2023; first post-transition Cycle No. 1 deadline 27 April **2026**.
- **NYISO** — transition-cluster window 1 August – 14 October 2024; next dedicated window expected 2026.
- **ISO-NE** — Order 2023 compliance tariff effective 3 May 2025; next window expected 5 October – 19 November **2026**.
- **MISO** — applications halted June 2023; the 2023 cycle window opened April 2024.

**Why it matters.** This is the single most important methodological fact in the report. It invalidates monthly national modelling, and it means an empty month in CAISO, PJM, NYISO or ISO-NE is *missing data*, not zero demand.

---

## F5 — PJM request dates are unreliable from 2023 onward; the 388 records dated 2025 are legacy requests

**Class:** D · **Confidence:** Medium · **Exhibit:** `../analysis/output/A15_pjm_probe.txt`

PJM shows 2 requests in 2024 and 388 in 2025 (Feb 201, Mar 106). All 388:
- carry `AG2-` or `AH1-` queue identifiers — prefixes that also appear on PJM records dated 2020 and 2021, with **interleaved numbering** (`AG2-005` dated 2025; `AG2-075`…`AG2-691` dated 2021);
- are labelled cluster **`TC2`** (Transition Cycle 2) — 100% of them, against 0% of the PJM records dated 2022–2023;
- are at "System Impact Study" phase;
- carry proposed online years from 2020 (26 propose 2022, 88 propose 2023, 145 propose 2024).

PJM's only 2025 intake was the RRI window (28 Feb – 14 Mar, **94 applications**, 51 selected, mostly uprates). 388 ≠ 94, and all 388 are `project_type = Generation`, not `Upgrade`.

**Why it matters.** The national 2025 total of 2,323 is overstated by roughly **17%**, and the 2020–2021 PJM totals are correspondingly understated.

**Why Medium not High.** The inference that these are re-dated legacy requests is internally consistent and strongly supported, but has not been confirmed against PJM's published queue. Resolving it is research priority 3.

---

## F6 — Solar's share of national requests halved; gas rose eightfold from its 2021 trough

**Class:** D · **Confidence:** High · **Exhibits:** `F03_national_tech_mix.png`, `E03`

Solar 52.2% (2019) → 27.6% (2025). Gas 4.3% → 1.7% (2021 trough) → 13.3% (2025). Standalone battery 17.8% → 31.3% (2023 peak) → 24.4%. Hybrid 14.5% → 27.4% (2023 peak) → 19.0%.

**Limitations.** Composition in any single year depends on which markets had an open window that year. This is why F7 exists.

---

## F7 — The composition shift survives the coverage correction: it appears in ERCOT, which has no application window

**Class:** D · **Confidence:** High · **Exhibits:** `F04_ercot_tech_mix.png`, `E04`

ERCOT, 2019 → 2025: solar **48.2% → 17.6%**; requests containing storage **15.9% → 66.0% (2023) → 69.2% (2024) → 61.8%**; gas **6.9% → 9.0%**; standalone battery 16 → 210 (2023) → 124 requests.

ERCOT accepts requests continuously, files in 84 of 84 months, and has the highest effective-filing-month count of any market. Window timing cannot produce this pattern.

**Why it matters.** This converts the national composition shift from "possibly an artefact" to "real, with the magnitude uncertain."

**Limitations.** ERCOT is one market with an unusual design (energy-only, single state, no capacity market). It establishes that the shift is not an artefact; it does not establish the national magnitude.

---

## F8 — Standalone storage gained share in all nine markets; solar lost share in eight of nine

**Class:** D · **Confidence:** High · **Exhibits:** `F07_regional_change.png`, `E07`

Comparing each region's 2019–2021 composition to its 2023–2025 composition:

| Technology | Rose | Fell | Largest movers |
|---|---|---|---|
| Battery | **9 of 9** | 0 | ISO-NE +46.7pp, ERCOT +19.6pp, NYISO +9.1pp |
| Solar | 1 | **8 of 9** | ISO-NE −28.9pp, ERCOT −21.2pp, MISO −18.0pp |
| Wind | 8 of 9 | 1 | SPP +5.5pp, NYISO +3.5pp |
| Gas | 6 of 9 | 3 | Southeast +9.2pp, MISO +6.3pp |
| Hybrid | 5 of 9 | 4 of 9 | ERCOT +12.7pp; ISO-NE −12.3pp |

**Why it matters.** Standalone storage is the only universal movement in the dataset. It occurs under every intake structure and every market design, which is the strongest cross-sectional evidence available here for a common national cause.

**Limitations.** Shares are computed within each region's own observed requests, so a region whose only observation in the later period is a single cluster window is represented by that window's composition. CAISO 2023–2025 rests entirely on April 2023; PJM's rests on 167 records in 2023 plus the 388 questionable 2025 records (F5). The **battery result does not depend on either**: it rises in the seven other regions too.

---

## F9 — Gas is a capacity and unit-size story, not a count story

**Class:** D · **Confidence:** High · **Exhibits:** `F05_gas.png`, `F12_request_size.png`, `E05`, `E13`

| Gas (standalone) | 2021 | 2025 |
|---|---|---|
| Requests | 53 | 309 |
| Requested GW (`mw_1`) | 14.1 | 156.1 |
| Median request MW | 99.0 | 408.2 |
| Requests ≥ 500 MW | 10 | 127 |

In 2025 gas is **13.3% of requests but 28.8% of requested capacity** — more than standalone battery (19.3%) or standalone solar (17.8%).

**Why it matters.** A count-weighted read of the queue misses the largest capacity movement of the period. The unit-size shift from ~100 MW peakers to ~400 MW combined-cycle plant is the clearest queue-side signature of large-load-driven procurement.

**Limitations.** `mw_1` is the full plant rating for standalone gas, so this series is unaffected by the hybrid capacity problem (F3). Gas hybrids (Gas+Battery, 71 requests) are excluded.

---

## F10 — Standalone and co-located storage peaked in different years and diverged

**Class:** D · **Confidence:** Medium · **Exhibits:** `F06_storage_participation.png`, `E06`

Solar+battery peaked in **2022** (846 requests); standalone battery peaked in **2023** (1,065) and was the larger of the two from 2021 onward. Requests containing any storage component: 32.0% (2019) → 58.5% (2023) → 43.3% (2025).

**Limitations.** The 2023 national peak is amplified by CAISO's April 2023 intake, which was ~90% storage-inclusive and was followed by two years of zero. In ERCOT the peak is 2024. **Medium** confidence reflects that the peak *year* is coverage-dependent even though the level shift is not.

---

## F11 — A gas request is five times likelier to reach operation than a solar request and nine times likelier than a battery request

**Class:** D · **Confidence:** High · **Exhibits:** `F11_attrition.png`, `E12`

2019–2022 request cohorts, status as of the year-end 2025 file:

| Technology | Requests | Withdrawn | Still in queue | Operational |
|---|---|---|---|---|
| Gas | 342 | 44.4% | 31.3% | **24.3%** |
| Wind | 593 | 57.5% | 36.8% | 5.7% |
| Solar | 4,840 | 66.9% | 28.6% | 4.4% |
| Battery | 2,653 | 64.4% | 33.1% | 2.5% |
| Hybrid | 2,523 | 60.6% | 37.7% | 1.6% |

The ranking is stable within each single cohort year (2019 cohort: gas 32.7%, wind 11.5%, solar 10.0%, battery 6.3%, hybrid 5.6%), so it is not a pooling artefact.

**Why it matters.** Queue share is not pipeline share. Any forecast built on queue MW without differential conversion will over-forecast solar and storage and under-forecast gas.

**Limitations.** LBNL notes that operational and withdrawn records may be delayed or unavailable for some balancing authorities, so completion rates are **lower bounds**. Withdrawal is not project failure: under cluster reform a withdrawn project may be resubmitted later, and LBNL explicitly counts CAISO Cluster 15 requests not resubmitted in 2024 as withdrawn. Post-2023 withdrawal rates therefore mix cancellation with process churn.

---

## F12 — The supplied ATB panel is correct; 47 of 47 overlapping values verified

**Class:** D · **Confidence:** High · **Exhibits:** `../analysis/output/A12_atb_panel.txt`, `E08`

An independent re-extraction from the seven raw NREL files (2030, Moderate/Mid scenario, R&D case, 30-year CRP) reproduces `ATB_combined_2019_2025.csv` exactly: **47 matches to within 1×10⁻⁴, zero disagreements**, across CAPEX, LCOE and CF for four technologies and seven vintages.

Three specific claims in the supplied package were confirmed as accurate:
- **2023 battery CAPEX is genuinely unavailable.** ATB 2023 publishes only OCC (1,203.85) and Fixed O&M for 4-hour utility-scale battery — no CAPEX under any scenario, case or CRP — while other technologies do have CAPEX. OCC excludes grid-connection cost and construction financing and is not a substitute.
- **2019 solar and wind CAPEX are configuration-invariant.** ATB 2019 publishes a single CAPEX (861.66 solar, 1,252.31 wind) across all five PV locations and all ten LTRG wind classes. A genuine structural break against later class-specific vintages.
- **2019 battery duration is unspecified.** `techdetail` is literally `*`.

One new finding: **ATB 2022 carried forward the ATB 2021 Class 4 land-based wind values exactly** — CAPEX, CF and LCOE identical to 13 significant figures. Verified in the source files; this is an NREL carry-forward, not a pipeline error.

---

## F13 — The ATB LCOE series contains a definitional break at the 2023 vintage

**Class:** D · **Confidence:** High · **Exhibits:** `F10_atb_lcoe_break.png`, `E11_atb_lcoe_case_break.csv`

From the ATB 2023 vintage the **Market case carries the IRA tax credits and the R&D case does not**. In ATB 2021–2022 the two cases were near-identical. The same vintage change therefore moves the two series in opposite directions:

| Expected 2030 LCOE, $/MWh | ATB 2022 | ATB 2023 | Change |
|---|---|---|---|
| Wind — Market | 21.77 | 9.31 | **−57%** |
| Wind — R&D | 20.77 | 23.26 | +12% |
| Solar — Market | 20.69 | 18.85 | −9% |
| Solar — R&D | 20.59 | 32.20 | **+56%** |

CAPEX is unaffected: identical across cases in the 2021, 2023 and 2024 vintages, 0.4% apart in 2022.

ATB 2025 compounds the problem by replacing the Market case with an `Exp` case that is *not* its successor (Exp and R&D CAPEX differ in 2025, whereas Market and R&D CAPEX were identical in 2021/2023/2024).

**Why it matters.** Any cross-vintage LCOE comparison spanning 2022/2023 measures an accounting change, not a cost expectation. **CAPEX is the only ATB measure in this panel that supports a descriptive cross-vintage comparison.**

---

## F14 — ATB cost expectations do not explain queue composition, and for gas the sign is backwards

**Class:** S · **Confidence:** High (as a negative result) · **Exhibits:** `F08_atb_capex.png`, `F09_atb_vs_queue.png`, `E09`, `E10`

Correlating each technology's ATB CAPEX against its share of national requests filed under that vintage:

| Technology | n | Pearson r | Spearman ρ |
|---|---|---|---|
| Gas | 6 | **+0.81** | +0.49 |
| Battery | 5 | +0.39 | +0.60 |
| Wind | 6 | +0.25 | +0.14 |
| Solar | 6 | −0.40 | −0.26 |

Three of four are wrong-signed for a cost story. Gas is the decisive case: expected 2030 CAPEX +50% from the 2021 to the 2025 vintage while share rose from 1.7% to 13.3% and requested capacity rose elevenfold.

**Why the negative result is strong.** Four structural problems, any one disqualifying:
1. Six annual observations per technology (five for battery).
2. All four technologies' CAPEX rose 50–72% together after 2022 — a common shock.
3. **ATB has no regional variation.** In a region × technology × month panel it is perfectly collinear with any time effect.
4. Comparability breaks (battery CF definition changes between the 2020 and 2021 vintages, 0.85 → 0.167; gas configuration labelling changes three times; dollar years change; grid-connection cost separated from ATB 2024).

No p-values are reported. At n = 5–6 none would be informative, and reporting one would manufacture significance.

**Externally supported context.** Industry reporting places gas turbine price increases at roughly 3× since 2019 and lead times at 5–7 years against 2–3 previously, with order books full into 2029–2030. Gas requests surged while gas became more expensive and harder to procure. Published capital-cost expectations are not the driver.

---

## F15 — The prior ERCOT relative-LCOE finding replicates in direction but does not survive scrutiny

**Class:** S · **Confidence:** Medium · **Exhibit:** `E20_solar_wind_relative_lcoe.csv`

The prior ERCOT study reported wind's share of requested wind+solar MW correlating with the ATB Solar/Wind LCOE ratio at r = 0.82 (n = 5). Reproduced on the national vintage alignment: **all regions r = +0.68, ERCOT r = +0.55, non-ERCOT r = +0.72, each on n = 4.**

The direction replicates. The result does not survive, for two reasons:
1. The ratio takes only **two distinct values** across the usable vintages — ≈0.99 (ATB 2021, 2022) and ≈1.35 (ATB 2023, 2024). The correlation is a two-group before/after comparison, not a dose-response relationship.
2. The jump in the ratio is **largely definitional** (F13), arising from NREL's 2023 restructuring of the Market and R&D cases around the IRA, not from a revision to underlying cost expectations.

**Restated honestly:** wind's share of requested wind+solar capacity rose after 2022, and so did the ATB Solar/Wind R&D LCOE ratio. That is a far weaker claim than r = 0.82 implies.

---

## F16 — ERCOT does not lead the other markets; the obvious early-warning indicator fails its test

**Class:** S · **Confidence:** Medium · **Exhibits:** `E16_ercot_lead_test.csv`, `E17`

Correlating ERCOT's technology share in year *t* against the always-open regions' share in year *t* (n = 7) and in year *t+1* (n = 6):

| Technology | Contemporaneous r | Lagged r |
|---|---|---|
| Battery | 0.74 | **0.89** |
| Solar | 0.75 | 0.54 |
| Gas | 0.79 | **0.19** |
| Wind | 0.26 | −0.50 |
| Hybrid | −0.25 | −0.73 |
| Other | −0.53 | −0.70 |

The lag improves the correlation for **one technology out of six**. For gas — the most consequential case — the lag destroys the relationship.

**This indicator is not validated and must not be described as predictive.** What ERCOT genuinely provides is a *contemporaneous control*: a read on composition uncontaminated by window timing, useful for judging whether a national move is real. That is not forecasting.

**Limitations.** Six annual points cannot establish a lead relationship even if one existed. A proper test needs a filing-cycle-aligned panel (research priority 2).

---

## F17 — "West" and "Southeast" conceal entity-level cluster batching

**Class:** D · **Confidence:** High · **Exhibit:** `E19_regional_coverage.csv`

The two non-ISO regions hold **35 and 12 balancing authorities** and 31% of the sample. Both look continuous in aggregate (84 of 84 months) while individual entities batch heavily:

| Entity | 2019 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|
| BPA (West) | 24 | 114 | **225** | 12 | 14 |
| FPL (Southeast) | 18 | 71 | **123** | 19 | **0** |
| PacifiCorp (West) | 120 | 255 | 219 | 182 | 105 |
| Duke (Southeast) | 46 | 123 | 144 | 167 | 123 |

**Why it matters.** Presenting the nine LBNL regions as nine comparable markets is a category error. West and Southeast trends should be analysed at entity level.

---

## F18 — Requests got larger across every technology

**Class:** D · **Confidence:** High · **Exhibits:** `F12_request_size.png`, `E13`

Median requested MW, 2019 → 2025: Battery **56 → 175**, Solar **80 → 127**, Gas **89 → 408**, Wind **203 → 250**.

**Hypothesis (H), not established here:** rising per-application study cost, rising network-upgrade cost allocation and readiness deposits under cluster reform all favour fewer, larger applications. The LBNL extract contains no network-upgrade cost field, so this cannot be tested from the supplied data.

---

## F19 — Reliability fast-track processes are identifiable and gas-heavy

**Class:** D + X · **Confidence:** Medium · **Exhibit:** `../analysis/output/A14_probe.txt`

61 records in the 2025 sample carry an ERAS/RRI marker:
- **SPP ERAS-2025-001** — 36 records (19 gas, 7 hybrid, 4 battery, 3 solar, 2 other, 1 wind), identifiable by `ERAS` in `q_id`.
- **MISO ERAS Study Cycles 1–2** — 25 records, identifiable in the `cluster` field.
- **PJM RRI** — not separately tagged in the extract; PJM reports 94 applications and 51 selections, of which half the new-build projects are gas.

LBNL's own published breakout gives MISO ERAS 21.67 GW of standalone gas and SPP ERAS 8.98 GW.

**Why it matters.** These processes exist because ISOs judged that the ordinary cluster process could not deliver dispatchable capacity fast enough. They are evidence about *what the gas surge is for*, and they are a distinct population that should be flagged in any queue analysis.

**Why Medium.** PJM RRI records cannot be isolated in this extract, so the total fast-track population is understated.

---

## F20 — Large-load growth is the best-supported explanation for the gas surge, but it is not measured here

**Class:** X + H · **Confidence:** Medium for the interpretation, Low as a measured association

Externally documented: turbine order books at GE Vernova, Siemens Energy and Mitsubishi extend to 2029–2030; GE Vernova's backlog reached ~100 GW with roughly a third tied to AI and hyperscaler demand; lead times 5–7 years against 2–3 previously; BloombergNEF projects data-centre consumption more than tripling by 2035 and accounting for nearly half of U.S. demand growth to 2030.

Consistent with the data: gas median unit size 99 → 408 MW; requests ≥ 500 MW 10 → 127; gas concentrated in the Southeast and MISO; ISOs creating expedited dispatchable-capacity processes (F19).

**What is missing.** The LBNL extract contains **no field identifying a data-centre-serving project**. The link is an interpretation built on external evidence plus a consistent data signature. It is not a measured association and must not be presented as one. `county` and `fips_code` would support a spatial test against published data-centre siting — research priority 5.

---

## F21 — Policy timing is consistent with some shifts but does not establish causation for any of them

**Class:** X + H · **Confidence:** Low to Medium, varying by policy

| Policy | Date | Consistency with the data | Assessment |
|---|---|---|---|
| **FERC Order No. 2023** | Issued 28 Jul 2023; effective 6 Nov 2023; compliance due 3 Apr 2024 | Directly explains the 2024–2025 window closures in NYISO and ISO-NE and contributes in MISO and SPP | **Established** for its effect on *observed request counts*; its effect on developer behaviour is unmeasured |
| **Inflation Reduction Act** | Enacted 16 Aug 2022; ATB first reflects it in the 2023 vintage | Standalone storage became independently ITC-eligible and standalone battery requests rose to a 2023 peak — but battery requests had already risen 111% from 2020 to 2021, before the IRA | **Not established.** Timing alone is insufficient. The 9-of-9 cross-regional universality of the storage shift is consistent with a federal cause, which is the strongest available statement |
| **One Big Beautiful Bill Act** | Signed 4 Jul 2025; wind/solar credits phase out for construction starts after 5 Jul 2026; storage and others retain credits to 2033 | Most 2025 filing occurred **before** enactment (PJM RRI closed 14 Mar; SPP's largest month was Mar; MISO's cycle opened Jan) | **Cannot be a driver of anything in this dataset.** It is the most important thing to watch in the 2026–2027 vintages |
| **Texas Energy Fund** | Constitutional election 7 Nov 2023; $5bn FY2025–26 | ERCOT gas requests 16 (2023) → 31 (2024) → 35 (2025) | **Low.** Real but small; the national gas surge is in the Southeast (101 requests in 2025) and MISO (67), not ERCOT |

**Standing rule applied throughout:** coincidence of timing is not attribution. No policy is credited with a queue movement on timing alone.

---

## Findings explicitly *not* made

- No causal effect of cost expectations on queue composition is claimed or estimated.
- No forecast of future request volumes or composition.
- No claim that any technology's queue share predicts its installed capacity.
- No attribution of any individual request to a data centre or large load.
- No claim about interconnection study duration or throughput — the data supports this analysis but it was not performed (research priority 1).
- No regression is reported. See report Section 7.5 for why.

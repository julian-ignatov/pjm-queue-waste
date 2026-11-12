# Research Limitations and Outstanding-Data Register

**Companion to:** *What Moved the U.S. Interconnection Queue?* · 22 September 2026

Unresolved issues ranked by their capacity to reverse or invalidate a finding, with the specific evidence that would settle each one.

## Severity scale

| Level | Meaning |
|---|---|
| **1 — Could reverse a stated finding** | If resolved unfavourably, a conclusion in the report changes direction or must be withdrawn. |
| **2 — Could materially change a magnitude** | The direction survives but a headline number moves enough to matter to a decision. |
| **3 — Bounds the scope of a finding** | Constrains what the finding can be applied to; does not threaten it. |
| **4 — Known and disclosed** | Documented, quantified, and already reflected in how the finding is stated. |

---

## Severity 1 — could reverse a finding

### L1. PJM request dates from 2023 onward are not application dates

**Affects:** the national 2025 request level; PJM's 2020–2021 levels; any PJM annual series after 2022; Figures 3, 7, 14.

**What we know.** All 388 PJM records dated 2025 carry `AG2-`/`AH1-` queue identifiers with numbering interleaved against records dated 2020–2021, are 100% labelled cluster `TC2`, sit at "System Impact Study" phase, and have proposed online years from 2020 (145 propose 2024, 88 propose 2023). PJM's only 2025 intake was the RRI window — 94 applications, closed 14 March, predominantly uprates, which would be `project_type = Upgrade`; all 388 are `Generation`.

**What could change.** If these are re-dated legacy requests, the national 2025 total of 2,323 is overstated by roughly **17%** and PJM's 2020–2021 totals are understated by a similar count. The Figure 14 conclusion that the post-2023 decline is "partly real" would strengthen, not weaken — the national line would fall further in 2025 — but every PJM-specific annual statement in Section 6 would need restating.

**What would resolve it.** Match the 388 `AG2`/`AH1` identifiers against PJM's published New Services Queue, which carries both the original submission date and the transition-cycle assignment. A half-day task with public data.

**What we did.** Excluded PJM from the "never-closed regions" series, disclosed the bias in the Figure 14 caption, restricted PJM annual analysis to 2019–2022 in the Section 6.3 usability table, and never used PJM 2024–2025 as evidence for a composition claim.

---

### L2. Hybrid component capacity is unavailable for 80.6% of hybrid requests and 0% in seven of nine regions

**Affects:** any capacity-weighted statement about storage; any cross-regional capacity comparison involving hybrids; the storage-participation finding if it were ever restated in MW.

**What we know.** LBNL deliberately excludes its imputed hybrid storage capacity from the public extract. Observed `mw_2` coverage: CAISO 99.8%, West 19.7%, **zero** in ERCOT, PJM, MISO, Southeast, SPP, ISO-NE and NYISO. Coverage falls over time: 38.8% (2023) → 4.0% (2024) → 4.5% (2025).

**What could change.** Nothing in the report as written, because every storage statement is a **count** statement. But the natural next question — "how much storage capacity is in the queue?" — cannot be answered from this file at all, and the obvious wrong answer (sum `mw_1` over storage-containing requests, or treat missing `mw_2` as zero) understates hybrid storage by an amount that is 100% of it in seven regions.

**What would resolve it.** The full LBNL *Queued Up* report dataset, which contains the imputed values, or ISO-published hybrid component capacity (CAISO and ERCOT both publish it separately).

**What we did.** Reported storage participation as a share of *requests*, never of capacity. Disclosed the understatement in the Figure 13 caption and in report Section 4.4. Refused to construct a component-level split.

---

### L3. The "always-open" comparison group still contains batching

**Affects:** the Figure 14 conclusion that the post-2023 decline is partly real; the coverage-adjusted composition series in Appendix A.8.3.

**What we know.** The four never-closed regions are ERCOT, SPP, Southeast and West. SPP runs an annual DISIS cluster window whose dates moved repeatedly (its 2025 opening was deferred from December 2024). West aggregates 35 balancing authorities, several with their own windows: BPA filed 225 requests in 2023 and 12 in 2024. Southeast aggregates 12: FPL filed 123 in 2023, 19 in 2024 and **zero** in 2025.

**What could change.** The Figure 14 statement "the post-2023 fall is not only an artefact of closed windows" rests on the never-closed series and on ERCOT. ERCOT alone peaks in **2024**, not 2023, and falls 21% in 2025. If SPP, West and Southeast batching accounts for more of the 2023→2024 drop than we can currently isolate, the honest conclusion narrows to: *ERCOT fell in 2025, and nothing else in the dataset is clean enough to compare.*

**What would resolve it.** An entity-level window calendar. The `cluster` and `entity` fields plus each balancing authority's published tariff would allow a filing-cycle-aligned panel — research priority 2 in the main report.

**What we did.** Reported ERCOT separately from the four-region set in Figure 14 and stated that only the ERCOT series is free of window timing. Flagged West and Southeast entity batching in Section 6.2 and the Figure 7 caption.

---

## Severity 2 — could materially change a magnitude

### L4. The ATB 2025 publication date could not be externally verified

**Affects:** the assignment of requests filed August–December 2025 to an ATB vintage; Figure 9; the vintage-aligned relative-cost test.

**What we know.** The supplied pipeline sets it to **2026-09-02**, flagged `release_date_verified = TRUE` but `data_version_verified = FALSE`. External sources consulted still show the **2024** Electricity ATB as the live edition (page last updated 28 July 2026); no announcement of a 2025 release was locatable. The `ATBe2025.csv` file itself is genuine: 1,161,588 rows, `atb_year = 2025`, with structural features consistent with a newer edition (a `tax_credit_case` column, `Exp`/`R&D` case names, an explicit `Round-Trip Efficiency` parameter).

**What could change.** If ATB 2025 was in fact published in mid-2025, five months (August–December 2025) are assigned to vintage 2024 when they should be assigned to 2025. That would add a seventh point to three of the four Figure 9 series and a fifth to the relative-cost test. The direction of the gas result (share rises as CAPEX rises) would be unchanged and arguably strengthened, since ATB 2025 gas CAPEX is the highest in the series.

**What would resolve it.** NREL's ATB release announcement or the file's own metadata/DOI.

**What we did.** Preserved the pipeline's calendar rather than substituting a guess; disclosed in Appendix A.4.4 and in the Figure 10 caption; did not treat the 2025 vintage as governing any month.

---

### L5. Requested capacity is reported on a `mw_1` basis throughout

**Affects:** every GW figure in the report.

**What we know and by how much.** Summing `mw_1` understates LBNL's published annual requested capacity by **6.64 GW (2024, 1.2%)** to **65.58 GW (2021, 11.4%)**. The entire gap is the missing hybrid components (Appendix A.8.1 shows the residual after adding observed `mw_2` and `mw_3` is at most 0.075 GW in any year).

**What could change.** The gas capacity finding is unaffected — `mw_1` is the full plant rating for a standalone gas request. Hybrid capacity figures are understated by an unknown, regionally uneven amount. The statement "gas requested more capacity than standalone battery or standalone solar in 2025" compares standalone classes only and holds.

**What would resolve it.** Same as L2.

**What we did.** Stated the `mw_1` basis in every capacity figure caption; published the reconciliation table; avoided capacity-weighted hybrid comparisons.

---

### L6. 2025 is the least settled year in the dataset

**Affects:** every 2025 figure.

**What we know.** LBNL states: *"The full data sample can vary somewhat year-over-year — particularly as missing records or data fields are filled in over time."* Two biases run in opposite directions for 2025: the PJM re-dating (L1) inflates the total by roughly 388, while sample completion is expected to revise it upward.

**What would resolve it.** The next annual LBNL release, which will restate 2025.

**What we did.** Disclosed both biases in the Figure 14 caption; anchored the central composition finding on ERCOT and on the 2019→2023 movement, which is not exposed to this.

---

### L7. Completion rates are lower bounds

**Affects:** Figure 11 and every implication drawn from it.

**What we know.** LBNL sheet `02. Data Sample by Region`, note 2: *"Data were sought from 7 ISOs and 50 non-ISO BAs; operational and withdrawn project data may be delayed or unavailable."* Note 1: *"The number of operational and withdrawn projects with available data may be fewer than the total."* Separately, 236 of the 665 records with no request date are `operational` — completed projects whose queue dates were never recorded, which are excluded from the cohort analysis by construction.

**What could change.** The *levels* (gas 24.3%, solar 4.4%) could all rise. The **ranking** is what the report uses, and it holds within every single cohort year, so it would take a technology-correlated reporting gap to overturn it. No such gap is documented.

**What would resolve it.** EIA-860 matching on plant name and county, which would independently establish operational status.

**What we did.** Labelled the rates as lower bounds in the Figure 11 caption; reported by-cohort as well as pooled; framed the finding as a ratio, not a level.

---

### L8. Withdrawal after 2023 conflates cancellation with process churn

**Affects:** the interpretation, not the arithmetic, of Figure 11.

**What we know.** LBNL note 4: *"Withdrawn includes CAISO cluster 15 requests that were not resubmitted in 2024 (as required by CAISO to continue)."* Under cluster reform generally, a project may withdraw from one cycle and re-enter a later one. The dataset has no field distinguishing the two.

**What could change.** Nothing in the cross-technology ranking, but "66.9% of solar requests were withdrawn" should not be read as "two-thirds of solar projects were cancelled."

**What would resolve it.** Matching withdrawn records to later requests on developer, county and capacity — feasible from the existing fields, not attempted here.

**What we did.** Stated the caveat in the Figure 11 caption, in Section 10.1 and in Findings Register F11.

---

## Severity 3 — bounds the scope of a finding

### L9. ERCOT carries the entire coverage-free composition claim

The central argument that the composition shift is real rests on one market with an unusual design: energy-only, no capacity market, single-state, ERCOT-specific interconnection rules, and its own grid. It establishes that the shift is **not an artefact of window timing**. It does not establish the national **magnitude**, and it cannot rule out that ERCOT's own market design contributes to its particular pattern.

Supporting evidence partially offsets this: standalone battery rose in 9 of 9 regions and solar fell in 8 of 9 (Figure 7), computed within each region's own observed requests and therefore not dependent on ERCOT.

### L10. The ATB panel cannot identify a cost response, by construction

Six annual observations per technology; a common cost shock across all four technologies; **no regional variation at all**, making ATB perfectly collinear with any time effect in a region × technology × month panel; and documented comparability breaks in battery CF, gas configuration, dollar year, grid-connection cost accounting and LCOE case definition.

This is not a sample-size problem that more data would fix within this design. It is the design. The negative result in Figure 9 is reported as a negative result, and no regression is fitted (Appendix A.7.2).

### L11. No data-centre or large-load variable exists in the extract

The strongest available explanation of the gas surge — large-load-driven procurement — rests entirely on external evidence (turbine backlogs to 2029–2030, lead times 5–7 years, prices ~3× since 2019, BloombergNEF demand projections) plus a consistent signature in the data (median gas unit size 99 → 408 MW; requests ≥ 500 MW 10 → 127; ISOs creating expedited dispatchable processes).

**There is no field in the LBNL extract identifying a project's offtaker or load type.** The link is an externally supported interpretation and is labelled as such (Findings Register F20). `county` and `fips_code` would support a spatial test against published data-centre siting — research priority 5.

### L12. No network-upgrade cost, transmission-capacity or price data

Three leading alternative explanations cannot be tested from the supplied package:
- **Interconnection cost and delay** driving the shift to fewer, larger requests (Figure 12) — no network-upgrade cost field.
- **Transmission constraint** — no transmission capacity data. `poi_name` and `fips_code` would support a spatial study.
- **Wholesale price levels** — no national price panel. The prior ERCOT stages found that no price-to-queue relationship survived excluding calendar 2021 at p < 0.05, which is a reason for caution rather than a national result.

### L13. Interconnection progress and throughput were not analysed

`ia_date`, `on_date`, `wd_date` and `IA_phase_clean` are present and unused. Study-duration analysis — the question regulators are actually asking about FERC Order No. 2023 — is the highest-value open item and is research priority 1. Nothing in this report makes any claim about study duration or throughput.

### L14. Non-ISO regions are analysed at regional level in most exhibits

West and Southeast hold 31% of the sample and 47 of the 55 entities. Entity-level detail was produced for Section 6.2 but the main composition exhibits aggregate to region. Findings about West and Southeast trends should be checked at entity level before being acted on.

---

## Severity 4 — known, quantified, disclosed

### L15. 665 workbook records have no request date

Excluded by construction. Skewed to the Southeast (330) and ERCOT (149) and to withdrawn (338) and operational (236) status — i.e. older records. A known LBNL limitation, not a processing artefact. Affects the denominator of any all-time analysis; the 2019–2025 sample reconciles exactly with LBNL's published totals, which are computed on the same basis.

### L16. Three negative and one zero `mw_1` value

Negatives set to missing rather than zero, records retained and flagged. Four records out of 19,794.

### L17. 475 records have no `project_type`

348 of them are 2023 records. All retained. 96.9% of the sample is `Generation`, so the effect on any composition statistic is immaterial.

### L18. The 2019 ATB vintage is not configuration-comparable

ATB 2019 publishes a single solar CAPEX across all five PV locations and a single wind CAPEX across all ten LTRG resource classes; battery duration is `*`. The 2019 vintage is excluded from the CAPEX index (Figure 8) and its comparability flags are preserved in `exhibits/E08_atb_panel.csv`.

### L19. ATB source-file version certification is incomplete

`data_version_verified = FALSE` on all 28 rows of the supplied panel. This study verified that the **values** match the files present in the project (47/47), but not that those files are the current published editions. Relevant because NREL revises ATB files after initial release.

### L20. The palette validator could not be executed

The project's data-visualisation standard requires running a colourblind-safety validator on any categorical palette. No Node.js runtime is available on this machine. Mitigation: the palette used is the documented reference palette in its validated adjacent-pair order, unmodified, and every figure ships with the numeric table required by the relief rule for the low-contrast light-mode slots.

---

## Consolidated priority list

| Rank | Item | Severity | Effort | Unlocks |
|---|---|---|---|---|
| 1 | Resolve PJM 2023–2025 date provenance (L1) | 1 | Half a day, public data | PJM annual series; corrects the national 2025 level |
| 2 | Build an entity-level filing-window calendar (L3) | 1 | 1–2 weeks | Valid cross-market comparison; a filing-cycle-aligned panel |
| 3 | Obtain hybrid component capacity (L2, L5) | 1 | Depends on LBNL/ISO access | All capacity-weighted storage analysis |
| 4 | Study-duration and throughput analysis (L13) | 3 | Days — data already present | The Order 2023 effectiveness question |
| 5 | Spatial test of the gas surge against data-centre siting (L11) | 3 | 1–2 weeks | The highest-value commercial question |
| 6 | Confirm the ATB 2025 release date (L4) | 2 | Minutes, if findable | Vintage alignment for Aug–Dec 2025 |
| 7 | EIA-860 match for completion status (L7) | 2 | 1 week | Converts completion-rate lower bounds to estimates |
| 8 | Withdrawal-to-resubmission matching (L8) | 2 | Days | Separates cancellation from process churn |

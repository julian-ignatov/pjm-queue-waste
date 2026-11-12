# Technical Research Appendix

**Companion to:** *What Moved the U.S. Interconnection Queue?* · 22 September 2026

Reproducibility, data grains, join keys, classification rules, ATB alignment, and every validation check run.

---

## A.1 Dataset inventory and grain

### A.1.1 Source files (not modified)

| File | Grain | Rows | Role |
|---|---|---|---|
| `Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx`, sheet `03. Complete Queue Data` | one interconnection request | 38,201 | Authoritative source for all queue analysis |
| `Confounding Variables Stage/ATBe{2019…2025}.csv` | ATB row: vintage × technology × techdetail × scenario × case × CRP × metric × forecast year | 290k – 1.16M each | Authoritative source for all cost expectations |

### A.1.2 Supplied pipeline outputs (audited, not modified)

| File | Grain | Rows | Audit verdict |
|---|---|---|---|
| `LBNL_raw.rds` | one request | 38,201 | **Defective** — `mw_2`, `mw_3` imported as logical (A.4.1) |
| `LBNL_national_clean.rds` | one request, 2019–2025 | 19,794 | Correct; matches independent rebuild |
| `LBNL_national_monthly.csv` | region × entity × month × technology group × original technology | — | Counts reconcile |
| `LBNL_region_monthly.csv` | region × month × technology group | 2,167 | Counts reconcile (Σ = 19,794) |
| `National_queue_outcomes.csv` | region × technology group × month | 2,167 | Identical grain; no ATB duplication |
| `National_model_foundation.csv` | region × technology group × month + month-start ATB | 2,167 | **No row multiplication** — 2,167 distinct region×tech×month keys, 2,167 rows |
| `National_ATB_monthly_region.csv` | region × technology group × month × exact ATB vintage | — | Contains duplicated activity by design; not used here |
| `ATB_combined_2019_2025.csv` | ATB vintage × technology | 28 | **Verified** — 47/47 overlapping values match (A.5.2) |
| `ATB_month_calendar.csv` | month | 84 | Month-start vintage assignment; verified logic (A.5.3) |
| `foundation_coverage.csv` | ATB vintage × technology group | 42 | Coverage audit; consistent with independent recomputation |
| `National_LBNL_ATB_project.csv` | one request + publication-date-aligned ATB | 19,794 | Project-level master; finer alignment than the monthly foundation |

### A.1.3 Products of this study (new)

| Path | Contents |
|---|---|
| `national_research/analysis/A01`–`A19*.R` | Independent audit scripts |
| `national_research/analysis/B00`–`B06*.R` | Exhibit-generation scripts |
| `national_research/analysis/output/` | Raw execution logs and the corrected re-import `LBNL_raw_fixed.rds` |
| `national_research/reports/figures/F01`–`F14*.png` | 14 exhibits |
| `national_research/reports/exhibits/E01`–`E20*.csv` | 20 machine-readable tables |

**No file in `national_research/` outside `analysis/` and `reports/` was created, modified or deleted.**

---

## A.2 Join keys and uniqueness

### A.2.1 Project identity

LBNL codebook, field `q_id`: *"queue position / ID number — Combine with `entity` to form a unique identifier across the full dataset."*

| Key | Distinct values in full workbook (38,201 rows) | Distinct values in 2019–2025 sample (19,794 rows) |
|---|---|---|
| `q_id` | 30,299 | — |
| `q_id + entity` | 38,066 | **19,794 (perfectly unique)** |
| `q_id + entity + q_date + type_clean + mw_1` | 38,069 | — |

135 `q_id + entity` pairs appear twice in the full workbook (270 rows). All are pre-2019 Southeast records — Duke (1997-04-01) and TVA (1997-12-01) — appearing once with and once without `county`/`state`. **None fall inside the research window**, so no deduplication was needed and none was applied.

**Key used throughout:** `q_id + entity`.

### A.2.2 Queue-to-ATB join

Two alignments exist in the supplied package and both were preserved:

| Alignment | Join key | Used for |
|---|---|---|
| **Month-start** | `month` → newest ATB vintage published on or before the first day of that month | `National_model_foundation.csv`; Figure 9 of this report |
| **Publication-date** | `request_date` → newest ATB vintage published on or before that exact date | `National_LBNL_ATB_project.csv` |

Both are **many-to-one** (many requests → one vintage). Neither multiplies rows. Verified: `National_model_foundation.csv` has 2,167 rows and 2,167 distinct `region × technology_group × month` keys.

**Future-information check.** The join filter is `publication_date <= request_date` (project level) or `publication_date <= first day of month` (monthly). A request can never be matched to a vintage published after it was filed. The 1,560 requests filed between 1 January 2019 and 22 July 2019 — before the first ATB publication date inside the window — carry no vintage and are excluded from all ATB analysis rather than being back-filled.

---

## A.3 Inclusion and exclusion decisions

| Decision | Rule | Records affected |
|---|---|---|
| Research window | `request_date` in [2019-01-01, 2025-12-31] | 19,794 retained of 38,201 |
| Missing request date | Excluded (cannot be placed in time) | 665 workbook records, all years; 330 Southeast, 149 ERCOT, 106 West, 48 PJM, 26 SPP, 6 MISO |
| Regions | All nine retained, none merged | — |
| Entities | All 55 retained | — |
| `project_type` | All retained (Generation, Surplus, Replacement, Upgrade, missing) | Generation 19,180; missing 475; Surplus 99; Replacement 21; Upgrade 19 |
| `q_status` | All retained (active, withdrawn, operational, suspended, unknown) | — |
| Negative `mw_1` | Set to **missing**, not zero; record retained | 3 (ERCOT solar, ERCOT wind, Southeast battery) |
| Zero `mw_1` | Retained as zero | 1 |
| Missing `mw_2` / `mw_3` | Treated as **missing**, never as zero | 3,508 of 4,350 hybrids lack `mw_2` |
| Deduplication | **None applied** | — |
| Zero-fill of months | **None applied** — no synthetic zero-request months created | — |

The no-zero-fill rule is essential. Creating zero rows for CAISO's 70 empty months would assert that no developer wanted to interconnect in California for six years, when the correct statement is that CAISO was not accepting applications.

---

## A.4 Data-quality findings

### A.4.1 The `mw_2` / `mw_3` import defect

`readxl` types a column from the first `guess_max` rows (default 1,000). The first 1,000 rows of `mw_2` and `mw_3` are empty, so both columns were typed as logical and every non-missing value was coerced to `TRUE`.

| Field | Pipeline import (`LBNL_raw.rds`) | Corrected re-import | Recovered |
|---|---|---|---|
| `mw_2` | logical; 1,096 `TRUE` | numeric; 1,096 values, min 1.0, median 150.0, max 2,107.4 | **238,195 MW** |
| `mw_3` | logical; 45 `TRUE` | numeric; 45 values, min 1.0, median 205.9, max 1,650.0 | **20,097 MW** |

Verification that nothing else differs: `mw_1` is numerically identical (`all.equal` TRUE) and `q_id` is identical between the two imports.

**Corrected import used here:** `read_excel(path, sheet = "03. Complete Queue Data", skip = 1, guess_max = 100000)`.

### A.4.2 Hybrid capacity availability

LBNL codebook, fields `mw_2` and `mw_3`: *"The full report includes imputed storage capacity for hybrid and co-located generators where `mw_2` and `mw_3` values are missing. Those imputed values are excluded from the data reported here."*

Workbook sheet `02. Data Sample by Region`, note 3: *"Capacity (GW) shown in these tables does not include estimates for missing hybrid storage capacity."*

Coverage by region and by year is in `exhibits/E14_hybrid_coverage.csv` and Figure 13.

### A.4.3 PJM request-date provenance

See report Section 4.6 and Findings Register F5. Evidence: `analysis/output/A15_pjm_probe.txt`.

### A.4.4 ATB 2025 publication date is not externally verified

The supplied pipeline sets the ATB 2025 publication date to **2026-09-02**, with `release_date_verified = TRUE` and `data_version_verified = FALSE`. Web sources consulted for this report still show the **2024** Electricity ATB as the live edition (page last updated 28 July 2026) and no announcement of a 2025 release could be located.

The claim could therefore not be confirmed or refuted. Its analytical consequence is bounded and is recorded in the Limitations register: if ATB 2025 was in fact published in mid-2025, then the five months August–December 2025 are assigned to vintage 2024 when they should be assigned to 2025. That affects vintage-aligned analysis only, not any composition finding.

The pipeline's own `data_version_verified = FALSE` flag on **all 28 ATB rows** is accurate and was not overridden.

---

## A.5 ATB extraction and vintage alignment

### A.5.1 Extraction specification

Every value in the authoritative panel is extracted at:

| Parameter | Value |
|---|---|
| Forecast year (`core_metric_variable`) | **2030** |
| Scenario | **Moderate** (2019 vintage: **Mid**) |
| Case (`core_metric_case`) | **R&D** |
| Cost-recovery period (`crpyears`) | **30** |

Representative configurations:

| Queue technology | ATB technology | `techdetail` / `display_name` by vintage |
|---|---|---|
| Solar | `UtilityPV` | 2019–2020: location-based (`KansasCity`); 2021–2025: `Class5` |
| Wind | `LandbasedWind` | 2019–2020: `LTRG4`; 2021–2025: `Class4` |
| Battery | 2019: `Battery`; 2020: `Battery`; 2021+: `Utility-Scale Battery Storage` | 2019: `*` (unspecified); 2020+: `4Hr Battery Storage` |
| Gas | 2019–2020: `NaturalGas`; 2021+: `NaturalGas_FE` | 2019–2022: `CCAvgCF`; 2023: display name `NG Combined Cycle (F-Frame)`; 2024–2025: `NG 2-on-1 Combined Cycle (F-Frame)` |

For the 2024 and 2025 vintages, which add a `tax_credit_case` column, the base row (`tax_credit_case` empty) is used.

### A.5.2 Independent verification result

A full independent re-extraction from the seven raw files was compared cell-by-cell against `ATB_combined_2019_2025.csv`:

| Comparison outcome | Count |
|---|---|
| **Match** (< 1×10⁻⁴ difference) | **47** |
| **Disagree** | **0** |
| Both missing | 25 |
| One missing (2019 scenario handling; the six values this study adds) | 12 |

Log: `analysis/output/A12_atb_panel.txt`.

### A.5.3 Month-start vintage calendar

| ATB vintage | Publication date used | Months it governs |
|---|---|---|
| — | — | 2019-01 … 2019-07 (7 months, no vintage) |
| 2019 | 2019-07-23 | 2019-08 … 2020-07 |
| 2020 | 2020-07-28 | 2020-08 … 2021-07 |
| 2021 | 2021-07-12 | 2021-08 … 2022-06 |
| 2022 | 2022-06-28 | 2022-07 … 2023-06 |
| 2023 | 2023-06-28 | 2023-07 … 2024-06 |
| 2024 | 2024-06-25 | 2024-07 … 2025-12 |
| 2025 | 2026-09-02 (unverified — A.4.4) | none inside the window |

Requests per governing vintage range from **2,430 to 4,024** — an inherently unbalanced design, which is one reason no regression is reported.

### A.5.4 Documented gap resolutions

Two gaps in the supplied panel were investigated. The authoritative panel was **not modified**; the resolutions below appear only in `exhibits/E08_atb_panel.csv` as a clearly labelled `CAPEX_ext` column with a `capex_source` provenance field.

| Gap | Supplied panel | Resolution | Basis |
|---|---|---|---|
| **2020 Wind CAPEX** | `NA` — "Unresolved: multiple resource CAPEX values" | **1,226.7177 $/kW** | ATB 2020 land-based wind publishes five distinct CAPEX values across ten LTRG resource classes. `LTRG4` is the direct analogue of the `Class4` configuration used from 2021, and is the mid-quality resource class. Value verified in `ATBe2020.csv`. Marked as a resolution made by this study. |
| **2023 Battery CAPEX** | `NA` — "CAPEX unavailable — do not substitute OCC" | **Left unresolved** | ATB 2023 publishes only `OCC` (1,203.85) and `Fixed O&M` for 4-hour utility-scale battery, under every scenario, case and CRP, while other technologies do have CAPEX. CAPEX ≈ OCC + grid-connection cost + construction-financing cost; the 2024 and 2025 vintages imply a CAPEX/OCC ratio of 1.116 and 1.133 respectively. Applying that ratio would give ≈1,348 $/kW, but this would be a constructed value, not a published one. **Not used anywhere in this report.** The supplied panel's refusal to substitute OCC was correct. |

### A.5.5 Cross-vintage comparability

| Break | Vintages affected | Nature | Handling |
|---|---|---|---|
| Solar CAPEX configuration-invariance | 2019 | ATB 2019 publishes one CAPEX (861.66) across all five PV locations; later vintages are resource-class specific | 2019 excluded from the CAPEX index (Figure 8) |
| Wind CAPEX configuration-invariance | 2019 | One CAPEX (1,252.31) across all ten LTRG classes | 2019 excluded from the CAPEX index |
| Wind resource taxonomy | 2019–2020 → 2021+ | `LTRG1…LTRG10` → `Class1…Class10` | LTRG4 ↔ Class4 mapping documented (A.5.4) |
| Solar resource taxonomy | 2019–2020 → 2021+ | City locations → resource classes | KansasCity ↔ Class5 mapping documented; CF and LCOE not compared across the break |
| Battery duration | 2019 | `techdetail = *`; duration genuinely unspecified | Flagged; 2019 battery CAPEX not used in the index |
| **Battery capacity factor definition** | 2020 → 2021 | **0.85 → 0.167.** 0.167 = 4 h ÷ 24 h, i.e. a cycling assumption; 0.85 is a round-trip-efficiency-like quantity. ATB 2025 adds a separate `Round-Trip Efficiency` parameter, confirming the two are different concepts | Battery CF is not used in any analysis |
| Gas configuration labelling | 2022, 2023, 2024 | `CCAvgCF` → blank `techdetail` with descriptive `display_name` → `NG 2-on-1 Combined Cycle (F-Frame)`; ATB 2024 introduces 1-on-1 vs 2-on-1 | F-frame combined cycle tracked throughout; the 2-on-1 variant selected from 2024 as the direct successor |
| **LCOE case restructuring** | 2022 → 2023 | From ATB 2023 the Market case carries IRA tax credits and the R&D case does not; before, the two were near-identical | **No cross-2022/2023 LCOE comparison is made.** Documented in Figure 10 and Findings Register F13 |
| Case renaming | 2024 → 2025 | `Market` replaced by `Exp`, which is not its successor (Exp and R&D CAPEX differ in 2025; Market and R&D CAPEX were identical in 2021/2023/2024); explicit `+ TC` variants added | 2025 Market/Exp point omitted from Figure 10 |
| Dollar year | throughout | Each vintage reports in its own dollar year | Disclosed in every ATB figure caption; no deflation applied, and nominal-basis comparisons are labelled as such |
| Grid-connection cost | 2023 → 2024 | ATB separates a grid-connection cost component from 2024 | Disclosed in Figure 8 caption |
| ATB 2022 wind carry-forward | 2021 → 2022 | ATB 2022 Class 4 land-based wind CAPEX, CF and LCOE are identical to ATB 2021 to 13 significant figures | Verified in the raw source as a genuine NREL carry-forward, not a pipeline error |

---

## A.6 Technology classification

### A.6.1 Rule

Six mutually exclusive groups, applied to LBNL's `type_clean` field, with **no reallocation of any record**:

```
tech6 = "Solar"            if type_clean == "Solar"
        "Wind"             if type_clean == "Wind"
        "Battery"          if type_clean == "Battery"
        "Gas"              if type_clean == "Gas"
        "Hybrid"           if type_2 is populated
        "Other Technology" otherwise
```

Evaluated in that order. `type_2` populated is LBNL's own definition of a hybrid / co-located project (codebook, field `type_2`).

| Group | 2019–2025 requests | Share |
|---|---|---|
| Solar | 7,175 | 36.2% |
| Battery | 5,155 | 26.0% |
| Hybrid | 4,350 | 22.0% |
| Wind | 1,263 | 6.4% |
| Gas | 946 | 4.8% |
| Other Technology | 905 | 4.6% |

This reproduces the supplied pipeline's `technology_group` exactly, with one clarification: the pipeline detected hybrids via `grepl("+", type_clean, fixed = TRUE)`; this study uses `!is.na(type_2)`. The two agree on all 19,794 records.

### A.6.2 Hybrid composition

| `type_clean` | Requests | Share of hybrids |
|---|---|---|
| Solar+Battery | 3,946 | 90.7% |
| Wind+Battery | 106 | 2.4% |
| Other+Battery | 82 | 1.9% |
| Solar+Wind+Battery | 72 | 1.7% |
| Gas+Battery | 31 | 0.7% |
| all others | 113 | 2.6% |

### A.6.3 Why hybrids are not split

Splitting a Solar+Battery request into a solar MW and a battery MW requires `mw_2`, which is present for **19.4% of hybrids** and, critically, **0% in seven of nine regions** (A.4.2). Splitting on the available subset would produce a component series that is 99.8% CAISO-sourced.

A count-based split (assigning half a request to each component) was considered and rejected: it would create fractional requests, would not reflect capacity, and would contradict the instruction not to merge hybrids without a documented component-level methodology.

**Consequence carried through every exhibit:** the Hybrid class is reported in its own right, its `mw_1` figure is labelled as first-component-only, and storage participation is reported as a *count* statistic ("share of requests containing a battery component"), never as a capacity statistic.

---

## A.7 Statistical methods

### A.7.1 What was used

| Method | Where | Justification |
|---|---|---|
| Counts and shares | Throughout | The primary evidence. Every claim reducible to arithmetic on the source file. |
| Herfindahl concentration index over monthly counts, reported as its inverse (effective filing months) | Figure 2, `E02` | A single interpretable number for "how batched is this market's intake". 12 = uniform across the year, 1 = one month. |
| Pearson and Spearman correlation | Figure 9, `E10`, `E16` | Descriptive association only. Both reported, because with n = 5–6 rank and linear correlation can diverge materially. |
| Median rather than mean for request size | Figure 12, `E13` | Within the 2019-2025 sample the MW distribution is heavily right-skewed (mean 188 MW, median 130 MW, max 3,526 MW). |
| Cohort status shares | Figure 11, `E12` | Conditioning on request year controls for time in queue. Reported both pooled (2019–2022) and by single cohort year to demonstrate the ranking is not a pooling artefact. |
| Index to a common base year | Figures 8 and 14 | Permits comparison of series with different levels on **one axis**. No dual-axis chart appears anywhere in this report. |

### A.7.2 What was deliberately not used, and why

**No regression is reported.** A panel regression of request counts on ATB CAPEX with region and technology fixed effects would execute and produce coefficients with standard errors. Those coefficients would be uninterpretable:

1. ATB varies **only over time** — the same vintage applies to every region in a given month. Adding any time effect makes the ATB coefficient not identified. Omitting time effects makes it absorb the national trend.
2. The dependent variable's time variation is dominated by administrative window timing (Figure 1), which is correlated with calendar time and uncorrelated with cost.
3. The cost shock is **common across technologies**: all four rose 50–72% together after 2022 (Figure 8).
4. Six annual ATB observations per technology.

The prior ERCOT stages reached the structurally identical conclusion about a different variable: *"`total_capacity_mw` is not measuring capacity. It has R² = 0.967 against a linear time trend… The sign of the renewable-penetration effect is not identified in this dataset."*

**No p-values are reported anywhere in this study.** At n = 4–7 a p-value is a statement about a null distribution that the data cannot inform. Reporting one would manufacture significance.

**No forecast or predictive claim is made.** The one candidate leading indicator was constructed, tested and reported as **failing** (A.8.4).

---

## A.8 Sensitivity checks and validation

### A.8.1 Reconciliation against the publisher

`exhibits/E18_reconciliation.csv`. Counts match LBNL's published annual totals in all seven years with zero difference. Capacity computed as `mw_1 + mw_2 + mw_3` matches published GW to within **0.08 GW** in every year — the residual is 0.000 GW in four years and at most 0.075 GW in the others.

### A.8.2 Coverage sensitivity of the volume trend

The national annual request count was recomputed on four populations (`exhibits/E15_coverage_adjusted_totals.csv`, Figure 14):

| Population | 2019 | 2023 | 2025 | Peak year |
|---|---|---|---|---|
| All nine regions | 2,329 | 3,400 | 2,323 | 2022 |
| Excluding documented closed region-years | 2,329 | 3,367 | 1,918 | 2022 |
| Four never-closed regions | 953 | 2,343 | 1,466 | 2023 |
| ERCOT only | 245 | 470 | 387 | **2024** |

The 2023 peak and post-2023 decline survive the correction; the peak *year* shifts to 2024 when restricted to the one market with no window. This is reported as a partial, not a total, administrative explanation.

### A.8.3 Coverage sensitivity of the composition finding

The central composition claim was tested on progressively cleaner populations:

| Population | Solar share 2019 → 2025 | Storage-inclusive share 2019 → peak |
|---|---|---|
| All nine regions | 52.2% → 27.6% | 32.0% → 58.5% (2023) |
| ERCOT, SPP, Southeast, West | 49.2% → 17.3% | 30.5% → 56.3% (2022) |
| ERCOT only | 48.2% → 17.6% | 15.9% → 69.2% (2024) |

Direction and rough magnitude are stable across all three. The **peak year** for storage is not: 2023 nationally, 2024 in ERCOT. Reported as such.

### A.8.4 Leading-indicator validation (failed)

`exhibits/E16_ercot_lead_test.csv`. ERCOT technology share in year *t* against the always-open regions' share in year *t* (n = 7) and *t+1* (n = 6). The lagged correlation exceeds the contemporaneous one for **one of six technologies**; for gas it collapses from 0.79 to 0.19. **The indicator is reported as not validated.**

### A.8.5 Technology-classification robustness

The two possible hybrid detection rules — `grepl("+", type_clean, fixed = TRUE)` (the pipeline's) and `!is.na(type_2)` (this study's) — agree on all 19,794 records. No classification sensitivity exists.

### A.8.6 Correlation-measure robustness

Both Pearson and Spearman are reported for every correlation in `E10`. The gas result is the one that matters and it is positive under both (+0.81 Pearson, +0.49 Spearman) — i.e. wrong-signed for a cost story under either measure.

### A.8.7 Attrition robustness

Completion rates are reported pooled over the 2019–2022 cohorts and separately by single cohort year (`exhibits/E12_attrition_by_cohort.csv`). The technology ranking — gas highest, hybrid lowest — holds in each individual cohort year, so it is not driven by pooling cohorts of different maturity.

---

## A.9 Reproduction

Environment: R 4.4.3 on Windows 11. Packages: `dplyr`, `tidyr`, `lubridate`, `readxl`, `data.table`, `ggplot2`, `scales`, `ggrepel`, `ragg`.

Run from `research/national/`:

```
Rscript analysis/A02_reimport_check.R   # creates analysis/output/LBNL_raw_fixed.rds - run first
Rscript analysis/A11_atb_break.R        # creates analysis/output/atb_case_comparison.csv
Rscript analysis/B01_windows_fig.R
Rscript analysis/B02_tech_fig.R
Rscript analysis/B03_storage_region.R
Rscript analysis/B04_atb.R
Rscript analysis/B05_attrition.R
Rscript analysis/B06_decomp.R
```

Audit scripts `A01`, `A03`–`A10`, `A12`–`A19` are independent and may be run in any order after `A02`. All write their console output to `analysis/output/`.

### A.9.1 Chart specification

Exhibits follow the project's data-visualisation standard: one axis per chart (no dual-axis chart appears anywhere), categorical hues assigned by entity in a fixed order and never cycled, direct labels on selected series rather than on every point, recessive grid and axes, and a numeric table published alongside every figure in `exhibits/`.

The categorical palette is the documented reference palette in its validated adjacent-pair order — Battery `#2a78d6`, Gas `#eb6834`, Wind `#1baf7a`, Solar `#eda100`, Hybrid `#e87ba4` — with a neutral `#8c8c85` for "Other Technology". **The palette validator could not be executed** (no Node.js runtime on this machine), so the palette is used exactly as documented rather than re-derived, and every figure ships with the numeric table that the relief rule requires for the three light-mode slots below 3:1 contrast.

---

## A.10 Discrepancies between the supplied summaries and the underlying files

| Prior statement | Status after audit |
|---|---|
| "19,794 LBNL project records from 2019–2025" | **Confirmed**, and reconciles exactly with LBNL's published annual totals |
| "Nine LBNL geographic region categories" | **Confirmed**; but West and Southeast are non-ISO aggregates of 35 and 12 balancing authorities and are not comparable to the seven ISOs |
| "Seven ATB vintages covering 2019–2025" | **Confirmed**; but the 2025 vintage governs **zero months** inside the queue window under the pipeline's own publication calendar |
| "28 technology-vintage combinations in the combined ATB panel" | **Confirmed** (4 technologies × 7 vintages); 26 of 28 have CAPEX, 12 have LCOE, 17 have CF |
| "2,167 observed region × technology × month combinations" | **Confirmed**, and verified to contain no duplicated rows |
| "The project-level master preserves original technology classifications and identifies hybrid projects" | **Confirmed** |
| "The monthly foundation uses the ATB vintage available at the start of each month; the project-level master retains finer publication-date alignment" | **Confirmed** |
| "The 2020 Wind CAPEX was left unresolved because resource groups have different values" | **Confirmed.** Resolved here as LTRG4 = 1,226.7177, documented as a study-level extension only |
| "The 2023 Battery CAPEX is unavailable in the existing representative panel" | **Confirmed and correct.** ATB 2023 publishes no CAPEX for battery storage under any scenario, case or CRP |
| "The 2019 Battery duration is not explicitly identified" | **Confirmed.** `techdetail` is literally `*` |
| "Some historical Solar and Wind configurations are structurally different from later ATB configurations" | **Confirmed and quantified.** ATB 2019 publishes a single CAPEX across all resource classes and locations for both technologies |
| "Hybrid projects do not yet have defensible component-level ATB economics" | **Confirmed**, and this study finds the underlying obstacle is worse than stated: component *capacity* is unavailable for 80.6% of hybrids and 0% of hybrids in seven of nine regions |
| "Source-file version certification remains incomplete" | **Confirmed.** `data_version_verified = FALSE` on all 28 rows is accurate. The ATB 2025 publication date of 2026-09-02 could not be externally confirmed (A.4.4) |
| `LBNL_raw.rds` is a faithful copy of the source workbook | **Refuted.** `mw_2` and `mw_3` are stored as logical vectors; 258,292 MW of reported hybrid component capacity is lost at the import step (A.4.1) |
| "CAISO filing activity concentrated in April 2023, with very few or no subsequent dated requests" | **Confirmed and explained.** CAISO's Cluster 15 window ran 3–17 April 2023; Cluster 16 was postponed with FERC's acceptance on 29 March 2024 and opens 1–15 October 2026 |
| "PJM showing extremely low 2024 request counts" | **Confirmed and explained**, plus a further finding: the 388 PJM records dated **2025** are not new applications (A.4.3) |
| "MISO exhibiting large filing concentrations in particular months" | **Confirmed and explained.** September 2022 (852 requests) and April 2024 (544) are cycle windows; the April 2024 window is the deferred 2023 cycle |
| "NYISO showing substantial filing concentration during 2024" | **Confirmed and explained.** Transition-cluster window 1 August – 14 October 2024 |
| "ISO-NE showing unusually sparse 2025 activity" | **Confirmed and explained.** Order 2023 compliance tariff effective 3 May 2025; next new-request window expected October–November 2026 |

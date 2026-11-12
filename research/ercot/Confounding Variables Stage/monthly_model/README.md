# monthly_model — canonical ERCOT technology × month panel

**Status:** data construction only. No regressions, p-values or model choices. Not committed.

Build: `Rscript monthly_model/scripts/build_technology_month_panel.R` (R 4.4; data.table, readxl, nanoparquet).
Outputs: `data/ercot_technology_month_panel.csv`, `data/ercot_technology_month_panel.parquet`, `data/atb_release_dates.csv`, `diagnostics/*`.

## 1. Source files (read-only; none modified)

| Role | File | Used for |
|---|---|---|
| Authoritative project-level queue source | `Stage 1/RawData/LBNL_Ix_Queue_Data_File_thru2025.xlsx`, sheet `03. Complete Queue Data` (38,201 rows; 3,757 ERCOT) | monthly aggregation from `q_date` |
| Existing monthly merged source | `Stage 2.5/rawdata/ERCOT_stage1_queue_merged_monthly.csv` | monthly market variables; reference monthly queue series |
| Existing quarterly source | `Stage 2.5/rawdata/ERCOT_stage1_queue_merged_quarterly.csv` | quarterly reconciliation target |
| ATB technology × vintage panel | `Confounding Variables Stage/atb_insight/data/ATB_ERCOT_annual_merged.csv` | ATB expectation variables |
| Annual targets | `Confounding Variables Stage/atb_insight/data/ERCOT_queue_annual.csv` (= report Table 9.1) | annual reconciliation |

No script in the repository previously documented how the quarterly/monthly queue files were built from the LBNL workbook. The mapping below was recovered by testing candidate conventions against the existing monthly file; the chosen one reproduces it exactly (max |diff| = 0.000000 MW in all 336 technology-months).

## 2. Row definition

One row per `technology` ∈ {Solar, Wind, Battery, Gas} × calendar month, 2019-01 … 2025-12: **336 rows = 4 × 84 months**, explicit zero rows included (47 technology-months have zero entries: Battery 7, Gas 18, Solar 0, Wind 22).

## 3. Date definition

- Timing variable: LBNL `q_date` = "interconnection request date (date project entered queue)" (LBNL codebook). It is **not** `prop_date` (proposed COD), `on_date` (operational), `wd_date` (withdrawal) or `ia_date`. Queue entry is therefore measured at the request date.
- ERCOT `q_date` values are true daily dates (entries spread across all days of the month; e.g. last dates 2025-12-17, 2025-12-23), so monthly aggregation is direct — nothing is inferred from quarterly totals.
- 149 ERCOT rows have no `q_date` (and no `q_year`); they cannot be placed in time and are excluded (listed in `diagnostics/undated_ercot_rows.csv`; mostly pre-2019 "operational"/"withdrawn" projects, e.g. Solar 22 withdrawn / 2,641 MW, Battery 23 active / 228 MW). This matches the existing files, which also exclude them.
- Fields: `year`, `month`, `year_month` (YYYY-MM), `quarter` (YYYY-Qn), `month_index` (2019-01 = 1 … 2025-12 = 84), `month_start`, `month_end`.

## 4. Technology mapping (existing project convention, preserved)

`technology = type_clean` for standalone `type_clean` ∈ {Solar, Wind, Battery, Gas}; capacity = `mw_1`; **all** `q_status` values (active, withdrawn, suspended, operational) and all `project_type` values (Generation and blank) are counted as new entries — i.e. the series measures gross request flow, not surviving projects.

**Hybrids.** LBNL codes co-located projects as `type_clean = "Solar+Battery"` / `"Wind+Battery"` with `mw_1` = generation MW and `mw_2` (storage MW) *not reported* for ERCOT (all 516 Solar+Battery rows have `mw_2` missing; LBNL notes imputed storage MW is excluded from the public file). The existing convention **excludes hybrids entirely** from all four technology series and from the four-technology denominators. This panel preserves that convention and adds memo columns (`memo_hybrid_projects_excluded`, `memo_hybrid_mw1_excluded`, on the Solar and Wind rows) so the excluded volume is visible. Other `type_clean` values (Other, Oil, Coal, Nuclear, Hydrogen; 216 rows 2019–25) are outside the four-technology universe, as before.

Excluded hybrid volume (mw_1 = solar/wind portion only):

| Year | Standalone Solar MW | Excluded Solar+Battery mw_1 | Hybrid projects | Standalone Wind MW | Excluded Wind+Battery mw_1 |
|---|---|---|---|---|---|
| 2019 | 24,668 | 5,260 | 23 | 5,382 | 0 |
| 2020 | 19,994 | 7,485 | 24 | 1,157 | 0 |
| 2021 | 19,171 | 11,473 | 58 | 2,050 | 135 |
| 2022 | 20,291 | 15,097 | 78 | 2,935 | 0 |
| 2023 | 17,603 | 20,312 | 98 | 11,059 | 301 |
| 2024 | 18,785 | 26,445 | 125 | 11,027 | 2,477 |
| 2025 | 19,220 | 25,227 | 110 | 13,204 | 799 |

This is the single largest methodological caveat in the panel (see §9).

## 5. Aggregation logic

Per technology-month: `new_project_count` = number of rows; `new_mw` = Σ `mw_1`; `avg_project_mw`, `median_project_mw`, `min_project_mw`, `max_project_mw` over those rows (NA when count = 0). Per month: `total_fourtech_mw`, `total_fourtech_projects` = sums over the four technologies (repeated on each technology row); `queue_share_mw` = `new_mw / total_fourtech_mw`; `queue_share_projects` = `new_project_count / total_fourtech_projects` (NA only if the monthly denominator is 0 — never occurs in 2019–2025).

## 6. Market variables (monthly, from the existing merged monthly source)

`avg_dam_price`, `henry_hub_price`, `firm_headroom_gw`, `peak_load_mw`, `avg_load_mw`, `installed_gas_mw`, `installed_solar_mw`, `installed_wind_mw`, `installed_storage_mw` — attached at monthly frequency (no missing months). Lags/logs/residuals from the earlier stage are not carried; they are model choices.

## 7. ATB availability convention (step function on public release date)

ATB values are annual. They are attached as a **step function of the vintage publicly available on the first day of the month** — a vintage released mid-month applies from the following month, so every queue-entry decision in a month post-dates the release. Repeating a value across months does not create new ATB observations: `atb_obs_flag` (= `atb_new_vintage_month`) marks the one true observation per technology × vintage block (7 per technology at most); `months_since_atb_release` and `atb_release_in_month` are provided for alternative conventions.

| Vintage | Release date used | Source | First month available |
|---|---|---|---|
| 2019 | 2019-07-24 | OSTI 1544562 dataset publication date | 2019-08 |
| 2020 | 2020-07-28 | OSTI 1644189 | 2020-08 |
| 2021 | 2021-07-12 | OSTI 1807473 / OEDI 4129 | 2021-08 |
| 2022 | 2022-06-01 | OSTI 1871952 / OEDI 5716 | 2022-06 |
| 2023 | 2023-06-09 | OSTI 1987306 / OEDI 5865 (launch webinar 2023-07-24) | 2023-07 |
| 2024 | 2024-06-24 | OSTI 2377191 / OEDI 6006 (webinar 2024-07-23) | 2024-07 |
| 2025 | **2025-08-01 (assumed)** | NREL 2025 ATB states assumptions "as of July 10, 2025"; exact posting date not verified | 2025-08 |

Notes: (i) 2023 dataset posting (June 9) precedes the launch webinar (July 24); the panel uses the posting date. Under the webinar convention only 2023-07 would change (to vintage 2022). (ii) The 2025 date is an assumption; only 2025-08/09 rows could change if the true posting date was in Aug/Sep 2025. (iii) NREL's 2025 "Changes" page confirms the 2025 dollar year is 2023 USD (2022→2023, +4.1%), which verifies the `capex_2030_real` deflation that the ATB report had flagged as assumed. (iv) NREL's 2025 financial-cases page defines the 2025 "R&D + TC" case as the successor of the 2024 "Markets and Policies" case and "Exp" as "Expanded cost drivers" (new in 2025) — consistent with the policy-case mapping used upstream. (v) Months before 2019-08 carry no ATB (2018 vintage not in the project).

ATB columns (all from `ATB_ERCOT_annual_merged.csv`, 2030 horizon, Moderate, 30-yr CRP, R&D baseline unless named policy): `atb_vintage_available`, `atb_release_date`, `capex_2030_nominal`, `capex_2030_real` (2023 USD, CPI-U), `occ_2030_nominal`, `lcoe_2030_rd`, `lcoe_2030_policy`, `fom_2030`, `capacity_factor_2030`, `fcr_2030`, `real_wacc_2030`, `tax_credit_wedge` ($/MWh), `tax_credit_wedge_pct`, `capex_rel_gas`, `capex_rel_median`, `capex_rank`, `lcoe_rel_solar_wind_rd`, `lcoe_rel_solar_wind_policy`, `capex_per_mwh_yr`, `capex_revision_pct`, `capex_revision_real_pct`, `lcoe_revision_pct`, `capex_revision_gap_years`, `lcoe_revision_gap_years`, `capex_slope_2030_2040_pct`, `lcoe_slope_2030_2040_pct`, `atb_policy_case`, `atb_dollar_year`.

## 8. Missing-value conventions (structural missingness preserved, nothing imputed)

| Case | Rows | Handling |
|---|---|---|
| Solar/Wind before the 2021 vintage (location/LTRG resource systems) | 2019-01 … 2021-07 (31 months × 2) | all ATB columns NA (62 rows) |
| Battery vintage 2023 (OCC only) | Battery 2023-07 … 2024-06 | `capex_2030_nominal/real` NA, `occ_2030_nominal` present; relative-CAPEX measures NA; revision with 2-year gap flagged by `capex_revision_gap_years = 2` in the 2024 block |
| Battery LCOE / CF | all Battery rows | NA (no valid storage LCOE; 0.167 "CF" is a duration artefact) |
| Gas LCOE | Gas vintages ≥ 2021 | NA (published only in 2019–2020 ATB) |
| Gas FCR, CF | Gas vintages ≥ 2021 | NA |
| Tax-credit wedge, relative LCOE | Gas, Battery | NA |
| Pre-2019-08 months | all technologies | all ATB columns NA |
| Zero-entry months | 47 rows | counts/MW = 0; avg/median/min/max NA; shares = 0 |

## 9. Validation results (`diagnostics/build_log.txt`, `reconciliation_*.csv`)

1. Monthly vs existing monthly file: max |diff| = 0.000000 MW (336 technology-months).
2. Monthly → quarterly vs `ERCOT_stage1_queue_merged_quarterly.csv`: max |diff| = 0.000000 MW (112 technology-quarters).
3. Monthly → annual vs `ERCOT_queue_annual.csv` / Table 9.1: max |diff| = 0 MW, 0 share; 2019 Solar = 70.8%, 2023 Battery = 52.7%, 2025 Gas = 28.6% reproduced.
4. All shares within [0, 1].
5. Monthly MW and project shares sum to 1 in every month (max deviation 2e-16); no month has zero four-tech MW.
6. Duplicate `q_id`: 0 among dated ERCOT rows; 0 exact duplicate records; no missing/"not assigned" ids.
7. Re-filings: LBNL carries one row per ERCOT INR; a re-filed project receives a new INR and therefore appears as a new entry. Heuristics: 7 project-name groups with two INRs (e.g. Point Mountain Solar 2019-08 and 2022-07), and 46 POI + type + mw_1 groups with >1 INR (44 within 730 days, several with identical dates — plausibly multi-unit phases rather than amendments). Not deduplicated (preserves the existing convention and the annual targets); listed in `diagnostics/possible_refilings_*.csv`.

Diagnostics: `coverage.csv` (336 rows × 61 columns, 2019-01…2025-12, 84 months, 84 rows per technology), `summary_by_technology.csv` (mean monthly entries: Battery 10.2 projects / 1,854 MW; Solar 7.5 / 1,663; Gas 1.7 / 648; Wind 1.9 / 557), `type_clean_by_year.csv`, `undated_ercot_rows.csv`.

## 10. Unresolved data-quality and methodological issues (for review before modeling)

1. **Hybrid exclusion.** Solar+Battery requests (516 projects, 111 GW of solar-side MW, 2019–25) are excluded from Solar, from Battery and from the denominators, and since 2023 they exceed standalone Solar entries. The storage side of hybrids is not even observable (`mw_2` missing). Any conclusion about "Solar share" or "Battery share" is conditional on this convention. Alternatives (count hybrid `mw_1` as Solar; add a fifth "Hybrid" category) would change the annual targets and therefore the earlier ATB report — a decision for the user, not made here.
2. **Gross vs net entries.** Withdrawn/suspended projects are counted at entry (correct for a "what developers proposed" measure) but the data are end-2025 snapshots; LBNL revisions can add late-reported INRs, so 2025-Q4 may be revised in future editions.
3. **Possible re-filings** (item 7 above) — small, undeduplicated.
4. **ATB 2025 release date assumed** (2025-08-01) and 2023 posting-vs-webinar ambiguity (affects at most 2023-07 and 2025-08/09).
5. **Low monthly counts for Gas and Wind** (median 1–2 projects/month; 18 and 22 zero months): monthly shares for these technologies are lumpy and dominated by single large projects (max single-month Gas 5,749 MW).
6. **Market variables** are calendar-month means from the earlier stage; no new validation of their construction was done here.

## 11. Readiness

The outcome side of the panel is ready for monthly econometric work (exact reconciliation, true entry dates, explicit zeros). The ATB side is ready **as a step function with 7 true observations per technology at most** — any specification must respect that (e.g., cluster/aggregate by vintage block, use `atb_obs_flag`, or treat ATB terms as annual regressors), and must resolve the hybrid convention (issue 1) before interpreting Solar or Battery shares.

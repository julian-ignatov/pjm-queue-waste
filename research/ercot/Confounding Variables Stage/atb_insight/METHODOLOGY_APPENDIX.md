# Methodology Appendix — Derived Variables, Exclusions and Reproduction

Companion to `REPORT_ATB_ERCOT_queue_composition.md`.

## A. Reproduction

Run from any working directory with R ≥ 4.4 (data.table, dplyr, tidyr, ggplot2, patchwork, scales):

```
Rscript scripts/01_build_rich_atb.R      # ATB_ercot_full.csv -> data/ATB_rich_long.csv, data/atb_dollar_years.csv
Rscript scripts/02_build_panels.R        # -> data/ATB_case_panel_2030_2035_2040.csv, ATB_annual_baseline_panel.csv,
                                         #    ERCOT_queue_quarterly_long.csv, ERCOT_queue_annual.csv,
                                         #    ERCOT_queue_release_aligned.csv, ATB_ERCOT_annual_merged.csv
Rscript scripts/02b_analysis_tables.R    # -> tables/T_*.csv and figure inputs in data/
Rscript scripts/03_figures.R             # -> figures/F01..F11
```

Inputs: `../research_outputs/ATB_ercot_full.csv`, `../../Stage 2.5/rawdata/ERCOT_stage1_queue_merged_quarterly.csv`.

## B. Selection rules applied to the ATB

| Rule | Value |
|---|---|
| Representative configurations | Gas: `CCAvgCF` (2019–22), `techdetail2 == "F-Frame CC"` (2023), `NG 2-on-1 Combined Cycle (F-Frame)` (2024–25). Solar: `Class5` (2021–25). Wind: `Class4` (2021–25). Battery: `*` (2019, single 4-h configuration), `4Hr Battery Storage` (2020–25) |
| Pre-break context rows (never analysed) | Solar `KansasCity`, Wind `LTRG4`, 2019–2020; carried in `ATB_rich_long.csv` with `comparability = "pre-break context only"` and filtered out of every panel |
| Financing rows | `techdetail == "*"`, parameters: WACC Real, WACC Nominal, Debt Fraction, Calculated Interest Rate Real, Calculated Rate of Return on Equity Real, Interest Rate Nominal, Rate of Return on Equity Nominal, Inflation Rate, Tax Rate, FCR, CRF |
| Scenario | `Moderate`; for the 2019 vintage `Mid` is mapped to `Moderate` (2019 labels cost metrics Mid/Low/High/Constant and O&M metrics Moderate/Advanced/Conservative) |
| CRP | `30` where the metric is CRP-specific, `*` otherwise; values averaged over any residual duplicates (none differ) |
| Financial cases | `R&D` = primary baseline in every vintage. Policy case = `Market` (2019–24), `R&D + TC` (2025). `Exp` and `Exp + TC` (2025) are retained in `ATB_case_panel_2030_2035_2040.csv` but not used |
| Forecast years | 2030 (primary), 2035, 2040; 2025–2050 for term-structure curves |

## C. Dollar years and deflator

| ATB vintage | Dollar year | Source | CPI-U | Factor to 2023$ |
|---|---|---|---|---|
| 2019 | 2017 | ATB documentation | 245.120 | 1.243 |
| 2020 | 2018 | ATB documentation | 251.107 | 1.213 |
| 2021 | 2019 | ATB documentation | 255.657 | 1.192 |
| 2022 | 2020 | ATB documentation (2023 ATB states the 2020→2021 update) | 258.811 | 1.177 |
| 2023 | 2021 | ATB 2023 documentation | 270.970 | 1.124 |
| 2024 | 2022 | ATB 2024 documentation (CPI-U used for conversion) | 292.655 | 1.041 |
| 2025 | 2023 | **Assumed by pattern; not verified** | 304.702 | 1.000 |

CPI-U annual averages (BLS). Variables with suffix `_2023usd` are nominal × factor.

## D. Derived variables (all in `data/ATB_ERCOT_annual_merged.csv` unless stated)

| Variable | Definition | Notes |
|---|---|---|
| `rev_X`, `revpct_X`, `gap_X` | X(v) − X(v′), X(v)/X(v′) − 1, v − v′ where v′ is the most recent earlier vintage with a non-missing X | `gap_X = 2` flags a two-vintage change (Battery CAPEX 2024); `revpct_CAPEX_1yr`, `revpct_LCOE_1yr` are NA when gap ≠ 1 |
| `lcoe_no_credit` | (FCR × CAPEX + FOM) / (CF × 8760) × 1000 | Solar/Wind only; reproduces published R&D LCOE within $0.05/MWh |
| `credit_term` | LCOE − lcoe_no_credit | ≈0 in R&D; the $/MWh tax-credit term in Market/+TC cases |
| `LCOE_policy`, `FCR_policy`, `WACC_real_policy`, `CAPEX_policy`, `credit_term_policy` | Same-vintage values from the policy case | Never chained across vintages as a level series |
| `tc_wedge`, `tc_wedge_pct` | LCOE_policy − LCOE; ÷ LCOE | "Policy wedge" |
| `wacc_wedge` | WACC_real_policy − WACC_real | |
| Policy-wedge decomposition (`tables/T_policy_wedge_decomposition.csv`) | wacc_effect = (FCR_policy − FCR) × CAPEX_policy /(CF × 8760) × 1000; capex_diff_effect = FCR × (CAPEX_policy − CAPEX)/(CF × 8760) × 1000; credit_term as above | Sums to the wedge up to rounding |
| `dln_LCOE`, `dln_CAPEX_contrib`, `dln_FCR_contrib`, `dln_FOM_contrib`, `dln_CF_contrib`, `dln_resid` | Exact log decomposition: dln LCOE = s·dln FCR + s·dln CAPEX + (1−s)·dln FOM − dln CF + resid, s = average share of FCR·CAPEX in FCR·CAPEX + FOM over the two vintages (log-mean approximation) | Solar/Wind, R&D; residual ≤ 0.3 log points |
| `capex_per_mwh_yr` | CAPEX / (CF × 8760) × 1000 | $ per MWh of expected annual output; Solar/Wind only |
| `occ_share_of_capex` | OCC / CAPEX | 2023+ |
| `capex_rel_gas`, `capex_rel_gas_2023usd` | CAPEX / Gas CAPEX in the same vintage | |
| `capex_rel_median`, `capex_rel_median_gen` | CAPEX / median CAPEX across technologies in the vintage (all four; generation only) | |
| `capex_rank` | Rank of CAPEX within vintage (1 = cheapest $/kW) | |
| `lcoe_rel_solar_wind`, `lcoe_policy_rel_solar_wind` | LCOE / mean(Solar, Wind LCOE) in the vintage | |
| `z_CAPEX`, `z_LCOE`, `z_rev_CAPEX`, `z_capex_rel_gas` | Within-technology standardisation over comparable vintages | |
| `rev_capex_rel_*`, `rev_lcoe_rel_*`, `rev_capex_rank` | First differences of the relative measures | |
| `CAPEX_2035`, `CAPEX_2040`, `LCOE_2035`, `LCOE_2040` | R&D, Moderate values at those horizons | |
| `capex_slope_2030_2040`, `capex_slope_pct`, `lcoe_slope_*` | 2040 − 2030 level; ÷ 2030 level | Term-structure slope |
| `gas_fixed_cost_mwh` | (FCR × CAPEX + FOM)/(0.55 × 8760) × 1000 + VOM | Gas only; FCR only published 2019/2020/2024 so mostly NA; not used in the report |
| Financing exposure (`tables/T_financing_exposure.csv`) | LCOE with 2023 FCR and 2022 costs ÷ LCOE with 2022 FCR and 2022 costs − 1. Gas: FCR_v = CRF(WACC_v, 30) × 1.071 (2020 FCR/CRF), 55% CF, heat rate 6.238 (ATB 2023, 2030), $3.50/MMBtu | Solar/Wind exact; Gas constructed |
| Scenario spread (`tables/T_scenario_dispersion.csv`) | (Conservative − Advanced)/Moderate | R&D case |
| Solar/Wind pair (`data/solar_wind_pair.csv`) | lcoe_ratio_rd, lcoe_ratio_policy, capex_ratio, capex_mwh_ratio (Solar ÷ Wind); wind_share_pair_* = Wind MW/(Wind + Solar MW) | |

### Queue variables (`data/ERCOT_queue_*.csv`)

| Variable | Definition |
|---|---|
| `queue_mw` | New ERCOT queue entries (MW) by technology and quarter (LBNL) |
| `share` | queue_mw / four-technology total, per quarter |
| `share_mw_weighted` (annual) | Σ queue_mw / Σ total over the calendar year (primary) |
| `share_mean_q` | Mean of quarterly shares (alternative, as in the earlier package) |
| `release_vintage` | ATB vintage whose post-release window the quarter falls in: Q3–Q4 of year v and Q1–Q2 of v+1 → v |
| `share_rel`, `share_rel_prev`, `d_share_rel_window` | Share in the release window of vintage v; the window before it; difference |
| `share_t`, `share_t1`, `d_share_t`, `d_share_t1` | Calendar-year share in v, in v+1, and their year-on-year changes |
| `dlog_mw_t1`, `dlog_mw_rel` | Log change in MW (calendar t+1 vs t; release window vs previous) |

## E. Exclusions and non-comparabilities honoured

1. Solar/Wind 2019–2020 excluded from all quantitative analysis.
2. Battery 2023 CAPEX does not exist and is not imputed; the OCC series (2023–25) and the two CAPEX segments are reported as three separate series.
3. OCC, CFC, GCC and CAPEX are never mixed; revisions are computed metric-by-metric.
4. Gas LCOE (2021+), Gas CF (2021+), Fuel (2021+) do not exist in the extract; no Gas LCOE is used beyond the 2019–2020 published values (Table 5.1 footnote) and the Section 8.3 construction.
5. Gas FOM 2020→2021 (+112%) is a definitional break and is not interpreted.
6. Battery "CF" (0.167) is set to NA; no Battery LCOE or $/MWh metric is constructed.
7. Market vs R&D differences are compared only within a vintage; the policy case is never chained as a level across vintages.
8. Financing variables are never entered jointly; FCR is the single summary of financing cost in decompositions.
9. Quarterly ATB values are never used as independent observations; all correlations use annual technology × vintage units with n reported.
10. Multivariate regressions were not estimated (n ≤ 7 per technology). The only regression run (Gas share on CAPEX and headroom, n = 6) is reported nowhere as evidence.
11. Two-vintage changes (Battery CAPEX 2022→2024) are labelled with `gap = 2` and excluded from one-year revision statistics.
12. The 2025 `Exp` cases are not used (meaning not verifiable; empirically a Solar cost path ~4% above R&D with identical financing).

## F. Sample sizes

| Unit | Solar | Wind | Gas | Battery |
|---|---|---|---|---|
| Comparable vintages with CAPEX | 5 (2021–25) | 5 | 7 (2019–25) | 6 (no 2023) |
| One-vintage CAPEX revisions | 4 | 4 | 6 | 3 (+1 two-year) |
| LCOE vintages / revisions | 5 / 4 | 5 / 4 | 2 / 1 (2019–20) | 0 |
| Financing vintages | 7 | 7 | 7 | 1 (2025, partial) |
| Queue years / quarters | 7 / 28 | 7 / 28 | 7 / 28 | 7 / 28 |
| Pooled technology × vintage rows in merged panel | 28 | | | |

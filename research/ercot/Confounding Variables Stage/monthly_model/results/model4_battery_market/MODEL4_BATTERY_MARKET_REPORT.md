# Model 4 — ERCOT battery market saturation / revenue compression and Battery entry

**Status:** estimated. Battery-only NB2 on `new_project_count` (primary), PPML on `new_mw`, Gamma on average project size; monthly market series constructed from ERCOT's own price archives. Associational. Nothing committed; no new Gas variables.
Script: `monthly_model/scripts/model4_battery_market_nb.R` → `monthly_model/results/model4_battery_market/` (constructed series in `source_data/`).

Label key — **DATA FACT** / **MODEL ESTIMATE** / **ROBUSTNESS RESULT** / **INTERPRETATION**.

---

## 1. Data inventory (repository)

**DATA FACT.** Already present: `installed_storage_mw` (monthly operating storage capacity, same source as the other capacity columns; 94 MW in 2019-01 → 2.1 GW 2023-01 → 4.0 GW 2024-01 → 8.4 GW 2025-01 → 13.8 GW 2025-12 — consistent with EIA/ERCOT year-end figures); hourly DAM settlement-point prices 2019–2026 (`Stage 1/RawData/Prices`, HB_NORTH/HB_HUBAVG and load zones; the 2019 workbook reads as empty under read-only parsing and was re-pulled from ERCOT MIS, doc 694281912, identical file); monthly DAM hourly statistics incl. negative-price hours (`Stage 1/CLAUDEanalysis/output/tables/t_hourly_price_stats.csv`). **Absent:** ancillary-service prices/quantities, RT prices (no DA/RT spread possible), curtailment, battery revenue benchmarks.

## 2. Series constructed (`source_data/`)

| File | Content | Source |
|---|---|---|
| `ercot_dam_as_prices_monthly.csv` | Monthly mean DAM ancillary-service clearing prices ($/MW-h): REGUP, REGDN, RRS, NSPIN, ECRS (from 2023-06); `best_any_as_price` = monthly mean over hours of the highest-priced service in that hour (upper bound of what one MW could clear from AS in that hour) | ERCOT NP4-181-ER "Historical DAM Clearing Prices for Capacity", annual files 2019–2025 (MIS docs 694281905 … 1177658395) |
| `ercot_dam_arbitrage_monthly.csv` | For HB_NORTH and HB_HUBAVG: monthly mean of the daily (mean of top-4 hours − mean of bottom-4 hours) DAM price = gross 4-hour one-cycle arbitrage spread ($/MWh); daily max−min; negative-price hour share; monthly mean (reconciles with the existing `avg_dam_price` to $0.03) | ERCOT NP4-180-ER DAM settlement point prices (repo files + 2019 re-pull) |
| `battery_opportunity_index_monthly.csv` | Documented composite: per day, max(Σ_h best AS price [$/MW], 4 MWh × 0.85 × top4−bottom4 spread [$/MW]); summed per month ($/MW-month); share of days where AS dominates | derived from the two above |

Half-year picture (`battery_halfyear_market_and_entry.csv`):

| Half | Battery entries | Installed storage (GW, end) | Best AS price ($/MW-h) | REGUP | RRS | ECRS | 4-h arb spread ($/MWh) | Opportunity ($/MW-month) |
|---|---|---|---|---|---|---|---|---|
| 2022-H2 | 84 | 2.1 | 28.6 | 23.4 | 21.5 | — | 117 | 21,233 |
| 2023-H1 | 115 | 2.4 | 20.4 | 12.7 | 10.3 | 88.9 (Jun) | 64 | 14,744 |
| 2023-H2 | 95 | 3.8 | 55.8 | 40.5 | 32.0 | 54.3 | 259 | 41,328 |
| 2024-H1 | 104 | 5.0 | 13.7 | 8.0 | 7.7 | 12.5 | 66 | 10,249 |
| 2024-H2 | 103 | 8.1 | 4.9 | 3.9 | 3.6 | 3.8 | 43 | 4,620 |
| 2025-H1 | 101 | 9.8 | 4.4 | 3.2 | 3.1 | 2.8 | 48 | 5,157 |
| 2025-H2 | 23 | 13.8 | 3.5 | 2.7 | 2.4 | 2.1 | 47 | 5,088 |

(2021-H1 values are dominated by Winter Storm Uri: best AS price $661/MW-h, opportunity $446k/MW-month.)

**DATA FACT.** ERCOT battery revenue opportunity collapsed between 2023-H2 and 2024-H2: the best available AS clearing price fell by ~90% (55.8 → 4.9 $/MW-h) and the composite opportunity index by ~89% (41k → 4.6k $/MW-month), while installed storage rose from 3.8 to 8.1 GW. Battery queue entries did **not** fall for another twelve months: 2024-H1 104, 2024-H2 103, 2025-H1 101, then 23 in 2025-H2. Independent benchmarks (Enverus: $149/kW-yr in 2023 → $17/kW-yr in 2025; Modo: ~70% revenue decline in 2024; IMM 2024 SOM) agree with the direction and size of the constructed series.

## 3. Structural break in the market series (defined from the series)

**MODEL ESTIMATE.** A supF search for a single mean shift in log best-AS price over 2020-01…2024-12 dates the break at **2023-12** (opportunity index: 2023-11); mean best-AS price $92/MW-h before (inflated by Uri) vs $6.5 after (`market_series_supF.csv`). Battery entries around that break (NB2 with trend, HAC): −6…−1: −0.34 [−0.71, 0.04]; 0…+5: −0.72 [−1.11, −0.34]; +6…+11: −1.21; +12…+17: −1.37; ≥ +18: −2.78 [−3.62, −1.95] (`event_study_as_break.csv`).

**ROBUSTNESS RESULT (timing placebo, level + slope break).** Anchoring the break at 2023-06, 2023-12, 2024-06 or 2024-12 gives a level shift of ≈ 0 in every case and a negative post-slope in every case (−0.09 to −0.22/month); AIC differences ≤ 3.5. The pattern is "entries stopped growing and then fell relative to a rising trend", not a step at the AS break; the break date is not identified from the entry series.

## 4. Battery-only count models (n = 72, 2020-01…2025-12 once 12-month lags exist)

**MODEL ESTIMATE** (`battery_count_model_comparison.csv`, `battery_count_model_coefficients.csv`; HAC = Newey–West 6 lags; CR2 = clustered by half-year, 12 clusters).

| Model | k | AIC | BIC | α | ΔAIC vs B0 | Key coefficient (HAC SE; CR2 p) |
|---|---|---|---|---|---|---|
| B0 trend | 2 | 482.8 | 489.6 | 0.365 | — | Ljung–Box p = 0.005 |
| B-policy (IRA level+slope, OBBBA step) | 5 | 442.6 | 456.3 | 0.140 | −40.2 | OBBBA −1.53 (0.14; 0.002) |
| B1a installed storage GW (t−1) | 3 | 451.7 | 460.8 | 0.190 | −31.0 | **−0.309 per GW (0.059; 0.033)**, IRR 0.73 |
| B1b storage YoY growth | 3 | 480.5 | 489.6 | 0.340 | −2.2 | +0.21 per +100% (wrong sign; growth peaked 2021–22) |
| B1c 6-month storage change | 3 | 474.8 | 483.9 | 0.303 | −8.0 | −0.52 per GW (0.27; 0.15) |
| B1d log storage | 3 | 475.7 | 484.8 | 0.300 | −7.1 | +1.12 (collinear with trend, r = 0.91) |
| B2a log best-AS price t−1…−3 | 3 | 480.3 | 489.4 | 0.337 | −2.5 | +0.24 (0.12; 0.21) |
| B2b AS bins 1–3 / 4–6 / 7–12 | 5 | 471.9 | 485.6 | 0.259 | −10.8 | +0.13 / **+0.19 (0.07; 0.07)** / **+0.40 (0.17; 0.13)** |
| B2r log REGUP t−1…−3 (n = 69) | 3 | 463.4 | — | 0.297 | — | +0.16 (0.10; 0.23) |
| B3a log 4-h arbitrage spread t−1…−3 | 3 | 482.4 | 491.5 | 0.350 | −0.4 | +0.21 (0.14; 0.30) |
| B3b arbitrage bins | 5 | 480.9 | 494.5 | 0.308 | −1.9 | +0.22 / +0.20 / +0.36 (all p > 0.06) |
| B3o2 opportunity-index bins | 5 | 478.4 | 492.1 | 0.297 | −4.3 | +0.12 / +0.17 (0.07) / +0.39 (0.19) |
| **B4 storage + log AS t−1…−3** | 4 | **451.4** | 462.8 | 0.180 | −31.4 | storage **−0.361 (0.056; 0.02)**; AS −0.17 (0.10; 0.21) |
| B4c storage + AS + arbitrage | 5 | 453.0 | 466.7 | 0.179 | −29.8 | storage −0.37; AS −0.27; arb +0.14 (ns) |
| B5 storage + AS + policy | 7 | 445.8 | 464.0 | 0.137 | −37.0 | storage −0.08 (ns); OBBBA −1.35 (0.24; 0.02) |
| B5m storage + AS + OBBBA step | 5 | 444.9 | 458.6 | 0.148 | −37.8 | storage −0.23 (0.06; 0.03); OBBBA −1.11 (0.27; 0.05) |
| B5p storage + OBBBA step | 4 | 443.4 | **454.8** | 0.150 | −39.3 | storage −0.20 (0.06; 0.06); OBBBA −1.18 (0.27; 0.06) |

Collinearity: storage level vs trend r = 0.91; storage vs lagged AS price −0.75; storage vs OBBBA step 0.69; AS vs arbitrage 0.50.

**INTERPRETATION.**
- *Installed storage* is the only market variable with a large, stable fit improvement (ΔAIC −31, Ljung–Box residual autocorrelation removed). Its identification is the curvature of the storage path: the level accelerates in 2024–25 (3.8 → 13.8 GW) while entries plateau and fall. Growth-rate and log formulations do not work because storage grew fastest (in % terms) in 2021–22 when entries were rising — the "saturation" signal is the *level*, i.e. cumulative capacity, not the growth rate. Sign is as hypothesised: −0.31 to −0.36 per GW ⇒ each additional GW of installed storage is associated with 26–30% fewer expected monthly Battery entries.
- *Ancillary-service prices* enter with the hypothesised positive sign but only at 4–12-month lags (+0.19 and +0.40 elasticities; ΔAIC −11) — plausibly the decision lag — and become negative and insignificant once storage is included. AS prices and storage are two faces of the same 2024 regime (r = −0.75).
- *Arbitrage spreads* and the composite opportunity index add little (ΔAIC 0 to −4); the arbitrage channel is not where the information is.
- Adding market variables to the policy structure adds nothing (B5 vs B-policy: ΔAIC +3); adding the OBBBA step to the storage model improves it by 8 AIC points (B5p vs B1a) with storage still −0.20/GW. **Storage level + July-2025 step is the most parsimonious description of the whole Battery path (BIC 454.8, the best of all models).**

## 5. Lag structure

**MODEL ESTIMATE.** AS-price bins (elasticity): t−1…−3 +0.13 (ns), t−4…−6 +0.19 (HAC p 0.006), t−7…−12 +0.40 (p 0.02). Opportunity-index bins: +0.12 / +0.17 (p 0.02) / +0.39 (p 0.04). Arbitrage bins: none below p 0.06. Storage: level at t−1 dominates changes (6-month change −0.52/GW, p 0.06; 3-month change weaker).

**ROBUSTNESS RESULT (lead placebo, `placebo_lead.csv`).** Future AS prices (t+1…+3) predict current entries **more** strongly than lagged prices (lead 0.42, HAC 0.09 vs lag 0.25, 0.11; jointly lead 0.38 vs lag 0.19), and future storage (t+6) predicts current entries (−0.21/GW). Both series are smooth regimes, so lead and lag are indistinguishable: the association is between the *level* of the 2024–25 market regime and the *level* of entries, not a dated response to price changes. The 4–12-month lag pattern should therefore not be read as an estimated response delay.

## 6. Battery 2023-H1

**MODEL ESTIMATE** (`episode_accounting_battery.csv`; observed 115): B0 trend 70.6 (residual +44.4); B-policy 98.2 (62% explained); B1 storage 102.7 (72%); B2 AS price 71.2 (1%); B3 arbitrage 67.0 (worse); **B4 storage + AS 109.2 (87%)**; B5 market + policy 101.4 (69%).

**DATA FACT.** In 2023-H1 installed storage was 2.4 GW (low), the best-AS price averaged $20/MW-h (below 2022-H2's $29; the ECRS-driven spike came in 2023-H2), and the arbitrage spread $64/MWh (below 2022-H2's $117).

**INTERPRETATION.** The 2023-H1 strength is consistent with *low saturation* (the storage model fits it best) and not with elevated contemporaneous AS or arbitrage prices, which were ordinary. Market economics — through the storage-level channel — explain more of the episode than the policy structure (87% vs 62%), but "low storage" in early 2023 is also just "early in the hump", and the storage model's advantage over policy comes from the curvature of the series rather than from any 2023-specific market event. Neither channel is separately identified for 2023-H1.

## 7. Battery 2025-H2 (the key target)

**MODEL ESTIMATE** (observed 23):

| Model | Fitted 2025-H2 | Residual | % of B0 residual explained | Fitted 2025-H1 (obs. 101) |
|---|---|---|---|---|
| B0 trend | 116.6 | −93.6 | — | 105.5 |
| B-policy (OBBBA step) | 23.0 | 0.0 | 100% (mechanical) | 104.4 |
| B1 storage | 43.4 | −20.4 | 78% | 65.1 |
| B2 AS price | 102.9 | −79.9 | 15% | 90.1 |
| B3 arbitrage | 110.4 | −87.4 | 7% | 98.0 |
| B4 storage + AS | 39.7 | −16.7 | 82% | 66.8 |
| B5 market + policy | 23.0 | 0.0 | 100% | 98.9 |

Monthly path (`battery_fitted_monthly.csv`): B4 fitted falls smoothly from 11.4 (2025-01) to 4.7 (2025-12); observed 14, 33, 18, 15, 3, 18 in H1, then 4, 0, 8, 1, 6, 4.

**INTERPRETATION.** The storage-saturation model reproduces the *magnitude* of the 2025-H2 level (fitted 40 vs observed 23; 78–82% of the trend residual) **without any policy term**, but it gets the *timing* wrong: it predicts the decline starting in early 2025 (fitted 65–67 for 2025-H1 against 101 observed) and cannot produce the abrupt July drop. The policy step reproduces the timing exactly but only because it is a July-2025 dummy. Market saturation explains why 2025-H2 entries are low; it does not explain why they were still high in June.

## 8. Policy vs market identification

**ROBUSTNESS RESULT.** Policy-only AIC 442.6; market-only (B4) 451.4; storage + OBBBA 443.4 (best BIC); full market + policy 445.8 with the storage coefficient shrinking to −0.08 (ns) and the OBBBA step remaining −1.35. The market variables deteriorated 12–18 months *before* July 2025 (AS prices from 2024-H1, storage accelerating from 2024), so they are not merely post-event artefacts — but their smooth evolution cannot distinguish a July-2025 break from a gradual decline, and the storage level is correlated 0.69 with the OBBBA step. **Identification between the two is weak:** the data support a saturation-driven decline in the *level* that was already "due" by late 2024, with the *date* of the collapse coinciding with the federal policy change. Both are needed to fit the path; neither is separately identified.

## 9. Placebos

- **Lead placebo:** fails in the sense described in §5 (leads predict as well as lags) — the AS/storage association is a regime coincidence, not a timed response.
- **Technology placebo** (`placebo_technology.csv`; pooled NB, technology × variable, DK SE): AS-price elasticity — Battery **+0.31 (0.13)**, Solar −0.05 (0.06), Wind −0.08 (0.15), Gas −0.02 (0.17). Installed-storage response per GW — Battery **−0.34 (0.05)**, Solar +0.01 (0.03), Wind +0.06 (0.08), Gas +0.09 (0.05). Both market measures are Battery-specific in the expected direction; the small positive Gas loading on storage is the Gas 2024–25 regime seen in Model 3.
- **Timing placebo** (§3): the AS break date is not identified; any 2023–24 anchor gives the same "flat level, negative slope" shape.

## 10. MW model and size decomposition

**MODEL ESTIMATE** (`battery_mw_ppml_coefficients.csv`). PPML on Battery MW: storage −0.26 per GW (HAC p < 0.001); AS price −0.07 (ns); with policy: storage −0.09 (ns), OBBBA −0.75 (p 0.001). Gamma on average project size given entry: storage +0.08/GW (p 0.05), AS +0.11 (p 0.02) — surviving projects in the saturated regime are somewhat larger.

**DATA FACT** (`battery_size_decomposition_halfyear.csv`):

| Half | Projects | MW | MW/project | Median project MW |
|---|---|---|---|---|
| 2023-H1 | 115 | 19,865 | 173 | 178 |
| 2024-H1 | 104 | 19,652 | 189 | 173 |
| 2024-H2 | 103 | 21,119 | 205 | 203 |
| 2025-H1 | 101 | 16,761 | 166 | 105 |
| 2025-H2 | 23 | 7,970 | 347 | 201 |

The 2025 decline is **fewer projects**, not smaller ones: MW per project rose in 2025-H2 (a few large projects), and the median project size in 2025-H1 fell to 105 MW because of a run of small projects. MW fell less than counts (−62% vs −77% vs 2024-H2).

## 11. Fit, validation, stability

**ROBUSTNESS RESULT.** Expanding-window out-of-sample MAE (`oos_expanding_window_battery.csv`):

| Model | 2023 | 2024 | 2025 |
|---|---|---|---|
| B0 trend | 8.97 | 15.05 | 21.18 |
| B-policy | 8.76 | 6.51 | 10.69 |
| B1 storage | 6.10 | 7.53 | **6.17** |
| B2 AS price | 8.87 | 17.02 | 18.65 |
| B4 storage + AS | **6.06** | 7.21 | **6.13** |
| B5 market + policy | 10.14 | 10.05 | 6.65 |

The storage model forecasts every test year better than the trend and forecasts 2025 better than the policy model (which cannot know the July step in advance): it is the only variable in the project with genuine out-of-sample content for Battery. Leave-one-year-out (B4): storage −0.33 to −0.40 per GW in all six drops; AS −0.19 to −0.21 except −0.09 when 2025 is dropped. Residual diagnostics (B4): Ljung–Box(12) p = 0.48; α = 0.18; largest influence 2025-02 (33 entries) and the 2025-H2 months.

## 12. Interpretation standard

**A. Does installed capacity / saturation explain Battery entry?** Yes, as a level effect: −0.31 to −0.36 per GW (IRR ≈ 0.70–0.73), ΔAIC −31 vs trend, Battery-specific, stable across years, and the best out-of-sample predictor in the project. The identification is the 2024–25 acceleration of installed capacity coinciding with the plateau-and-fall of entries. *(MODEL ESTIMATE / ROBUSTNESS RESULT)*

**B. Do ancillary-service economics explain Battery entry?** Weakly and only as a regime: positive elasticities at 4–12-month lags (+0.19, +0.40; ΔAIC −11) that vanish once storage is included, with leads predicting as well as lags. The AS collapse (late 2023 → 2024) preceded the entry collapse by 12–18 months. *(MODEL ESTIMATE / ROBUSTNESS RESULT)*

**C. Does arbitrage opportunity explain Battery entry?** No (ΔAIC ≤ 2; no coefficient below p 0.06; the opportunity index adds ΔAIC −4 only through its 4–12-month bins). *(MODEL ESTIMATE)*

**D. Which variable is strongest?** Installed storage (level, t−1). *(MODEL ESTIMATE)*

**E. Is the relationship correctly timed?** Not as a response: leads and lags are equally predictive because the series are smooth regimes; the storage model dates the decline to early 2025 while the data show a July-2025 break. *(ROBUSTNESS RESULT)*

**F. Does it explain Battery 2023-H1?** 72–87% of the trend residual (vs 62% for policy), via low saturation — consistent, but not distinguishable from "early in the hump". *(MODEL ESTIMATE)*

**G. Does it explain Battery 2025-H2?** 78–82% of the *level* residual with no policy term; 0% of the *timing*. *(MODEL ESTIMATE)*

**H. Does it outperform the policy-only explanation?** In-sample no (AIC 451 vs 443); out-of-sample yes (2025 MAE 6.1 vs 10.7); the best-BIC model combines storage with the July-2025 step. *(ROBUSTNESS RESULT)*

**I. Is the effect Battery-specific?** Yes: storage per GW Battery −0.34 vs |≤ 0.09| for the others; AS elasticity Battery +0.31 vs ≈ 0. *(MODEL ESTIMATE)*

**J. Is the result economically meaningful?** Yes: the observed 2024-01 → 2025-12 storage increase (4.0 → 13.8 GW) implies exp(−0.31 × 9.8) ≈ 0.05, i.e. the model attributes a ~95% reduction in expected entries to saturation — of the same order as the observed fall from ~17 to ~4 per month. *(INTERPRETATION)*

**K. Battery 2025-H2 is best described as:** **both — and jointly unidentified in timing.** Market saturation (installed storage, with AS prices as its price signal) accounts for the *size* of the collapse and predicted it out of sample; the July-2025 federal change accounts for its *date*. The two are correlated (0.69) and the sample contains one collapse. Neither "policy-driven" nor "saturation-driven" alone is supported; "saturation-conditioned collapse triggered at the policy date" is the description the data allow, and it remains an interpretation. *(INTERPRETATION)*

## Files

`source_data/` (AS prices, arbitrage, opportunity index), `battery_monthly_analysis_data.csv`, `battery_halfyear_market_and_entry.csv`, `battery_count_model_comparison.csv`, `battery_count_model_coefficients.csv`, `market_series_supF.csv`, `event_study_as_break.csv`, `placebo_as_break_timing.csv`, `placebo_lead.csv`, `placebo_technology.csv`, `battery_mw_ppml_coefficients.csv`, `battery_size_decomposition_halfyear.csv`, `episode_accounting_battery.csv`, `battery_fitted_monthly.csv`, `oos_expanding_window_battery.csv`, `leave_one_year_out_B4.csv`, `diag_B4_*.csv`, `plots/P1–P3`, `model_objects.rds`, `estimation_log.txt`.

# Model 1 — Real ATB CAPEX and monthly ERCOT project entry (NB2 family)

**Status:** first model family estimated as approved in `MODEL_SPECIFICATION.md` §15. Associational only. No Model 2 work, no external variables, nothing committed.
Script: `monthly_model/scripts/model1_capex_nb.R` → `monthly_model/results/model1_capex/` (tables, diagnostics, plots, `model_objects.rds`).

Label key — **DATA FACT** (property of the sample), **MODEL ESTIMATE** (a fitted quantity), **ROBUSTNESS RESULT** (how the estimate behaves under a check), **INTERPRETATION** (our reading).

---

## 1. Sample

**DATA FACT.** Canonical panel: 336 technology-months. Estimation sample = rows with a legitimately available comparable real 2030 CAPEX under the release-date step convention: **248 rows**.

| Technology | Rows | Coverage | ATB vintages (blocks) | True CAPEX changes |
|---|---|---|---|---|
| Solar | 53 | 2021-08 … 2025-12 | 5 | 4 |
| Wind | 53 | 2021-08 … 2025-12 | 5 | 4 |
| Battery | 65 | 2019-08 … 2025-12, excluding 2023-07 … 2024-06 (2023 vintage has no CAPEX) | 6 | 5 |
| Gas | 77 | 2019-08 … 2025-12 | 7 | 6 |
| Total | 248 | | 23 blocks, 7 distinct vintages | **19** |

Nothing is imputed: Solar/Wind before 2021-08 (no comparable resource class), all technologies before 2019-08 (no ATB in the project), and the Battery 2023 block are absent. The monthly N of 248 must not be read as 248 CAPEX observations: the predictor takes **23 distinct technology-vintage values and changes 19 times**. Sub-samples: common sample for alignment variants (base, 3- and 6-month delays all available) = 218 rows; lead-placebo sample (next vintage's CAPEX exists) = 215 rows, 18 blocks.

## 2. Benchmark models (identical sample, 248 rows)

**MODEL ESTIMATE.**

| Model | k | log-lik | AIC | BIC | α (1/θ) | Pearson χ²/df | LR vs previous |
|---|---|---|---|---|---|---|---|
| M0A technology FE | 4 | −597.1 | 1204.2 | 1221.7 | 0.384 | 0.96 | — |
| M0B + technology-specific linear trends | 8 | −575.9 | 1169.9 | 1201.5 | 0.284 | 0.98 | 42.3, p = 1.5e-8 |
| M0C + quarter-of-year | 11 | −574.5 | 1173.1 | 1215.2 | 0.282 | 0.96 | 2.8, p = 0.42 |

**ROBUSTNESS RESULT.** Technology-specific trends are essential (ΔAIC −34). Quarter seasonality does not improve fit (LR p = 0.42; AIC +3.2, BIC +13.7) → **not retained**; A2/B2 are reported for completeness only. A Gas-specific July/August residual pattern exists (§9) but is carried by two months (2024-07, 2025-07), not by a seasonal cycle.

## 3. Scheme A — time variation (technology FE + technology trends)

**MODEL ESTIMATE (A1).** β̂ on log(real CAPEX) = **−0.770**, IRR = 0.463.

Because both the NB mean (log link) and the regressor are in logs, β is an **elasticity**: a 1% higher expected real CAPEX is associated with 1.01^β − 1 = **−0.76%** expected entries; +10% CAPEX → 1.10^β − 1 = **−7.1%**. The IRR of 0.463 is the multiplicative change for a one-log-unit (×2.72) CAPEX change and is not the "per-unit" effect.

| SE method | SE | 95% CI | p (reference only) |
|---|---|---|---|
| NB2 model-based | 0.593 | [−1.93, 0.39] | 0.19 |
| Driscoll–Kraay (Bartlett, 6 lags) | 0.723 | [−2.19, 0.65] | 0.29 |
| Cluster technology × vintage, HC1 (23) | 1.016 | [−2.76, 1.22] | 0.45 |
| Cluster technology × vintage, CR2 Satterthwaite (23; df ≈ 6) | 1.270 | [−3.9, 2.3] | 0.57 |

**MODEL ESTIMATE.** LR test A1 vs M0B: 1.59, p = 0.21; ΔAIC = +0.4, ΔBIC = +3.9. With quarters (A2): β̂ = −0.987, DK SE 0.737, LR p = 0.12, ΔAIC −0.5, ΔBIC +3.0.

**INTERPRETATION.** The sign is the hypothesised one and the magnitude is not trivial (a 10% CAPEX increase ↔ 7% fewer entries), but the estimate is imprecise under every SE estimator and the model does not fit better than trends alone by AIC/BIC. The four SE estimators disagree by a factor of two (0.59 → 1.27); the model-based SE is the least credible because it treats 248 rows as independent draws when the regressor has 19 changes.

## 4. Scheme B — within-year composition (adds year FE)

**MODEL ESTIMATE (B1).** β̂ = **+0.149**, IRR 1.16; DK SE 0.890 (CI [−1.60, 1.89]); CR2 SE 1.591; LR vs the Scheme-B null 0.04, p = 0.84; ΔAIC +2.0, ΔBIC +5.5. B2 (with quarters): β̂ = +0.014.

**What identifies β under year FE.** Year effects absorb everything common to the four technologies in a calendar year — the level of total entry, the macro environment, and the common component of ATB revisions (e.g. the 2023 financing shock that raised every technology's CAPEX). Technology FE absorb average differences; technology trends absorb each technology's drift. What remains is whether a technology whose *relative* expected CAPEX (relative to the other three, in the same year, net of its own trend) is higher shows relatively fewer entries. B1 answers: **within a given year, technologies with different expected real CAPEX do not show systematically different entry counts** (β ≈ 0, wide CI). B1 is not comparable with A1 in level: A1 uses within-technology time variation, B1 removes all common time variation.

## 5. ATB availability / response-timing variants (common sample, 218 rows)

**MODEL ESTIMATE.**

| Variant | β̂ | IRR | DK SE (p) | CR2 SE (p, df) | AIC | +10% CAPEX |
|---|---|---|---|---|---|---|
| A-base | −0.513 | 0.60 | 0.726 (0.48) | 1.150 (0.67, 6.1) | 1031.7 | −4.8% |
| A-delay3 | −1.856 | 0.16 | 0.685 (0.007) | 0.991 (0.11, 6.7) | 1025.2 | −16.2% |
| A-delay6 | −2.056 | 0.13 | 0.802 (0.010) | 1.123 (0.13, 5.0) | 1022.9 | −17.8% |
| B-base | +0.414 | 1.51 | 0.854 (0.63) | 1.488 (0.79, 5.3) | 1034.0 | +4.0% |
| B-delay3 | −1.365 | 0.26 | 0.799 (0.09) | 1.212 (0.30, 6.8) | 1032.1 | −12.2% |
| B-delay6 | −2.956 | 0.05 | 1.349 (0.03) | 2.127 (0.22, 5.0) | 1029.8 | −24.6% |

**ROBUSTNESS RESULT.** Delayed alignment makes the coefficient markedly more negative and improves AIC by 6–9 points, and under Driscoll–Kraay the delay variants would be "significant". Under block-aware inference (CR2, ~5–7 df) none is. Leave-one-technology-out (`alignment_leave_one_technology_out.csv`) shows why:

| Dropped | A-base | A-d3 | A-d6 | B-base | B-d3 | B-d6 |
|---|---|---|---|---|---|---|
| none | −0.51 | −1.86 | −2.06 | +0.41 | −1.37 | −2.96 |
| Battery | +0.15 | −0.94 | **+0.07** | −0.69 | −1.81 | **+1.40** |
| Gas | −1.00 | −2.00 | −2.29 | +0.60 | −0.02 | +1.18 |
| Solar | −0.74 | −2.61 | −2.94 | +1.27 | −2.22 | −5.69 |
| Wind | −0.28 | −1.59 | −2.03 | +0.82 | −0.99 | −3.13 |

**DATA FACT.** Under a 6-month delay the Battery 2024 vintage value ($1,511/kW real, the highest in the sample) is carried through 2026-01, i.e. across the entire 2025-H2 Battery collapse (23 entries vs 129 fitted), while under base alignment the lower 2025 value ($1,229) applies from 2025-08. The delay variants therefore pair the highest CAPEX block with the lowest entry months.

**INTERPRETATION.** The "stronger response with delay" is not evidence of a lagged CAPEX response; it is one technology's late-2025 collapse being attributed to a CAPEX value that had already been revised down. Removing Battery removes the effect. The delay results do not upgrade the base finding.

## 6. Lead placebo (215 rows, 18 blocks)

**MODEL ESTIMATE.** Next vintage's log CAPEX entered instead of the current one: Scheme A β̂ = +0.153 (DK SE 0.656, CI [−1.13, 1.44]); Scheme B β̂ = +0.617 (DK SE 0.671, CI [−0.70, 1.93]). On the same sample the current value gives A −1.106 (DK 0.743, p 0.14) and B −1.441 (0.870, p 0.10). Jointly: A base −1.10 / lead +0.09; B base −1.39 / lead +0.44.

**ROBUSTNESS RESULT.** The lead coefficient is small and positive with wide uncertainty, and the current-value coefficient is unchanged when the lead is added. Future CAPEX does not predict earlier entry.

**INTERPRETATION.** The placebo does not undermine a temporal reading, but it is weakly informative: with an SE of 0.65 it cannot exclude lead effects of the same size as the base coefficient. A passed placebo here means "no evidence of anticipation", not "timing confirmed". It also does not rescue the base model, whose own coefficient remains imprecise.

## 7. Inference summary and block-level companion

**MODEL ESTIMATE (block-level regressions, one observation per technology × vintage, n = 23).**

| Model | β̂ on log CAPEX | SE | 95% CI |
|---|---|---|---|
| OLS log(mean monthly count) ~ CAPEX + technology FE + technology trend (A) | −0.081 | 1.595 (HC3 3.63) | [−3.2, 3.0] |
| OLS + vintage FE (B) | +0.138 | 2.412 | [−4.6, 4.9] |
| NB on block totals with log(months) offset (A) | −0.375 | 1.152 | [−2.6, 1.9] |
| NB + vintage FE (B) — *convergence warning ("alternation limit"), unstable* | +0.699 | 1.332 | [−1.9, 3.3] |

**ROBUSTNESS RESULT.** At the true information frequency the CAPEX association is indistinguishable from zero with intervals spanning ±3 in elasticity. The block NB with vintage FE is numerically unstable (9 residual df) and should not be quoted. Across the four SE families for the monthly A1 model, uncertainty rises monotonically as the estimator respects more of the dependence structure (model 0.59 < DK 0.72 < block HC1 1.02 < block CR2 1.27); Driscoll–Kraay is valid for the time-series dependence but still counts within-block months as informative about a constant regressor, so the block-based intervals are the ones to report for CAPEX.

## 8. Overdispersion and fit

**MODEL ESTIMATE.** NB dispersion α = 0.281 (A1), 0.232 (B1). Poisson vs NB on identical regressors: log-lik −654.3 vs −575.1 (A1), LR = 158.3; −617.3 vs −569.2 (B1), LR = 96.1 (boundary-corrected p ≈ 0). Pearson χ²/df: Poisson 2.43 / 2.47 vs NB 0.97 / 1.18. AIC Poisson 1326.6 vs NB 1170.3 (A1).

**INTERPRETATION.** NB2 is required; Poisson is rejected decisively. The NB variance function is adequate (Pearson χ²/df ≈ 1 for A1).

## 9. Residual and time-series diagnostics (A1; B1 where different)

**DATA FACT / MODEL ESTIMATE.**
- Serial correlation (Pearson residuals, Ljung–Box lag 12): Solar p = 0.25, Wind 0.61, Gas 0.70, **Battery p = 0.0004** (lag 6: 2e-5). Under B1 Battery's residual autocorrelation disappears (p = 0.48) because year FE absorb its hump; the Scheme A Battery equation therefore needs a dynamic term or a richer trend in the next stage (`diag_A1_resid_acf_pacf.csv`, plot P4).
- Cross-technology residual correlation within month: Wind–Battery 0.34, otherwise |r| ≤ 0.17 — weak, consistent with DK being adequate for cross-sectional dependence.
- Seasonality: mean Pearson residual by quarter is within ±0.2 except Gas Q3 (+0.60) and Q1 (−0.41), and Wind Q3 (+0.36); the Gas pattern is two Julys.
- Influence: largest Cook's distances 0.083 (Gas 2019-08: 5 entries vs 0.82 fitted), 0.050 (Wind 2022-09: 7 vs 1.6), 0.041 (Gas 2024-07: 9 vs 2.2); no single month is decisive. Dropping 2021-02, 2024-Q3, 2025-Q3 or 2025-Q4 moves β̂(A1) between −0.78 and −1.22 and β̂(B1) between +0.14 and −0.56.
- Leave-one-vintage-out: β̂(A1) ranges from **+0.58** (2019 vintage dropped) to **−1.75** (2025 dropped); β̂(B1) from +1.17 to −1.74. The sign of the Scheme A coefficient depends on which vintage is in the sample.

Systematic episodes (mean Pearson residual over a half-year; observed vs fitted entries):

| Episode | Technology | Observed | Fitted (A1) | Mean residual |
|---|---|---|---|---|
| 2023-H1 Wind surge | Wind | 18 | 11.7 | +0.59 |
| 2023-H1 Battery peak | Battery | 115 | 70.4 | +1.02 |
| 2024-H2 Gas | Gas | 22 | 13.6 | +0.76 |
| 2025-H2 Gas | Gas | 25 | 17.1 | +0.59 |
| **2025-H2 Battery collapse** | Battery | **23** | **129.4** | **−1.43** |
| 2022-H1 Wind lull | Wind | 3 | 8.4 | −0.64 |

**INTERPRETATION.** The three episodes the project cares about — the 2023 Wind surge, the 2024–25 Gas surge and the 2025 Battery decline — all remain as large, signed, clustered residuals. CAPEX plus trends does not describe any of them; the Battery collapse is the largest miss in the sample (fitted 5.6× observed).

## 10. Technology heterogeneity (EXPLORATORY)

**MODEL ESTIMATE.** log CAPEX × technology (all other structure as A1 / B1):

| Technology | Scheme A β̂ | DK SE | CR2 95% CI | Scheme B β̂ | DK SE | CR2 95% CI |
|---|---|---|---|---|---|---|
| Solar | +0.004 | 0.54 | [−2.2, 2.2] | −0.057 | 0.78 | [−4.9, 4.8] |
| Wind | −3.75 | 1.98 | [−11.1, 3.6] | −3.13 | 2.02 | [−9.6, 3.3] |
| Battery | −1.42 | 1.20 | [−11.9, 9.0] | +0.35 | 1.50 | [−9.4, 10.1] |
| Gas | **+5.01** | 1.93 | [−0.4, 10.4] | **+7.06** | 2.10 | [−0.4, 14.5] |

LR heterogeneous vs common slope: A 8.0 (p = 0.045), ΔBIC +8.5; B 9.7 (p = 0.02), ΔBIC +6.9. CR2 degrees of freedom are 2–3 per coefficient.

**INTERPRETATION.** Slopes differ by technology, but not in the direction of a common cost mechanism: Solar ≈ 0; Wind strongly negative (its CAPEX rose every vintage while its entries rose with a positive trend, so the within-trend deviation is negative); Gas strongly **positive** (entries surged while its CAPEX rose); Battery negative under A, ~0 under B. With 4–7 blocks per technology these are patterns, not estimates; the Gas sign is the notable one and is the wrong sign for the hypothesis.

## 11. Effect sizes (A1 and B1)

**MODEL ESTIMATE.** Predicted mean monthly entries at each technology's observed CAPEX range, holding the technology's own mean level (other terms at their sample means):

| Technology | Mean count | CAPEX min / med / max (2023 $/kW) | A1: predicted at min → max | A1 change min→max | A1 +10% CAPEX | B1 change min→max |
|---|---|---|---|---|---|---|
| Solar | 6.77 | 885 / 1,164 / 1,243 | 8.37 → 6.44 | −23.0% | −0.48 projects | +5.2% |
| Wind | 2.21 | 1,118 / 1,293 / 1,631 | 2.47 → 1.85 | −25.2% | −0.16 | +5.8% |
| Battery | 10.02 | 935 / 1,007 / 1,511 | 10.61 → 7.33 | −30.9% | −0.71 | +7.4% |
| Gas | 1.70 | 1,059 / 1,193 / 1,494 | 1.86 → 1.43 | −23.3% | −0.12 | +5.3% |

**INTERPRETATION.** If A1's point estimate were taken at face value, the entire observed CAPEX range would move a technology's monthly entries by about a quarter (e.g. 2.7 fewer Battery projects per month between its cheapest and dearest vintage) — economically meaningful relative to means of 2–10 projects, but small relative to the observed swings (Battery 115 → 23 per half-year; Gas 6 → 25) and unsupported by the intervals. B1 implies the opposite sign at similar magnitude. Neither is a usable effect size.

## 12. Model comparison table

| Model | Sample n (blocks) | β̂ CAPEX | IRR | DK SE | 95% CI (DK) | CR2 p | AIC | BIC | α | Interpretation |
|---|---|---|---|---|---|---|---|---|---|---|
| M0 (tech FE + trends, null) | 248 (23) | — | — | — | — | — | 1169.9 | 1201.5 | 0.284 | Benchmark |
| M0 + year FE (null) | 248 (23) | — | — | — | — | — | 1168.5 | 1221.2 | 0.233 | Scheme-B benchmark |
| A-base (A1) | 248 (23) | −0.770 | 0.46 | 0.723 | [−2.19, 0.65] | 0.57 | 1170.3 | 1205.4 | 0.281 | Right sign, no fit gain, wide |
| A-delay3 | 218 (23) | −1.856 | 0.16 | 0.685 | [−3.20, −0.51] | 0.11 | 1025.2 | 1059.0 | 0.267 | Driven by Battery 2025-H2 |
| A-delay6 | 218 (19) | −2.056 | 0.13 | 0.802 | [−3.63, −0.48] | 0.13 | 1022.9 | 1056.7 | 0.254 | Vanishes without Battery |
| B-base (B1) | 248 (23) | +0.149 | 1.16 | 0.890 | [−1.60, 1.89] | 0.93 | 1170.5 | 1226.7 | 0.232 | No within-year relative effect |
| B-delay3 | 218 (23) | −1.365 | 0.26 | 0.799 | [−2.93, 0.20] | 0.30 | 1032.1 | 1082.8 | 0.251 | As A-delay3 |
| B-delay6 | 218 (19) | −2.956 | 0.05 | 1.349 | [−5.60, −0.31] | 0.22 | 1029.8 | 1080.5 | 0.245 | Flips to +1.40 without Battery |
| Lead placebo A (lead only) | 215 (18) | +0.153 | 1.17 | 0.656 | [−1.13, 1.44] | 0.86 | 953.3 | 987.0 | 0.180 | No anticipation; weakly informative |
| Lead placebo B (lead only) | 215 (18) | +0.617 | 1.85 | 0.671 | [−0.70, 1.93] | 0.50 | 957.9 | 1011.8 | 0.158 | As above |

AIC/BIC are comparable only within a sample (base 248; common 218; lead 215). Full columns in `model_comparison.csv`; alignment detail in `alignment_variants.csv`; placebo in `lead_placebo.csv`; block companions in `block_level_companion.csv`.

## 13. Visuals

- `plots/P1_observed_vs_fitted_A1.png` — observed vs fitted counts by technology (A1). The fitted lines are trends with small CAPEX steps; the 2025-H2 Battery collapse, the 2024-07/2025-07 Gas spikes and the 2023-H1 Wind cluster sit far from the fit.
- `plots/P2_capex_coefficient_across_specs.png` — β̂ with DK (black) and block-CR2 (grey) intervals across base / delay3 / delay6 / Scheme A / Scheme B / lead placebo. Every block-CR2 interval includes zero; only the delay variants exclude zero under DK.
- `plots/P3_residuals_time_A1.png` — Pearson residuals by technology over time.
- `plots/P4_residual_acf_pacf_A1.png` — residual ACF/PACF; Battery shows persistent positive autocorrelation.

## 14. Interpretation standard

**A. Does real ATB CAPEX have a stable relationship with monthly ERCOT project entry?** No. The Scheme A elasticity is −0.77 with intervals spanning roughly −2 to +0.6 (DK) or −4 to +2 (block CR2); it ranges from +0.58 to −1.75 across leave-one-vintage-out samples; it is +0.15 under year fixed effects; and it is ≈ 0 at the block level (n = 23). *(ROBUSTNESS RESULT)*

**B. Is the sign consistent with "higher expected cost → fewer entries"?** Only in Scheme A (and its delay variants), where the sign is negative in every variant of the full sample. It is not consistent under Scheme B (+0.15 base; +0.41 on the common sample) or at the block level. Within technologies, Gas has the wrong sign (+5 to +7) and Solar has no slope. *(MODEL ESTIMATE)*

**C. Does the result survive** — technology trends: the point estimate survives (−0.77) but the fit gain is nil (LR p = 0.21, ΔBIC +3.9); seasonality: unchanged (seasonality itself is not supported); year fixed effects: **no** (sign flips to ≈ 0/positive); timing delays: the coefficient strengthens but the strengthening is a Battery-2025 artefact; block-aware inference: **no** (CR2 p ≥ 0.1 in every specification; block-level CIs span ±3). *(ROBUSTNESS RESULT)*

**D. Is the estimated effect economically large or small?** The point estimate would be moderate (−7% entries per +10% CAPEX; about −25% across each technology's observed CAPEX range) but the intervals include effects from strongly negative to positive, and the implied magnitudes are an order of magnitude smaller than the observed episode swings. *(INTERPRETATION)*

**E. Does the lead placebo support or weaken a temporal interpretation?** It does not weaken it — future CAPEX does not predict earlier entry (lead β̂ +0.15 / +0.62, both with CIs spanning zero) — but its power is low (SE ≈ 0.65), so it cannot confirm timing either. *(ROBUSTNESS RESULT)*

**F. Which technologies / periods remain badly unexplained?** Battery 2025-H2 (23 observed vs 129 fitted), Battery 2023-H1 (115 vs 70), Gas 2024-H2 and 2025-H2 (22 vs 14; 25 vs 17), Wind 2023-H1 (18 vs 12), Wind 2022-H1 (3 vs 8). The Battery equation also retains serial correlation under Scheme A. These are exactly the composition episodes motivating the project, and they are residuals to trend + CAPEX. *(DATA FACT / MODEL ESTIMATE)*

**G. Does CAPEX materially improve explanatory performance beyond trend and seasonality?** No. Relative to technology FE + technology trends: LR = 1.59 (p = 0.21), ΔAIC +0.4, ΔBIC +3.9 (Scheme A); LR = 0.04, ΔAIC +2.0 (Scheme B). Trends alone explain what CAPEX explains; CAPEX adds essentially nothing. *(MODEL ESTIMATE)*

**Conclusion for this stage (INTERPRETATION).** Expected real CAPEX, entered as the ATB step function with proper block-aware inference, is not a usable explanatory variable for monthly ERCOT project entry in this sample. The next stage should be driven by the residual episodes in §9 rather than by further CAPEX specifications: the Battery 2025 collapse, the Gas 2024–25 surge and the Wind 2023 surge are large, signed and clustered in time, which points to event/policy structure and technology-specific market variables (specification §8, §9) rather than to cost levels.

## Files

`sample_by_technology.csv`, `true_capex_changes.csv`, `benchmark_models.csv`, `capex_vs_null_LR.csv`, `poisson_vs_nb.csv`, `alignment_variants.csv`, `alignment_leave_one_technology_out.csv`, `lead_placebo.csv`, `block_level_companion.csv`, `block_level_data.csv`, `heterogeneity_exploratory.csv`, `heterogeneity_LR.csv`, `effect_sizes_by_technology.csv`, `model_comparison.csv`, `coefficient_tables.csv`, `diag_A1_*` / `diag_B1_*` (ACF/PACF, Ljung–Box, residuals by quarter, cross-correlation, half-year episodes, influential months), `fitted_A1.csv`, `fitted_B1.csv`, `leave_one_vintage_out.csv`, `influential_month_sensitivity.csv`, `plots/P1–P4`, `model_objects.rds`.

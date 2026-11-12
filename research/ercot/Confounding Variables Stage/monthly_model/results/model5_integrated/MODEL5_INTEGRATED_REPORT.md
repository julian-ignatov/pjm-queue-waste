# Model 5 — Final integrated synthesis

**Status:** final econometric stage. One parsimonious pooled NB2 model containing only the mechanisms admitted by Models 1–4, a nested build, a CAPEX control, a PPML confirmation, out-of-sample checks and diagnostics. No new data, no new branches. Nothing committed.
Script: `monthly_model/scripts/model5_integrated_nb.R` → `monthly_model/results/model5_integrated/`.

Label key — **DATA FACT** / **MODEL ESTIMATE** / **ROBUSTNESS RESULT** / **INTERPRETATION**. Claim levels per §14: L1 descriptive fact, L2 robust association, L3 timing-consistent mechanism, L4 causal (not used).

---

## 1. Modeling philosophy

Pooled technology-month panel (336 rows), NB2 on `new_project_count`; technology fixed effects and technology-specific linear trends as in every prior stage; no seasonality (rejected in the pooled panel in Model 1; the Gas-only quarter effect of Model 3 rests on two July months and is not carried); Driscoll–Kraay (6-lag) primary inference with technology × year CR2 clustering (28 clusters) as the block-aware check. Each admitted mechanism enters only for the technology in which it earned admission.

## 2. Admitted variables and the primary model

```
new_project_count_it ~ technology FE + technology × trend
                     + Wind  × [IRA level shift (2022-08) + IRA slope change]        (Model 2)
                     + Gas   × ERCOT expected 5-yr peak growth (LTLF vintage step)   (Model 3)
                     + Battery × installed storage GW (t−1)                          (Model 4)
                     + Battery × July-2025 step                                      (Models 2, 4; competing timing mechanism)
```

Excluded by rule: CAPEX (control only, §7), CDR reserve margins, realized headroom, arbitrage, AS prices, TEF terms, event-study bins, Solar-specific terms (none was ever admitted).

## 3. Nested comparison

**MODEL ESTIMATE** (`nested_model_comparison.csv`; n = 336).

| Model | k | log-lik | AIC | BIC | α | LR vs previous (p) | Ljung–Box(12) p: Battery / Gas |
|---|---|---|---|---|---|---|---|
| M5-0 trend baseline | 8 | −784.4 | 1586.9 | 1621.2 | 0.268 | — | 0.000 / 0.52 |
| M5-1 + Wind IRA (level + slope) | 10 | −775.4 | 1572.7 | 1614.7 | 0.254 | 18.1 (1e-4) | 0.000 / 0.52 |
| M5-2 + Gas × LTLF growth | 11 | −772.7 | 1569.3 | 1615.1 | 0.250 | 5.4 (0.02) | 0.000 / 0.34 |
| M5-3 + Battery × storage | 12 | −741.2 | 1508.3 | 1557.9 | 0.147 | 63.0 (2e-15) | 0.58 / 0.35 |
| **M5-4 = M5-primary (+ Battery July-2025 step)** | 13 | −736.2 | **1500.4** | **1553.9** | 0.131 | 9.9 (0.002) | 0.84 / 0.35 |
| M5-primary on CAPEX sample (248) | 13 | −540.4 | 1108.7 | 1157.9 | 0.127 | — | 0.50 / 0.59 |
| M5-5 + log real CAPEX (248) | 14 | −540.2 | 1110.3 | 1163.0 | 0.125 | 0.4 (0.54) | 0.49 / 0.60 |

Single-mechanism fits (`single_mechanism_fit.csv`): Wind IRA alone AIC 1572.7; Gas LTLF alone 1583.5; Battery storage alone 1528.9; Battery July-step alone 1544.2.

**INTERPRETATION.** Relative to the trend baseline the final model gains 86 AIC / 67 BIC points; the Battery saturation term contributes two-thirds of that gain (−61 AIC) and is the term that removes Battery's residual serial correlation. Wind policy adds −14, Gas load growth −3, the July-2025 step −8 once storage is present (−43 alone).

## 4. Primary model coefficients

**MODEL ESTIMATE** (`coefficient_table.csv`).

| Term | Scale | β̂ | IRR | DK SE | 95% CI (DK) | tech×year CR2 SE (p) | Economic reading |
|---|---|---|---|---|---|---|---|
| Wind × IRA level | shift from 2022-08 | +1.704 | 5.50 | 0.353 | [1.01, 2.40] | 0.549 (0.07) | Wind entries ×5.5 relative to its pre-2022 trend |
| Wind × IRA slope | per month after 2022-08 | +0.046 | 1.047 | 0.013 | [0.02, 0.07] | 0.020 (0.09) | +4.7%/month additional drift |
| Gas × LTLF growth | per +10 pp expected 5-yr growth | +0.139 | 1.149 | 0.049 | [0.04, 0.23] | 0.026 (0.01) | observed +56 pp step ⇒ ×2.2 Gas entries |
| Battery × installed storage | per +1 GW (t−1) | −0.241 | 0.786 | 0.051 | [−0.34, −0.14] | 0.065 (0.03) | each GW ⇒ −21% expected Battery entries |
| Battery × July-2025 step | shift from 2025-07 | −1.071 | 0.343 | 0.291 | [−1.64, −0.50] | 0.392 (0.16) | −66% at the policy date, given saturation |

## 5. Does each mechanism survive jointly?

**ROBUSTNESS RESULT** (alone → joint; `coefficient_table.csv`, plot P4).

| Mechanism | Alone | Joint (M5-primary) | Sign | Magnitude | Uncertainty | Fit contribution |
|---|---|---|---|---|---|---|
| A. Wind IRA level / slope | +1.69 / +0.045 | +1.70 / +0.046 | stable | stable (±1%) | unchanged (DK 0.35 → 0.35) | −14 AIC; meaningful |
| B. Gas LTLF growth | +0.139 | +0.139 | stable | stable | unchanged | −3 AIC; marginal in the panel (−4 in the Gas-only model) |
| C. Battery storage | −0.328 | −0.241 | stable | **attenuates 27%** when the July step is added | DK 0.051 → 0.051; CR2 p 0.001 → 0.03 | −61 AIC; dominant |
| D. Battery July-2025 step | −2.171 | −1.071 | stable | **halves** when storage is present | DK 0.21 → 0.29; CR2 p 0.08 → 0.16 | −43 AIC alone → −8 jointly |

A and B are orthogonal to the Battery terms (different technologies; cross-technology correlation of residuals ≤ 0.31) and are unaffected. C and D compete for the same 2025 collapse: together they fit it almost exactly (2025-H2 residual −0.2) but each takes a share from the other.

## 6. Episode decomposition

**MODEL ESTIMATE** (`episode_decomposition.csv`; half-year sums of entries).

| Episode | Observed | Trend | + Wind policy | + Gas load growth | + Battery saturation | Final (+ July step) | Residual (final) | % of baseline residual explained (before step / final) |
|---|---|---|---|---|---|---|---|---|
| Wind 2023-H1 | 18 | 12.1 | 14.8 | 14.8 | 14.8 | 14.8 | +3.2 | 46% / 46% |
| Battery 2023-H1 | 115 | 67.3 | 67.3 | 67.3 | 104.0 | 98.6 | +16.4 | 77% / 66% |
| Gas 2024-H2 | 22 | 13.7 | 13.7 | 18.0 | 18.0 | 18.0 | +4.0 | 51% / 51% |
| Gas 2025-H1 | 10 | 14.8 | 14.9 | 18.1 | 18.1 | 18.1 | −8.1 | −67% / −67% |
| Gas 2025-H2 | 25 | 16.1 | 16.1 | 18.0 | 18.0 | 18.0 | +7.0 | 22% / 22% |
| Battery 2025-H2 | 23 | 144.4 | 143.7 | 143.5 | 42.3 | 23.2 | −0.2 | 84% / 100% |
| Wind 2022-H1 (lull) | 3 | 10.7 | 3.2 | 3.2 | 3.1 | 3.1 | −0.1 | 98% / 98% |
| Battery 2025-H1 | 101 | 124.0 | 123.5 | 123.3 | 64.8 | 88.0 | +13.0 | −58% / 43% |

**INTERPRETATION.** The integrated model explains about half of the Wind 2023-H1 and Gas 2024-H2 excesses, two-thirds of Battery 2023-H1, and all of Battery 2025-H2 — the last mostly by saturation (84%) with the July step closing the remainder and correcting the saturation model's premature 2025-H1 decline. Gas 2025-H1 is made worse by every mechanism (the load-growth regime predicts a level Gas did not deliver in that half) and Gas 2025-H2 is only 22% explained: the two Gas July spikes are the largest unexplained events in the panel.

## 7. Collinearity and identification

**DATA FACT** (`collinearity_common_series.csv`, `collinearity_within_technology.csv`, `vif_M5_primary.csv`). Common-series correlations: trend–IRA regime 0.87, trend–installed storage 0.88, trend–LTLF growth 0.70, LTLF growth–storage 0.87, storage–July step 0.68. Within technology: Wind trend–IRA level 0.87, IRA level–IRA slope 0.77; Gas trend–LTLF 0.70; Battery trend–storage 0.88, storage–step 0.68. VIFs on the weighted design: Wind IRA level 14.4, Wind IRA slope 10.8, Battery storage 12.7, Gas LTLF 5.1, July step 1.8; condition number 250.

**INTERPRETATION — what identifies what.**
- *Wind IRA*: identified by **event timing** — a level shift at a known date against a Wind-specific trend, with the placebo evidence (±6, −12 months) as the discriminating check. The level and slope terms are collinear with each other and with the trend (VIF 10–14); the *sum* of their effect (the post-2022 Wind level) is well determined, their split is not.
- *Gas load growth*: identified by **one publication-vintage change** (April 2024) within the Gas trend. It is a Gas-specific 2024-05 step under another name; it cannot be separated from the Texas dispatchable-policy regime (same months) or from a generic 2024–25 Gas break (Model 3 placebos).
- *Battery storage*: identified by **within-technology curvature** — installed capacity accelerates in 2024–25 while the linear trend does not — and confirmed by **cross-technology heterogeneity** (no other technology loads on it). It is not identified by timing (leads and lags equivalent).
- *Battery July step*: identified by **event timing** (abrupt, no pre-decline) but structurally collinear with the storage acceleration (0.68); with one collapse in the sample the two terms split the effect arbitrarily. Coefficients on C and D must be read as a pair.
- Nothing in the model separates "policy regime" from "expectations regime" from "saturation regime" in 2024–25 beyond the technology-specificity of each loading.

## 8. CAPEX robustness control

**ROBUSTNESS RESULT** (M5-5, 248-row sample). log real CAPEX: −0.40 (DK SE 0.49, tech×year CR2 0.58; p 0.41–0.52); LR vs M5-primary on the same sample 0.4 (p 0.54); ΔAIC +1.6, ΔBIC +5.1. Other mechanisms unchanged on the same sample (Wind level 1.88 → 1.86; Gas 0.119 → 0.125; storage −0.263 → −0.239; step −1.09 → −1.24). **CAPEX remains uninformative after the structural mechanisms are present** — consistent with Model 1 and with the wrong-signed Gas heterogeneity found there.

## 9. Count vs MW confirmation (PPML, final specification)

**MODEL ESTIMATE** (`ppml_mw_confirmation.csv`; DK SE): Wind IRA level +2.38 (IRR 10.8; p < 0.001), slope +0.06; Gas LTLF +0.140 per 10 pp (p 0.06); Battery storage −0.233 per GW (p < 0.001); Battery July step −0.46 (IRR 0.63; p 0.14).

**INTERPRETATION.** Wind, Gas and Battery-saturation mechanisms carry over to proposed capacity with the same signs and similar magnitudes (Wind larger in MW: post-IRA Wind projects were bigger). The July-2025 step is weaker in MW than in counts (−37% vs −66%) because 2025-H2 Battery MW fell less than counts — the few projects that entered were large (MW/project 347 vs 166–205 before; `size_decomposition_halfyear.csv`). The Gas surge is more and larger projects (MW/project ≈ 250 → 650).

## 10. Out-of-sample validation (expanding window by year, no shuffling)

**ROBUSTNESS RESULT** (`oos_expanding_window.csv`; MAE, all technologies pooled; event/step terms usable only when non-zero in the training window).

| Model | 2023 | 2024 | 2025 |
|---|---|---|---|
| trend | 4.19 | 6.66 | 8.31 |
| single Wind IRA | 4.27 | 6.58 | 8.23 |
| single Gas LTLF | 4.19 | **21.44** | 8.34 |
| single Battery storage | 2.80 | **3.56** | 3.03 |
| integrated without July step | 2.91 | 18.41 | 3.07 |
| final integrated | 2.91 | **18.41** | 3.07 |

Per technology in 2025: Battery 6.3 (trend 27.5), Gas 1.8 (1.6), Solar 2.4 (2.4), Wind 1.7 (1.8).

**INTERPRETATION — stated plainly.** The final model forecasts 2023 and 2025 far better than the trend (MAE 2.9 / 3.1 vs 4.2 / 8.3), entirely because of the Battery storage term, and forecasts **2024 much worse** (18.4 vs 6.7) because the Gas load-growth term, estimated on vintages with 7–12% expected growth, is extrapolated to a 64% regime it has never seen. The storage-only model is the best forecaster in every year. In-sample, the integrated model is the best model; out-of-sample, the Gas load-growth term is a liability, which is the honest statement of what a one-step regime variable can and cannot do.

## 11. Residual diagnostics (final model)

**MODEL ESTIMATE.** α = 0.131. Ljung–Box(12) on Pearson residuals: Solar 0.24, Wind 0.85, Battery 0.84, Gas 0.35. Cross-technology residual correlation ≤ 0.31. Half-years with |mean Pearson residual| > 0.5: Gas 2025-H1 (−0.66), Gas 2025-H2 (+0.57), Wind 2020-H2 (−0.53), Wind 2021-H2 (+0.61), Battery 2019-H2 / 2020-H1 (−0.56 / −0.58), Battery 2020-H2 (+0.72). Largest single months (`diag_influential.csv`): the Gas spikes 2024-07 and 2025-07, Wind 2022-09, Battery 2025-02 (33).

**INTERPRETATION.** What remains unexplained is (i) the Gas episodic shape — the lull of 2025-H1 and the July spikes — and (ii) early-sample Wind and Battery noise before either technology's mechanism is active. This is the final model; these residuals are reported, not modelled.

## 12. Technology × mechanism matrix

`technology_mechanism_matrix.csv` (evidence notes in each cell). Summary:

| Mechanism | Solar | Wind | Battery | Gas |
|---|---|---|---|---|
| CAPEX (ATB) | no evidence | weak / mixed | weak / mixed | **contradicted** |
| Relative / policy-adjusted economics | no evidence | moderate | n/a | n/a |
| IRA / federal policy | no evidence | **strong** | weak (2023) / moderate (2025 timing) | no evidence |
| ERCOT load-growth expectations | no evidence | no evidence | contradicted (regime coincidence) | moderate |
| Reliability / reserve margin | no evidence | no evidence | contradicted | no evidence |
| Installed battery saturation | no evidence | no evidence | **strong (association)** | weak / mixed |
| Ancillary-service economics | no evidence | no evidence | weak / mixed | no evidence |
| Arbitrage | not tested | not tested | no evidence | not tested |

## 13. Final questions

**A. What best explains Wind's 2023 increase?** The IRA: a Wind-specific level shift of ×5.5 beginning the month after enactment, persistent, with no positive pre-trend and a uniquely good fit at the true date; it closes about half of the 2023-H1 excess and all of the 2022-H1 lull. Consistent with the contemporaneous ATB relative-LCOE shift. **Level 3.**

**B. What best explains Gas's 2024–2025 regime shift?** A level shift that ERCOT's expected-load-growth series describes (×2.2 from May 2024) but does not date or identify: the pre-trend starts in 2023-H2, earlier breaks fit as well, the Texas dispatchable-policy regime occupies the same months, and the term has no forecasting value. Neither CAPEX (wrong sign), TEF policy, nor reserve margins explain it. **Level 2**, with the episodic timing (July spikes, 2025-H1 lull) unexplained.

**C. What best explains Battery's 2025 collapse?** Both admitted mechanisms, jointly and inseparably: installed-storage saturation reproduces the size of the collapse (84% of the residual) and forecast it out of sample, while the July-2025 federal change dates it. Neither survives alone at its single-mechanism magnitude (storage attenuates 27%, the step halves). **Level 2 (size, saturation) / Level 3 (timing, policy)**; the description "saturation-conditioned collapse coinciding with the policy date" stands.

**D. Does Solar have a distinct mechanism in this project?** No. Standalone Solar entry is a slowly declining trend with no response to any tested variable (all |β| ≤ 0.3). Its main caveat is the data convention: solar-side hybrid MW has exceeded standalone Solar since 2023 and is excluded. **Level 2 (null).**

**E. Does CAPEX explain queue entry after richer controls?** No. −0.40 (SE 0.49), no fit gain, other coefficients unmoved; Gas wrong-signed throughout. **Level 2 (null).**

**F. Which variables have genuine out-of-sample predictive value?** Only installed battery storage (2024 MAE 3.6 vs 6.7 trend; 2025 3.0 vs 8.3). The Wind IRA term helps marginally once the regime is in training; the Gas load-growth term is harmful out of sample; the July-2025 step cannot be forecast.

**G. Which findings are statistically robust but not causally identified?** All four surviving mechanisms. Wind–IRA has the best timing evidence but no within-ERCOT control; Gas–load growth is a one-step regime collinear with policy; Battery–storage is a curvature association with equivalent leads and lags; Battery–July step is a single dated collapse shared with saturation.

**H. Which major episodes remain unexplained?** Gas 2025-H1 (over-predicted by 8 projects) and 2025-H2 (only 22% explained), and the two Gas July spikes (2024-07: 9; 2025-07: 8); the Wind 2021-H2 and early Battery/Wind noise; the exact timing of the Battery collapse if the policy step is not accepted as a mechanism.

**I. One common process or technology-specific regimes?** Technology-specific regimes. Common-slope specifications are rejected wherever tested (load growth, storage, AS: LR p < 0.001), each admitted mechanism loads on exactly one technology, and no common economic variable — CAPEX, prices, reserve margins — explains composition. The ERCOT queue over 2019–2025 is four technologies responding to four different things: a federal policy step (Wind), an expectations/policy regime (Gas), market saturation plus a policy date (Battery), and a slow trend (standalone Solar).

## Files

`nested_model_comparison.csv`, `single_mechanism_fit.csv`, `coefficient_table.csv`, `collinearity_common_series.csv`, `collinearity_within_technology.csv`, `vif_M5_primary.csv`, `episode_decomposition.csv`, `fitted_monthly_nested.csv`, `oos_expanding_window.csv`, `ppml_mw_confirmation.csv`, `size_decomposition_halfyear.csv`, `diag_resid_acf_pacf.csv`, `diag_influential.csv`, `diag_halfyear_residuals.csv`, `diag_resid_crosscorr.csv`, `technology_mechanism_matrix.csv`, `FINAL_FINDINGS_TABLE.csv`, `plots/P1–P4`, `model_objects.rds`, `estimation_log.txt`.

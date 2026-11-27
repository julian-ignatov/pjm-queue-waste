# Solar S1 validation report: annual generation per MW for unseen plants

**Status:** research only.
**Date:** 2026-11-26
**Script:** `08_solar_s1.py`
**Tests:** `tests/test_08_solar_s1.py`

| | |
|---|---|
| Inputs | The frozen outputs of `07_estimation_samples.py`: the solar sample (2,032 plant-years, 333 plants) and `financial_validation_folds_v1`. Their content hashes are checked against the 07 manifest |
| Fixed | No sample filter, fold or spec was changed |
| Not fitted | S2, S3 and the wind models |
| Untouched | The engine, the simulation, the price data and `/compare` |

**Scope of the result:**
- **Predicts generation only.** This model predicts **annual net generation per MW of AC nameplate** (EIA-923 ÷ EIA-860). It says nothing about market revenue.
- **Not causal.** Coefficients describe associations in the 2013–2025 PJM fleet.
- **Aggregates only.** Plant-level predictions are in git-ignored `outputs/`.

---

## Verdict

### **S1 is usable only with wider uncertainty or restricted support.**

**What works.** For a new plant in a pricing zone the model has seen, S1 predicts annual MWh/MW reasonably well:
- mean absolute error 196 MWh/MW (2.2 capacity-factor points) against a mean of 1,657 MWh/MW (CF 0.189);
- MAPE 13%;
- pooled bias −1.3%.

S1 beats the zone + year baseline (S0) on every validation scheme, by a lot for newer vintages.

**What is not yet defensible:**
1. **Intervals for genuinely new plants are too narrow.**
   - The primary 5-fold check is borderline but inside the pre-registered ±5-point tolerance: 80% interval → 76.1% coverage, 90% interval → 87.2%.
   - Coverage fails for newer vintages (73.3% at the 80% level) and for plants entering after the forecast origin (69.0% / 80.5%).
2. **Unseen zones are not supported.** In leave-one-zone-out, coverage collapses (58.7% / 71.9%). Holding out DOM gives a −13% bias.
3. **Recent years are over-predicted.** In the rolling-origin tests for 2023–2025, S1 over-predicts by 4–6%. The cause is a downward trend in the year effects, which also absorb fleet ageing (§5). Averaging historical year effects therefore over-predicts recent and future years.

**Restrictions for financial-model research use:**
- only zones with training support (zones in the training data with ≥ 10 plants; the 6–7-plant pools are flagged as low support);
- vintages beyond 2024+ labelled as extrapolation;
- interval widths reported as **lower bounds** until a calibration method chosen on training data only is pre-registered (decision D1 at the end).

I did **not** widen intervals or change specs after seeing the test results.

---

## 1. Models and training-fold rules

Target: y = log(annual MWh / MW_AC).

| Model | Terms | Parameters |
|---|---|---|
| S0 | pooled-zone FE (11 levels) + year FE | 23 |
| S1 | S0 + COD-vintage bins (≤2014, 2015–17, 2018–20, 2021–23, 2024+) + log MW | 28 |
| S1-C | S0 + continuous COD year (centred in the training fold) + log MW | 25 |

These rules run inside every training fold. Test rows are never used.

| Rule | |
|---|---|
| R1. Robust screen | Training rows with \|y − median\| > 3 × 1.4826 × MAD are dropped before estimation. That is 33 of about 1,625 rows per k-fold, and 41 of 2,032 in the full sample. Test rows are never screened |
| R2. Uncertainty from all training rows | The predictive distribution (smearing, intervals) uses the residuals of **all** training rows. So the low tail removed in R1 stays in the uncertainty |
| R3. Future-year rule | The year effect is replaced by the **equal-weight mean of the training year effects**: every historical year is treated as equally likely, with no knowledge of future weather. The spread of the year effects enters the Gaussian interval. A "year-known" variant is a diagnostic only |
| R4. Unseen categories | An unseen zone gets the plant-weighted mean of the training zone effects. An unseen vintage bin gets the **latest bin seen in training**, labelled as an extrapolation baseline |
| R5. Back-transformation | Mean prediction = exp(xb) × smear. The smear is the Duan smearing factor: the weighted mean of exp(training residual), with weight 1/T_i so each plant counts once. Median prediction = exp(xb). MWh/MW → CF uses the hours in the year (8,760 or 8,784) |
| R6. Intervals for a new plant in a random year | **Primary:** xb + weighted empirical quantiles of the training residuals. **Alternative:** Gaussian, xb ± z·√(σ²_plant + σ²_within + σ²_year), with variance components from a one-way random-effects ANOVA on training residuals |

Rules R1, R2, R3, R5 and R6 were pre-registered in `model_specs/financial_model_specs_v1.json`. R4 is the approved decision.

**Back-transformation check:**
- On synthetic log-normal data with plant and year effects, the smeared mean is within 2% of the true mean, while exp(xb) alone is biased low.
- Empirical intervals reach 80% ± 5 and 90% ± 4 points of coverage when the model is correctly specified.
- Both are tested in `test_08`.

**One side effect.** On the real data the S1 smear is 0.958, below 1. Under rule R3, xb uses the average year effect. Training rows are concentrated in recent years, which have lower year effects. The smear therefore also partly corrects for that year mix (see §5).

---

## 2. In-sample fit (full sample, R1-screened, n = 1,991)

| | R² | Adj. R² |
|---|---|---|
| S0 | 0.291 | 0.283 |
| S1 | 0.380 | 0.371 |
| S1-C | 0.385 | 0.377 |

## 3. Out-of-sample: 5-fold cross-validation grouped by plant (primary)

Each split's R²_oos is computed against its own training mean, then the splits are averaged weighted by rows. Errors are on the bias-corrected mean prediction.

| | R²_oos (log) | R²_oos (level) | MAE MWh/MW (CF pts) | RMSE MWh/MW (CF pts) | Bias | MAPE |
|---|---|---|---|---|---|---|
| S0 | 0.176 | 0.210 | 200.3 (2.29) | 268.8 (3.07) | +2.05% | 13.9% |
| **S1** | **0.211** | **0.290** | **195.8 (2.23)** | **256.0 (2.92)** | **−1.29%** | **13.1%** |
| S1-C | 0.207 | 0.282 | 198.0 (2.26) | 257.2 (2.93) | −1.81% | 13.2% |

Interval coverage and median width (CF points; MWh/MW in brackets):

| | 80% empirical: coverage / width | 90% empirical: coverage / width | Below lower bound (80%) | 80% / 90% Gaussian coverage (80% width) |
|---|---|---|---|---|
| S0 | 0.793 / 7.25 (635) | 0.895 / 9.69 (849) | 12.9% | 0.865 / 0.923 (8.78) |
| **S1** | **0.761 / 6.71 (589)** | **0.872 / 9.10 (797)** | 10.5% | 0.870 / 0.926 (8.79) |
| S1-C | 0.764 / 6.79 (595) | 0.867 / 8.96 (785) | 9.3% | 0.865 / 0.924 (8.91) |

How to read the interval results:
- **Per-fold variation is large.** S1's 80% coverage ranges from 0.672 to 0.821 across folds.
- **Misses fall on both sides.** For S1's 80% interval, 10.5% of outcomes fall below and 13.4% above.
- **Neither interval is calibrated.** The pre-registered empirical interval under-covers slightly. The Gaussian interval over-covers in k-fold (wider by about 2 CF points) but also fails in leave-one-zone-out (§7).
- **Knowing the year would not help.** The "year-known" diagnostic has an MAE of 201 MWh/MW, no better than the year-averaged 196. Year-specific weather is a small share of the error.

## 4. Does adding size and vintage help? (S1 vs S0)

| Scheme | MAE change | Bias S0 → S1 | Notes |
|---|---|---|---|
| Grouped 5-fold | −2.3% (RMSE −4.8%) | +2.1% → −1.3% | R²_oos (log) 0.176 → 0.211 |
| Vintage holdout | **−14.6%** | **−9.0% → −2.2%** | S0 cannot represent newer, higher-yield vintages |
| Rolling origin | −5.4% | +1.7% → +2.5% | |
| Leave-one-zone-out | −9.4% | −0.8% → −4.4% | R²_oos 0.07 → 0.21 |

Multi-year plant averages are the quantity a lifetime cash flow depends on. Error of each plant's multi-year mean, for 255 k-fold plants with ≥ 3 years:

| | MAPE | Median APE | p90 APE |
|---|---|---|---|
| S0 | 10.4% | 7.7% | 21.1% |
| S1 | 9.5% | 7.7% | 18.1% |
| S1-C | 9.6% | 8.2% | 17.2% |

**Conclusion.** Size and vintage help, modestly for a random new plant in a familiar zone and clearly for newer vintages. Most plant-level variation stays unexplained (§5).

## 5. Persistent vs year-to-year variation

One-way random-effects decomposition, log scale:

| Residual of | σ²_plant (persistent) | σ²_within (year to year) | Plant share (ICC) |
|---|---|---|---|
| Raw target, year-demeaned (n = 2,032, unscreened) | 0.0214 | 0.0181 | 0.54 |
| S0, full sample (screened) | 0.0100 | 0.0109 | 0.48 |
| **S1**, full sample (screened) | **0.0081** | **0.0102** | **0.44** |

Note that the raw row and the model rows are not on identical samples, because R1 screening drops 41 rows.

**Reading:**
- About 9% (σ ≈ 0.090 in logs) of a plant's output level is persistent and unexplained by zone, vintage and size. Likely causes: site resource, tracking, DC/AC ratio, shading, availability.
- About 10% (σ ≈ 0.10) varies from year to year within a plant.
- S1 cuts persistent variance by about 19% relative to S0. Raw plant heterogeneity is about 2.6 times S1's residual heterogeneity (the samples differ slightly).
- **The persistent part does not average out over a project's life.** That is why plant-average errors still have a p90 of 18%.

**The year effects are not pure weather.**
- In S1 the year effects fall steadily, to −0.150 in 2025 (cluster SE 0.023), while the vintage effects rise to +0.18.
- Age = year − COD, so year, vintage and age cannot be separated. The year effects absorb a common within-plant decline of about 1.2%/yr in log terms. That is larger than typical module degradation, and is probably a mix of degradation, curtailment, availability and reporting effects. The data cannot separate them.
- S0, without vintage, shows much smaller year effects: their variance is 0.0005, against 0.0026 for S1.
- Consequence: rule R3's equal-weight average treats this decline as random weather. That explains the recent-year over-prediction in §8, and it is the main structural risk for out-of-sample use (decision D2).

## 6. Vintage holdout (COD ≥ 2020 held out: 431 rows, 152 plants)

S1 maps 264 rows in unseen bins (2021–23, 2024+) to the latest training bin, 2018–20.

| | R²_oos (log) | MAE (CF pts) | Bias | 80% / 90% coverage | 80% / 90% width (CF pts) |
|---|---|---|---|---|---|
| S0 | 0.176 | 262.5 (2.99) | −8.96% | 0.594 / 0.733 | 7.28 / 10.33 |
| **S1, category mapping** | **0.341** | **224.3 (2.56)** | **−2.24%** | 0.733 / 0.861 | 7.50 / 10.58 |
| S1-C, continuous COD year | 0.160 | 228.2 (2.60) | +4.86% | 0.775 / 0.937 | 7.84 / 10.95 |

Bias by test vintage:

| | 2018–20 | 2021–23 | 2024+ |
|---|---|---|---|
| S1 mapping | −0.5% | −3.3% | −2.9% |
| S1-C | +3.5% | +4.9% | **+10.9%** |

**Reading:**
- **Category mapping is conservative.** It under-predicts newer plants by about 3%, because their gains are not credited.
- **The continuous trend over-extrapolates.** S1-C's +1.8%/yr COD trend over-predicts the newest plants by 11%.
- The holdout was run once. Per the approved rule, it is **not** used to choose between specs.

## 7. Leave-one-zone-out (11 splits; every test row is in a zone unseen in training)

| | R²_oos (log) | MAE (CF pts) | Bias | 80% / 90% coverage |
|---|---|---|---|---|
| S0 | 0.069 | 281.9 (3.22) | −0.8% | 0.585 / 0.725 |
| **S1** | **0.210** | **255.4 (2.91)** | **−4.4%** | **0.587 / 0.719** |
| S1-C | 0.192 | 259.7 (2.96) | −5.1% | 0.596 / 0.697 |

S1 by held-out zone:

| Held-out zone | Plants | Bias | 80% coverage |
|---|---|---|---|
| DOM | 177 | −13.2% | 0.42 |
| JCPL | 42 | +11.8% | |
| PSEG | 24 | +11.2% | |
| APS | 16 | +11.4% | |
| AEP | 23 | −0.2% | 0.87 |
| Pooled groups | | +2 to +7% | |

**Reading.** Zone effects are material, about ±10% (DOM +7% vs JCPL/PSEG −9%, relative to AEP). Their uncertainty is not in the intervals. **S1 must not be used for a zone with no training support.**

## 8. Rolling origin (origins 2018–2024, test year T+1; 1,642 rows)

| | R²_oos (log) | MAE (CF pts) | Bias | 80% / 90% coverage |
|---|---|---|---|---|
| S0 | 0.208 | 203.5 (2.32) | +1.7% | 0.779 / 0.876 |
| **S1** | **0.201** | **192.4 (2.20)** | **+2.5%** | **0.798 / 0.886** |
| S1-C | 0.177 | 189.3 (2.16) | +3.1% | 0.805 / 0.905 |

| | Rows | MAE | Bias | 80% / 90% coverage |
|---|---|---|---|---|
| New plants only: S1 | 200 | 241.9 | +0.2% | **0.690 / 0.805** |
| New plants only: S0 | 200 | | | 0.685 / 0.795 |

**Reading:**
- S1's bias by origin is −3.6% (2021 test year), then +5.0% (2023 test), +6.0% (2024 test) and +4.3% (2025 test). **Recent years are over-predicted**, consistent with §5.
- 79 rows needed vintage mapping because their bin was absent at the origin.

## 9. Bias by group (S1, grouped 5-fold)

| Group | Bias range | MAPE | 80% coverage | Low support (< 10 plants) |
|---|---|---|---|---|
| Zone | −3.5% to +1.5% | 8–17% | 0.66 (DPL) to 0.92 | pool_COMED (6), pool_MAAC_East (6), pool_MAAC_SW (7), pool_MAAC_West (7) |
| Size: 5–10 / 10–20 / 20–50 / 50–100 / ≥100 MW | −1.4 / −0.9 / −2.5 / −1.6 / +2.0% | 12–14% | 0.74–0.81 | none |
| Vintage: ≤2014 / 15–17 / 18–20 / 21–23 / 24+ | −2.8 / −1.5 / −1.3 / +1.4 / +4.1% | 12–15% | 0.66–0.83 | none (2024+ has 36 rows, all from a single year per plant) |

Under-coverage is concentrated in the oldest vintage (≤2014: 0.66), DPL (0.66) and two small pools.

## 10. Coefficients: full-sample S1 (screened, n = 1,991; standard errors clustered by plant)

Reference categories: zone AEP, year 2013, vintage ≤2014. Associations, not effects.

| Term | Coef. | SE | Term | Coef. | SE |
|---|---|---|---|---|---|
| const | 7.380 | 0.061 | vintage 2015–17 | +0.077 | 0.022 |
| log MW | +0.0175 | 0.0070 | vintage 2018–20 | +0.120 | 0.025 |
| zone DOM | +0.070 | 0.045 | vintage 2021–23 | +0.172 | 0.028 |
| zone JCPL | −0.095 | 0.050 | vintage 2024+ | +0.179 | 0.034 |
| zone PSEG | −0.095 | 0.052 | year 2018 | −0.094 | 0.023 |
| zone APS | −0.092 | 0.056 | year 2020 | −0.102 | 0.022 |
| zone DPL | +0.014 | 0.058 | year 2023 | −0.127 | 0.023 |
| pool_West | +0.042 | 0.057 | year 2024 | −0.145 | 0.023 |
| pool_MAAC_West | −0.070 | 0.065 | year 2025 | −0.150 | 0.023 |

**S1-C:**
- COD year +0.0180/yr (SE 0.0026);
- log MW +0.0135 (SE 0.0067).

Doubling plant size is associated with about +1.2% MWh/MW in S1.

Full tables for S0, S1 and S1-C are in `outputs/solar_s1_metrics_v1.json`.

---

## Decisions needed before S1 feeds the PV-loss model

**D1. Interval calibration.** Choose and pre-register a calibration rule computed **inside training folds**. Candidates:
- nested plant-grouped cross-validation inside each training fold to scale the empirical quantiles;
- adopting the Gaussian variance-components interval.

Then re-evaluate once. Until then, report the current intervals as lower bounds.

**D2. Year-effect / ageing rule.** R3's equal-weight average does not fit a declining year trend. Options, which are research choices and not data-identified:
- (a) weight recent years more;
- (b) an explicit within-plant decline (degradation) assumption applied over project life, with year effects demeaned;
- (c) keep R3 and add the observed recent-year bias as a documented uncertainty band.

**D3. Unseen-zone policy.** Block financial estimates for zones with no training support, or provide them only with an interval inflated by the across-zone variance. My recommendation is to block in V1.

**D4.** Whether to fit S2 (tracking, DC/AC ratio) next. It targets the persistent variance that S1 leaves unexplained (§5).

Per instructions, wind modeling waits for this review.

## Reproduce

```powershell
py research/financial_layer/07_estimation_samples.py build
```

```powershell
py research/financial_layer/08_solar_s1.py
```

```powershell
py -m pytest research/financial_layer/tests -q
```

| Output (git-ignored, in `outputs/`) | Contents |
|---|---|
| `solar_s1_predictions_v1.parquet` | Every test prediction, by model, scheme and split |
| `solar_s1_fold_diagnostics_v1.parquet` | Per-split metrics |
| `solar_s1_models_v1.pkl` | Full-sample parameters and cluster covariance, plus per-split coefficients |
| `solar_s1_metrics_v1.json` | Summaries, coefficients and hashes |

- Rebuilds are byte-identical.
- 97 tests pass: 12 for solar S1, 17 for the estimation samples, plus the existing pricing and LMP tests.

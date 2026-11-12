# Model 2 — Policy / event structure and monthly ERCOT project entry (NB2 family)

**Status:** estimated as specified (technology FE + technology-specific linear trends + technology-specific event terms; NB2 on `new_project_count`; full 336-row panel, with a 248-row CAPEX-sample replication). Associational. No reliability/load-growth or battery-market variables. Nothing committed.
Script: `monthly_model/scripts/model2_policy_nb.R` → `monthly_model/results/model2_policy/`.

Label key — **DATA FACT** / **MODEL ESTIMATE** / **ROBUSTNESS RESULT** / **INTERPRETATION**.

---

## 1. Event timeline

`event_timeline.csv` holds 25 dated events with announcement, enactment, effective and developer-information dates, expected technology effects, source and confidence. Only well-documented events from the research workflow are included. Events modelled in this stage:

| Event (anchor month) | Developer-information date | Terms in the policy model | Expected |
|---|---|---|---|
| Inflation Reduction Act (2022-08) | 2022-07-27 deal / 2022-08-16 enactment | technology-specific level shift + slope change from 2022-08; binned event study | Wind ++, Battery ++ (standalone ITC from 2023-01), Solar +, Gas 0 |
| Standalone-storage ITC effective (2023-01) | 2022-08-16 | Battery level shift from 2023-01 (variant) | Battery ++ |
| Texas SB 2627 / HB 1500 passed (2023-05/06) | 2023-05-28 | Gas level shift from 2023-06 | Gas + |
| TEF application window (2024-04 … 2024-07; queue position required) | 2024-03-21 rule adopted | Gas window indicator | Gas ++ |
| TEF post-window (from 2024-08) | 2024-08-29 selection | Gas level shift | Gas + |
| OBBBA enacted (2025-07-04) | 2025-05-12 House text; 2025-07-04 | Solar/Wind/Battery level shift from 2025-07 (variant: from 2025-05) | Solar/Wind −−, Battery − |

Not modelled here (kept in the timeline): IRA guidance notices (2022-11 … 2025-01), Prop 7 (collinear with the 2023-06 regime), PUCT TEF rule/first loan/2025 top-up, reliability standard, PCM shelving, ECRS launch (battery-market channel reserved), PUCT §25.195 interconnection allowance, EO 14315 / Notice 2025-42 (inside the OBBBA post period), ERCOT load-forecast events (Model 3).

## 2. Models and fit

**MODEL ESTIMATE** (full 336-row sample unless noted).

| Model | k | log-lik | AIC | BIC | α | LR vs M1 (df, p) |
|---|---|---|---|---|---|---|
| M1 baseline: technology FE + technology trends | 8 | −784.4 | 1586.9 | 1621.2 | 0.268 | — |
| M2 IRA event study: technology × 8 event-time bins | 40 | −753.7 | 1589.5 | 1746.0 | 0.191 | 61.4 (32, 0.001) |
| M2 event study, coarse pre-bins (−6…−1 merged) | 36 | — | 1585.3 | 1726.5 | — | — |
| **M2 policy**: IRA level+slope ×4, TEF ×3 (Gas), OBBBA ×3 | 22 | −732.3 | **1510.5** | **1598.3** | 0.122 | 104.3 (14, 7e-16) |
| M2 policy + Battery ITC onset (2023-01) | 23 | −731.7 | 1511.4 | 1603.0 | 0.120 | 105.4 (15, 1e-15) |
| M2 policy, 2025 anchor = House text (2025-05) | 22 | −734.3 | 1514.5 | 1602.3 | 0.125 | 100.3 (14, 4e-15) |
| M2 policy without the Gas post-IRA level/slope | 20 | — | 1509.0 | — | — | — |
| *CAPEX sample (248):* M1 baseline / M1 CAPEX / M2 event study / M2 policy / M2 policy + CAPEX | 8/9/40/22/23 | −575.9/−575.1/−554.5/−539.1/−539.0 | 1169.9/1170.3/1189.0/**1124.1**/1126.0 | 1201.5/1205.4/1329.5/1204.9/1210.4 | | policy vs M1: 73.8 (14, 4e-10) |

**ROBUSTNESS RESULT.** The parsimonious policy model improves on the trend baseline by 76 AIC / 23 BIC points and halves the NB dispersion (0.27 → 0.12). The 32-parameter binned event study does not beat the baseline on AIC and is far worse on BIC — it is a diagnostic tool, not a model. CAPEX adds nothing to the policy model (β̂ = +0.25, DK SE 0.78; ΔAIC +1.9), confirming Model 1.

## 3. IRA event study

**MODEL ESTIMATE** (coarse pre-bins; coefficients relative to ≥ 12 months before Aug 2022, with technology trends; DK 95% CI). Fine-bin coefficients are in `event_study_coefficients.csv`; the fine −6…−4 Wind cell is not estimable (zero Wind entries in Feb–Apr 2022 → β → −36), which is why joint tests use the coarse version.

| Bin | Solar | Wind | Battery | Gas |
|---|---|---|---|---|
| −11…−7 | +0.09 [−0.15, 0.34] | +0.44 [−0.27, 1.14] | +0.25 [−0.53, 1.02] | −0.28 [−1.03, 0.47] |
| −6…−1 | −0.01 [−0.35, 0.33] | −0.69 [−1.84, 0.46] | +0.47 [−0.54, 1.48] | −0.46 [−0.99, 0.06] |
| 0…+3 | +0.11 [−0.30, 0.52] | **+1.46 [0.41, 2.52]** (IRR 4.3) | +0.46 [−0.74, 1.65] | +0.12 [−0.49, 0.73] |
| +4…+6 | −0.27 [−0.72, 0.17] | **+1.34 [0.20, 2.48]** (3.8) | +0.01 [−1.32, 1.34] | −0.69 [−1.75, 0.37] |
| +7…+12 | +0.05 [−0.44, 0.54] | **+1.87 [0.65, 3.10]** (6.5) | +0.44 [−1.08, 1.96] | 0.00 [−0.78, 0.78] |
| +13…+18 | +0.11 [−0.50, 0.73] | **+1.79 [0.41, 3.17]** (6.0) | +0.23 [−1.55, 2.01] | +0.22 [−0.69, 1.14] |
| ≥ +19 | −0.02 [−0.72, 0.67] | **+2.34 [0.47, 4.22]** (10.4) | −0.62 [−2.85, 1.61] | +0.77 [−0.42, 1.96] |

Joint Wald tests (DK): pre-trend bins = 0 — Solar p = 0.40, Wind p = 0.043, Battery p = 0.46, Gas p = 0.19; post bins = 0 — Solar 0.010, Wind 0.039, Battery 7.6e-7, Gas 0.004; immediate 0…+6 — Solar 0.011, Wind 0.025, Battery 7.7e-5, Gas 0.15. Quarter-clustered CR2 SEs are 1.1–1.5× the DK SEs (`event_study_coefficients_coarse_pre.csv`).

**INTERPRETATION.** Wind is the only technology with a clear, immediate, persistent step: entries jump in the first post-enactment quarter (×4) and stay 4–10× the pre-period level relative to trend. Wind's "pre-trend" rejection is a *negative* deviation (the 2022-H1 lull, −0.69), i.e. the opposite of an anticipatory rise — it strengthens rather than weakens the step reading, but it also means the estimated step partly measures recovery from an unusually quiet half-year. Solar shows nothing (all bins within ±0.3). Battery's individual bins are all small and imprecise; the joint significance reflects correlated small positive bins from the pre-period through +12 followed by a negative ≥ +19 bin — a hump, not an event response. Gas's post bins are zero until ≥ +19 (2024-03 onward), which is the 2024–25 Gas surge, unrelated to the IRA.

## 4. Wind 2023-H1

**DATA FACT.** Monthly Wind entries around enactment: 2022-02 … 2022-07 = 0, 0, 0, 2, 0, 0; 2022-08 = 1; 2022-09 = 7; 2022-10 … 2023-06 = 2, 0, 1, 5, 0, 3, 2, 1, 7. Twelve months before Aug 2022: 0.75/month; twelve months after: 2.67/month; months 13–24: 2.25/month.

**MODEL ESTIMATE.** 2023-H1: observed 18; M1 trend fitted 12.1 (residual +5.9); M1 CAPEX 11.7; M2 event study 16.3 (residual +1.7, **71% of the residual explained**); M2 policy 14.9 (+3.1, 47%). 2022-H1 lull: observed 3, M1 10.7, M2 policy 3.1 (98%). Policy-model Wind terms: level +1.73 (IRR 5.6; DK SE 0.36, CR2 0.50 with 12 df; DK CI [1.03, 2.42]); slope +0.044/month (DK 0.013).

**ROBUSTNESS RESULT (placebos, Wind level shift, DK SE, model AIC).** Actual 2022-08: +1.70 (0.35), AIC 1525.8. Moved −6 months (2022-02): +0.83 (0.57), AIC 1537.6. Moved +6 months (2023-02): +0.72 (0.58), AIC 1538.0. Pseudo-break 12 months earlier (2021-08): +0.92 (0.46), AIC 1539.2. Storage-ITC date (2023-01): +1.11 (0.49), AIC 1533.6. The actual date gives the largest, most precise step and the best fit by 8–13 AIC points.

**INTERPRETATION.** The Wind response begins in the month after enactment (September 2022), not before, is uniquely well-timed relative to shifted and pseudo dates, and closes most of the 2023-H1 residual (71% in the event study, 47% with the parsimonious level+slope form). This is the strongest event result in the project. It is still associational: the IRA coincides with the ERCOT-specific 2022–23 environment (post-Uri reliability concerns, transmission planning) and the event study cannot separate the IRA from any other national shock in Aug–Sep 2022; but no such competing shock with Wind-specific timing has been identified in the research workflow.

## 5. Battery 2023-H1

**DATA FACT.** Battery entries 12 months before / after Aug 2022: 11.3 → 16.7 per month; months 13–24: 16.5. 2023-H1 observed 115.

**MODEL ESTIMATE.** 2023-H1: M1 trend fitted 67.3 (residual +47.7); M1 CAPEX 70.4; M2 event study 98.3 (65% explained); M2 policy 98.2 (65%); M2 policy + standalone-ITC onset (2023-01) 107.4 (**84%**). Policy-model Battery terms: IRA level −0.09 (DK SE 0.15), IRA slope **−0.061/month** (DK 0.010); ITC-onset level +0.28 (IRR 1.32; DK SE 0.12, p 0.02) but ΔAIC +0.9 / ΔBIC +4.7 against the model without it.

**ROBUSTNESS RESULT.** Under every placebo date (−6, +6, −12 months, 2023-01) the Battery post-period *slope* is −0.08 to −0.09 with the same precision — the term is capturing the shape of the Battery path (steep rise to 2022, plateau, decline), not anything specific to August 2022. The Battery level effect at enactment is zero. The ITC-onset step is the only Battery term with the expected sign and timing, and it is weak by information criteria.

**INTERPRETATION.** The policy model "explains" 65–84% of the Battery 2023-H1 residual mainly by allowing Battery's trend to bend at 2022-08 (a steeper pre-2022 growth and a flat-to-declining path afterwards), which raises the fitted level for early 2023. That is a description of the hump, not a policy effect. The standalone-storage ITC adds a plausibly timed +32% step at 2023-01, but it is small relative to the surge and not preferred by AIC/BIC. IRA/storage policy is not established as the explanation for Battery 2023-H1; the timing is consistent, the evidence is weak.

## 6. Gas 2024–2025

**DATA FACT.** Gas monthly entries: 2024-01…03 = 1, 1, 3; TEF window 2024-04…07 = 1, 0, 3, **9**; 2024-08…12 = 5, 3, 2, 1, 2; 2025-H1 = 1, 1, 1, 2, 2, 3; 2025-H2 = **8**, 4, 1, 5, 5, 2. Means: 12 months before the window 1.67; window 3.25; post-window to 2025-06 2.09; 2025-H2 4.17.

**MODEL ESTIMATE (policy model).** TEF terms: law (post 2023-06) −0.04 (DK SE 0.30); window +0.375 (IRR 1.45; DK 0.41, CR2 1.11); post-window −0.17 (DK 0.47); joint p = 0.57. Without the Gas post-IRA level/slope terms (which act as a 2022-08 trend break for Gas and are not a policy mechanism): law +0.44 (IRR 1.56, p 0.04), window +0.67 (IRR 1.96, p 0.09), post-window +0.56 (IRR 1.76, p 0.025); AIC 1509.0 vs 1510.5 — the two Gas parameterisations are statistically indistinguishable and mutually collinear.

Episode accounting (observed / M1 / M2 policy / M2 policy without Gas break; % of M1 residual explained):
- 2024-H2: 22 / 13.7 / 14.4 (9%) / 17.6 (47%). The window term captures 2024-07 (9 entries) only partially; 2024-07 remains the most influential observation in the model (Cook's D 0.145).
- 2025-H1: 10 / 14.8 / 16.4 (−32%) / 17.0 (−44%) — every policy variant over-predicts the 2025-H1 lull.
- 2025-H2: 25 / 16.1 / 20.6 (51%) / 16.7 (7%). The 51% comes entirely from the Gas post-IRA slope term (a trend break from 2022-08), not from any TEF term.

**INTERPRETATION.** Texas dispatchable-resource policy events, as dated here, do not explain the Gas acceleration. The TEF window coincides with one large month (2024-07) and the TEF terms are jointly insignificant, wrong-signed for the post-window period in the full model, and unstable across parameterisations. What fits Gas is a steepening trend from 2022–23 onward, which is precisely the kind of pattern a load-growth / reliability expectation variable would be needed to explain. **Gas remains an unexplained structural residual for Model 3.**

## 7. Battery 2025-H2

**DATA FACT.** Battery entries 2024-11 … 2025-06: 19, 20, 14, 33, 18, 15, **3**, 18; 2025-07 … 2025-12: 4, 0, 8, 1, 6, 4. Twelve months before 2025-07: 17.0/month; after: 3.83/month. The decline begins in 2025-07 (May 2025 is one low month followed by a normal June). Event dates: House text 2025-05-12, House passage 2025-05-22, enactment 2025-07-04, EO 2025-07-07, Notice 2025-42 2025-08-15, FEOC effective 2026-01-01.

**MODEL ESTIMATE.** OBBBA Battery level −1.53 (IRR 0.22, −78%; DK SE 0.14; CR2 0.19 with 1.9 df; DK CI [−1.80, −1.25]). Solar +0.21 (DK 0.17), Wind +0.08 (0.30). 2025-H2 accounting: observed 23; M1 144.4 (residual −121.4); M1 CAPEX 129.4; event study 106.6 (31%); policy 23.0 (100%). House-text anchor (2025-05): Battery −1.25 (DK 0.21), AIC 4.0 worse than the enactment anchor.

**ROBUSTNESS RESULT.** With six post-months and one technology-specific dummy, the 100% "explanation" is mechanical: any July-2025 break in Battery would produce it. What the model can say is (i) the break is abrupt, not preceded by a decline (2025-H1 Pearson residuals under M1 are ≈ 0 apart from May), (ii) the enactment month fits better than the House-text month, and (iii) Solar and Wind did not fall after OBBBA — their post-July entries are at or above trend (Solar 6.5/month vs 5.4 before), consistent with a begin-construction rush before the July-2026 deadline rather than with the "strong negative" prior in the timeline.

**INTERPRETATION.** The timing of the Battery collapse is consistent with the July 2025 federal change (FEOC exposure for Chinese-cell storage; earlier House text that would have terminated the storage ITC), and inconsistent with an earlier onset. But timing consistency with one dated event and six post-months is not identification: any ERCOT-specific July-2025 development (battery revenue saturation, PUCT's July-2025 firming draft that initially excluded storage, tariff uncertainty) would fit identically. Policy is *sufficient to fit* and *not shown to be the cause*. The Solar/Wind non-response is itself informative: the federal change did not reduce renewable entry in 2025-H2.

## 8. Effect sizes (policy model; observed and fitted monthly means)

| Window | Technology | Observed mean | M1 fitted | M2 policy fitted |
|---|---|---|---|---|
| IRA −12…−1 / 0…+11 / +12…+23 | Wind | 0.75 / 2.67 / 2.25 | 1.75 / 1.98 / 2.24 | 0.57 / 2.47 / 2.57 |
| IRA −12…−1 / 0…+11 / +12…+23 | Battery | 11.25 / 16.67 / 16.50 | 7.88 / 10.70 / 14.51 | 11.95 / 16.29 / 16.79 |
| IRA −12…−1 / 0…+11 | Solar | 7.92 / 7.17 | 7.62 / 7.05 | 7.50 / 7.15 |
| TEF: 12 m before / window / post to 2025-06 / 2025-H2 | Gas | 1.67 / 3.25 / 2.09 / 4.17 | 1.95 / 2.17 / 2.39 / 2.68 | 1.65 / 3.22 / 2.49 / 3.43 |
| OBBBA: 12 m before / after | Battery | 17.0 / 3.83 | 19.2 / 24.1 | 17.3 / 3.83 |
| OBBBA: 12 m before / after | Solar | 5.42 / 6.50 | 6.08 / 5.73 | 5.73 / 6.51 |
| OBBBA: 12 m before / after | Wind | 3.00 / 3.00 | 2.51 / 2.76 | 2.67 / 3.00 |

Coefficient summary (`policy_model_coefficients.csv`): IRA Wind level IRR 5.6 [2.8, 11.2] (+461%); IRA Wind slope +4.5%/month; IRA Battery level 0.91 [0.68, 1.22]; IRA Battery slope −5.9%/month; IRA Solar level 1.05 [0.84, 1.31]; IRA Gas slope +5.2%/month [1.0, 9.5]; TEF window 1.45 [0.65, 3.25]; OBBBA Battery 0.22 [0.17, 0.29]; OBBBA Solar 1.24 [0.89, 1.73]; OBBBA Wind 1.09 [0.61, 1.94].

## 9. Residual accounting

**MODEL ESTIMATE** (`residual_accounting_episodes.csv`; entries summed over the half-year).

| Episode | Observed | M1 trend | M1 CAPEX | M2 event study | M2 policy | Residual after M2 policy | % of M1 residual explained (event study / policy) |
|---|---|---|---|---|---|---|---|
| Wind 2023-H1 | 18 | 12.1 | 11.7 | 16.3 | 14.9 | +3.1 | 71% / 47% |
| Battery 2023-H1 | 115 | 67.3 | 70.4 | 98.3 | 98.2 (ITC variant 107.4) | +16.8 | 65% / 65% (84% with ITC step) |
| Gas 2024-H2 | 22 | 13.7 | 13.6 | 17.4 | 14.4 (no-Gas-break variant 17.6) | +7.6 | 45% / 9% (47%) |
| Gas 2025-H1 | 10 | 14.8 | 15.4 | 17.5 | 16.4 | −6.4 | worse / worse |
| Gas 2025-H2 | 25 | 16.1 | 17.1 | 17.5 | 20.6 (no-Gas-break 16.7) | +4.4 | 16% / 51% (7%) |
| Battery 2025-H2 | 23 | 144.4 | 129.4 | 106.6 | 23.0 | 0.0 | 31% / 100% (mechanical) |
| Wind 2022-H1 (lull) | 3 | 10.7 | 8.4 | 2.5 | 3.1 | −0.1 | 93% / 98% |
| Battery 2025-H1 | 101 | 124.0 | 97.2 | 86.8 | 104.3 | −3.3 | 38% / 86% |

CAPEX explains none of the episodes (−7% to +12%, apart from the Battery 2025-H1 figure that reflects the 2025 CAPEX step).

## 10. Inference

**ROBUSTNESS RESULT.** For the policy model the three SE families agree on the two large effects (Wind IRA level: model 0.45, DK 0.36, quarter-CR2 0.50; OBBBA Battery: 0.30, 0.14, 0.19) and disagree on the TEF window (model 0.47, DK 0.41, CR2 1.11 with 3 df) and the small IRA terms. Quarter-clustered CR2 degrees of freedom are 2–13, so the CR2 intervals for post-2024 terms are wide. DK is the primary estimator; block/quarter clustering is reported wherever it changes the conclusion (only the TEF window, which is already insignificant under DK). Joint tests are reported for all event-bin groups (`event_study_joint_tests.csv`, `policy_model_joint_tests.csv`).

## 11. Diagnostics

**MODEL ESTIMATE.** Ljung–Box(12) on Pearson residuals, M1 → M2 policy: Solar 0.29 → 0.24; Wind 0.69 → 0.85; Battery 1e-10 → 0.76; Gas 0.52 → 0.24 — Battery's serial correlation, the main failure of Model 1, is removed by the hump/step structure. Cross-technology residual correlation ≤ 0.31 (Solar–Battery). Largest Cook's distances: Gas 2024-07 (0.145; 9 vs 3.4), Gas 2024-05 (0.045; 0 vs 3.2), Wind 2025-07 (0.044), Wind 2022-09 (0.036). Half-years with |mean Pearson residual| > 0.5 after M2: Wind 2020-H2, Wind 2021-H2 (+0.61: the bent pre-IRA Wind trend now under-fits late 2021), Battery 2020-H2, Gas 2020-H1, Gas 2024-H1 (−0.53), Gas 2024-H2 (+0.64), Gas 2025-H1 (−0.57).

**Expanding-window out-of-sample** (policy terms used only if non-zero in the training window; unknown future events set to zero):

| Test year | M1 MAE / RMSE / Poisson deviance | M2 policy MAE / RMSE / deviance |
|---|---|---|
| 2023 | 4.19 / 7.37 / 178.7 | 4.63 / 6.48 / 387.8 |
| 2024 | 6.66 / 10.86 / 269.9 | 3.21 / 4.71 / 114.9 |
| 2025 | 8.31 / 15.20 / 508.7 | 4.13 / 6.57 / 205.0 |

**INTERPRETATION.** Forecasting 2023 from data through 2022, the IRA slope terms (5 post-months in training) extrapolate badly and the policy model is worse than trends; once the IRA regime is a year old, the policy structure halves the forecast error in 2024 and 2025 — but the 2025 gain comes from correctly carrying the IRA-era levels, not from anticipating OBBBA, which the model cannot see in training.

## 12. Visuals

- `plots/P1_ira_event_study.png` — coarse-pre-bin event-study coefficients by technology with DK intervals (Wind step visible; others flat).
- `plots/P2_observed_vs_fitted_M1_M2.png` — observed bars with M1 (dashed) and M2 policy (solid) fitted paths; shows the Wind step, the Battery hump/collapse fit, and the unexplained Gas spikes.
- `plots/P3_residuals_M2.png` — Pearson residuals after M2 by technology.
- `plots/P4_episode_residuals.png` — episode residuals by model.

## 13. Interpretation standard

**A. Does policy/event structure materially improve explanatory power beyond trends?** Yes for the parsimonious form: ΔAIC −76, ΔBIC −23, dispersion halved, Battery serial correlation removed, out-of-sample error halved in 2024–25. But most of the gain comes from three things: the Wind step at 2022-08, the Battery trend bend at 2022-08 (a shape term), and the Battery step at 2025-07 (mechanical with six post-months). The binned event study, the only form that lets the data choose the timing, does not improve on trends by AIC. *(ROBUSTNESS RESULT)*

**B. Does the IRA timing statistically align with Wind 2023-H1?** Yes. The Wind step starts in 2022-09, is 4–10× relative to trend, persists, has no positive pre-trend (the pre-period deviation is negative), and the actual date fits 8–13 AIC points better than dates shifted ±6 months or a pseudo-break 12 months earlier. It closes 47–71% of the 2023-H1 residual. Associational, but the best-timed result in the project. *(MODEL ESTIMATE / ROBUSTNESS RESULT)*

**C. Does IRA / storage policy align with Battery 2023-H1?** Weakly. The IRA level effect for Battery is zero; the residual reduction comes from a trend bend that is date-invariant across placebos; the standalone-ITC step (+32% at 2023-01) has the right sign and timing but is not supported by AIC/BIC. Not established. *(INTERPRETATION)*

**D. Do Texas dispatchable-resource policies explain Gas 2024–2025?** No. TEF terms are jointly insignificant (p = 0.57), unstable across parameterisations, fit one month (2024-07), over-predict 2025-H1 and leave 2025-H2 unexplained unless a Gas trend break dated to the IRA is allowed — which is not a policy explanation. Gas is preserved as an unexplained structural residual. *(MODEL ESTIMATE / INTERPRETATION)*

**E. Do 2025 policy changes explain Battery 2025-H2?** They fit it — the July-2025 step is −78% and abrupt, better timed to enactment than to the House text, with no pre-decline — but the design cannot distinguish OBBBA/FEOC from any other July-2025 ERCOT-specific development, and Solar/Wind show no post-OBBBA decline. Sufficient to fit, insufficient to attribute. *(INTERPRETATION)*

**F. Which target residuals remain large after Model 2?** Gas 2024-H2 (+7.6 of +8.3), Gas 2025-H1 (−6.4), Gas 2025-H2 (+4.4 to +8.3 depending on whether a trend break is allowed); Battery 2023-H1 (+16.8 of +47.7); Wind 2023-H1 (+3.1 of +5.9, small). Battery 2025-H2 is "explained" only by construction. *(MODEL ESTIMATE)*

**G. Which unresolved residual should drive Model 3?** Gas 2024–2025. It is the largest composition shift in the panel, no policy term dated here explains it, and its best empirical description is a steepening trend from 2023 — exactly what the ERCOT load-forecast / reliability expectation channel reserved for Model 3 (LTLF April 2024, large-load queue growth, CDR reserve-margin shortfall) would be expected to produce. The second candidate is the Battery 2025-H2 collapse, where a market-revenue/saturation variable is needed to compete with the July-2025 policy step. *(INTERPRETATION)*

## Files

`event_timeline.csv`, `model_comparison.csv`, `event_study_coefficients.csv`, `event_study_coefficients_coarse_pre.csv`, `event_study_joint_tests.csv`, `policy_model_coefficients.csv`, `policy_model_joint_tests.csv`, `effect_sizes_windows.csv`, `residual_accounting_episodes.csv`, `fitted_monthly_all_models.csv`, `wind_around_ira_monthly.csv`, `battery_around_ira_monthly.csv`, `gas_2024_2025_monthly.csv`, `battery_2025_pre_event_months.csv`, `placebo_ira_anchor.csv`, `diag_ljungbox.csv`, `diag_resid_crosscorr_M2.csv`, `diag_influential_M2.csv`, `diag_episodes_halfyear_M1_M2.csv`, `oos_expanding_window.csv`, `plots/P1–P4`, `model_objects.rds`, `estimation_log.txt`.

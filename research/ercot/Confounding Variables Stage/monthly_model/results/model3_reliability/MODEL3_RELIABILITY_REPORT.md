# Model 3 — ERCOT load-growth / reliability expectations and Gas entry

**Status:** estimated. Gas-only NB2 on `new_project_count` (primary), PPML on `new_mw` (secondary), expectation variables as publication-vintage step functions built from ERCOT's own CDR and long-term load-forecast publications. No battery-market variables. Associational. Nothing committed.
Script: `monthly_model/scripts/model3_reliability_nb.R` → `monthly_model/results/model3_reliability/` (source tables in `source_data/`).

Label key — **DATA FACT** / **MODEL ESTIMATE** / **ROBUSTNESS RESULT** / **INTERPRETATION**.

---

## 1. Data inventory (repository)

**DATA FACT.** The repository contains: realized monthly ERCOT load (EIA hourly demand → monthly average/peak, `Stage 1/R Scripts/Ercot Demand.R`); monthly operating capacity by fuel (`coal_mw, gas_mw, nuclear_mw, solar_mw, wind_mw, storage_mw`; construction script absent, values step monthly, consistent with EIA-860M nameplate); DAM/Henry Hub prices; an ELCC table for 2024–25 (`Stage 1/CSV/ercot_elcc_exact_2024_2025.csv`). There is **no** forecast peak, CDR reserve margin, load-forecast revision, large-load request, or resource-adequacy series anywhere in the project. Everything in §3 was built from ERCOT publications in this stage.

## 2. The existing `firm_headroom_gw` variable

**DATA FACT (verified to 1e-14).** `firm_headroom_gw = (coal_mw + gas_mw + nuclear_mw − peak_load_mw) / 1000`: installed thermal nameplate minus the **realized** monthly peak load. Thermal capacity moves within 83–87 GW over the whole sample, so the variable is essentially the seasonal peak-load cycle with the sign flipped (r = −1.00 with `peak_load_mw`; ACF(12) = 0.68). It is contemporaneous, realized, monthly, not interpolated, and carries no forward-looking information. It is used only as G1 (with lagged bins) and never together with `peak_load_mw`.

## 3. Expectation series constructed (publication-vintage step functions)

Sources are archived at `source_data/` (`ercot_cdr_vintages.csv` with URLs and the report rows used; `ercot_ltlf_vintages_raw.csv` extracted from ERCOT's "Monthly Peak Demand and Energy Forecast" workbooks; `ercot_ltlf_publication_dates.csv`). Availability rule: a publication is usable from the first full month after its publication date (for the 2024 LTLF, after the first public presentation of the figures on 2024-04-24; the workbook was posted 2024-07-18 and is used as a sensitivity).

**A. ERCOT long-term load forecast (LTLF), 7 vintages** (`ltlf_vintage_table.csv`):

| Vintage | Public | Peak y0 (GW) | y0+3 | y0+5 | 2030 | Expected 3-yr growth | Expected 5-yr growth | Revision at y0+3 vs prior vintage |
|---|---|---|---|---|---|---|---|---|
| 2019 | 2018-12-11 | 74.9 | 80.5 | 83.7 | — | +7.5% | +11.8% | — |
| 2020 | 2019-12-16 | 76.7 | 81.6 | 84.2 | — | +6.4% | +9.8% | −0.6% |
| 2021 | 2020-12-28 | 77.2 | 81.3 | 82.8 | 85.8 | +5.2% | +7.2% | −2.1% |
| 2022 | 2022-02-10 | 77.6 | 81.1 | 82.7 | 85.2 | +4.5% | +6.7% | −1.2% |
| 2023 | 2023-01-18 | 82.3 | 87.1 | 89.1 | 90.3 | +5.9% | +8.2% | +6.3% |
| 2024 (HB 5066 loads) | 2024-04-24 (xlsx 2024-07-18) | 86.0 | 121.1 | 140.9 | 148.0 | **+40.8%** | **+63.8%** | **+36.9%** |
| 2025 ERCOT-adjusted | 2025-04-08 | 85.8 | 121.5 | 138.9 | 138.9 | +41.7% | +62.0% | −11.5% |

The 2025 TSP-provided (unadjusted) forecast implies +122% five-year growth; ERCOT's own adjusted series is used as primary.

**B. ERCOT CDR, 15 editions Dec 2018 → Dec 2025** (`cdr_vintage_table.csv`): forecast summer peak and planning reserve margin (PRM) for the five summers after publication. Second-summer PRM (`cdr_prm_h2`): 10.7 (Dec 2018) → 15–27 (2019–20) → 35–46 (2021–May 2023) → 46.7 (Dec 2023) → 54.4 (May 2024, base case excluding new large loads) → **5.2 (Dec 2024, published 2025-02-12, incorporating NPRR1180 officer-letter loads)** → 9.0 (May 2025) → 11.4 (Dec 2025). Forecast demand growth over the five-year window: 5–10% in every edition through May 2024, then 58% (Dec 2024), 48%, 49%.

**C. Large-load requests.** No reproducible monthly/quarterly series is retrievable (ERCOT's status reports are not linked as files). Public dated points (Jan 2023: 38 GW, mostly crypto; end-2024: 63 GW; Nov 2025: 226–233 GW, >70% data centers) are recorded in `source_data/large_load_public_datapoints.csv` and **not** used as a regressor.

**D. Ex ante "major revision" rule:** |3-year-ahead LTLF revision| > 10% → the 2024 vintage (+36.9%) and 2025 (−11.5%); CDR second-summer PRM change < −10 pp → Dec 2024 (−49.2 pp). The 2024 LTLF is the event used in §6.

**INTERPRETATION.** Two things happened in the expectation data: a single, enormous upward step in expected load growth (from ≈8% to ≈64% over five years) that became public in April 2024, and a methodology-driven collapse of published reserve margins ten months later. Everything that follows is, in effect, an assessment of whether Gas entry moved with that step.

## 4. Gas-only count models

**DATA FACT.** Gas monthly entries: mean 1.7, 18 zero months; 2024-07 = 9 and 2025-07 = 8 are the two largest months in the series. Seasonality for Gas alone is weakly supported (quarter dummies: LR p = 0.026, ΔAIC −3.2, driven by the July months); G0 is kept trend-only for comparability with Models 1–2, with a quarter-dummy variant reported.

**MODEL ESTIMATE** (`gas_count_model_coefficients.csv`, `gas_count_model_comparison.csv`; n = 84 unless noted).

| Model | Variable (scale) | β̂ | IRR | HAC SE (p) | Block-CR2 SE (p, blocks) | ΔAIC vs own null |
|---|---|---|---|---|---|---|
| G0 trend | — | — | — | — | — | AIC 281.8 |
| G-policy (TEF ×3) | — | — | — | — | — | −0.3 |
| G1a | realized headroom, t (per GW) | −0.012 | 0.988 | 0.013 (0.35) | — | +0.6 |
| G1b (n = 75) | headroom t−1…−3 (GW) / t−4…−9 | −0.003 / +0.064 | 0.997 / 1.066 | 0.014 (0.80) / 0.032 (0.05) | — | −5.8 |
| **G2a** | **LTLF expected 5-yr growth (per +10 pp)** | **+0.139** | **1.149** | **0.049 (0.004)** | **0.048 (0.07, 7)** | **−4.1** |
| G2b | LTLF expected 3-yr growth (per +10 pp) | +0.224 | 1.251 | 0.075 (0.003) | 0.074 (0.07, 7) | −4.5 |
| G2c (n = 60) | LTLF 2030 peak (per GW) | +0.009 | 1.009 | 0.006 (0.18) | 0.005 (0.23, 5) | — |
| G3a (n = 72) | LTLF 3-yr-ahead revision (per +10 pp) | −0.023 | 0.977 | 0.091 (0.80) | 0.109 (0.86, 6) | +1.9 |
| G3b (n = 79) | CDR fixed-year demand revision (per +10 pp) | −0.262 | 0.769 | 0.089 (0.003) | 0.091 (0.13, 13) | −21.2 |
| G4a | CDR PRM 2nd summer (per pp) | −0.008 | 0.992 | 0.007 (0.23) | 0.009 (0.45, 14) | 0.0 |
| G4b | CDR PRM 3rd summer (per pp) | −0.006 | 0.994 | 0.005 (0.21) | 0.007 (0.44, 14) | −0.1 |
| G4c | CDR minimum 5-yr PRM (per pp) | −0.004 | 0.996 | 0.005 (0.42) | 0.008 (0.62, 14) | +1.1 |
| G4d | CDR 5-yr demand growth (per +10 pp) | +0.082 | 1.085 | 0.070 (0.24) | 0.109 (0.51, 14) | +0.5 |

Combined and policy-controlled (`gas_reliability_vs_policy*.csv`): LTLF growth5 + CDR PRM h2 (G4): +0.127 (HAC p 0.03, CR2 p 0.07) and −0.004 (ns), AIC 279.3 (worse than G2a alone, 277.6); the two series are uncorrelated (r = −0.04). Policy only: AIC 281.5. LTLF growth5 + policy: AIC 281.8, growth5 +0.220 (HAC p < 0.001 but CR2 p 0.48) with the TEF post-window term turning to −0.96 — the two 2024 regimes are collinear and offset. LTLF growth5 + CDR + policy: AIC 282.3.

**Sign convention.** For reserve margins the hypothesis is "lower expected reserve margin → more Gas entry", so the expected coefficient is negative: G4a's −0.008/pp means a 10-pp *decrease* in the published second-summer PRM is associated with +8% expected Gas entries (IRR 1.08), with a CI that comfortably includes zero. For the growth variable the hypothesis is positive: +0.139 per 10 pp means the observed step from 8% to 64% expected five-year growth (+56 pp) implies ×exp(0.0139 × 56) ≈ **2.2× expected monthly Gas entries** (from ≈1.4 to ≈3.0 per month in the fitted path).

**INTERPRETATION.** Among the expectation measures only the *level of expected load growth* (LTLF) has the hypothesised sign, a fit improvement and any robustness; the reserve-margin measures (CDR PRM at any horizon), the CDR demand growth, and realized headroom do nothing. The CDR fixed-year revision (G3b) has a large wrong-signed coefficient: its two large values are the Dec 2024 upward revision (+19%, available 2025-03…05, when Gas entries were 1–2/month) followed by the May 2025 downward revision (−16%, available from 2025-06, when entries surged) — a methodology artefact, not a behavioural response.

## 5. Block-level companions and information count

**ROBUSTNESS RESULT** (`block_level_companions.csv`). LTLF growth5 takes **7 distinct values** in 84 months; CDR PRM h2 takes 14. At block level (one observation per vintage): LTLF growth5 OLS on log mean Gas count with a trend: +1.14 per unit (SE 0.35; = +0.114 per 10 pp), block NB +1.27 (SE 0.51) — the association survives with 7 blocks and 4 residual df, but it is one high block (2024) and one very high block (2025) against five low ones. CDR PRM h2: −0.007/pp (SE 0.006), not distinguishable from zero. Leave-one-vintage-out for growth5: +0.110 to +0.186 per 10 pp across the seven drops — stable because the 2024 and 2025 blocks carry the same information (dropping either leaves the other). Leave-one-CDR-edition-out for PRM h2: −0.006 to −0.009 except −0.018 (drop May 2024) and +0.003 (drop May 2025) — unstable.

## 6. Event study around the 2024 load-forecast revision

**MODEL ESTIMATE** (`event_study_ltlf2024_*.csv`; event month 2024-05; reference ≥ 7 months before; HAC SE):

| Bin | β̂ | IRR | 95% CI |
|---|---|---|---|
| −6…−1 (Nov 2023–Apr 2024) | **+0.51** | 1.66 | [0.19, 0.82] |
| 0…+3 (May–Aug 2024) | +1.36 | 3.91 | [0.81, 1.92] |
| +4…+9 | +0.44 | 1.56 | [−0.04, 0.93] |
| +10…+15 | +1.16 | 3.17 | [0.53, 1.78] |
| ≥ +16 | +1.15 | 3.14 | [0.60, 1.69] |

Pre-trend test: p = 0.002 (the six months before the release are already elevated); post 0…+9: p < 0.001; all post: p < 0.001. AIC 279.3 vs 281.8 (five extra parameters).

**ROBUSTNESS RESULT (timing placebos, level + slope break; `placebo_event_timing.csv`).** Actual anchor 2024-05: level +0.73 (HAC 0.39), joint p 0.010, AIC 279.5. Anchor −6 months (2023-11): level +0.63, slope +0.026/month, joint p 0.0002, **AIC 278.8 (better)**. Anchor −12 months (2023-05): joint p < 0.0001, **AIC 278.9 (better)**. Anchor +3 months (the workbook posting month, 2024-08): level +0.14, joint p 0.53, AIC 283.9 (worse). Anchor +6 months: AIC 282.4.

**INTERPRETATION.** The Gas rise is not a step at the forecast release. Entries were already above trend in the six months before April 2024, and a break dated six or twelve months earlier fits at least as well. What the data show is a gradual regime change beginning in 2023-H2, punctuated by two July spikes (2024-07: 9 entries; 2025-07: 8) that no smooth or step specification captures. The April 2024 forecast is better read as ERCOT codifying expectations that developers and transmission providers were already acting on (the officer-letter loads in that forecast came from the TSPs' own interconnection pipelines) than as a shock that triggered entry.

## 7. Distributed lags and timing

**MODEL ESTIMATE.** Realized headroom bins: t−1…−3 ≈ 0; t−4…−9 +0.064/GW (HAC p 0.05) — positive, i.e. *more* headroom 4–9 months earlier is followed by more entries; this is the winter-headroom → July-entry seasonal pattern, not a scarcity response. For the publication-vintage variables, lags are step alignments: the LTLF growth5 result depends on the availability date — with the workbook posting date (2024-08) instead of the public presentation (2024-05), β̂ falls from +0.139 to +0.064 per 10 pp (HAC p 0.32, no fit gain). The difference is one month: 2024-07 (9 entries) is "post" under the April date and "pre" under the July date.

## 8. Placebos / falsification

- **Lead placebo** (`placebo_lead_and_posting.csv`): next LTLF vintage's growth5 +0.084 per 10 pp (HAC 0.053, p 0.12; n = 76) — smaller than the base coefficient but not zero, consistent with a gradual rise that any 2024–25 regime indicator picks up. Next CDR PRM h2: −0.017/pp (p 0.003) — the *future* reserve margin "predicts" current entries better than the current one, which confirms the CDR association is a 2025-period coincidence, not a response to publication.
- **Technology placebo** (`pooled_interaction_*.csv`; pooled NB with technology FE + trends, DK SE): LTLF growth5 per 10 pp — Gas +0.139 (0.049), Wind +0.068 (0.068), Solar −0.025 (0.025), **Battery −0.185 (0.064)**; heterogeneity LR p < 0.001; common-slope estimate −0.04. CDR PRM h2 per pp — Gas −0.008 (0.007), Battery +0.029 (0.008), Solar/Wind ≈ 0. The variable is not a generic time effect (Solar and Wind do not respond), and Gas is the only technology with a positive response — but Battery's strongly negative loading shows the same regime coincides with the Battery collapse, so the "dispatchable-capacity demand" reading is supported only in the sense that Gas is the sole positive responder.
- **Timing placebo:** §6 — earlier pseudo-breaks fit as well as the true date.

## 9. MW model and project-size decomposition

**MODEL ESTIMATE (PPML on Gas MW; `gas_mw_ppml_coefficients.csv`).** LTLF growth5: +0.140 per 10 pp (HAC 0.074, p 0.06; CR2 p 0.15) — the same magnitude as for counts; CDR PRM h2: −0.009/pp (ns). With policy controls the growth5 coefficient inflates to +0.386 (HAC p < 0.001, CR2 p 0.14) through the same collinearity as in the count model. Gamma model of average project size given entry: +0.074 per 10 pp (HAC p 0.13; CR2 p 0.02) — projects entering under the high-growth regime are larger.

**DATA FACT (size decomposition, half-years; `gas_size_decomposition_halfyear.csv`).**

| Half | Projects | MW | MW per project | Median project MW |
|---|---|---|---|---|
| 2023-H1 | 6 | 1,467 | 245 | 189 |
| 2023-H2 | 10 | 2,887 | 289 | 213 |
| 2024-H1 | 9 | 6,007 | 667 | 750 |
| 2024-H2 | 22 | 8,005 | 364 | 234 |
| 2025-H1 | 10 | 6,447 | 645 | 711 |
| 2025-H2 | 25 | 16,459 | 658 | 717 |

**INTERPRETATION.** The Gas surge is **both** more projects and larger projects: MW per project roughly doubled from ≈250–290 MW (2023) to ≈650–670 MW (2024-H1, 2025-H1, 2025-H2), and 2025-H2 combines the largest count (25) with the large size. Counts and MW therefore tell the same story in 2025-H2; 2024-H1 and 2025-H1 are "few but large" half-years that the count models read as lulls.

## 10. Episode accounting

**MODEL ESTIMATE** (`episode_accounting_gas.csv`; Gas projects, half-year sums; "% explained" = 1 − |residual|/|M1 residual|).

| Episode | Observed | M1 pooled trend | M2 pooled policy | G0 Gas trend | G-policy | G2 LTLF growth5 | G4a CDR PRM | G4 LTLF + CDR | G4 + policy | Residual after G4 | % of M1 residual explained (G2 / G4 / G4+policy) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2024-H1 | 9 | 12.7 | 15.3 | 12.7 | 14.8 | 11.4 | 11.3 | 10.8 | 14.2 | −1.8 | 36% / 50% / −42% |
| 2024-H2 | 22 | 13.7 | 14.4 | 13.8 | 17.6 | 18.0 | 11.6 | 16.4 | 15.1 | +5.6 | 51% / 32% / 16% |
| 2025-H1 | 10 | 14.8 | 16.4 | 14.9 | 17.0 | 18.1 | 16.8 | 18.6 | 17.7 | −8.6 | −64% / −79% / −59% |
| 2025-H2 | 25 | 16.1 | 20.6 | 16.2 | 16.7 | 18.0 | 20.0 | 19.6 | 19.2 | +5.4 | 21% / 40% / 35% |

**INTERPRETATION.** The load-growth regime variable lifts the whole fitted Gas path from ≈1.4 to ≈3 per month from May 2024, which recovers 21–51% of the two H2 surges but makes the 2025-H1 lull *worse* (fitted 18 vs observed 10). It explains the level shift, not the episodic shape.

## 11. Model comparison and out-of-sample

| Model | n | k | log-lik | AIC | BIC | α | Ljung–Box(12) p | OOS MAE 2024 / 2025 |
|---|---|---|---|---|---|---|---|---|
| G0 trend | 84 | 2 | −137.9 | 281.8 | 289.1 | 0.174 | 0.51 | 1.71 / 1.58 |
| G0 + quarter | 84 | 5 | −133.3 | 278.5 | 293.1 | 0.088 | 0.35 | — |
| G-policy (TEF) | 84 | 5 | −134.7 | 281.5 | 296.1 | 0.131 | 0.31 | 1.67 / 1.69 |
| G1 headroom (t) | 84 | 3 | −137.2 | 282.4 | 292.1 | 0.160 | 0.44 | — |
| G2 LTLF growth5 | 84 | 3 | −134.8 | 277.6 | 287.4 | 0.128 | 0.35 | **62.4** / 1.81 |
| G3 LTLF revision | 72 | 3 | −116.3 | 240.5 | 249.6 | 0.116 | 0.47 | — |
| G4a CDR PRM h2 | 84 | 3 | −136.9 | 281.8 | 291.5 | 0.159 | 0.52 | 1.75 / 1.70 |
| G4 LTLF + CDR | 84 | 4 | −135.7 | 279.3 | 291.4 | 0.125 | 0.38 | 2.83 / 1.93 |
| G4 + policy | 84 | 7 | −134.1 | 282.3 | 301.7 | 0.102 | 0.31 | — |
| G4 + quarter | 84 | 7 | — | 276.6 | — | — | — | — |

**ROBUSTNESS RESULT.** The expanding-window forecast for 2024 with the LTLF model is unusable (MAE 62): trained on 2019–2023, the regressor ranges 6.7–11.8%; in 2024 it jumps to 63.8%, and the log-linear extrapolation explodes. This is the empirical statement that the variable has one informative step, outside the support of anything before it. In 2025 no model beats the trend by more than 0.1 project/month.

## 12. Diagnostics (G4)

**MODEL ESTIMATE.** α = 0.125 (NB required: Poisson Pearson χ²/df ≫ 1 in G0). Ljung–Box(12) p = 0.38; residual ACF within bands. Influence: 2024-07 (Cook's D 0.37; 9 observed vs 2.7 fitted), 2025-07 (0.14), 2019-08 (0.11). The result is not driven by a single forecast vintage (§5) but the 2024 timing is driven by a single month (§7).

## 13. Interpretation standard

**A. Do load-growth expectations improve explanation of Gas project entry?** Modestly and only as a regime level. The ERCOT expected five-year peak growth (7 vintages) has the hypothesised sign, ΔAIC −4 vs trend, HAC p ≈ 0.004, block-CR2 p ≈ 0.07 with 7 blocks, and survives leave-one-vintage-out. It is the only expectation variable with any explanatory content. *(MODEL ESTIMATE / ROBUSTNESS RESULT)*

**B. Does reliability / expected firm-capacity scarcity improve explanation?** No. CDR planning reserve margins at the 2nd/3rd/minimum horizon, CDR demand growth and realized firm headroom add nothing (ΔAIC ≥ 0, HAC p ≥ 0.2, unstable across editions, and a lead placebo that "works" better than the actual series). *(MODEL ESTIMATE)*

**C. Which variable performs best?** LTLF expected 5-year (or 3-year) peak growth — but it is effectively a May-2024 step (one informative revision). *(MODEL ESTIMATE)*

**D. Is the relationship correctly timed?** Not cleanly. Gas entries were already elevated in the six months before the forecast's public release (pre-trend p = 0.002); breaks dated 6–12 months earlier fit at least as well; and the coefficient halves if the forecast is dated to its workbook posting (July 2024) instead of the April presentation, because the decisive month is 2024-07. The forecast looks like a codification of expectations that were already moving, not a trigger. *(ROBUSTNESS RESULT)*

**E. Is the relationship robust to policy controls?** The 2024 load-forecast regime and the 2024 TEF regime are the same months and cannot be separated: adding TEF terms inflates the growth coefficient (+0.22) while driving the TEF post-window term to −0.96, with a worse AIC. Neither "reliability beyond policy" nor "policy beyond reliability" is identified in this sample. *(ROBUSTNESS RESULT)*

**F. Does it explain 2024-H2?** Partly: 51% (LTLF alone) / 32% (with CDR) of the M1 residual; the 2024-07 spike (9 entries, the TEF application deadline month) remains the largest influential observation. *(MODEL ESTIMATE)*

**G. Does it explain 2025-H2?** Partly: 21–40%. And it *worsens* 2025-H1 (over-predicts a lull by 8 projects). *(MODEL ESTIMATE)*

**H. Counts, MW, or both?** Both, with the same magnitude (+0.14 per 10 pp on counts and on MW) and a positive average-size effect; the surge is more *and* larger projects (MW per project ≈ 250 → 650). *(MODEL ESTIMATE / DATA FACT)*

**I. Is the effect economically meaningful?** The point estimate implies the observed expectation step (+56 pp) roughly doubles expected monthly Gas entries (≈1.4 → ≈3.0), which is the size of the observed regime change. It is not a marginal effect that can be extrapolated — there is one such step in the data. *(INTERPRETATION)*

**J. Does Model 3 materially reduce the Gas residual left by Model 2?** Only for the H2 surges (residuals 8.3 → 5.6 and 8.9 → 5.4); 2025-H1 gets worse; net, the four half-years' absolute residuals fall from 25.7 (M1) to 21.4 (G4). *(MODEL ESTIMATE)*

**K. Major explanatory channel or still unexplained?** Load-growth expectations are the best-supported *description* of the Gas regime change and the only expectation variable that is technology-specific in the expected direction (Gas positive, Solar/Wind flat, Battery negative). But with one informative revision, a pre-trend, timing that shifts with a one-month dating choice, perfect collinearity with the Texas policy regime, and no explanation of the episodic July spikes or the 2025-H1 lull, it cannot be called an identified driver. Gas remains **partly explained as a level shift beginning in 2023-H2 and unexplained in its timing and episodes**. The honest conclusion is that this sample cannot separate "expected load growth" from "Texas dispatchable policy" from "a 2024–25 gas regime" — they are the same 20 months. *(INTERPRETATION)*

## Files

`source_data/` (CDR and LTLF vintage tables with URLs, publication dates, large-load datapoints), `ltlf_vintage_table.csv`, `cdr_vintage_table.csv`, `reliability_series_monthly.csv`, `gas_monthly_analysis_data.csv`, `gas_count_model_coefficients.csv`, `gas_count_model_comparison.csv`, `gas_reliability_vs_policy.csv`, `gas_reliability_vs_policy_coefficients.csv`, `block_level_companions.csv`, `block_level_data.csv`, `event_study_ltlf2024_coefficients.csv`, `event_study_ltlf2024_tests.csv`, `placebo_event_timing.csv`, `placebo_lead_and_posting.csv`, `leave_one_ltlf_vintage_out.csv`, `leave_one_cdr_edition_out.csv`, `pooled_interaction_ltlf_growth5.csv`, `pooled_interaction_cdr_prm_h2.csv`, `gas_mw_ppml_coefficients.csv`, `gas_size_decomposition_halfyear.csv`, `episode_accounting_gas.csv`, `gas_fitted_monthly.csv`, `oos_expanding_window_gas.csv`, `diag_G4_*.csv`, `plots/P1–P4`, `model_objects.rds`, `estimation_log.txt`.

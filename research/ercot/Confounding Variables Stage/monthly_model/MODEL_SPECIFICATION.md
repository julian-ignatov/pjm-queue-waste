# Model Specification — ERCOT technology-month queue-entry panel

**Scope:** specification only. Nothing here has been estimated. The only computations behind this document are descriptive inspections of the canonical panel (`diagnostics/spec_inputs/distribution_inspection.txt`, reproducible from the R snippet logged there). No upstream data were modified.

Panel: `monthly_model/data/ercot_technology_month_panel.csv` — 336 rows = 4 technologies × 84 months (2019-01…2025-12); standalone-technology convention (hybrids excluded, kept for §14).

---

## 1. Modeling objectives

| # | Question | Operational target |
|---|---|---|
| Q1 | What explains monthly entry (projects, MW) by technology? | Levels models on `new_project_count`, `new_mw` |
| Q2 | Do technology-specific expected economics (ATB) explain entry after time, policy, financing and system controls? | ATB families E1–E4 under two identification schemes (§4) |
| Q3 | Can the 2023 Wind increase be explained statistically? | Wind sub-model + IRA event study with technology-specific effects |
| Q4 | Can the 2024–25 Gas ↑ / Battery ↓ shift be explained? | Paired Gas/Battery count models + contrast model (§9) |
| Q5 | Which relationships are robust, economically meaningful and correctly timed? | Lag/lead placebo design (§6), rolling validation (§13), block-level inference (§7) |

Guiding constraints: ATB provides at most 7 true values per technology (28 technology × vintage blocks; Solar/Wind comparable from vintage 2021 = 5 blocks each; Battery has no 2023 CAPEX). Every ATB inference must be reported at that granularity. Common-to-all-technologies variables (DAM, Henry Hub, headroom, load growth, federal policy) cannot be identified once month effects are included with only four cross-sectional units (§4).

## 2. Outcome definitions (with inspection results)

### 2.1 Primary outcomes

**`new_project_count`** (projects entering per technology-month)

| Tech | mean | var | var/mean | zero share | max | ACF(1) | ACF(3) | Ljung-Box p (detrended) |
|---|---|---|---|---|---|---|---|---|
| Battery | 10.2 | 68.9 | 6.7 | 8% | 36 | 0.46 | 0.50 | 0.0003 |
| Solar | 7.5 | 13.8 | 1.8 | 0% | 16 | 0.09 | −0.12 | 0.33 |
| Gas | 1.7 | 2.8 | 1.7 | 21% | 9 | 0.34 | 0.18 | 0.27 |
| Wind | 1.9 | 3.2 | 1.7 | 26% | 7 | 0.13 | 0.16 | 0.86 |

- Distribution: non-negative integers, overdispersed (strongly for Battery; mildly for the others). Zeros are structural for Gas/Wind (small-count processes), not a separate regime — counts of 0 and 1 are the modal outcomes.
- Interpretation: number of developer decisions to file an INR. Cleanest behavioural unit; robust to one giant project.
- Strengths: well-defined likelihood (Poisson/NB), exact zeros, count-data inference; no compositional constraint.
- Weaknesses: ignores project size (Gas mean 354 MW vs Battery 177 MW per project; Gas size CV 0.93). Battery persistence violates independence unless modelled.
- Verdict: **Negative Binomial (NB2)** is required for Battery and nests Poisson for the others; a Poisson fit will fail the overdispersion test for Battery. Zero-inflated models are not warranted (no excess-zero mechanism beyond low means — check with a Vuong/score test, expected negative).

**`new_mw`** (MW entering per technology-month)

| Tech | mean | sd | CV | skew | zero share | p50 | max | cor(count, MW) | sd log1p |
|---|---|---|---|---|---|---|---|---|---|
| Battery | 1,854 | 1,571 | 0.85 | 0.9 | 8% | 1,579 | 7,584 | 0.92 | 2.28 |
| Solar | 1,663 | 967 | 0.58 | 0.6 | 0% | 1,468 | 4,123 | 0.87 | 0.77 |
| Gas | 648 | 968 | 1.49 | 2.6 | 21% | 297 | 5,749 | 0.70 | 2.77 |
| Wind | 557 | 707 | 1.27 | 1.9 | 26% | 302 | 3,939 | 0.79 | 2.89 |

Variance–mean relation across technology-year cells: log var ≈ 1.27 · log mean (Taylor power between Poisson = 1 and Gamma = 2).

Assessment of candidate treatments:
- *Levels OLS*: heteroskedastic (variance rises with mean), heavy right tail, negative fitted values possible for Gas/Wind → rejected as primary.
- *log1p(new_mw)*: zeros map to 0 while positive months are ≥ log(80) ≈ 4.4 (Solar) or spread 1–8.7 (Gas/Wind) → bimodal, the log of a sum of projects has no structural interpretation, and the retransformation bias is severe; sd of log1p for Gas/Wind is driven by the zeros. → rejected as primary; acceptable only for Solar (no zeros, low skew) as a check.
- *Gamma GLM*: cannot take zeros; would require a hurdle.
- *Two-part / hurdle*: P(entry > 0) × E[MW | entry > 0]. Coherent, but the first part is the count model in disguise and the second part conflates count and size.
- *Poisson pseudo-maximum-likelihood on MW levels (PPML)*: consistent under any variance–mean relation, handles zeros, log-link gives semi-elasticities directly comparable with the count model; with the observed power of 1.27 it is close to the efficient quasi-likelihood. → **primary estimator for `new_mw`**, with **Tweedie GLM (power ≈ 1.3–1.5)** and the **count × size decomposition** (NB count model + Gamma GLM on `avg_project_mw` conditional on entry) as robustness. The decomposition is analytically valuable: it tells whether MW moves through number of projects or through project size.

### 2.2 Secondary outcomes

- **`queue_share_mw`, `queue_share_projects`** (0–1, sum to 1 across technologies each month): compositional; a share can fall because others rose. Persistent (Battery/Solar ACF(1) ≈ 0.6). Use only in the compositional framework (§10), never as four independent OLS regressions.
- **Gas/Battery contrast**: `log((Gas_count+0.5)/(Battery_count+0.5))` or the MW analogue. Annual mean of the MW log-ratio moved from −3.7 (2023) to +0.6 (2025) — the shift is enormous. But 18 Gas-zero months make the monthly ratio noisy (sd ≈ 2.4–4.0 within years); it cannot separate "Gas up" from "Battery down". Use as a descriptive/contrast model at quarterly frequency; decompose with the paired level models (§9).
- **Wind share of Wind+Solar entries**: never undefined (no month with zero Wind+Solar), mean 0.21, 25% of months exactly 0 → fractional logit with time controls, or the paired NB models for Wind and Solar. Useful for Q3 because it removes the common-to-renewables month shocks.

## 3. Candidate estimators

| Outcome | Primary | Robustness | Rejected (why) |
|---|---|---|---|
| Count | NB2 GLM (log link), technology-pooled with FE; technology-specific NB where heterogeneity demands | Poisson QML with robust SE; GEE-NB with AR(1) working correlation; NB with lagged log(1+y) | OLS (integer, zeros, overdispersion); ZINB (no excess-zero mechanism) |
| MW | PPML (Poisson QML on levels, robust/HAC SE) | Tweedie GLM; hurdle = NB count × Gamma on average size; log(MW) OLS for Solar only | OLS levels; log1p |
| Shares | Fractional multinomial logit (monthly) | Additive log-ratio OLS with HAC (Solar base); Dirichlet regression | Independent share OLS |
| Project-level composition | Multinomial logit on the 1,787 standalone entries (technology chosen ~ month covariates) | Conditional logit with technology-specific attributes | — |
| Contrasts | Quarterly log-ratio with ARMA errors | Monthly with +0.5 offset, HAC | — |

## 4. Panel specification and identifiability

Generic form for technology i, month t:

`g(E[y_it]) = α_i + f_i(t) + s(m_t) + β' x_it + γ' z_t + δ' (z_t × D_i) + θ' e_t × D_i`

α_i technology FE; f_i(t) technology-specific trend; s(m_t) calendar-month seasonality; x_it technology-specific regressors (ATB, installed capacity of own technology, technology-specific policy); z_t common monthly variables (DAM, Henry Hub, headroom, load-growth signals); e_t event indicators; D_i technology dummies.

Identifiability with 4 units and 84 months:

| Time structure | Absorbs | ATB (technology-specific) identified? | Common z_t identified? | Comment |
|---|---|---|---|---|
| Technology FE only | technology means | yes, from all time variation (7 blocks) | yes | Secular trends confound everything; not acceptable alone |
| + linear trend (common) | one common drift | yes | yes | Insufficient: Solar falls, Battery hump-shaped, Gas rises late |
| + technology-specific linear trends | 4 drifts | yes, from deviations around own trend | yes | Minimal defensible structure for common-variable questions (Scheme A) |
| + calendar-month dummies (11) | seasonality | yes | yes | Seasonality is weak and noisy (Gas Jul/Aug ratio 2.0/1.6 rests on 2–3 months); use quarter-of-year dummies or omit; test with LR |
| + year FE (7) | all common annual shocks | yes — **only from within-year cross-technology deviations** (relative economics) | **no** (common z_t absorbed at annual frequency; only within-year monthly variation of z_t survives, which is mostly noise for DAM/HH) | Scheme B: the composition question |
| + month FE (84) | every common time-varying variable | yes, from cross-technology deviations within month | **no** | Equivalent to modelling composition only; z_t enters only via z_t × D_i interactions |
| year FE × technology | everything at annual frequency, including all ATB variation | **no** | no | Over-absorbed; do not use |

Consequences:
1. **Scheme A ("levels with trends")**: technology FE + technology-specific linear trends (+ optional quarter-of-year dummies) + ATB + common z_t (lagged) + technology-interacted z_t. Answers Q1 and whether common conditions move total entry. Vulnerable to secular confounding, so every ATB coefficient must be checked against Scheme B.
2. **Scheme B ("within-vintage relative")**: technology FE + year FE + technology-specific linear trends + ATB. The ATB coefficient is identified by whether the technology whose expected cost worsened relative to the others in a vintage lost entries relative to the others in that period. This is exactly the composition question and is immune to common shocks. Common variables enter only as z_t × D_i (technology-differential responses, e.g. Henry Hub × Gas, installed storage × Battery), which are identified.
3. Technology-specific trends absorb within-technology drift; with 7 ATB blocks per technology, the residual ATB variation under Scheme B is the block-to-block *deviation from trend and from the cross-technology mean*. Degrees of freedom are few: expect wide block-clustered intervals, and prefer the revision family (E4) and event-style designs to level effects.
4. Technology-specific sub-models are required wherever ATB coverage differs (Gas: no LCOE after vintage 2020; Battery: no LCOE/CF, no 2023 CAPEX; Solar/Wind: comparable only from vintage 2021, i.e. from 2021-08). A "universal" model exists only for E1 (CAPEX) and E4 (CAPEX revisions), and even then Solar/Wind rows before 2021-08 and Battery 2023-07…2024-06 are missing by construction. **Do not impute** — estimate on the available rows and report the sample used.

Exact collinearities and exclusions found in the panel: `peak_load_mw` = −`firm_headroom_gw` (r = −1.00; headroom is computed from peak load) → never enter both, use headroom. Installed-capacity series are smooth trends → collinear with technology-specific trends; use only as technology-specific saturation regressors (installed storage × Battery) and difference them.

## 5. ATB treatment

### 5.1 Validity and redundancy (correlations across the 10 Solar/Wind vintage blocks)

| | CAPEX real | CAPEX nom | LCOE R&D | LCOE policy | FOM | FCR | WACC | TC wedge |
|---|---|---|---|---|---|---|---|---|
| CAPEX real | 1 | 0.98 | 0.47 | 0.02 | 0.48 | 0.72 | 0.73 | −0.40 |
| LCOE R&D | | | 1 | 0.42 | −0.30 | 0.60 | 0.61 | −0.32 |
| LCOE policy | | | | 1 | 0.02 | −0.32 | −0.30 | 0.71 |
| FCR | | | | | | 1 | 0.90 | −0.84 |
| WACC | | | | | | | 1 | −0.83 |

Mechanical relations: LCOE_rd = (FCR·CAPEX + FOM)/(8760·CF) exactly; FCR is a function of WACC; LCOE_policy = LCOE_rd + wedge. Therefore never co-enter (CAPEX, FCR, FOM, CF) with LCOE_rd, never FCR with WACC, never LCOE_policy with LCOE_rd and the wedge. Real vs nominal CAPEX are interchangeable (0.98); use **real (2023 USD)** as primary because the nominal series embeds dollar-year rebasing, and report nominal once.

### 5.2 Model families (one economics variable per model)

| Family | Regressor | Technologies with valid data | Interpretation | Notes |
|---|---|---|---|---|
| E1 | log(`capex_2030_real`) | all four (Battery block 2023 missing; Solar/Wind from 2021-08) | expected capital-cost elasticity | universal; primary |
| E2 | log(`lcoe_2030_rd`) | Solar, Wind (5 blocks each); Gas only 2019–20 (2 blocks — exclude) | underlying all-in cost | Solar/Wind sub-model |
| E3 | log(`lcoe_2030_policy`) **or** `tax_credit_wedge_pct` (not both) and `lcoe_rel_solar_wind_policy` | Solar, Wind | policy-adjusted / relative economics | For Q3; wedge enters as a technology-specific policy variable in Model 2 |
| E4 | `capex_revision_real_pct` (and `lcoe_revision_pct` for Solar/Wind), entered as a **step from the release month** | all (Battery 2024 revision has gap = 2 years — flag with `capex_revision_gap_years`, test with/without) | response to news rather than level | least exposed to trend absorption |
| E5 (aux.) | `real_wacc_2030` alone, or `fcr_2030` alone | Gas, Solar, Wind | financing channel | Model 3 only, never with E1–E3 in the same model |
| Relative measures | `capex_rel_gas`, `capex_rel_median`, `capex_rank`, `lcoe_rel_solar_wind_rd` | as available | competitiveness | Under Scheme B, E1 already identifies relative effects; relative measures are the Scheme A analogue. `capex_rank` has almost no variation (Solar always 1) — drop. |

Structural missingness handling: rows with a missing ATB regressor are dropped from that model (listwise on the single economics variable), the sample is reported, and the same time controls are re-estimated on the reduced sample so that nested comparisons are fair. Gas E2 is not estimated. Battery never enters E2/E3. The Battery 2023 block is missing in E1 (12 rows) but present in an OCC-based check (`occ_2030_nominal`, 3 blocks) — report separately, never spliced.

Pseudo-replication: within a (technology, vintage) block the ATB regressor is constant; the effective ATB sample is ≤ 28 blocks (Solar/Wind 5 each, Gas 7, Battery 6). Inference in §7 addresses this; additionally, report a **block-level regression** (technology × vintage means of the outcome on the ATB value, with technology FE) as the honest-n companion to every monthly ATB coefficient.

## 6. Lag strategy

Decision timing: an INR follows site control, deposit and study preparation; developer decisions plausibly precede entry by 1–9 months. The ATB step already applies the vintage only from the first full month after release (a built-in ≥ 1-month lag).

**Slow-moving ATB variables.** Within a vintage block the series is constant, so lagging by k < 12 months only shifts the step date. Distributed lags are meaningless; the right questions are (i) *availability lag*: does entry respond to the vintage available at t, t−3 or t−6 (three alternative step alignments, one per model, compared by AIC/deviance and rolling forecast error); (ii) *timing placebo*: enter the **next** vintage's value (lead) — a significant lead coefficient means the ATB codifies information developers already had (the Wind-2023 pattern) rather than causing entry; (iii) *event-time response* to a revision: post-release dummies in 0–2, 3–5, 6–11 month bins interacted with the sign/size of the revision (`capex_revision_real_pct`).

**Genuinely monthly variables** (DAM, Henry Hub, headroom, installed capacity): use **non-overlapping binned distributed lags** to avoid collinearity — bin 1 = mean over t−1…t−3, bin 2 = mean over t−4…t−9 (two coefficients per variable), with t−0 excluded (contemporaneous values cannot precede the decision). Henry Hub is highly persistent (ACF(1) 0.89, ACF(3) 0.71) so its bins will be correlated — enter one bin at a time if VIF > 5. DAM is monthly white noise with spikes (ACF ≈ 0; Feb 2021 Uri ≈ $509) — use log(DAM) or winsorize and include a Feb-2021 indicator; the 3-month bin smooths it. Headroom is seasonal (ACF(12) 0.68) — deseasonalise or rely on quarter dummies; it is mechanically tied to peak load.

Lag-length tools: cross-correlation functions between pre-whitened regressors (ARIMA-filtered) and pre-whitened outcomes by technology, plotted for lags −12…+12 (leads test timing); single-lag NB models at k ∈ {1, 3, 6, 9, 12} compared by AIC; the event-time bins above. Report the CCF plots for every monthly regressor before any lag is fixed.

## 7. Inference strategy

Facts: N = 336, T = 84, four units; Battery residual persistence (ACF 0.5 to lag 3) after detrending; Gas/Wind/Solar approximately white after trends; within-month cross-technology correlation weak (|r| ≤ 0.28); heteroskedasticity by construction (variance ∝ mean^1.3); ATB constant within 28 blocks.

Recommended:
1. **Primary: Driscoll–Kraay / time-clustered HAC standard errors** (cluster by month with a Bartlett kernel over 6–12 monthly lags). Robust to serial correlation of unknown form, heteroskedasticity, and any cross-technology dependence within a month; valid with large T and small N. For NB/PPML use the sandwich form on the score contributions.
2. **ATB coefficients additionally with cluster-by-(technology × vintage) SEs (28 clusters)** — reflects the true ATB information units; and the block-level regression (§5.2) as the honest-n check. With 28 clusters use small-sample corrections (CR2 / wild cluster bootstrap).
3. **Do not cluster by technology alone** (4 clusters → severely anti-conservative). If a technology-clustered result is ever reported, use a wild-cluster bootstrap with Webb weights and state that inference is unreliable.
4. **Two-way clustering (month × technology)** is not defensible with 4 technology clusters; two-way (month × technology-vintage block) is the acceptable analogue.
5. **Dynamic robustness**: re-estimate Battery-inclusive models with lagged log(1 + y_{i,t−1}) (T = 84 makes Nickell bias negligible); and GEE-NB with AR(1) working correlation as an alternative treatment of persistence. Coefficients that survive both HAC and the dynamic specification are reported as robust.
6. Report effect sizes as semi-elasticities (exp(β) − 1) with intervals, not stars.

## 8. Structural-break and event-study design

General interrupted-time-series form (per technology, or pooled with technology interactions):

`g(E[y_it]) = α_i + β_i·t + Σ_k [λ_ik·Post_k,t + φ_ik·(t − τ_k)·Post_k,t] + controls`

λ = level change, φ = slope change at event date τ_k. Pre-event trend test: over the 12 months before τ_k, the technology's trend must not already differ (estimate leads in 3-month bins: −12…−10, −9…−7, −6…−4, −3…−1; a significant pre-trend invalidates the event interpretation). Post windows in bins 0–2, 3–5, 6–11, 12–23, ≥ 24 months for the dynamic response. Placebo dates ±12 months.

Candidate events (dates are the earliest public availability; all must be verified against the confounder research before inclusion):

| Event | Date (τ) | Expected technology pattern | Treatment structure |
|---|---|---|---|
| Inflation Reduction Act | 2022-08 (enacted 16 Aug 2022) | Wind ≫ Solar (PTC/ITC extension, Wind strongest per ATB wedge); Battery (standalone-storage ITC from 2023-01); Gas none | **Technology-specific effects**: three separate λ/φ for Solar, Wind, Battery; Gas as within-panel control. Test Wind ≠ Solar explicitly (Q3). Expect a Wind level shift in 2023-Q1 (5–8 months lag) — allow a delayed onset at 2023-01 as an alternative τ. |
| 2023 Wind acceleration | endogenous (observed 2023-01…06) | — | Not an event; it is the outcome of the IRA test. Use a Bai–Perron / supF test on the Wind series to date the break without imposing it. |
| ERCOT load-forecast revision | 2024-04 (public LTLF), reinforced 2024-06 (Senate testimony) | Gas ↑ | Level + slope, Gas-specific; placebo on Solar |
| Texas Energy Fund application window | 2024-06…2024-07 (window), Prop 7 2023-11 | Gas ↑ concentrated in 2024-Q2/Q3 (queue position required to apply) | Window indicator (2024-04…2024-07) Gas-specific + post-window level |
| Battery ancillary-service saturation | continuous (installed storage MW; AS prices late-2023→2024) | Battery ↓ | Continuous regressor (`installed_storage_mw`, lagged bins), not a dummy |
| Federal credit phase-out (OBBBA) | 2025-05 (House bill) / 2025-07 (enactment) | Solar/Wind ↓ (COD ≥ 2028 cliff); Battery (FEOC) ↓ | Level change 2025-07, technology-specific; only 6 post months — report as descriptive |
| Interconnection cost-allocation rule (SGIAs after 2025-12) | 2025 | all ↑ late 2025 | Only affects the last months; treat as outlier check, not an event |

Rules: at most two events per model; every event enters with pre-trend bins; events common to all technologies are identified only through technology interactions under Scheme B; the number of parameters must remain far below the number of post-event months.

## 9. Gas-vs-Battery design (Q4)

Observed: 2023 Battery 52.7% / Gas 6.2% → 2025 Battery 30.9% / Gas 28.6%. Monthly means: Battery 10.2 projects (falling to 2.6 GW in 2025-Q3), Gas 1.7 projects (11.1 GW in 2025-Q4).

Formulations, strongest first:
1. **Paired NB count models (Gas, Battery) with identical time controls and regressors**, estimated as a system (stacked with technology interactions; Driscoll–Kraay SE). This is the only formulation that separates *Gas acceleration* (λ_Gas > 0) from *Battery decline* (λ_Battery < 0), and it uses the levels the composition is made of. Add PPML MW twins to see whether MW moved via counts or project size (Gas size CV 0.93: the 2025-Q4 11 GW quarter is partly a few very large projects).
2. **Fractional/multinomial share model** (§10) — shows the composition effect but not the decomposition.
3. **Log-ratio contrast** log((Gas+0.5)/(Battery+0.5)), quarterly (28 obs) with ARMA(1,0) errors — descriptive, single equation, cannot decompose; use as a headline figure only.
4. **Project-level multinomial choice** (later): P(technology = Gas | month covariates) on the 1,787 entries — strongest for "what kind of project enters", weakest for "how many".

Regressors specific to this design: Gas — `capex_2030_real` (E1), Henry Hub bins × Gas, headroom bins × Gas, load-forecast event, TEF window; Battery — `capex_2030_real` (E1, 2023 block missing), lagged installed storage MW (saturation), AS-price proxy if added later, OBBBA/FEOC indicator. Common shocks removed by year FE (Scheme B) or by including Solar and Wind as controls in the stacked model.

## 10. Compositional modelling options

| Method | Fit to this data | Recommendation |
|---|---|---|
| Fractional multinomial logit (monthly 4-share, QML) | Handles 0 shares, sums to 1, 84 months; covariates must be month-level or technology-interacted | **Best aggregate compositional model**; estimate after Model 4 |
| Multinomial logit at project level (1,787 entries) | Directly models the technology choice per entry; covariates = month-level ATB/market values at entry date; many observations, but observations within a month are not independent (cluster by month) | **Best for "which technology" question**; the natural companion to the count models |
| Additive log-ratio OLS (Solar base) with HAC | Simple, but undefined when a share is 0 (18 Gas-zero, 22 Wind-zero months) — needs +ε or quarterly aggregation | Descriptive only |
| Dirichlet regression | Same zero problem | Not recommended |

Recommendation: fractional multinomial logit for the monthly composition; project-level multinomial logit as the final compositional model, with month-clustered SE and month-level time controls (year FE + quarter dummies). Neither replaces the count models, which are needed to separate scale from composition.

## 11. Model build sequence

All stages: sample 2019-01…2025-12 unless ATB coverage restricts; Driscoll–Kraay SE (6-lag) primary; block-clustered SE for ATB terms; effects reported as exp(β) − 1.

| Stage | Outcome | Estimator | Explanatory variables | FE / trends | Lags | Interpretation |
|---|---|---|---|---|---|---|
| **M0 benchmark** | count; MW | NB2; PPML | none | technology FE + technology-specific linear trend + quarter-of-year dummies (test vs none by LR) | — | Baseline deviance/AIC; residual ACF establishes persistence to be modelled |
| **M1 economics** | count; MW | NB2; PPML | one of E1 / E2 / E3 / E4 (separate runs) | M0 controls (Scheme A) **and** M0 + year FE (Scheme B) | ATB step at t; availability-lag variants t−3, t−6; lead placebo | Does relative expected cost move entry? Compare A vs B; block-level companion |
| **M2 + policy** | count; MW | NB2; PPML | M1 (E1) + `tax_credit_wedge_pct` (Solar/Wind rows; 0 for Gas/Battery with technology interaction) + IRA technology-specific post indicators | Scheme B | wedge step; IRA bins | Policy-adjusted vs underlying economics; Q3 |
| **M3 + financing** | count; MW | NB2; PPML | M2 with `real_wacc_2030` replacing the wedge (never together with E2/E3 in the same run); Henry Hub bins × Gas | Scheme B | ATB step; HH bins t−1..−3, t−4..−9 | Financing channel and gas-fuel channel |
| **M4 + ERCOT system** | count; MW | NB2; PPML | M2 + headroom bins × technology; load-forecast event (2024-04) × Gas; DAM 3-month bin (Scheme A only) | Scheme A for common effects; Scheme B for interactions | bins | System conditions; common shocks only in Scheme A |
| **M5 + technology-specific market** | count; MW | NB2; PPML | M4 + lagged installed storage MW × Battery; TEF window × Gas; installed solar × Solar | Scheme B | bins t−1..−3, t−4..−9 | Saturation / Texas policy channels |
| **M6 event study** | count; MW | NB2; PPML | M2 controls + IRA, load-forecast, TEF, OBBBA with pre-trend and post bins (≤ 2 events per model) | technology FE + technology trends (year FE would absorb common events) | bins per §8 | Level/slope changes, timing, placebo |
| **M7 Gas vs Battery** | Gas & Battery counts and MW; quarterly log-ratio | stacked NB2 / PPML; ARMA log-ratio | §9 regressors | technology FE + trends; Solar/Wind rows as controls or year FE | bins | Decompose acceleration vs decline |
| M8 (later) composition | shares; project technology | fractional MNL; project MNL | M2/M4 covariates at month level | year FE + quarter dummies | — | Composition net of scale |

## 12. Diagnostics (to run once estimation begins)

1. Residual plots: Pearson/deviance residuals vs fitted, vs time, by technology.
2. Overdispersion: NB α (LR test vs Poisson); Pearson χ²/df for PPML; Taylor-power check on residual variance.
3. Serial correlation: ACF/PACF of Pearson residuals by technology; Ljung–Box (12) per technology; a panel Wooldridge/Breusch–Godfrey-type test on residuals. Durbin–Watson is not appropriate for GLM residuals or panels — omit.
4. Cross-sectional dependence: correlation matrix of monthly residuals across technologies; Pesaran CD (informal with N = 4).
5. Collinearity: VIF among regressors within each model (target < 5); condition number; ATB families never combined.
6. Influence: Cook's distance / dfbeta on 2021-02 (Uri), 2024-Q3, 2025-Q3–Q4; re-estimate excluding each of these months; leave-one-vintage-out for ATB coefficients.
7. Structural breaks: Bai–Perron on each technology's count series (M0 residuals) and supF/CUSUM on the Wind and Gas equations; compare detected dates with §8 event dates before imposing any dummy.
8. Stationarity: not central for count GLMs with trends; for the quarterly log-ratio and any log(MW) OLS run ADF/KPSS and use differences if needed.
9. Timing: lead placebos for ATB and events; CCF plots (§6).
10. Functional form: link test / RESET-type test on the linear predictor; compare NB vs Tweedie vs hurdle deviance on the MW outcome.
11. Zero handling: Vuong/score test for zero inflation (expected negative); hurdle first-stage fit.
12. Seasonality: LR test for quarter/month dummies; joint test of technology × season.

## 13. Validation and out-of-sample strategy

- Comparison criteria: AIC/BIC (same family and same sample only); deviance and McFadden/deviance pseudo-R² for GLMs; RMSE and MAE on counts and MW in levels; Poisson deviance loss for counts; coefficient stability across Scheme A/B, across lag variants and across leave-one-vintage-out; economic significance (semi-elasticity × observed regressor change vs observed outcome change, e.g. can the Wind-2023 coefficient reproduce the 2023 Wind level?). Adjusted R² is used only for the Solar log(MW) OLS and the quarterly log-ratio.
- **Rolling-origin (expanding-window) validation, never shuffled**: train 2019-01…2022-12 → forecast 2023; train …2023-12 → forecast 2024; train …2024-12 → forecast 2025. Report per-technology MAE/RMSE/deviance and the calibration of the 2023 Wind, 2024–25 Gas and 2025 Battery paths. ATB regressors use only the vintage available at forecast time (the step function guarantees this). Models whose gains are entirely in-sample (event dummies fitted to the test period) are excluded from this comparison by construction.
- Also a 12-month rolling one-step-ahead evaluation for the dynamic specifications.

## 14. Hybrid sensitivity plan (later; main data unchanged)

Facts: 516 Solar+Battery and 16 Wind+Battery entries excluded; solar-side `mw_1` of excluded hybrids ≈ 111 GW; excluded hybrid solar MW exceeds standalone Solar MW in 2023–2025 (20.3 vs 17.6; 26.4 vs 18.8; 25.2 vs 19.2 GW). Storage MW (`mw_2`) is unobserved.

Design:
1. Build a second panel variant `solar_incl_hybrid`: Solar count += hybrid projects; Solar MW += hybrid `mw_1`. Battery unchanged (no fabricated MW). Denominators change accordingly; recompute shares.
2. Re-estimate M0–M2 and M6 (IRA) on the variant; compare Solar coefficients and the Solar trend; compare rolling validation.
3. Report the hybrid share of Solar entries by month as a descriptive series; test whether the *timing* of hybrid growth coincides with the standalone-storage ITC (2023-01) — if hybrid entries substitute for standalone Solar, the standalone "Solar decline" is partly reclassification.
4. What cannot be learned: Battery totals and Battery shares under a hybrid-inclusive convention (storage MW missing); any MW-weighted composition including hybrid storage.
5. Materiality: likely **high for Solar** — the standalone Solar share fell from 71% to 24% while total solar-side entries (standalone + hybrid `mw_1`) rose from 29.9 GW (2019) to 44.4 GW (2025); conclusions about Solar's response to ATB economics may reverse in sign of trend, though not necessarily in the ATB coefficient under Scheme B. Any Solar conclusion in the main analysis must carry this caveat until the sensitivity is run.

## 15. Recommended first model

### FIRST MODEL TO ESTIMATE

- **Dependent variable:** `new_project_count` (technology-month), all four technologies pooled; sample = rows with non-missing `capex_2030_real` (Gas 2019-08…2025-12; Battery 2019-08…2025-12 excluding the 2023 block 2023-07…2024-06; Solar and Wind 2021-08…2025-12). Report n and the block count (Gas 7, Battery 6, Solar 5, Wind 5 = 23 blocks).
- **Estimator:** Negative Binomial (NB2) GLM, log link, maximum likelihood; Poisson QML as a nested check (LR test for α).
- **Regressors:** log(`capex_2030_real`) — family E1, one economics variable only.
- **Fixed effects / trends:** technology FE + **year FE** + technology-specific linear trends in `month_index` (Scheme B); quarter-of-year dummies included and tested by LR against their exclusion. Estimate the same specification without year FE (Scheme A) in the same run, and the nested M0 (no economics variable) on the identical sample as the null.
- **Lag structure:** ATB enters as the vintage available on the first day of the month (built-in ≥ 1-month lag). Two alignment variants (vintage available at t−3 and t−6) and one **lead placebo** (next vintage's value) estimated as separate runs.
- **Standard errors:** Driscoll–Kraay (month-clustered, Bartlett kernel, 6 lags) as primary; cluster by technology × vintage block (23 clusters, CR2 / wild-cluster bootstrap) as the ATB-specific check; block-level companion regression (23 block means on log real CAPEX with technology FE) reported alongside.
- **Diagnostics:** NB α and LR vs Poisson; Pearson-residual ACF/PACF and Ljung–Box(12) by technology (Battery expected to fail → dynamic variant with lagged log(1 + y) as follow-up); residual cross-technology correlation; leave-one-vintage-out coefficient path; Cook's distance for 2021-02, 2024-Q3, 2025-Q3/Q4; VIF trivially 1 for the single economics term but reported for trend/season terms; effect size as exp(β) − 1 per 10% CAPEX change and the implied change for each technology's observed CAPEX path vs its observed entry path.
- **Interpretation rule:** a negative, stable coefficient under Scheme B that survives block-level inference and the lead placebo would be the first evidence that relative expected capital cost moves entry; a coefficient that appears only in Scheme A, or only with the lead, is attributed to trends or to the ATB codifying prior information.

Not yet estimated. Stop for review.

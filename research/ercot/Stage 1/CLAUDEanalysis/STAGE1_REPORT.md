# ERCOT Stage 1: Demand, Installed Capacity, Generation Mix, Gas Prices and Day-Ahead Wholesale Prices

**An independent empirical audit and re-analysis of the Stage 1 monthly panel, 2019-01 to 2026-06**

Prepared 9 September 2026. All estimates below were produced from `Stage 1/CSV/stage1_merged_dataset.csv` and, where stated, recomputed directly from the raw ERCOT DAM workbooks in `Stage 1/RawData/Prices`. Code is in `Stage 1/analysis/`; every number in this report is reproducible by running `00_setup.R` through `09_final_tables.R` in order.

---

## 1. Executive Summary

The Stage 1 dataset is clean. Ninety consecutive months, no gaps, no duplicates, no missing values, capacity that adds up to the total exactly, and a Day-Ahead price series that I reproduced to thirteen decimal places from the raw ERCOT hub files. The data are not the problem.

The problem is functional form, and it has been mistaken for an outlier problem.

The prior analysis found that a levels regression of monthly average price on load, capacity and Henry Hub explains 6% of the variance with February 2021 in the sample and 64% with extreme months deleted, and concluded that scarcity months must be excluded to say anything. That conclusion does not survive scrutiny. Fitting the same three variables in logs on the **full 90-month sample with nothing deleted** yields an R² of 0.48, coefficients that are stable across every subsample, and residual diagnostics that pass tests the "normal conditions" levels model fails. February 2021's studentised residual falls from **56 to 11**. A Box-Cox test on the levels model returns λ̂ = −0.92 with a 95% interval of [−1.18, −0.69]: the levels specification (λ = 1) is rejected by an enormous margin. The $200 threshold was doing work that the log transform does better and without discarding evidence.

Four substantive findings survive every robustness check I could apply.

**One. Natural gas sets the price of ordinary power in ERCOT, and the pass-through is close to one-for-one.** The elasticity of monthly average DAM price with respect to Henry Hub is 0.77–0.87 depending on specification, and I cannot reject the hypothesis that it equals 1 (F = 1.27, p = 0.26). The median implied heat rate across the sample is 10.0 MMBtu/MWh, squarely in the range of a mid-efficiency combined-cycle unit. This coefficient is the single most stable object in the dataset: it barely moves under HC3 or Newey-West errors, it barely moves under a robust MM-estimator (0.86 → 0.82), and it is flat across the entire price distribution in quantile regression. A $1/MMBtu move in Henry Hub is worth roughly 22–25% on the monthly average price.

**Two. The capacity variable in the prior model is not measuring capacity.** `total_capacity_mw` has an R² of 0.967 against a linear time trend. Add an explicit trend to the prior preferred model and the capacity coefficient's p-value moves from 1.8 × 10⁻⁶ to 0.227 while its VIF jumps to 31. The "more capacity lowers prices" result is not separable from "prices drifted down over this period," and the same fate befalls every technology-share variable: the wind-plus-solar share correlates 0.990 with time, and its coefficient flips sign from −2.88 to +4.32 depending on what else is in the equation.

**Three. There is a capacity measure that works, and it is not total nameplate.** ERCOT's nameplate fleet grew 61% over the sample, from 110 GW to 177 GW. Its *dispatchable* fleet — coal plus gas plus nuclear — grew 2.7%, from 83.8 GW to 86.1 GW, while peak load grew 2.3 GW per year (annual-average peak: 61.7 GW in 2019, 74.5 GW in the first half of 2026). The gap between dispatchable capacity and monthly peak load ("firm headroom") is the only supply-side variable in this dataset that is not a disguised time trend (correlation with time: −0.41). It carries a coefficient of −0.0238 per GW that is stable across the full sample, the ex-Uri sample and the price-capped sample (−0.0238 / −0.0233 / −0.0192), survives robust standard errors, and passes the RESET functional-form test with p = 0.65 — the best of any specification tested. Each additional gigawatt of dispatchable headroom is associated with about **2.4% lower monthly average price** and, in a negative-binomial count model, about **10% fewer hours above $500/MWh**. In August 2023 that headroom fell to 251 MW; that month recorded the second-highest price in the sample.

**Four. The monthly average price is two economically different prices added together, and the fundamentals in this dataset explain one of them very well and the other very poorly.** Recomputing from the raw hourly files: in February 2021 the *median* hour cleared at $25.19/MWh while the monthly mean was $1,485.49. In August 2023 the median hour was $30.25 against a mean of $263.45. Splitting the monthly mean into a median-hour component and a scarcity premium (mean ÷ median) and modelling each separately produces the sharpest result in this study:

| Dependent variable | Tightness coefficient | Gas elasticity | R² |
|---|---|---|---|
| log(monthly **mean** price) | 3.61 (p < 0.001) | 0.87 (p < 0.001) | 0.485 |
| log(monthly **median** price) | 0.82 (p < 0.001) | 0.79 (p < 10⁻³⁷) | **0.856** |
| log(**scarcity premium**) | 2.79 (p < 0.001) | 0.08 (**p = 0.53**) | 0.164 |

Gas price explains the ordinary market and has *nothing whatsoever* to do with the scarcity premium. Capacity tightness explains the scarcity premium and only weakly touches the ordinary market. And 84% of the variation in scarcity is unexplained by anything in this dataset — which is exactly the space that weather, forced outages, congestion and actual renewable output occupy.

**Recommended Stage 1 models.** Primary: `ln(price) ~ peak_load/total_capacity + ln(Henry Hub)`, full 90-month sample, HC3 standard errors — two regressors, adjusted R² 0.473, no exclusions, best out-of-sample accuracy of any model tested (median absolute forecast error $8.52/MWh). Secondary: the same equation with firm headroom in place of the ratio, which has the cleanest diagnostics and the most directly usable Stage 2 coefficient. Scarcity treatment: do not delete and do not winsorise — decompose. Model the median-hour price and the scarcity premium separately.

**What this changes for the queue-risk stage.** The mechanism by which interconnection-queue attrition would affect ERCOT prices is *not* through the average level of prices, which gas dominates. It is through the frequency and severity of tight hours, which dispatchable headroom governs and which currently has an R² of 0.16. Stage 2 should be built around scarcity-hour counts and tail prices, not monthly averages — and around a dependable-capacity measure, not nameplate.

---

## 2. Research Question

Stage 1 asks whether the monthly time series of ERCOT wholesale prices can be explained by the fundamentals a resource-adequacy analyst would name first: how much electricity was demanded, how much generating capacity was installed, what that capacity consisted of, and what fuel cost. It is a descriptive and measurement exercise, not a causal one. Its purpose is to establish which of these relationships are strong enough and stable enough to bear the weight of the later question — whether poor interconnection-queue management distorts the supply-demand balance and thereby prices.

That framing implies a test Stage 1 must pass before Stage 2 is worth attempting: **there must be an identifiable, stable channel from installed capacity to price.** If capacity cannot be separated from a time trend, then queue outcomes — which arrive as slow-moving capacity additions — cannot be separated from a time trend either, and the later stage will estimate nothing.

Section 7 shows the naive version of this test fails and Section 12 shows a reformulated version passes.

---

## 3. Data Description

The panel is monthly, 2019-01 through 2026-06, 90 observations, assembled from three sources.

| Field | Source | Construction |
|---|---|---|
| `avg_dam_price` | ERCOT DAM Settlement Point Prices, annual workbooks | Simple mean of all hourly HB_NORTH settlement point prices in the calendar month |
| `avg_load_mw`, `peak_load_mw`, `total_load_mwh` | EIA API v2, hourly ERCO demand (`type=D`) | Mean, maximum and sum of hourly demand |
| `coal_mw` … `total_capacity_mw` | **Undocumented** — see §4.6 | Installed nameplate capacity by fuel type |
| `henry_hub_price` | EIA Henry Hub monthly spot | Monthly average, $/MMBtu |
| `model1_residual` | Derived | Residual of a prior regression; **not source data** |

Two features of the construction matter throughout.

*The price is a simple hourly mean, not a load-weighted mean.* Every hour of the month counts equally, including 3 a.m. in April. A load-weighted average would put more weight on the hours when scarcity occurs and would behave differently.

*Capacity is installed nameplate, not dependable capacity.* One megawatt of solar and one megawatt of combined-cycle gas enter `total_capacity_mw` identically. At the ERCOT evening net peak they are not remotely the same thing. This single measurement choice drives much of what follows.

**Table 3.1 — Descriptive statistics, 90 months**

| Variable | Mean | SD | Min | Median | Max | Skew | Kurtosis |
|---|---:|---:|---:|---:|---:|---:|---:|
| avg_dam_price ($/MWh) | 55.05 | 155.85 | 14.43 | 29.74 | 1,485.49 | 8.61 | 78.88 |
| avg_dam_price, ex-Feb-2021 | 38.98 | 32.46 | 14.43 | 29.70 | 263.45 | 4.26 | 27.11 |
| avg_load_mw | 49,038 | 8,189 | 36,647 | 48,418 | 67,863 | 0.45 | 2.24 |
| peak_load_mw | 67,193 | 10,334 | 45,281 | 67,914 | 85,544 | −0.11 | 1.93 |
| total_capacity_mw | 135,676 | 20,157 | 109,732 | 133,012 | 176,954 | 0.45 | 1.99 |
| henry_hub_price ($/MMBtu) | 3.35 | 1.63 | 1.49 | 2.74 | 8.81 | 1.58 | 4.95 |
| coal_mw | 14,162 | 441 | 13,322 | 14,330 | 14,739 | −1.13 | 2.95 |
| gas_mw | 65,464 | 1,360 | 63,659 | 64,876 | 67,669 | 0.20 | 1.38 |
| nuclear_mw | 5,138.6 | **0** | 5,138.6 | 5,138.6 | 5,138.6 | — | — |
| other_mw | 1,619 | 211 | 1,291 | 1,743 | 1,816 | −0.53 | 1.46 |
| solar_mw | 12,531 | 9,272 | 1,940 | 10,493 | 32,086 | 0.66 | 2.19 |
| storage_mw | 3,786 | 4,726 | 94 | 1,800 | 16,975 | 1.31 | 3.53 |
| wind_mw | 32,976 | 5,703 | 22,393 | 34,682 | 39,985 | −0.41 | 1.68 |

**Table 3.2 — Derived variables**

| Variable | Definition | Mean | Min | Max |
|---|---|---:|---:|---:|
| `util_peak` | peak_load / total_capacity | 0.500 | 0.369 | 0.669 |
| `util_avg` | avg_load / total_capacity | 0.364 | 0.286 | 0.506 |
| `slack_mw` | total_capacity − peak_load | 68,483 | 36,794 | 108,057 |
| `firm_slack_mw` | (coal+gas+nuclear) − peak_load | 17,571 | **251** | 38,293 |
| `vre_share` | (wind+solar) / total_capacity | 0.327 | 0.222 | 0.409 |
| `storage_share` | storage / total_capacity | 0.024 | 0.0009 | 0.096 |
| `load_factor` | avg_load / peak_load | 0.730 | 0.616 | 0.825 |

---

## 4. Data Audit

### 4.1 Coverage, duplicates, missingness — all clean

90 rows for 90 expected calendar months. No duplicate month keys. Months strictly increasing. Zero missing values in any source column. No negative prices in the monthly series. `peak_load_mw > avg_load_mw` in all 90 months and `peak_load_mw < total_capacity_mw` in all 90 months.

### 4.2 The price series is verified against source

I re-read all eight annual ERCOT workbooks, filtered to `HB_NORTH`, and recomputed the monthly mean independently. Maximum absolute discrepancy against the merged file: **4.5 × 10⁻¹³**. The Henry Hub column matches `RawData/henry_hub_monthly_spot_prices.csv` exactly. The price pipeline is correct.

Hour counts per month in the DAM data are 743 in every March and 721 in every November, reflecting the daylight-saving transitions in ERCOT local time. EIA demand is UTC-stamped and therefore shows 744/720. This is immaterial but means the March monthly mean is computed over 743 hours.

One genuine gap: implied hours for **2021-11** are 719 rather than 720, so one hourly demand observation is missing from the EIA pull that month.

### 4.3 Capacity adds up exactly

`total_capacity_mw` equals the sum of the seven technology columns to within 2.9 × 10⁻¹¹ MW in every month. There is no residual "other" bucket hiding inside the total. This also means **the technology columns and the total are perfectly linearly dependent** — a fact that guarantees the multicollinearity the prior analysis encountered and which no amount of respecification can remove.

### 4.4 Two variables carry no independent information

`nuclear_mw` is constant at 5,138.6 MW for all 90 months. It cannot be estimated and `lm()` silently drops it. (The correct ERCOT figure — Comanche Peak plus South Texas Project — so this is a data quality success, not a failure, but it is not a regressor.)

`total_load_mwh` is a deterministic function of `avg_load_mw` and days in the month: the correlation between `total_load_mwh` and `avg_load_mw × hours` is 0.9999998. It should never appear in a regression alongside `avg_load_mw`.

### 4.5 Near-constant and lumpy series

`coal_mw` takes **four distinct values in 90 months** and changes exactly three times (2019-10: −453.5 MW; 2021-01: +44.5 MW; 2025-01: −1,008.0 MW). Any regression coefficient on `d_coal_mw` is estimated from three events. It is not an elasticity; it is three date dummies with a common scaling. Section 9 returns to this.

`gas_mw` moves in 43 of 89 month-pairs but with a standard deviation of only 151 MW — 0.23% of the fleet.

`other_mw` jumps 30.3% in a single month (2022-01, +405.6 MW) and falls 12.6% in another (2020-01, −185.4 MW). Changes of that proportional size in a residual fuel category are more likely reclassification than construction and should be verified against the source.

**Table 4.1 — Capacity series behaviour**

| Series | Increases | No change | Decreases | Largest up (MW) | Largest down (MW) |
|---|---:|---:|---:|---:|---:|
| coal | 1 | 86 | 2 | +44.5 | −1,008.0 |
| gas | 43 | 34 | 12 | +685.7 | −402.6 |
| nuclear | 0 | 89 | 0 | 0 | 0 |
| other | 6 | 75 | 8 | +405.6 | −185.4 |
| solar | 64 | 25 | 0 | +1,608.8 | 0 |
| storage | 62 | 27 | 0 | +1,179.0 | 0 |
| wind | 43 | 44 | 2 | +1,272.3 | −429.9 |
| **total** | 85 | 1 | 3 | +2,436.3 | −453.5 |

Solar and storage are pure ratchets — they never decline. Total capacity declines in only 3 of 89 months. This near-monotonicity is precisely why total capacity behaves as a time trend.

Three of the six largest total-capacity jumps occur in December (2022-12, 2023-12, 2025-12), which is consistent with a year-end commercial-operation cadence but could also reflect an annual reporting artefact in the source. Worth confirming.

### 4.6 The capacity series is not reproducible from this repository

`R Scripts/MergedDataSets.R` merges `monthly_demand` with an object called `monthly_capacity`. **No script in the repository creates `monthly_capacity`.** The capacity data — the entire supply side of Stage 1 — has no documented provenance, no vintage, and no definition of what counts as "installed" (registered? commercial? summer-rated? winter-rated?). The values are plausible for ERCOT (nuclear at 5,138.6 MW is exactly right), but plausibility is not provenance.

This is the most serious finding of the audit. It should be fixed before anything else.

### 4.7 Two months of available data are being discarded

The 2026 DAM workbook contains complete HB_NORTH data for **July 2026 (744 hours, mean $31.82/MWh)** and **August 2026 (744 hours, mean $33.13/MWh)**, plus 120 hours of September. Henry Hub in `RawData` extends to August 2026. The panel stops at June 2026 because the capacity series stops there. Two summer months — the highest-information observations in an ERCOT dataset — are sitting unused in the repository.

### 4.8 `model1_residual` must not be used

The final column is the residual from the prior baseline regression, reproducible to 4.5 × 10⁻¹³. It correlates 0.969 with the dependent variable. Including it in any model would be a mechanical tautology. It is excluded from everything in this report.

### 4.9 Extreme values are not data errors

**Table 4.2 — Unconditional price outlier screen**

Tukey far-out threshold (Q3 + 3 × IQR) = $96.76/MWh. Five months exceed it: 2019-08 ($126.52), 2021-02 ($1,485.49), 2022-07 ($122.41), 2022-08 ($100.77), 2023-08 ($263.45). The same five are flagged by a median-absolute-deviation screen at |z| > 3.5.

None of these is a data error. Each reproduces exactly from the source workbooks, and each corresponds to a documented ERCOT event (Section 5). They are the events the research is about.

---

## 5. ERCOT Market Context

*This section draws on external sources. It is used to interpret the estimates, not to generate them. Findings estimated from the dataset are confined to Sections 6–13.*

**Winter Storm Uri, February 2021.** On 15 and 16 February 2021 the Public Utility Commission of Texas ordered prices set at the system-wide offer cap of $9,000/MWh, on the grounds that clearing prices below the cap during firm load shed were inconsistent with ERCOT's market design. Prices sat at or near the cap for roughly 77 hours, from midnight on 15 February to the morning of 19 February. ERCOT's independent market monitor, Potomac Economics, subsequently estimated that holding prices at the cap longer than necessary cost consumers $16 billion. Litigation over the orders reached the Texas Supreme Court, which upheld them in 2024. ([Reed Smith](https://www.reedsmith.com/en/perspectives/2024/06/supreme-court-texas-affirms-pucs-pricing-orders-during-winter-storm-uri); [EIA](https://www.eia.gov/todayinenergy/detail.php?id=47876); [Texas Tribune](https://www.texastribune.org/2023/03/17/puc-appeals-court-uri-prices/))

This matters enormously for interpretation. February 2021's monthly mean is **partly an administrative price, not a market-clearing price.** A regression cannot explain an administrative decision from load and capacity, and should not be asked to. The offer cap was subsequently lowered to $5,000/MWh effective 1 January 2022 ([S&P Global](https://www.spglobal.com/energy/en/news-research/latest-news/natural-gas/120221-texas-regulators-ok-5000mwh-cap-jan-1-replacing-9000mwh)), which is itself a structural break in the price-generating process that the dataset cannot observe.

**August 2019.** ERCOT entered summer 2019 with a planning reserve margin of 8.6%, the lowest in its history and far below the 13.75% one-day-in-ten-years standard. It set an all-time peak of 74,531 MW on 12 August, declared an Energy Emergency Alert on 13 August when operating reserves fell below 2,300 MW, and prices touched $9,000/MWh in several intervals. ([Norton Rose Fulbright](https://www.projectfinance.law/publications/2019/october/ercot-price-spikes); [ICF](https://www.icf.com/insights/energy/ercot-summer-forecast-scarcity)) The dataset records `peak_load_mw` = 74,533 for that month — an independent confirmation that the demand series is correct.

**August 2023.** ERCOT set an all-time peak of 85,435 MW on 10 August 2023 and set ten new peak records over that summer ([ERCOT](https://www.ercot.com/static-assets/data/news/content/a-peak-demand/all-time-records.htm)). The dataset records 85,432 MW. Firm headroom that month, as measured here, was 251 MW — the tightest in the sample.

**Summer 2022 was a different animal.** Henry Hub averaged $8.14–$8.81/MMBtu in May and August 2022. The hourly data confirm the distinction: in August 2022 the *median* hour cleared at $78.37/MWh and there were only 5 hours above $500 and none above $1,000. High prices all month, but no scarcity. In August 2019, by contrast, the median hour was $20.02 and there were 25 hours above $1,000. **Summer 2022 was a fuel-cost event; August 2019 and August 2023 were scarcity events.** The models confirm this: the 2022 summer months are high-leverage but well-fitted in every specification, while August 2019 and August 2023 are persistent positive outliers.

**Gas basis.** Henry Hub is a Louisiana benchmark. ERCOT's gas fleet buys at Texas points. In 2024, Waha (West Texas) spot traded **below zero on 42% of trading days** as Permian associated-gas production outran pipeline takeaway ([EIA](https://www.eia.gov/todayinenergy/detail.php?id=64445); [VanEck](https://www.vaneck.com/us/en/blogs/natural-resources/waha-no-longer-just-giving-natural-gas-away/)). Henry Hub is therefore a noisy and, in some periods, badly biased proxy for the marginal fuel cost facing an ERCOT generator. This is a measurement-error problem that biases the estimated gas elasticity toward zero, which makes the 0.77–0.87 estimates here a *lower* bound on true pass-through.

**Renewables and cannibalisation.** The merit-order effect — zero-marginal-cost wind and solar displacing thermal units and depressing clearing prices — is well documented, as is the resulting decline in renewables' own capture prices ([LBNL](https://eta-publications.lbl.gov/sites/default/files/net_value_final_report.pdf)). Section 8 finds this effect is *not identified* in this dataset, for reasons of collinearity rather than absence.

**Storage.** ERCOT battery capacity grew from 94 MW to 17.0 GW over the sample. Battery offer volumes in ancillary services roughly tripled in 2024, driving ancillary clearing prices from $21.8/MWh in 2023 to $7.03/MWh in 2024, and there is a credible argument that ERCOT now has enough storage to suppress most price spikes in ordinary weather ([Modo Energy](https://modoenergy.com/research/ercot-ancillary-services-saturation-battery-energy-storage-clearing-prices-all-time-low-offer-price-comparison-june-july-2024)). The dataset cannot separate this from the general downward drift.

**Interconnection queues (Stage 2 context only).** Berkeley Lab's *Queued Up* series reports that only 13% of capacity entering US interconnection queues between 2000 and 2020 had reached commercial operation by end-2025, with 75% withdrawn; ERCOT's active queue stood at 408 GW ([LBNL](https://emp.lbl.gov/queues)). Attrition of this magnitude is the phenomenon Stage 2 is designed to study. **No queue variable is used anywhere in this report.**

---

## 6. Exploratory Analysis

### 6.1 The dominant structural fact: almost everything on the supply side is a time trend

**Table 6.1 — R² of each series against a linear time trend**

| Series | Correlation with *t* | R² on trend | Slope per year |
|---|---:|---:|---:|
| total_capacity_mw | 0.983 | **0.967** | +9,106 MW |
| vre_share | 0.990 | **0.981** | +2.71 pp |
| wind_mw | 0.978 | 0.957 | +2,563 MW |
| solar_mw | 0.966 | 0.934 | +4,115 MW |
| gas_mw | 0.960 | 0.921 | +600 MW |
| storage_mw | 0.878 | 0.770 | +1,905 MW |
| coal_mw | −0.764 | 0.584 | −155 MW |
| avg_load_mw | 0.563 | 0.317 | +2,118 MW |
| peak_load_mw | 0.484 | 0.234 | +2,299 MW |
| util_peak | −0.446 | 0.199 | −1.58 pp |
| henry_hub_price | 0.114 | 0.013 | +$0.09 |
| avg_dam_price | −0.071 | 0.005 | −$5.10 |

Read that table carefully. Total capacity, the VRE share, wind, solar and gas capacity are all, statistically, restatements of the calendar. Demand is only partly trending. Gas price and electricity price are not trending at all. **Any levels regression of a non-trending dependent variable on a trending regressor is at high risk of estimating a spurious relationship**, and interpreting the capacity coefficient as a supply-curve slope requires believing that nothing else about ERCOT changed monotonically over 2019–2026 — which is plainly false (the offer cap fell, ORDC parameters changed, storage arrived, ancillary markets were restructured).

### 6.2 Correlations

Spearman rank correlations (used so that February 2021 does not dominate) with the monthly mean price:

| | price | avg load | peak load | capacity | Henry Hub | util_peak |
|---|---:|---:|---:|---:|---:|---:|
| **price** | 1.000 | 0.294 | 0.328 | 0.166 | 0.581 | 0.389 |
| **avg load** | 0.294 | 1.000 | 0.881 | 0.587 | 0.220 | 0.391 |
| **capacity** | 0.166 | 0.587 | 0.495 | 1.000 | 0.220 | −0.432 |
| **Henry Hub** | 0.581 | 0.220 | 0.220 | 0.220 | 1.000 | −0.068 |

The single strongest bivariate relationship with price in the entire dataset is Henry Hub (ρ = 0.58). In Pearson terms on the full sample it is only 0.21, because February 2021 wrecks the Pearson coefficient; excluding that month it is 0.40. Capacity's rank correlation with price is +0.17 — *positive*, the opposite sign to its regression coefficient, which is the signature of a suppressor relationship running through the load variable.

Within the capacity block, correlations are 0.94–1.00 (total capacity vs solar: 0.995; vs storage: 0.945; vs wind: 0.937). These six variables are one variable wearing six hats.

### 6.3 Seasonality

**Table 6.2 — Month-of-year averages**

| Month | Mean price | Mean price ex-Feb-2021 | Median price | Mean peak load (MW) | util_peak |
|---|---:|---:|---:|---:|---:|
| Jan | 34.66 | 34.66 | 27.92 | 65,174 | 0.484 |
| Feb | **206.58** | **23.87** | 21.01 | 64,929 | 0.486 |
| Mar | 25.47 | 25.47 | 23.48 | 56,612 | 0.423 |
| Apr | 29.28 | 29.28 | 26.31 | 60,468 | 0.447 |
| May | 34.95 | 34.95 | 27.51 | 70,146 | 0.518 |
| Jun | 40.64 | 40.64 | 30.18 | 75,413 | 0.555 |
| Jul | 47.39 | 47.39 | 36.24 | 77,617 | 0.589 |
| Aug | **92.08** | **92.08** | 41.36 | 79,303 | 0.598 |
| Sep | 47.89 | 47.89 | 45.25 | 74,979 | 0.563 |
| Oct | 34.37 | 34.37 | 30.54 | 68,069 | 0.507 |
| Nov | 31.20 | 31.20 | 30.35 | 55,741 | 0.413 |
| Dec | 30.24 | 30.24 | 25.06 | 59,355 | 0.436 |

August is the scarcity month; February's headline is one year. Formal tests of month-of-year effects are *not* significant (F = 0.83, p = 0.61 on price; F = 1.26, p = 0.26 on log price; Kruskal-Wallis p = 0.082) because with only 7–8 observations per calendar month the noise swamps the pattern. **Seasonality here is real economics but statistically weak evidence**, and month dummies do not earn their eleven degrees of freedom (nested F-test on the ex-Uri sample: F = 1.82, p = 0.066, while adding a single trend term gives F = 22.7, p = 8 × 10⁻⁶).

### 6.4 Price behaviour in conditional bins

**Table 6.3 — Mean and median price by quartile of each driver**

| Driver | Q1 | Q2 | Q3 | Q4 |
|---|---:|---:|---:|---:|
| Peak load — mean price | 24.49 | 29.16 | 112.26 | 55.67 |
| Peak load — *median* price | 23.00 | 24.87 | 40.38 | 34.91 |
| Henry Hub — mean price | 29.90 | 41.21 | 30.59 | 116.85 |
| Henry Hub — *median* price | 22.62 | 23.94 | 30.39 | 45.25 |
| Peak/capacity — mean price | 29.26 | 28.26 | 36.37 | 124.35 |
| Peak/capacity — *median* price | 25.06 | 26.15 | 30.25 | 42.23 |
| VRE share — mean price | 30.22 | 113.22 | 46.90 | 32.04 |
| Total capacity — mean price | 30.22 | 114.20 | 45.93 | 32.04 |

The Henry Hub and tightness gradients are monotone in the median and therefore real. The VRE-share and total-capacity gradients are non-monotone and identical to each other — which is what you would expect if both are simply indexing calendar time, with the 2021–2022 middle quartiles catching Uri and the gas spike.

A 2 × 2 split on load and gas makes the same point. With February 2021 included, the "low load / high gas" cell has a mean of $117.6/MWh — higher than either high-load cell — which is nonsense. Exclude that one month and the cell falls to $37.1. On *median* price, the 2 × 2 is orderly: $21.5 (low/low), $32.3 (high load, low gas), $36.1 (low load, high gas), $34.9 (high/high).

### 6.5 The implied heat rate is the single best diagnostic in the dataset

Dividing monthly price by monthly Henry Hub gives an implied heat rate in MMBtu/MWh. If ERCOT is a gas-marginal market, this should sit in the 7–11 range that a real gas unit occupies.

Median across all 90 months: **10.04 MMBtu/MWh**. First quartile 8.40, third quartile 11.62.

The months where it breaks out are exactly the scarcity months: 2019-08 (57.0), 2019-09 (31.2), 2021-02 (277.7), 2023-06 (32.4), 2023-07 (22.1), 2023-08 (102.1), 2023-09 (26.1), 2024-05 (20.2). Exactly one month sits below a plausible gas cost: 2026-02 at 5.46.

This is strong, model-free evidence that (a) gas is on the margin in ordinary hours and (b) the extreme months represent scarcity rent above marginal cost, not measurement error.

### 6.6 Renewable penetration and price

Wind-plus-solar rose from 22.2% to 40.9% of nameplate capacity; storage from 0.09% to 9.59%.

Raw correlation of VRE share with price: −0.069 (full sample), +0.066 (ex-Uri). Partialling out load and gas price gives −0.36 (full) and −0.44 (ex-Uri) — the sign the merit-order literature predicts. But VRE share correlates 0.990 with time, so this partial correlation is indistinguishable from "prices drifted down." Section 8 shows the coefficient's sign is not robust.

There is one piece of *unambiguous* evidence of renewable saturation in the raw hourly data, and it is a counting fact rather than a regression: **negative-price hours at HB_NORTH in the Day-Ahead market were zero in 2019–2023, six in all of 2024, and 63 in the first six months of 2026.**

### 6.7 Rolling statistics

Twelve-month rolling correlations show how unstable the bivariate relationships are. The rolling correlation of price with Henry Hub swings from −0.36 (window ending 2019-12) to +0.94 (2022-06) to −0.27 (2025-12). The rolling correlation with load moves from +0.77 to −0.09 to +0.72. The rolling median implied heat rate, by contrast, stays within 8.4–13.8 across every window — the ratio is stable even where the correlations are not.

### 6.8 Stationarity

**Table 6.4 — Unit-root evidence** (ADF H₀: unit root; KPSS H₀: stationary; p-values clipped at table bounds; n = 90 gives low power)

| Series | ADF p | KPSS level p | KPSS trend p | ADF p on Δ |
|---|---:|---:|---:|---:|
| price | 0.010 | >0.10 | >0.10 | 0.010 |
| ln price | 0.025 | >0.10 | 0.036 | 0.010 |
| avg load | 0.010 | <0.01 | >0.10 | 0.010 |
| peak load | 0.010 | <0.01 | >0.10 | 0.010 |
| **total capacity** | **0.976** | **<0.01** | **<0.01** | 0.010 |
| Henry Hub | 0.354 | >0.10 | 0.012 | 0.010 |
| util_peak | 0.010 | <0.01 | >0.10 | 0.010 |
| **VRE share** | **0.976** | **<0.01** | **<0.01** | 0.033 |

Price is stationary. Load is trend-stationary. Total capacity and VRE share fail every stationarity test in levels *and* trend-stationarity — they are I(1) with drift, or close enough. Henry Hub is borderline.

**Regressing a stationary variable on an I(1) variable is the textbook spurious-regression setup.** The saving grace is that the residuals of the levels models *are* stationary (ADF p = 0.010–0.020 for every specification tested in §10.6), which is consistent with a cointegrating relationship rather than a spurious one. With 90 observations, this is suggestive, not conclusive.

### 6.9 Serial correlation

Autocorrelation of the raw price series is essentially zero at every lag (ACF₁ = −0.019) — an artefact of February 2021, which makes every product term negative. In logs, ACF₁ = 0.262. Load shows the expected strong seasonal signature (ACF₁ = 0.778, ACF₁₂ = 0.756). Henry Hub is highly persistent (ACF₁ = 0.838, ACF₆ = 0.343).

---

## 7. Baseline Models

### 7.1 Reproduction of the prior results

Every prior result reproduces exactly.

**Table 7.1 — Model A: `avg_dam_price ~ avg_load_mw + total_capacity_mw + henry_hub_price`**

| | Full (n=90) | ex-Feb-2021 (n=89) | price ≤ 200 (n=88) |
|---|---:|---:|---:|
| avg_load_mw | 0.00158 (0.51) | 0.00246 (1.3e−8) | 0.00154 (3.7e−10) |
| total_capacity_mw | −0.00124 (0.21) | −0.000617 (0.0002) | −0.000438 (1.8e−6) |
| henry_hub_price | 20.65 (0.043) | 7.24 (3.3e−5) | 8.24 (1.3e−14) |
| R² | 0.062 | 0.428 | **0.643** |
| Adj. R² | 0.029 | 0.408 | 0.631 |
| Residual SE | 153.6 | 25.0 | 13.3 |

*p-values in parentheses.*

Note what happens to the Henry Hub coefficient: $20.65 on the full sample, $7.24 excluding one month, $8.24 with the price cap. A coefficient that moves by a factor of three depending on one observation is not an estimate of anything.

### 7.2 The capacity coefficient does not survive a time trend

**Table 7.2 — Model A with a linear trend added**

| | ex-Feb-2021 | price ≤ 200 |
|---|---:|---:|
| avg_load_mw | 0.00242 (2.5e−8) | 0.00154 (5.3e−10) |
| total_capacity_mw | −0.00132 (**0.074**) | −0.000481 (**0.227**) |
| henry_hub_price | 7.14 (4.3e−5) | 8.23 (2.2e−14) |
| *t* | 0.559 (0.327) | 0.034 (0.911) |
| VIF on capacity | **30.6** | **31.0** |
| R² | 0.435 | 0.643 |

The capacity coefficient becomes statistically indistinguishable from zero and its variance inflates thirty-fold. Neither capacity nor trend is individually significant; jointly they are. This is the classic signature of two variables measuring the same thing.

**This does not prove that capacity has no effect on price.** It proves that *this dataset cannot separate* a capacity effect from any other smooth downward drift in ERCOT prices over 2019–2026 — and there are several candidate drifts, including the reduction of the offer cap from $9,000 to $5,000/MWh in January 2022 and the arrival of 17 GW of batteries.

Dropping capacity entirely costs 11 points of R² on the ex-Uri sample (0.428 → 0.326) and 11 points on the capped sample (0.643 → 0.532), so it is doing real work in the fit. The question is what that work represents.

### 7.3 Peak load, average load, and both together

**Table 7.3**

| Specification (price ≤ 200 sample) | R² | Adj. R² |
|---|---:|---:|
| B: peak load + capacity + HH | 0.604 | 0.590 |
| A: average load + capacity + HH | 0.643 | 0.631 |
| C: average **and** peak load + capacity + HH | 0.6435 | 0.626 |
| C2: average load + load factor + capacity + HH | 0.6435 | 0.626 |

Average and peak load correlate 0.919. Including both adds 0.0001 to R² and costs a degree of freedom; the peak-load coefficient is insignificant when average load is present. **Average load is the better single demand regressor for explaining a monthly average price** — which makes sense, since the dependent variable is itself an average over all hours. Peak load becomes the better regressor once the question changes to scarcity (Section 11).

The "load factor" reparameterisation (average ÷ peak, a measure of how peaky the month was) is algebraically equivalent and adds nothing.

### 7.4 Technology-specific capacity: the multicollinearity is structural

**Table 7.4 — Model D, price ≤ 200 sample**

| Term | Coefficient | p | VIF |
|---|---:|---:|---:|
| avg_load_mw | 0.00161 | 4e−9 | 1.68 |
| gas_mw | −0.00436 | 0.29 | **28.7** |
| coal_mw | −0.00185 | 0.75 | **12.3** |
| wind_mw | −0.00035 | 0.64 | **30.4** |
| solar_mw | 0.00058 | 0.49 | **184.0** |
| storage_mw | −0.00194 | 0.11 | **71.4** |
| henry_hub_price | 8.13 | 3e−14 | 1.08 |

R² = 0.677. Condition index of the scaled design matrix: **62.6**. Every technology coefficient is insignificant.

The prior analysis was right to reject this model, but it is worth being explicit about *why* it cannot be fixed. `total_capacity_mw` is the exact sum of the technology columns, and each technology column is close to a monotone function of time. The design matrix is near-singular by construction, not by accident. Capacity shares are worse, not better, because shares are constrained to sum to one. **No respecification within these variables solves this.** The only fixes are (a) a different capacity concept, or (b) more identifying variation — which is what Stage 2's queue data would in principle provide.

### 7.5 Log specifications: the single most consequential change

**Table 7.5 — Model F: `ln(price) ~ ln(load) + ln(capacity) + ln(Henry Hub)`**

| | Full (n=90) | ex-Feb-2021 | price ≤ 200 |
|---|---:|---:|---:|
| ln(load) | **2.013** (7e−7) | 2.096 (4e−13) | 1.765 (1e−12) |
| ln(capacity) | **−1.692** (0.0002) | −1.439 (2e−6) | −1.267 (5e−7) |
| ln(Henry Hub) | **0.861** (7e−10) | 0.714 (2e−13) | 0.740 (<1e−16) |
| R² | **0.482** | 0.651 | 0.706 |
| Adj. R² | 0.464 | 0.639 | 0.695 |

Compare the first column with the first column of Table 7.1. Identical data, identical variables, one transformation: R² goes from 0.062 to 0.482, and all three coefficients go from insignificant to strongly significant.

**Box-Cox evidence.** Maximum-likelihood transformation parameters for the levels model:

| Sample | λ̂ | 95% CI |
|---|---:|---|
| Full | −0.915 | [−1.175, −0.690] |
| ex-Feb-2021 | −0.725 | [−1.030, −0.450] |
| price ≤ 200 | −0.525 | [−0.880, −0.205] |

λ = 1 (levels) lies far outside every interval. λ = 0 (log) also lies outside, on the other side — the data want a transformation *more* concave than the log, something near the inverse or inverse-square-root. I use logs anyway, because the coefficients are elasticities and a reciprocal transformation is nearly uninterpretable, but this should be stated honestly: **the log is a compromise, not the MLE. It is simply far closer to it than levels.**

**Testing whether only the ratio matters.** The load and capacity elasticities are close to equal and opposite (2.01 and −1.69), which suggests price depends on load *divided by* capacity rather than on each separately. Formally testing β_load + β_cap = 0: full sample F = 0.73, p = 0.396 (cannot reject); ex-Uri F = 7.13, p = 0.009 (reject); capped F = 5.79, p = 0.018 (reject). The ratio restriction is defensible on the full sample and rejected on the trimmed samples. Both forms are carried forward.

---

## 8. Capacity Adequacy, Renewable Penetration, and Interactions

### 8.1 Tightness measures and their economic content

Three tightness measures were constructed. Their economic interpretations differ materially.

**`util_peak` = peak_load / total_capacity.** The share of the nameplate fleet needed at the monthly system peak. Rising values mean less headroom and a position further up the supply stack, where the marginal unit is a less efficient, higher-heat-rate peaker. *Weakness:* it treats 1 MW of solar as 1 MW of gas. Over this sample, ERCOT's nameplate grew far faster than its peak, so `util_peak` *falls* from 0.555 (2019 average) to 0.427 (2026) — which would imply the grid got dramatically more comfortable. Anyone who followed ERCOT over that period knows it did not.

**`slack_mw` = total_capacity − peak_load.** Nameplate headroom in MW. Same weakness, absolute units.

**`firm_slack_mw` = (coal + gas + nuclear) − peak_load.** Headroom measured against *dispatchable* capacity only. This is the closest object in this dataset to a physical reserve margin, and — critically — **it is the only supply-side variable here that is not a disguised time trend** (correlation with *t* = −0.41, versus −0.45 for `util_peak` and +0.98 for total capacity).

The tightest six months by firm headroom:

| Month | Peak load (MW) | Dispatchable (MW) | Firm headroom (MW) | Mean price ($/MWh) |
|---|---:|---:|---:|---:|
| 2023-08 | 85,432 | 85,683 | **251** | 263.45 |
| 2024-08 | 85,544 | 86,380 | 836 | 34.79 |
| 2023-09 | 84,185 | 85,683 | 1,498 | 68.84 |
| 2025-08 | 83,597 | 85,820 | 2,223 | 38.47 |
| 2023-07 | 83,046 | 85,683 | 2,637 | 56.31 |
| 2026-06 | 82,591 | 86,129 | 3,538 | 28.98 |

The two tightest months produced prices of $263 and $35. That is not a defect in the variable; it is the correct economics. Firm headroom describes the *risk* of scarcity, and whether that risk materialises depends on weather, outages and the actual output of the 90 GW of wind, solar and storage that firm headroom deliberately ignores. August 2024 was tight and lucky; August 2023 was tight and unlucky.

This variable is not a reserve margin. It ignores forced outages, ambient derates, and — importantly — the genuine (non-zero) contribution of wind, solar and storage at the peak hour. It is a lower bound on available capacity that happens to be usefully correlated with the real thing.

### 8.2 Tightness models

**Table 8.1 — Log-price tightness specifications**

| Model | Sample | Tightness coefficient | ln(HH) | R² | Adj. R² |
|---|---|---:|---:|---:|---:|
| G1L: `ln p ~ util_peak + ln HH` | Full (90) | 3.607 (3e−7) | 0.868 | 0.485 | **0.473** |
| G1L | ex-Uri (89) | 3.092 (6e−9) | 0.753 | 0.563 | 0.553 |
| G1L | ≤200 (88) | 2.672 (1e−9) | 0.772 | 0.649 | 0.641 |
| G4L: `ln p ~ firm headroom (GW) + ln HH` | Full (90) | **−0.0238** (3e−5) | 0.773 | 0.429 | 0.416 |
| G4L | ex-Uri (89) | **−0.0233** (3e−8) | 0.652 | 0.545 | 0.534 |
| G4L | ≤200 (88) | **−0.0192** (7e−8) | 0.687 | 0.616 | 0.607 |

Two regressors. Full sample. Nothing deleted. Adjusted R² of 0.473 — higher than the three-variable log model and eight times the prior full-sample levels model.

The firm-headroom coefficient's stability across samples (−0.0238 / −0.0233 / −0.0192) is the strongest sign in this study that the relationship is real rather than an artefact of one month.

### 8.3 Renewable and storage penetration: the sign is not identified

**Table 8.2 — Penetration models, price ≤ 200 sample**

| | H1 | H2 | H3 (+ trend) | I3 (tightness instead of load+cap) |
|---|---:|---:|---:|---:|
| ln(load) | 1.696 (1e−11) | 1.751 (9e−13) | 1.748 (3e−12) | — |
| util_peak | — | — | — | 3.244 (4e−11) |
| ln(HH) | 0.768 | 0.722 | 0.679 | 0.716 |
| **vre_share** | **−2.876** (6e−6) | −0.767 (**0.421**) | **+4.317** (0.316) | **+1.702** (0.003) |
| storage_share | — | −5.357 (0.007) | — | — |
| *t* | — | — | −0.0164 (0.093) | — |
| VIF on vre_share | 1.56 | 4.32 | **83.1** | — |
| R² | 0.690 | 0.716 | 0.700 | 0.686 |

The VRE-share coefficient is −2.88, then −0.77, then +4.32, then +1.70, depending entirely on the conditioning set. Its VIF against a time trend is 83. **The dataset cannot tell you the sign of the renewable penetration effect.**

The storage-share result (−5.36, p = 0.007) is more suggestive — it would imply a percentage point of storage share lowers prices about 5% — and it aligns with the external evidence on batteries suppressing spikes. But storage share correlates 0.90 with time, so it inherits the same identification problem with slightly less severity. I would not report it as a finding.

### 8.4 Interactions: three tested, none supported

Three interactions were tested, chosen for economic reasons rather than by search.

1. **Tightness × gas price.** Hypothesis: in a tight month the marginal unit is an inefficient peaker, so a given gas price passes through at a higher implied heat rate. Predicted sign: positive. Result: −0.204 (p = 0.864) ex-Uri; +0.033 (p = 0.973) capped.
2. **Load × gas price.** Same idea in load space. Result: −0.252 (p = 0.701); −0.021 (p = 0.970).
3. **Tightness × VRE share.** Hypothesis: a larger VRE fleet blunts the price response to a tight month. Result: +3.558 (p = 0.674); −3.188 (p = 0.649).

All three are precisely estimated zeros in the sense that matters — the point estimates are small relative to their standard errors and flip sign across samples. **The multiplicative structure of the log model already captures whatever interaction exists.** No interaction terms are recommended for Stage 1.

---

## 9. First-Difference Analysis

### 9.1 Reproduction

The corrected first-difference specification reproduces exactly: n = 85 (dropping 2021-02, 2021-03, 2023-08, 2023-09), R² = 0.4539, adjusted R² = 0.4043, all VIFs 1.02–1.33.

**Table 9.1 — Model E, first differences**

| Term | Coefficient | SE (OLS) | p (OLS) | p (HC3) | p (Newey-West) |
|---|---:|---:|---:|---:|---:|
| d_load | 0.001952 | 0.000360 | 6.6e−7 | 6.3e−5 | 2.0e−4 |
| d_gas_mw | −0.02434 | 0.01203 | 0.047 | 0.010 | 0.014 |
| d_wind_mw | −0.00496 | 0.00577 | 0.392 | 0.451 | 0.416 |
| d_solar_mw | 0.00111 | 0.00534 | 0.836 | 0.818 | 0.745 |
| d_storage_mw | −0.00525 | 0.00723 | 0.469 | 0.323 | 0.234 |
| d_coal_mw | 0.02532 | 0.01453 | 0.085 | **0.604** | 0.018 |
| d_hh | 9.142 | 2.120 | 4.7e−5 | 4.7e−5 | 1.5e−5 |

### 9.2 The gas-capacity coefficient does not make economic sense

The prior analysis flagged `d_gas_mw` as significant at 5%. It is, but the magnitude is not credible.

−0.02434 $/MWh per MW means that **adding 1 GW of gas capacity in a single month would lower that month's average price by $24.3/MWh** — roughly 80% of the median monthly price. One gigawatt is 1.5% of ERCOT's gas fleet and 0.7% of total capacity. No supply curve is that steep.

What the coefficient is actually doing is visible in the variation available to estimate it: the standard deviation of monthly gas-capacity changes is 151 MW and the maximum is 686 MW. The fitted contribution of `d_gas_mw` to `d_price` therefore has a standard deviation of $3.67/MWh against a `d_price` standard deviation of $29.2/MWh. It is fitting a handful of months where a gas addition happened to coincide with a price fall.

`d_coal_mw` is worse and more clearly diagnosable. **Coal capacity changes in exactly three months of the entire sample** (2019-10, 2021-01, 2025-01). Its coefficient is estimated from three events, has the *wrong* sign (+0.0253: more coal, higher price), and its p-value moves from 0.085 under OLS to 0.604 under HC3 — the hallmark of a coefficient driven by one or two leverage points.

### 9.3 The renewable terms are jointly zero

Nested F-test dropping `d_wind_mw`, `d_solar_mw` and `d_storage_mw`: **F = 0.372, p = 0.773.** They contribute nothing. The parsimonious version (`d_load + d_gas_mw + d_coal_mw + d_hh`) has a *higher* adjusted R² (0.418 vs 0.404) and lower AIC.

### 9.4 What the first-difference model does establish

Two things, robustly.

**Demand.** `d_load` = 0.00195 $/MWh per MW, or **$1.95/MWh per +1 GW of month-over-month average load change**, p < 10⁻⁶ under every standard-error assumption.

**Gas.** `d_hh` = 9.14 $/MWh per $1/MMBtu, p < 10⁻⁴ everywhere. In the log version of the same model on the same sample, the gas-price elasticity is **1.017** — essentially exactly one-for-one pass-through, which is what a competitive gas-marginal market should deliver.

### 9.5 Two methodological cautions

**The log difference is better specified.** `d_ln_price ~ d_ln_load + d_ln_hh + technology deltas` on the same sample gives R² = 0.544 (vs 0.454) and adjusted R² = 0.503 (vs 0.404). But its RESET p-value is 0.014, so it too is misspecified — which is a signal that a first-difference framework is not the right one here.

**Differencing throws away the identifying variation.** Total capacity is a near-monotone ratchet. Differencing it leaves only the month-to-month construction noise — 151 MW of gas, 3 coal events — which is not enough variation to estimate a supply-curve effect. The levels/log models, whatever their trend problems, at least have 67 GW of capacity variation to work with. **First differences solve the collinearity problem by destroying the signal along with it.**

On the full contiguous 89-month sample (no exclusions), `d_price` regressions collapse entirely: R² = 0.275 and *only* `d_hh` survives, because February 2021's ±$1,464 swing dominates both differenced observations.

---

## 10. Statistical Diagnostics

**Table 10.1 — Diagnostic battery** (p-values; H₀ stated in each header)

| Model | n | Max VIF | BP<br>(homosk.) | BG(2)<br>(no AR) | DW | RESET<br>(form OK) | JB<br>(normal) | Max Cook |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A levels, full | 90 | 1.45 | 0.413 | 0.997 | 1.99 | 0.136 | <1e−16 | 0.90 |
| **A levels, ≤200 (prior preferred)** | 88 | 1.48 | **0.004** | **0.028** | **1.45** | 0.207 | <1e−16 | 0.77 |
| F log-log, full | 90 | 1.52 | 0.371 | 0.533 | 1.78 | 0.074 | <1e−16 | 0.62 |
| F log-log, ≤200 | 88 | 1.53 | **0.001** | **0.032** | **1.45** | 0.268 | <1e−14 | 0.46 |
| **G1L tightness, full** | 90 | 1.00 | 0.064 | 0.252 | 1.66 | 0.172 | <1e−16 | 0.67 |
| **G4L firm headroom, full** | 90 | 1.03 | 0.323 | 0.127 | 1.59 | **0.651** | <1e−16 | 0.49 |
| H2 shares, ≤200 | 88 | 4.32 | **0.002** | **0.048** | 1.51 | 0.368 | <1e−16 | 0.53 |
| J5 dynamic, full | 89 | 5.90 | **0.026** | 0.542 | 1.89 | **0.015** | <1e−16 | 1.12 |
| E first difference | 85 | 1.33 | 0.990 | **0.024** | 2.36 | 0.128 | <1e−16 | 1.44 |
| E log first difference | 85 | 1.33 | 0.998 | 0.060 | 2.30 | **0.014** | <1e−16 | 0.99 |
| MED median price, full | 90 | 1.00 | **0.003** | **<1e−5** | **1.02** | **0.016** | <1e−16 | 0.55 |

### 10.1 Multicollinearity

The preferred specifications have VIFs of 1.00–1.03 — as good as it gets. The technology models have VIFs of 12–184 and a condition index of 63. Adding a trend to any model containing total capacity or VRE share produces VIFs of 30–83. **Multicollinearity in this dataset is entirely a symptom of the trend problem**, and it is diagnostic rather than incidental: it is telling you the variables are not separately identified.

### 10.2 Heteroskedasticity

The prior preferred model (A, ≤200) is heteroskedastic (BP p = 0.004). The log models on the full sample are not (F: p = 0.371; G4L: p = 0.323). The structure is the same everywhere and worth stating: residual standard deviation by tercile of fitted value is 4.90 / 7.17 / 20.74 for A-normal and 0.169 / 0.407 / 0.740 for G4L. **All the heteroskedasticity lives in the top tercile — the scarcity tail.**

Consequence: HC3 standard errors inflate the load and capacity standard errors in the prior model by 73% and 69% respectively. Its published t-statistics overstate precision materially. The Henry Hub standard error inflates by only 12%.

### 10.3 Serial correlation

The prior preferred model has Durbin-Watson 1.45 and Breusch-Godfrey(2) p = 0.028 — meaningful positive residual autocorrelation, which biases OLS standard errors downward. The full-sample log models are cleaner (F: DW 1.78, BG p = 0.53; G1L: DW 1.66, BG p = 0.25; G4L: DW 1.59, BG p = 0.13). Newey-West standard errors with 3 lags are reported throughout §10.5 and change no conclusion.

The residual mean by calendar month is not significantly different from zero in any preferred model, so there is no leftover seasonality.

### 10.4 Normality

Rejected everywhere (Jarque-Bera p ≈ 0, Shapiro-Wilk p < 10⁻⁶). Residual skewness is 8.43 in the levels model, 4.33 in the log model, 3.91 in G4L.

This does not bias any coefficient. It invalidates exact small-sample t and F distributions. With n = 90 the central limit theorem gives approximate validity — *except* when a single observation carries most of the residual mass, which is exactly the levels model's condition (February 2021 alone contributes 93% of that model's residual sum of squares). This is one more argument for the log scale and for reporting robust standard errors.

### 10.5 Functional form: RESET is the deciding test

| Model | RESET p (powers 2–3) |
|---|---:|
| A levels, full | 0.136 |
| A levels, ≤200 | 0.207 |
| F log-log, full | 0.074 |
| **G4L firm headroom, full** | **0.651** |
| G1L tightness, full | 0.172 |
| E log first difference | **0.014** |
| J5 dynamic | **0.015** |

`G4L` — log price on firm headroom and log gas price, full sample — is the only specification that RESET is entirely comfortable with. The log first-difference model and the dynamic model both fail it.

### 10.6 Residual stationarity

| Model | ADF p (H₀: unit root) | KPSS p (H₀: stationary) | DW |
|---|---:|---:|---:|
| A, ≤200 | 0.020 | >0.10 | 1.45 |
| F log-log, full | 0.010 | >0.10 | 1.78 |
| G1L, full | 0.010 | >0.10 | 1.66 |
| G4L, full | 0.010 | 0.040 | 1.59 |

Residuals are stationary in every case (KPSS marginally rejects for G4L). Combined with the I(1) capacity regressor, this is consistent with cointegration rather than spurious regression — but with n = 90 these tests have low power and this should be read as "not obviously spurious" rather than "demonstrably cointegrated."

---

## 11. Scarcity Events, Influence, and the Case Against Deletion

### 11.1 The extreme months are influential in levels and merely large in logs

**Table 11.1 — Studentised residuals and Cook's distance, full sample, by specification**

| Month | Levels A |  | Log-log F |  | G1L |  | G4L |  |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| | *t* | Cook | *t* | Cook | *t* | Cook | *t* | Cook |
| 2019-08 | 0.36 | 0.003 | 2.13 | 0.096 | 2.18 | 0.117 | 2.88 | 0.074 |
| 2019-09 | 0.05 | 0.000 | 1.20 | 0.019 | 1.28 | 0.021 | 1.90 | 0.017 |
| **2021-02** | **56.27** | **0.899** | **10.89** | **0.621** | **8.81** | **0.668** | **9.38** | **0.485** |
| 2022-05 | −0.58 | 0.011 | −0.39 | 0.003 | −0.39 | 0.004 | −0.06 | 0.000 |
| 2022-07 | −0.26 | 0.002 | 0.01 | 0.000 | 0.32 | 0.003 | 0.59 | 0.009 |
| 2022-08 | −0.60 | 0.017 | −0.49 | 0.007 | −0.39 | 0.006 | −0.04 | 0.000 |
| 2023-06 | 0.17 | 0.000 | 1.37 | 0.021 | 1.52 | 0.026 | 1.40 | 0.028 |
| **2023-08** | 1.37 | 0.049 | **3.64** | **0.243** | **4.17** | 0.189 | **3.91** | 0.236 |
| 2026-01 | −0.19 | 0.001 | 0.59 | 0.009 | 0.57 | 0.009 | −0.09 | 0.000 |

Three things stand out.

**February 2021's studentised residual falls from 56 to 9–11.** The Bonferroni-corrected outlier p-value goes from 4 × 10⁻⁶⁷ to 8 × 10⁻¹⁶. It remains an outlier — no honest analysis would claim otherwise — but it goes from being a singularity that defines the regression line to being a large observation the model can accommodate.

**The 2022 summer months are not outliers in any specification.** They are high-*leverage* (they sit at the extreme of the gas-price distribution) but their residuals are small and often negative. The models explain summer 2022 well. This is a substantive result: **summer 2022 was a fuel-cost event and the fundamentals capture it.**

**August 2019 and August 2023 become *more* visible in logs, not less.** In the levels model their residuals are swamped by February 2021 (studentised residuals of 0.36 and 1.37). In the log model they emerge as genuine positive outliers (2.13 and 3.64) — which is correct, because they are genuine scarcity events that load, capacity and gas price do not explain.

### 11.2 Leave-one-out coefficient sensitivity

**Table 11.2 — Largest percentage change in any coefficient from dropping one month**

| Model | Worst month | Δ intercept | Δ load/tightness | Δ capacity | Δ gas |
|---|---|---:|---:|---:|---:|
| A levels, full | 2021-02 | −129% | **+56%** | **+50%** | **−65%** |
| A levels, ≤200 | 2019-08 | −60% | −19% | +27% | +5% |
| F log-log, full | 2021-02 | −448% | +4% | +15% | −17% |
| G1L, full | 2021-02 | +46% | **−14%** | −13% | — |
| **G4L, full** | 2023-08 | −4% | **+17%** | — | +5% |
| **G4L, full** | 2021-02 | +3% | **+2%** | — | −16% |

The levels model's slope coefficients move by 50–65% when one month is removed. The log models move by 4–17%. **G4L's firm-headroom coefficient moves by 2.3% when February 2021 is dropped.** That is the difference between an estimate and an artefact.

### 11.3 Influence on R²

| Model | R² (full) | Month whose removal raises R² most | R² without it |
|---|---:|---|---:|
| A levels | 0.062 | 2021-02 | **0.428** |
| A levels ≤200 | 0.643 | 2019-08 | 0.748 |
| F log-log | 0.482 | 2021-02 | 0.651 |
| G1L | 0.485 | 2021-02 | 0.563 |
| G4L | 0.429 | 2021-02 | 0.545 |

For every model the single month whose removal most improves fit is 2021-02, and in every model the month whose removal most *damages* fit is 2022-07. But the magnitude differs by a factor of six: removing Uri raises the levels R² by 0.366 and the G1L R² by 0.078.

### 11.4 The $200 threshold is doing more work than it should

**Table 11.3 — Coefficient sensitivity to the exclusion threshold**

| Threshold | n | **Levels** b_load | b_cap | b_HH | R² | **Logs** e_load | e_cap | e_HH | R² |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ≤60 | 77 | 0.000693 | −0.000155 | 6.70 | 0.706 | 1.085 | −0.648 | 0.690 | 0.698 |
| ≤80 | 83 | 0.001084 | −0.000279 | 7.03 | 0.616 | 1.480 | −0.988 | 0.702 | 0.661 |
| ≤100 | 85 | 0.001076 | −0.000265 | 7.70 | 0.679 | 1.475 | −0.954 | 0.737 | 0.698 |
| **≤200** | 88 | 0.001542 | −0.000438 | 8.24 | 0.643 | 1.765 | −1.267 | 0.740 | 0.706 |
| ≤500 | 89 | 0.002459 | −0.000617 | 7.24 | 0.428 | 2.096 | −1.439 | 0.714 | 0.651 |
| none | 90 | 0.001581 | −0.001240 | 20.65 | 0.062 | 2.013 | −1.692 | **0.861** | 0.482 |

The levels coefficient on load moves by a factor of 3.5 and on gas by a factor of 3.1 across thresholds. The log gas elasticity moves from 0.69 to 0.86 — a range of 25% — and the log R² from 0.48 to 0.71.

**Was $200 defensible?** Not really. It is not derived from any market feature: it is not the offer cap ($9,000 then $5,000), not an ORDC parameter, not a scarcity threshold. It happens to catch exactly one month (2021-02) that the ≤500 threshold also catches, and it excludes 2023-08 while including 2022-07 and 2022-08, which by every economic criterion belong in different categories from each other. A threshold based on hours above $500/MWh (Section 11.6) sorts the months correctly; a threshold on the monthly mean does not.

### 11.5 Winsorisation is not the answer either

| Dependent variable | b_load | b_cap | b_HH | R² |
|---|---:|---:|---:|---:|
| raw price | 0.00158 (0.51) | −0.00124 (0.21) | 20.65 (0.043) | 0.062 |
| capped at 99th pct ($397.9) | 0.00225 (0.002) | −0.000768 (0.008) | 10.49 (0.0005) | 0.232 |
| capped at 95th pct ($91.7) | 0.00145 (<1e−9) | −0.000403 (1e−6) | 7.92 (<1e−16) | 0.669 |

Winsorising works, in the sense that it produces significant coefficients. It works by *changing the dependent variable* — a 95th-percentile cap rewrites five months' prices, including replacing $1,485 with $91.65. The resulting coefficients then describe a counterfactual market where scarcity pricing has been legislated away. For a study whose entire eventual purpose is scarcity, that is a self-defeating transformation. **Prefer the log to either deletion or winsorisation.**

### 11.6 What the extreme months actually are: the hourly evidence

Recomputing from the raw ERCOT files:

**Table 11.4 — Hourly price structure in the flagged months**

| Month | Monthly mean | Monthly **median** | Max hour | Hours >$100 | Hours >$500 | Hours >$1,000 | Top 1% of hours as share of monthly total |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2021-02 | 1,485.49 | **25.19** | 8,998.99 | 194 | 163 | 158 | 6.3% |
| 2023-08 | 263.45 | **30.25** | 4,200.00 | 223 | 88 | 54 | 13.8% |
| 2019-08 | 126.52 | **20.02** | 3,500.92 | 118 | 39 | 25 | 22.8% |
| 2022-07 | 122.41 | **64.80** | 2,100.11 | 219 | 26 | 6 | 12.0% |
| 2022-08 | 100.77 | **78.37** | 809.23 | 228 | 5 | 0 | 5.4% |
| 2026-01 | 80.27 | **26.15** | 1,899.19 | 93 | 19 | 14 | 18.9% |
| 2019-09 | 79.92 | **21.03** | 5,010.22 | 50 | 16 | 10 | **43.2%** |
| 2023-06 | 70.64 | **23.13** | 2,491.96 | 57 | 17 | 8 | 27.3% |

This table settles the "bad data" question definitively. In February 2021 the median hour cleared at **$25.19/MWh** — an utterly ordinary price. The monthly mean of $1,485 is 158 hours of administratively capped scarcity pricing spread across 672 hours. In September 2019, the top 1% of hours (7 hours) accounted for **43% of the entire month's price sum**.

Compare 2022-08: median $78.37, five hours above $500, none above $1,000. Expensive gas all month, no scarcity. The mean-to-median ratio distinguishes these cases perfectly: 59.0 for Feb 2021, 8.7 for Aug 2023, 6.3 for Aug 2019, but only 1.29 for Aug 2022.

**The extreme months are not bad data and are not even, primarily, extreme prices. They are ordinary prices plus a small number of scarcity hours.** The right response is not to delete them. It is to stop aggregating two different economic objects into one number.

### 11.7 Modelling scarcity instead of deleting it

Flagging months with 20 or more hours above $500/MWh gives four: 2019-08, 2021-02, 2022-07, 2023-08. Those four months contain 316 of the 460 hours above $500 in the entire sample -- **69%**.

| Model (full 90 months) | R² | Adj. R² |
|---|---:|---:|
| `ln p ~ util_peak + ln HH` | 0.485 | 0.473 |
| `+ scarcity dummy` | **0.757** | 0.748 |
| `+ util_peak × scarcity` | 0.777 | 0.766 |

The scarcity dummy carries a coefficient of **+1.752** — a 5.8× price multiplier — and is significant at p = 1.2 × 10⁻¹⁵. The interaction is also significant (p = 0.007): tightness prices differently inside a scarcity month.

**Important caveat:** the scarcity flag is constructed from the price outcome being explained, so this is a *decomposition*, not a prediction. It is reported to demonstrate that the extreme months can be accommodated within one model rather than excised from it — not as a usable forecasting specification.

---

## 12. Decomposing the Monthly Mean: The Central Result

The hourly evidence in §11.6 suggests a reformulation. If the monthly mean is (ordinary price) + (scarcity rent), model the two separately. Both components are recoverable from the same raw ERCOT DAM file that produced `avg_dam_price` — this introduces no new data source, only a different aggregation.

- **Ordinary price** := median hourly DAM price in the month.
- **Scarcity premium** := monthly mean ÷ monthly median (a multiplicative factor; 1.0 in a month with no scarcity).

Across the 90 months, the median hour accounts for a median of **81.9%** of the monthly mean. Scarcity rent exceeds half the monthly mean in 10 of 90 months. **February 2021 alone accounts for 55.7% of all scarcity rent in the sample.**

**Table 12.1 — The same two regressors, three dependent variables, full 90-month sample**

| Dependent variable | Tightness (util_peak) | ln(Henry Hub) | R² |
|---|---:|---:|---:|
| log(monthly **mean** price) | 3.607 (p = 3.0e−7) | 0.868 (p = 2.3e−10) | 0.485 |
| log(monthly **median** price) | 0.819 (p = 4.2e−5) | **0.789** (p = 9.3e−38) | **0.856** |
| log(**scarcity premium**) | 2.788 (p = 9.5e−5) | 0.079 (**p = 0.534**) | 0.164 |

**Table 12.2 — Same, with firm headroom**

| Dependent variable | Firm headroom (per GW) | ln(Henry Hub) | R² |
|---|---:|---:|---:|
| log(mean price) | −0.0238 (p = 3.2e−5) | 0.773 | 0.429 |
| log(median price) | −0.0059 (p = 2.3e−4) | 0.765 | **0.850** |
| log(scarcity premium) | −0.0179 (p = 1.8e−3) | 0.008 (**p = 0.95**) | 0.109 |

This is the sharpest economic result in the study, and it is clean.

**Gas price explains the ordinary market and has nothing to do with scarcity.** The gas elasticity on median price is 0.789 with a t-statistic of 22.3 (p ≈ 10⁻³⁷). On the scarcity premium it is 0.079 with p = 0.53 and 0.008 with p = 0.95. This is the correct economics of scarcity pricing: when the ORDC adder or the offer cap is setting the price, the marginal unit's fuel cost is irrelevant.

**Tightness explains scarcity and only weakly touches the ordinary market.** The tightness coefficient is 3.4× larger on the scarcity premium than on the median price; the firm-headroom coefficient is 3.0× larger.

**And most of scarcity is unexplained.** R² of 0.11–0.16 on the scarcity component. Roughly 85% of the variation in when and how hard ERCOT prices spike is driven by things this dataset does not contain: weather, forced outages, transmission congestion, and the actual real-time output of the 90 GW of wind, solar and storage that installed capacity counts but cannot dispatch.

### 12.1 A count model for scarcity hours

The quantity a queue-attrition study ultimately cares about is not the price level but how often the market runs out of headroom. Negative-binomial regression of hours above $500/MWh per month:

| Term | Coefficient | Incidence-rate ratio | p |
|---|---:|---:|---:|
| Firm headroom (per GW) | −0.1009 | **0.904** | 0.010 |
| ln(Henry Hub) | +1.7637 | 5.834 | 0.008 |
| util_peak | +17.822 | — | 0.0002 |

**Each additional gigawatt of dispatchable headroom is associated with about 10% fewer hours above $500/MWh.** For hours above $100/MWh the equivalent figure is 4.7% (p = 0.003).

These are the coefficients Stage 2 should be trying to move.

### 12.2 Diagnostic caveat

The median-price models have strong residual serial correlation (DW = 1.02, Breusch-Godfrey p < 10⁻⁵) — the median hourly price is a smooth, persistent series and a static regression leaves autocorrelated residuals. Newey-West standard errors leave both coefficients overwhelmingly significant (util_peak p = 5.4 × 10⁻⁴; ln HH p = 5.6 × 10⁻¹⁹), and the RESET p-value of 0.016 says a richer dynamic specification would fit better. **The point estimates are trustworthy; the model is not the final word on the dynamics.**

---

## 13. Time-Series Structure and Structural Breaks

### 13.1 Trend, month dummies, and lags

**Table 13.1 — Adding time-series controls to `ln p ~ ln load + ln HH`** (ex-Uri sample, n = 89)

| Specification | R² | Adj. R² | Nested F-test vs baseline |
|---|---:|---:|---|
| baseline | 0.542 | 0.531 | — |
| + month-of-year dummies (11 df) | 0.638 | 0.575 | F = 1.82, p = 0.066 |
| + linear trend (1 df) | 0.638 | 0.626 | **F = 22.7, p = 8e−6** |
| + lagged price | 0.560 | 0.545 | — |
| + lagged gas | 0.554 | 0.538 | — |

A single trend term buys as much as eleven month dummies. The trend coefficient is −0.0086 per month on the full sample (p = 0.0006), i.e. roughly **10% per year of downward drift in ERCOT log prices that load and gas do not explain.** That drift is the same object that the capacity coefficient claims.

### 13.2 The dynamic specification

`ln p ~ util_peak + ln HH + ln HH(−1) + ln p(−1)`, full sample:

| Term | Coefficient | p (HC3) |
|---|---:|---:|
| util_peak | 2.675 | 0.0004 |
| ln(Henry Hub) | **1.594** | 0.003 |
| ln(Henry Hub)₍₋₁₎ | **−0.976** | 0.041 |
| ln(price)₍₋₁₎ | 0.191 | 0.003 |

R² = 0.553, adjusted 0.531 — the highest of any mean-price model that does not use an outcome-derived variable. But note the structure: the contemporaneous and lagged gas coefficients nearly cancel. The implied long-run gas elasticity is (1.594 − 0.976)/(1 − 0.191) = **0.764**, consistent with everything else in this report. What the two terms are jointly saying is that price responds to both the *level* and the *change* in gas price — which is what you would expect when the monthly Henry Hub average is a smoothed proxy for the daily gas cost a generator actually faced.

RESET fails on this model (p = 0.015) and its maximum Cook's distance is 1.12. It is informative, not preferred.

### 13.3 Structural breaks

**Table 13.2 — Chow tests at economically motivated dates**

| Break date | G1L, full | G1L, ex-Uri | F log-log, ex-Uri | G4L, ex-Uri |
|---|---:|---:|---:|---:|
| 2021-03 (post-Uri) | **1.3e−6** | 0.005 | 0.451 | 0.514 |
| 2022-01 (offer cap cut to $5,000) | 0.005 | 0.0006 | 0.145 | 0.728 |
| 2023-01 (solar+storage build-out) | 0.032 | 0.0002 | 0.031 | 0.090 |
| 2024-01 (large-load era) | 0.517 | 0.480 | 0.001 | **5.6e−5** |

*p-values.*

On the full sample every test finds Uri, which is uninformative — supF unknown-breakpoint tests estimate the break at 2021-02 or 2021-04, i.e. they find the event itself. Excluding February 2021, the picture changes: supF locates a break at **2023-02** for the tightness model and **2024-05** for the log-log and firm-headroom models, and the strongest Chow evidence is at **2024-01** for the firm-headroom model (F = 8.48, p = 5.6 × 10⁻⁵).

OLS-CUSUM rejects parameter stability for both preferred specifications (G1L p = 0.005; G4L p = 0.003).

**Table 13.3 — Regime-specific coefficients**

| Regime | n | util_peak | ln(HH), G1L | Firm headroom/GW | ln(HH), G4L |
|---|---:|---:|---:|---:|---:|
| 2019–2020 (pre-Uri) | 24 | 3.98 (1.07) | 0.883 | −0.0345 (0.0099) | 1.014 |
| 2021–2022 (post-Uri, high gas) | 24 | 3.71 (2.06) | 0.971 | −0.0226 (0.0180) | 0.902 |
| 2021–2022 ex-Uri | 23 | 1.74 (0.48) | 1.005 | −0.0148 (0.0039) | 0.910 |
| 2023–2026 (build-out) | 42 | 4.83 (0.78) | 0.642 | −0.0282 (0.0066) | 0.316 |

*Standard errors in parentheses.*

The tightness coefficient is broadly stable (1.7–4.8, with wide standard errors in the short regimes). **The gas elasticity is not: 0.88 → 0.97 → 0.64 (and 1.01 → 0.90 → 0.32 in the firm-headroom form).** Rolling 36-month windows confirm this: the G4L gas elasticity drifts from 1.31 (window ending 2021-12) to 0.21 (2025-12).

That is an economically meaningful drift, and there are at least three plausible explanations that this dataset cannot separate: (i) increasing renewable penetration means gas is on the margin in a declining share of hours; (ii) growing Waha/Henry Hub basis divergence means Henry Hub is an increasingly poor proxy for Texas gas cost; (iii) battery arbitrage flattening the intraday price shape. All three predict the same downward drift.

### 13.4 A level shift, not a slope change

`ln p ~ util_peak + ln HH + post-Uri dummy` (ex-Uri sample): the dummy is **+0.335 (p = 0.0004)** — roughly a 40% higher price level after March 2021 conditional on tightness and gas. Adding interactions with tightness and gas: both interactions insignificant (p = 0.78, p = 0.48).

**The post-Uri change in ERCOT was a level shift, not a change in how fundamentals translate into price.** That is consistent with the market-design response (higher ancillary procurement, a conservative operating posture, the reserve-margin-driven "operational reserve" changes) raising the baseline cost of serving load without changing the supply curve's shape.

---

## 14. Robustness Checks

### 14.1 Robust standard errors

| Model | Term | Coefficient | p (OLS) | p (HC3) | p (Newey-West, 3) |
|---|---|---:|---:|---:|---:|
| A ≤200 | avg_load_mw | 0.001542 | 3.7e−10 | 9.4e−5 | 1.7e−4 |
| A ≤200 | total_capacity_mw | −0.000438 | 1.8e−6 | 0.0032 | 0.0030 |
| A ≤200 | henry_hub_price | 8.237 | 1.3e−14 | 1.4e−12 | 1.8e−15 |
| F full | ln_load | 2.013 | 7.3e−7 | 2.0e−5 | 1.1e−4 |
| F full | ln_cap | −1.692 | 1.5e−4 | 3.2e−4 | 2.9e−4 |
| F full | ln_hh | 0.861 | 6.9e−10 | 1.2e−6 | 2.1e−6 |
| **G4L full** | firm headroom | −0.0238 | 3.2e−5 | **1.5e−5** | 3.6e−4 |
| **G4L full** | ln_hh | 0.773 | 4.8e−8 | 4.5e−7 | 8.5e−7 |

Nothing qualitative changes. The prior model's load and capacity standard errors inflate by 73% and 69% under HC3; the log models inflate by 10–20%.

### 14.2 Robust regression (MM-estimator)

| Model | Term | OLS | MM-robust | % change |
|---|---|---:|---:|---:|
| A full | avg_load_mw | 0.001581 | 0.000609 | **−62%** |
| A full | henry_hub_price | 20.649 | 8.104 | **−61%** |
| F full | ln_load | 2.013 | 1.074 | **−47%** |
| F full | **ln_hh** | 0.861 | 0.819 | **−5%** |
| G1L full | util_peak | 3.607 | 1.477 | **−59%** |
| G1L full | **ln_hh** | 0.868 | 0.848 | **−2%** |
| G4L full | firm headroom | −0.0238 | −0.0125 | −48% |
| G4L full | **ln_hh** | 0.773 | 0.795 | **+3%** |

This is one of the most informative tables in the report. **The gas elasticity is essentially immune to downweighting the extreme months (−5%, −2%, +3%).** The load and tightness coefficients are roughly halved.

The MM-estimator downweights 2019-08, 2019-09, 2021-02, 2023-06, 2023-07, 2023-08, 2023-09 and 2024-05 in every specification — precisely the scarcity months.

**The interpretation is not that the tightness effect is fragile. It is that the tightness effect on the monthly *mean* operates through the scarcity tail, which robust regression is designed to discard.** For a study about resource adequacy, discarding the tail discards the phenomenon. This is why §12 splits the components instead.

### 14.3 Quantile regression

**Table 14.1 — `ln p ~ util_peak + ln HH`, full sample, bootstrap SEs (2,000 reps)**

| τ | util_peak | SE | ln(Henry Hub) | SE |
|---:|---:|---:|---:|---:|
| 0.10 | 1.699 | 0.564 | 0.858 | 0.064 |
| 0.25 | 1.502 | 0.323 | 0.906 | 0.059 |
| 0.50 | 1.667 | 0.458 | 0.870 | 0.074 |
| 0.75 | 2.771 | 0.922 | 0.668 | 0.109 |
| 0.90 | **5.015** | 1.499 | 0.690 | 0.262 |
| *OLS* | *3.607* | *0.650* | *0.868* | *0.121* |

The same pattern in the log-log form: ln(load) elasticity 1.21 / 1.20 / 1.27 / 2.01 / **3.24** across τ = 0.10 to 0.90, while ln(HH) is 0.80 / 0.87 / 0.87 / 0.69 / 0.79.

**The gas elasticity is flat across the entire price distribution. The tightness elasticity triples from the 10th to the 90th percentile.**

This is the convexity of the supply stack, measured directly. In a slack month, tightness barely matters. In a tight month, it matters enormously. It is also a warning about OLS: the OLS tightness coefficient of 3.61 does not describe any particular month — it is a blend of ~1.7 in normal months and ~5.0 in stressed ones.

### 14.4 Out-of-sample forecasting

Expanding-window one-step-ahead forecasts, first forecast month 2022-01 (so February 2021 is always in the training window, never the forecast window), 54 forecasts. Log models retransformed with a Duan smearing factor so all errors are on the dollar scale.

| Model | MAE | RMSE | Median AE | MAPE |
|---|---:|---:|---:|---:|
| **G1L tightness (logs)** | **$22.22** | $41.86 | **$8.52** | **41.5%** |
| F log-log | $24.81 | $39.83 | $15.51 | 56.0% |
| log gas price alone | $31.93 | $45.43 | $20.74 | 78.0% |
| G4L firm headroom (logs) | $35.96 | $48.39 | $29.44 | 84.6% |
| gas price alone (levels) | $56.72 | $92.06 | $25.09 | 124.5% |
| **A levels (prior baseline)** | **$71.47** | $118.65 | $30.93 | **172.3%** |

The log tightness model's median absolute forecast error is $8.52/MWh against a median price of ~$30/MWh. The levels model's mean absolute percentage error is 172%. No forecast error exceeded $500/MWh for any model.

This is independent confirmation, on data the models never saw, that the specification change is a genuine improvement and not in-sample overfitting.

---

## 15. Economic Interpretation of Coefficients

All magnitudes are evaluated at sample means (average load 49,038 MW; peak load 67,193 MW; nameplate 135,676 MW; Henry Hub $3.35/MMBtu; firm headroom 17,571 MW) and expressed at the sample *median* price of $29.74/MWh, since the sample mean of $55.05 is itself distorted by one month.

**Table 15.1 — Economic magnitudes**

| Effect | Model | % change in price | $ at median price |
|---|---|---:|---:|
| +1,000 MW average load | F log-log | +4.15% | +$1.23/MWh |
| +1,000 MW peak load (capacity fixed) | G1L | +2.69% | +$0.80/MWh |
| +1,000 MW peak load (firm headroom −1 GW) | G4L | +2.41% | +$0.72/MWh |
| +1,000 MW nameplate capacity | F log-log | −1.23% | −$0.37/MWh |
| +1,000 MW nameplate capacity (peak fixed) | G1L | −3.13% | −$0.93/MWh |
| **+1,000 MW dispatchable capacity** | **G4L** | **−2.35%** | **−$0.70/MWh** |
| +1,000 MW dispatchable — *median-hour price* | MED2 | −0.59% | −$0.15/MWh |
| +1,000 MW dispatchable — *scarcity premium* | RENT2 | −1.78% | — |
| +1,000 MW dispatchable — *hours above $500/MWh* | NB count | **−9.6%** | — |
| **+$1/MMBtu Henry Hub (from $3.35)** | **F log-log** | **+25.2%** | **+$7.50/MWh** |
| +$1/MMBtu Henry Hub | G4L | +22.4% | +$6.66/MWh |
| +$1/MMBtu Henry Hub — *median-hour price* | MED2 | +22.1% | +$5.74/MWh |
| +1 pp renewable capacity share | H1 (≤200) | −2.83% | **not identified** |
| +1 pp storage capacity share | H2 (≤200) | −5.22% | **weakly identified** |

### 15.1 The gas result, in economic terms

The estimated elasticity of 0.77–0.87 cannot be statistically distinguished from 1.0 (F = 1.27, p = 0.26 in the log-log model; F = 1.19, p = 0.28 in the tightness model). A pass-through elasticity of exactly 1.0 is what a market with a constant-heat-rate gas unit on the margin in every hour would produce. The median implied heat rate of 10.0 MMBtu/MWh independently confirms the same story.

For the *median-hour* price the elasticity is 0.789 and this **is** significantly below 1 (p = 4.9 × 10⁻⁸). Economically sensible: in some ordinary hours the marginal unit is coal, or wind at near-zero marginal cost, so pass-through is slightly less than one-for-one.

Two caveats. Henry Hub is a Louisiana price and ERCOT generators buy Texas gas, whose basis to Henry Hub was severely negative through 2024 — classical measurement error, which attenuates the estimate toward zero. And this is a *reduced-form pass-through*, not a causal experiment; gas price and power price are jointly determined, though the direction of causality from a national gas benchmark to a regional power price is not seriously in doubt.

### 15.2 The capacity result, in economic terms

**A gigawatt of new dispatchable capacity is associated with about 2.4% lower monthly average prices, of which only about 0.6 percentage points shows up in the ordinary price and about 1.8 in the scarcity premium.** Equivalently, in the count model, about 10% fewer scarcity hours.

That decomposition is the economically important part. Firm capacity in ERCOT does not mainly earn its keep by shifting the everyday supply curve — it earns it by reducing the frequency of the hours when the curve goes vertical.

### 15.3 What none of these numbers are

**None of these are causal estimates.** The design is a 90-observation observational time series with no exogenous variation in capacity, no instrument, and a supply-side regressor that is 97% explained by calendar time. Every coefficient in this report is a conditional association. The strongest defensible claim is that these are *reduced-form associations that survive a wide battery of robustness checks*, which is a useful thing but is not identification.

The specific threat to a causal reading of the capacity coefficient is straightforward simultaneity: high expected prices induce capacity investment, which lowers prices. That mechanism biases the observed capacity-price relationship in an unknown direction depending on lag structure. Nothing in Stage 1 addresses it.

---

## 16. Key Findings

**Findings We Can Defend**

1. **The Stage 1 dataset is internally sound.** 90 complete consecutive months, capacity that sums exactly, a price series verified to 4.5 × 10⁻¹³ against the raw ERCOT workbooks, demand peaks that match ERCOT's published all-time records (74,533 vs 74,531 MW in Aug 2019; 85,432 vs 85,435 MW in Aug 2023).

2. **Natural gas price is the dominant driver of ERCOT monthly wholesale prices, with pass-through statistically indistinguishable from one-for-one.** Elasticity 0.77–0.87; not distinguishable from 1.0 (p = 0.26); median implied heat rate 10.0 MMBtu/MWh; stable under HC3, Newey-West, MM-robust estimation, and across every quantile of the price distribution. A $1/MMBtu move is worth roughly 22–25% on the monthly average price.

3. **Demand tightness raises prices, and the effect is strongly convex.** The tightness elasticity triples from the 10th to the 90th percentile of the price distribution (1.70 → 5.02). Tightness barely matters in a slack month and dominates in a stressed one.

4. **Dispatchable (firm) headroom is a usable, non-spurious capacity measure and total nameplate capacity is not.** Firm headroom correlates −0.41 with time; total capacity correlates +0.98. The firm-headroom coefficient (−0.0238 per GW) is stable across the full, ex-Uri and price-capped samples, robust to HC3 and Newey-West, moves 2.3% when February 2021 is dropped, and passes RESET with p = 0.65.

5. **The extreme months are legitimate scarcity events, not data errors, and deleting them was the wrong response.** In February 2021 the median hour cleared at $25.19/MWh; the monthly mean of $1,485 is 158 hours of capped scarcity pricing. In the log specification the same 90 observations produce R² = 0.48 with no deletions, and February 2021's studentised residual falls from 56 to 11.

6. **The levels specification is rejected by the data.** Box-Cox λ̂ = −0.92 with 95% CI [−1.18, −0.69]; λ = 1 is nowhere near. The log model out-forecasts the levels model by a factor of three out-of-sample (MAE $22 vs $71; MAPE 42% vs 172%).

7. **Summer 2022 was a fuel-cost event, not a scarcity event, and the models capture it correctly.** August 2022 median hour $78.37, five hours above $500, none above $1,000. Those months are high-leverage but well-fitted in every specification.

8. **The monthly mean price conflates two economically distinct objects, and separating them roughly doubles explanatory power.** Median-hour price: R² = 0.856 with two regressors on the full sample. Gas explains the ordinary market (t = 22.3) and has no relationship at all with the scarcity premium (p = 0.53).

9. **ERCOT experienced a post-Uri level shift, not a change in price formation.** A post-March-2021 dummy is +0.335 (p = 0.0004); interactions with tightness and gas are insignificant.

10. **Negative Day-Ahead price hours at HB_NORTH have emerged.** Zero in 2019–2023, 6 in 2024, **63 in the first half of 2026** — direct evidence of renewable saturation, obtained by counting rather than by regression.

**Findings We Should Not Claim**

1. **We cannot claim that adding capacity causes lower prices.** Total capacity is 97% explained by a linear time trend; adding a trend renders its coefficient insignificant (p = 0.227, VIF 31). The dataset cannot distinguish a supply-curve effect from any other monotone drift, and there are known candidates (the offer cap fell from $9,000 to $5,000/MWh in January 2022; 17 GW of batteries arrived).

2. **We cannot claim any sign for the renewable-penetration effect.** The VRE-share coefficient is −2.88, −0.77, +4.32 or +1.70 depending on the conditioning set, with a VIF of 83 against a time trend. The merit-order effect is well established in the literature; it is simply not identified *here*.

3. **We cannot claim the storage result.** −5.36 per percentage point (p = 0.007) is suggestive and consistent with external evidence, but storage share correlates 0.90 with time.

4. **We should not claim the first-difference technology coefficients.** `d_coal_mw` is estimated from three events in 90 months, carries the wrong sign, and its p-value moves from 0.085 (OLS) to 0.604 (HC3). `d_gas_mw` implies a $24.3/MWh price impact from 1 GW added in one month, which is economically impossible. The renewable delta terms are jointly zero (F = 0.37, p = 0.773).

5. **We should not treat any coefficient as causal.** No exogenous variation, no instrument, no natural experiment, n = 90, and an obvious simultaneity channel (high prices induce entry).

6. **We should not claim seasonality is statistically established.** August is visibly the scarcity month, but month-of-year F-tests do not reject (p = 0.61 on price, 0.26 on log price) with 7–8 observations per month.

7. **We should not claim these relationships are structurally stable.** OLS-CUSUM rejects stability for both preferred models (p = 0.005, p = 0.003), and the gas elasticity has drifted from ~1.3 to ~0.4 in rolling windows.

8. **We should not claim the scarcity-dummy model (R² = 0.757) as a result.** The flag is derived from the price outcome being explained. It is a decomposition, not a prediction.

9. **We should not claim that the log is the correct transformation.** It is far better than levels, but Box-Cox prefers something more concave still, and the 95% intervals exclude λ = 0.

---

## 17. Limitations

Each limitation below is assessed for whether it *materially* changes the interpretation, rather than merely listed.

| Limitation | Materiality | Assessment |
|---|---|---|
| **Monthly aggregation** | **Severe** | This is the binding constraint. §12 shows the monthly mean conflates ordinary pricing with scarcity rent, and that 55.7% of the sample's total scarcity rent sits in one month. Everything else on this list is second-order by comparison. |
| **Installed capacity ≠ generation** | **Severe** | Nameplate grew 61% while dispatchable capacity grew 2%. Treating 1 MW of solar as 1 MW of gas is what makes `util_peak` fall over a period when ERCOT visibly tightened. |
| **Henry Hub ≠ Texas gas** | **High** | Waha traded below zero on 42% of 2024 trading days. Classical measurement error attenuates the gas elasticity toward zero, so 0.77–0.87 is a lower bound. It does not overturn any conclusion but understates the gas result. |
| **No weather** | **High** | Directly explains the 84% of scarcity-premium variation left unexplained. Temperature is the single largest omitted variable. |
| **No generator outages** | **High** | The difference between "tight and lucky" (Aug 2024, $34.79) and "tight and unlucky" (Aug 2023, $263.45) is largely forced outages plus weather. Firm headroom cannot see this. |
| **DAM average ≠ hourly distribution** | **High** | Partially addressed in §12 by recomputing the hourly distribution, which is why that section is the most informative in the report. |
| **Capacity provenance undocumented** | **High** | Not a statistical issue but a reproducibility failure; the supply side of Stage 1 cannot currently be regenerated from this repository. |
| **No reserve margin / ORDC** | **Moderate–High** | `firm_slack_mw` is a crude proxy. ERCOT's published planning reserve margin and hourly ORDC adder would be far better. |
| **No congestion** | **Moderate** | HB_NORTH is one hub in a market with material West-Texas congestion; using a single hub understates system-wide price variation. |
| **No curtailment / actual VRE output** | **Moderate** | The reason renewable penetration is unidentified: capacity share is a poor proxy for the merit-order effect, which operates through *output*. |
| **Administrative pricing in Feb 2021** | **Moderate** | A meaningful part of that month's mean was a PUCT order, not a market outcome. This is a reason to model it as a regime rather than expect fundamentals to explain it. |
| **Offer cap change (Jan 2022)** | **Moderate** | An unobserved structural break in the price-generating process, sitting inside the sample. |
| **n = 90** | **Moderate** | Enough for 2–4 regressors, not enough for the 7-regressor technology models, and it gives ADF/KPSS/Chow tests low power. All unit-root evidence here should be read as indicative. |
| **Simultaneity / endogeneity** | **Moderate** | High prices induce entry; entry lowers prices. Direction of bias unknown. It is the reason no causal claim is made. |
| **Non-normal residuals** | **Low** | Does not bias coefficients; handled with robust SEs. |
| **`nuclear_mw` constant, `total_load_mwh` redundant** | **Low** | Identified in the audit and excluded. |

---

## 18. Recommended Models

### 18.1 Primary Stage 1 model

```
ln(avg_dam_price) = β₀ + β₁·(peak_load_mw / total_capacity_mw) + β₂·ln(henry_hub_price) + ε
```
Full 90-month sample, no exclusions, HC3 standard errors.

| Term | Coefficient | HC3 SE | p (HC3) |
|---|---:|---:|---:|
| Intercept | 0.763 | 0.453 | 0.096 |
| util_peak | 3.607 | 0.842 | 4.7e−5 |
| ln(Henry Hub) | 0.868 | 0.138 | 1.2e−8 |

R² = 0.485, adjusted 0.473, n = 90, max VIF 1.00, BP p = 0.064, BG(2) p = 0.252, RESET p = 0.172, out-of-sample MAE $22.22.

**Why this one.** It uses every observation. It has two regressors and no multicollinearity. Both variables have unambiguous economic meaning. It has the best out-of-sample accuracy of anything tested. It does not require an arbitrary threshold and does not require deleting the events the research is about.

**Its weakness,** stated plainly: `util_peak` uses nameplate capacity in the denominator and therefore inherits the nameplate problem. Its coefficient is a blend across the price distribution (§14.3), and it is estimating a mean effect of a strongly convex relationship.

### 18.2 Secondary / robustness model

```
ln(avg_dam_price) = β₀ + β₁·[(coal + gas + nuclear − peak_load)/1000] + β₂·ln(henry_hub_price) + ε
```

| Term | Coefficient | HC3 SE | p (HC3) |
|---|---:|---:|---:|
| Intercept | 3.092 | 0.207 | 9.2e−26 |
| Firm headroom (GW) | **−0.0238** | 0.0052 | 1.5e−5 |
| ln(Henry Hub) | 0.773 | 0.142 | 4.5e−7 |

R² = 0.429, n = 90, max VIF 1.03, BP p = 0.323, **RESET p = 0.651** (the cleanest functional-form evidence of any model), coefficient stable across all three samples.

**Why this one as the robustness check.** It has the best diagnostics, the most stable coefficient, the smallest sensitivity to February 2021, and — decisively for the larger project — it is the only capacity measure here that is not collinear with time. Its coefficient is directly interpretable in the units Stage 2 will produce: dollars per megawatt of dispatchable capacity.

### 18.3 Scarcity / stress-event treatment

**Do not delete. Do not winsorise. Decompose.** Report three regressions on the full sample:

1. `ln(median hourly price) ~ util_peak + ln(HH)` — the ordinary market. R² = 0.856. Report with Newey-West SEs (the residuals are strongly autocorrelated).
2. `ln(mean/median) ~ firm_headroom + ln(HH)` — the scarcity premium. R² = 0.109. Report the low R² prominently; it *is* the finding.
3. `hours above $500/MWh ~ firm_headroom + ln(HH) + util_peak`, negative binomial — the scarcity count. This is the Stage 2 dependent variable.

Report the monthly mean-price model alongside, with February 2021 flagged in every table as a partly administrative price rather than silently dropped.

### 18.4 Models that should be retired

- The full-sample **levels** model (R² = 0.062): rejected by Box-Cox, superseded by the log form.
- The **price ≤ 200** levels model: threshold not economically motivated, coefficients move 3× across thresholds, heteroskedastic and serially correlated, out-forecast by a factor of three.
- The **technology-levels** and **capacity-share** models: structurally unidentifiable (VIF up to 184, condition index 63), and no respecification within these variables fixes it.
- The **first-difference technology terms**: renewable deltas jointly zero, `d_coal_mw` estimated from three events with the wrong sign, `d_gas_mw` economically implausible. Retain only `d_load` and `d_hh` if the first-difference framework is kept at all.

---

## 19. Implications for the Queue-Risk Stage

*This section is forward-looking context. No queue variable was used in any estimate above.*

**1. The dependent variable should change.** Stage 1 establishes that the monthly mean price is dominated by gas cost, and gas cost has nothing to do with capacity adequacy (§12: gas elasticity on the scarcity premium is 0.08, p = 0.53). If queue attrition affects ERCOT, it does so through the frequency and severity of tight hours. **Stage 2's dependent variables should be scarcity-hour counts, tail prices, and price volatility — not monthly averages.** The negative-binomial count model in §12.1 is the natural template.

**2. The capacity variable should change.** Queue outcomes arrive as megawatts of a specific technology at a specific location. Stage 1 shows that adding those megawatts to a nameplate total produces a variable indistinguishable from calendar time. **Queue-derived capacity must be converted to a dependable-capacity or effective-load-carrying-capability basis before it can enter a price regression.** ERCOT publishes peak-average capacity contribution factors for wind and solar; use them.

**3. The identification problem is inherited, and Stage 2 must have an answer for it.** The core difficulty in Stage 1 — capacity is 97% explained by time — will not go away by adding queue data, because queue-driven capacity additions are also monotone in time. Stage 2 needs a source of variation that is *not* the calendar. Candidates worth considering: cross-sectional variation across ERCOT zones or load zones (which the current single-hub design throws away); variation in attrition *rates* rather than levels; interconnection-study timing shocks; or a difference-in-differences design around a specific queue-process reform.

**4. There is a quantifiable target.** The count model gives a benchmark: each gigawatt of dispatchable headroom is associated with ~10% fewer hours above $500/MWh. If Stage 2 can estimate how many gigawatts of firm capacity queue attrition removes from ERCOT's expected fleet, that coefficient converts it into a scarcity-hour impact.

**5. Expect the effect to be non-linear and tail-concentrated.** §14.3 shows the tightness elasticity triples between the 10th and 90th percentiles of the price distribution. A linear model of the mean will understate queue risk in exactly the states of the world where it matters. **Quantile regression or an explicit tail model should be part of Stage 2's design from the outset, not a robustness check.**

**6. Attrition is large enough to matter.** Berkeley Lab reports 75% withdrawal rates for capacity entering US queues 2000–2020, with ERCOT's active queue at 408 GW ([LBNL](https://emp.lbl.gov/queues)). Against a dispatchable fleet that grew 2.3 GW in seven and a half years, small changes in the realised completion rate of firm projects are material to the variable Stage 1 identifies as the one that matters.

---

## 20. Ranked List: The Five Most Valuable Next Data Additions

Ranked by expected analytical value per unit of acquisition effort.

### 1. Hourly ERCOT prices, already in this repository, aggregated differently *(highest value, zero acquisition cost)*

The raw workbooks in `RawData/Prices` already contain every hour from 2019 to September 2026. Section 12 shows what falls out of them: a median-price model with R² = 0.856, a clean separation of the gas channel from the scarcity channel, and a scarcity-hour count variable suitable as a Stage 2 dependent variable. Add to each month: median price, 95th-percentile price, hours above $100/$500/$1,000, hours below zero, and standard deviation.

**Why first:** it resolves the single most severe limitation in the study, it is free, and I have already demonstrated it works.

### 2. ERCOT hourly generation by fuel type *(resolves the deepest measurement problem)*

Installed capacity is not generation. This is the variable that would let you estimate the merit-order effect that §8.3 shows is currently unidentified, compute actual wind and solar output at the net peak, construct a real net-load series, and replace nameplate-based tightness with output-based tightness. Available from ERCOT's Fuel Mix Report and from the EIA API using the same key and pattern as the existing demand script.

**Why second:** it converts the entire supply side from a proxy into a measurement, and it directly addresses the "installed capacity vs actual generation" limitation.

### 3. Weather — population-weighted ERCOT temperature, heating and cooling degree days *(the biggest omitted variable)*

Roughly 84% of the scarcity-premium variation is unexplained (§12). Temperature is the leading candidate. It is also the closest thing available to an exogenous instrument: weather drives load and scarcity but is not caused by prices, which opens a path toward genuine identification rather than association. NOAA or ERCOT's own weather-zone data.

**Why third:** it is the largest single source of unexplained variation and the most plausible route to a causal design.

### 4. Texas gas prices — Waha and Houston Ship Channel *(fixes a known measurement error)*

Henry Hub is a Louisiana benchmark. Waha traded below zero on 42% of 2024 trading days. Using the actual gas price ERCOT generators face would sharpen the single most robust coefficient in the study, and the Waha–Henry Hub basis is itself an interesting variable: it should predict when West Texas wind is being curtailed. Available from EIA and commercial price reporters.

**Why fourth:** it improves the best-estimated relationship rather than creating a new one, and the current estimate is a defensible lower bound in the meantime.

### 5. ERCOT reserve margin, generator outages, and the ORDC adder *(replaces the crude proxy)*

`firm_slack_mw` is a hand-built proxy for a quantity ERCOT publishes properly. The Capacity, Demand and Reserves report gives planning reserve margins; ERCOT publishes hourly physical responsive capability, forced-outage data, and the ORDC price adder. These would let you distinguish "the fleet was small" from "the fleet was out," which is precisely the difference between August 2023 ($263/MWh) and August 2024 ($35/MWh) at nearly identical headroom.

**Why fifth:** high value, but meaningfully more acquisition effort than the first four, and partially substitutable with items 2 and 3.

**Also worth doing, at essentially no cost:** extend the panel to include July and August 2026 (§4.7) and document the capacity data's provenance (§4.6).

---

## 21. Final Conclusion

The prior Stage 1 analysis reached a defensible conclusion from an indefensible specification. Its central finding — that gas price, demand and capacity all matter, but only after removing extreme months — turns out to be half right in a way that matters.

Gas price does matter, and it matters more than anything else. That result is the most robust thing in the dataset: an elasticity of 0.77–0.87 that cannot be distinguished from one-for-one pass-through, that survives every alternative estimator, that is flat across the price distribution, and that is corroborated by a median implied heat rate of 10.0 MMBtu/MWh.

Demand tightness matters, and it matters convexly — barely in a slack month, enormously in a tight one.

Capacity, as measured in this dataset, does not identify anything. Total nameplate capacity is 97% a time trend. So is the wind-plus-solar share. So is storage. The negative capacity coefficient in the prior model is a downward drift in ERCOT prices over 2019–2026 wearing a capacity costume, and there are at least two better-documented candidates for that drift — the offer cap falling from $9,000 to $5,000/MWh and the arrival of 17 GW of batteries.

But there is a capacity variable in here that works, and it is the one that matters: **ERCOT's dispatchable fleet grew 2.7% -- 2.3 GW -- while its peak load grew 21%, or about 12.7 GW on an annual-average basis.** The gap between them is the only supply-side measure in the dataset that is not collinear with time, and it carries a stable, robust, well-diagnosed coefficient of roughly 2.4% of price per gigawatt — of which three-quarters operates through the scarcity tail rather than through everyday prices.

And the extreme months were never a data problem. February 2021's *median* hour cleared at $25.19/MWh. What made that month extreme was 158 hours of capped scarcity pricing, most of it under a PUCT order, spread across an otherwise unremarkable month. Deleting it did not remove noise — it removed the phenomenon. Taking logs, which the Box-Cox test demands anyway, keeps every observation, improves out-of-sample accuracy by a factor of three, and reduces that month from a singularity to a large residual.

For the larger project, the most useful thing Stage 1 can say is a negative result with a positive corollary. **The monthly average price is the wrong dependent variable for a study about interconnection-queue risk**, because gas cost dominates it and gas cost has no relationship whatsoever to capacity adequacy. **The right dependent variable is the scarcity tail** — hours above a threshold, the mean-to-median ratio, tail prices — where capacity headroom does the explaining, gas does none, and 85% of the variation is still waiting for weather, outage and actual-generation data to explain it.

Stage 1 has done its job. It has shown which relationships are strong enough to build on and, just as usefully, which are illusions of the calendar.

---

## Appendix A: Complete Model Inventory

Full inventory of all 75 fitted models with specification, sample, n, R², adjusted R², key coefficients, p-values, diagnostic concerns and recommendation: `analysis/output/tables/t_master_model_inventory.csv`.

Head-to-head comparison of the ten candidate models: `analysis/output/tables/t_head_to_head.csv`.

## Appendix B: Tables

All tables are written as CSV to `analysis/output/tables/`:

| File | Contents |
|---|---|
| `t_desc_source.csv`, `t_desc_derived.csv` | Descriptive statistics |
| `t_corr_pearson.csv`, `t_corr_spearman.csv` | Correlation matrices |
| `t_variation.csv`, `t_capacity_monotonicity.csv`, `t_large_moves.csv` | Audit tables |
| `t_trend_content.csv` | R² of each series against a time trend |
| `t_seasonality.csv`, `t_yearly.csv`, `t_conditional_bins.csv`, `t_rolling.csv` | EDA |
| `t_unitroot.csv` | ADF / KPSS |
| `t_model_comparison.csv`, `t_master_model_inventory.csv`, `t_head_to_head.csv` | Regression comparison |
| `t_vif.csv` | Multicollinearity |
| `t_influence_by_spec.csv`, `t_r2_influence.csv`, `t_threshold_sensitivity.csv` | Influence diagnostics |
| `t_diagnostics.csv` | Diagnostic battery |
| `t_quantile.csv`, `t_rolling_coefs.csv`, `t_oos.csv` | Robustness |
| `t_chow.csv`, `t_chow_exuri.csv`, `t_regimes.csv`, `t_regimes_exuri.csv` | Structural breaks |
| `t_hourly_price_stats.csv`, `t_price_decomposition.csv`, `t_decomposition_models.csv`, `t_yearly_hours.csv` | Scarcity decomposition |
| `t_economic_magnitudes.csv` | Economic interpretation |

## Appendix C: Figures

Twenty figures in `analysis/output/figures/`:

| Figure | Contents |
|---|---|
| fig01, fig02 | DAM price over time, linear and log axes |
| fig03 | Average and peak load over time |
| fig04 | Installed capacity by technology (stacked) |
| fig05, fig06 | Nameplate vs dispatchable capacity vs peak load; firm headroom |
| fig07 | Henry Hub vs DAM price, log-log, with heat-rate locus |
| fig08, fig09, fig10 | Price vs load, vs tightness, vs firm headroom |
| fig11 | Renewable, storage and gas capacity shares |
| fig12, fig13 | Monthly mean vs median hourly price; scarcity hours per month |
| fig14 | Studentised residuals, levels vs logs |
| fig15, fig16 | Fitted vs actual, mean price and median price |
| fig17 | Rolling 36-month coefficients |
| fig18 | Quantile regression coefficients |
| fig19 | Seasonality |
| fig20 | Spearman correlation heat map |

## Appendix D: Code

All analysis code is in `Stage 1/analysis/`, run in numerical order:

| Script | Purpose |
|---|---|
| `00_setup.R` | Paths, packages, data load, derived variables, shared helper functions |
| `01_audit.R` | Data integrity audit |
| `01b_price_provenance.R` | Independent recomputation of monthly prices from raw ERCOT workbooks; hourly price distribution |
| `02_eda.R` | Descriptive statistics, correlations, trend content, seasonality, conditional bins, rolling statistics, stationarity |
| `03_models.R` | The full specification ladder (models A–J) |
| `04_influence.R` | Influence diagnostics, threshold sensitivity, winsorisation |
| `05_diagnostics.R` | Assumption tests, robust SEs, robust regression, quantile regression |
| `06_regimes.R` | Chow tests, supF, CUSUM, regime regressions, rolling coefficients |
| `07_scarcity_decomposition.R` | Median/scarcity decomposition, count models |
| `08_figures.R` | All twenty figures |
| `09_final_tables.R` | Master inventory, economic magnitudes, out-of-sample evaluation |

Text output from each script is in `analysis/output/*.txt`.

**Environment:** R 4.4.3; packages `car`, `lmtest`, `sandwich`, `tseries`, `urca`, `quantreg`, `MASS`, `strucchange`, `nortest`, `zoo`, `ggplot2`, `scales`, `readxl`.

---

## Sources

- [Reed Smith — Supreme Court of Texas affirms PUC's Uri pricing orders](https://www.reedsmith.com/en/perspectives/2024/06/supreme-court-texas-affirms-pucs-pricing-orders-during-winter-storm-uri)
- [EIA — Average Texas electricity prices were higher in February 2021](https://www.eia.gov/todayinenergy/detail.php?id=47876)
- [Texas Tribune — PUC set power prices too high during Winter Storm Uri, court rules](https://www.texastribune.org/2023/03/17/puc-appeals-court-uri-prices/)
- [S&P Global — Texas regulators OK $5,000/MWh cap replacing $9,000/MWh](https://www.spglobal.com/energy/en/news-research/latest-news/natural-gas/120221-texas-regulators-ok-5000mwh-cap-jan-1-replacing-9000mwh)
- [Norton Rose Fulbright — ERCOT price spikes, October 2019](https://www.projectfinance.law/publications/2019/october/ercot-price-spikes)
- [ICF — What price spikes in ERCOT mean for market design](https://www.icf.com/insights/energy/ercot-summer-forecast-scarcity)
- [Potomac Economics — 2019 State of the Market Report for the ERCOT Electricity Markets](https://www.potomaceconomics.com/wp-content/uploads/2020/06/2019-State-of-the-Market-Report.pdf)
- [ERCOT — All-time peak demand records](https://www.ercot.com/static-assets/data/news/content/a-peak-demand/all-time-records.htm)
- [ERCOT — Tight grid conditions, 25 August 2023](https://www.ercot.com/news/release/2023-08-25-ercot-expects-tight)
- [EIA — Waha hub natural gas prices](https://www.eia.gov/todayinenergy/detail.php?id=64445)
- [VanEck — Waha: no longer just giving natural gas away](https://www.vaneck.com/us/en/blogs/natural-resources/waha-no-longer-just-giving-natural-gas-away/)
- [LBNL — Grid value and cost of utility-scale wind and solar](https://eta-publications.lbl.gov/sites/default/files/net_value_final_report.pdf)
- [Modo Energy — Are ancillary services now saturated with battery energy storage?](https://modoenergy.com/research/ercot-ancillary-services-saturation-battery-energy-storage-clearing-prices-all-time-low-offer-price-comparison-june-july-2024)
- [Potomac Economics — 2024 State of the Market Report for the ERCOT Electricity Markets](https://www.potomaceconomics.com/wp-content/uploads/2025/06/2024-State-of-the-Market-Report.pdf)
- [LBNL — Queued Up: characteristics of power plants seeking transmission interconnection](https://emp.lbl.gov/queues)

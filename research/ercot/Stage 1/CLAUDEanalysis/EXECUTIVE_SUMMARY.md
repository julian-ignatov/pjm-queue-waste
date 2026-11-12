# ERCOT Stage 1 — Executive Summary

**Independent audit and re-analysis of the monthly ERCOT panel, 2019-01 to 2026-06 (n = 90).**
Full report: `STAGE1_REPORT.md`. Code: `analysis/00_setup.R` … `09_final_tables.R`.

---

**The data are sound; the specification was not.** Ninety consecutive months, no gaps, no missing values, capacity that sums to the total exactly, and a Day-Ahead price series I reproduced to thirteen decimal places from the raw ERCOT hub workbooks. The audit found three fixable issues: the capacity series has no documented provenance anywhere in the repository; July and August 2026 DAM data are sitting unused in `RawData`; and `nuclear_mw` (constant) and `total_load_mwh` (a deterministic function of average load × hours) carry no independent information.

**The February 2021 problem was a functional-form problem, not an outlier problem.** Fitting the same three variables in logs on the full 90-month sample with nothing deleted gives R² = 0.48 versus 0.06 in levels, coefficients stable across every subsample, and February 2021's studentised residual falling from **56 to 11**. A Box-Cox test returns λ̂ = −0.92 with 95% CI [−1.18, −0.69]; the levels form (λ = 1) is decisively rejected. Out of sample, the log model's median absolute forecast error is **$8.52/MWh against the levels model's $30.93**, and its MAPE is 42% against 172%. The $200 threshold was doing work that the log transform does better without discarding evidence.

**Four findings survive every robustness check.**

1. **Gas sets the price, at close to one-for-one pass-through.** Elasticity 0.77–0.87; cannot reject 1.0 (p = 0.26). Median implied heat rate 10.0 MMBtu/MWh. Moves less than 5% under a robust MM-estimator and is flat across every quantile of the price distribution. A $1/MMBtu move is worth ~22–25% on the monthly average price. Because Henry Hub is a poor proxy for Texas gas — Waha traded below zero on 42% of 2024 trading days — this is a lower bound.

2. **`total_capacity_mw` is not measuring capacity.** It has R² = 0.967 against a linear time trend. Add an explicit trend and its p-value goes from 1.8 × 10⁻⁶ to 0.227 with VIF 31. The same fate befalls every technology-share variable: the wind-plus-solar share correlates 0.990 with time and its coefficient flips from −2.88 to +4.32 depending on conditioning. **The sign of the renewable-penetration effect is not identified in this dataset.**

3. **There is a capacity measure that works.** ERCOT's nameplate fleet grew 61% (110 → 177 GW); its *dispatchable* fleet grew 2.7% (83.8 → 86.1 GW) while peak load grew ~2.3 GW/year. The gap — dispatchable capacity minus peak load — is the only supply-side variable here that is not a disguised time trend (correlation with time −0.41). Its coefficient is stable across all three samples (−0.0238 / −0.0233 / −0.0192 per GW), robust to HC3 and Newey-West, moves 2.3% when February 2021 is dropped, and passes RESET with p = 0.65. **Each gigawatt of dispatchable headroom ≈ 2.4% lower monthly price and ~10% fewer hours above $500/MWh.** In August 2023 that headroom was 251 MW.

4. **The monthly mean is two prices added together, and separating them nearly doubles explanatory power.** Recomputed from the raw hourly files: in February 2021 the *median* hour cleared at $25.19/MWh against a monthly mean of $1,485.49. Splitting the mean into a median-hour component and a scarcity premium:

   | Dependent variable | Tightness | Gas elasticity | R² |
   |---|---:|---:|---:|
   | log(monthly **mean**) | 3.61 *** | 0.87 *** | 0.485 |
   | log(monthly **median**) | 0.82 *** | 0.79 *** | **0.856** |
   | log(**scarcity premium**) | 2.79 *** | 0.08 (p = 0.53) | 0.164 |

   Gas explains the ordinary market and has **no relationship at all** with scarcity. Tightness explains scarcity. And 84% of scarcity variation is unexplained — the space where weather, forced outages, congestion and actual renewable output live.

**Recommended models.** *Primary:* `ln(price) ~ peak_load/total_capacity + ln(Henry Hub)`, full 90 months, HC3 errors — two regressors, adjusted R² 0.473, VIF 1.00, best out-of-sample accuracy tested. *Secondary:* the same with firm headroom instead of the ratio — cleanest diagnostics, most stable coefficient, directly usable Stage 2 units. *Scarcity treatment:* do not delete, do not winsorise — **decompose**, and report the low scarcity R² prominently, because it *is* the finding.

**Retire:** the full-sample levels model, the price ≤ 200 levels model, the technology-levels and capacity-share models (VIF up to 184, condition index 63, structurally unidentifiable), and the first-difference technology terms — `d_coal_mw` is estimated from three events in 90 months with the wrong sign, `d_gas_mw` implies an impossible $24.3/MWh impact from 1 GW added in one month, and the renewable deltas are jointly zero (F = 0.37, p = 0.773).

**What this changes for the queue-risk stage.** Queue attrition cannot plausibly act on the monthly average price, which gas dominates and which has no relationship to capacity adequacy. It acts on the scarcity tail. **Stage 2 should be built around scarcity-hour counts and tail prices, not monthly averages, and around dependable capacity, not nameplate.** It will also inherit Stage 1's identification problem — queue-driven additions are as monotone in time as installed capacity — so it needs a source of variation that is not the calendar: cross-zone variation, attrition rates rather than levels, or a design around a specific queue-process reform.

**Top five next data additions:** (1) hourly ERCOT prices, already in this repository, aggregated to median / percentile / scarcity-hour counts — highest value, zero cost, already demonstrated to work; (2) hourly generation by fuel type, which converts the supply side from proxy to measurement; (3) weather, the largest omitted variable and the most plausible route to identification; (4) Waha and Houston Ship Channel gas prices, to fix a known measurement error in the best-estimated coefficient; (5) ERCOT reserve margin, forced outages and the ORDC adder, to distinguish "the fleet was small" from "the fleet was out" — the difference between August 2023 at $263/MWh and August 2024 at $35/MWh with nearly identical headroom.

**No causal claim is made anywhere.** Ninety observations, no exogenous variation in capacity, no instrument, and an obvious simultaneity channel (high prices induce entry). Every coefficient here is a conditional association that survives a wide battery of robustness checks — which is useful, and is not identification.

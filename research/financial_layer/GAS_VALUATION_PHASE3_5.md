# Natural gas Phase 3.5: financial consistency and Waste Estimator integration preparation

**Research only (2026-12-01).** Nothing here changes the PJM forecasting engine, the Monte Carlo simulation, the solar or wind results, the Next.js routes or the UI, and **gas remains disabled** in the Waste Estimator (tested).

Data locations (all git-ignored):
- Price-derived outputs: `outputs/gas_cashflow/`
- Raw CPI download: `data/raw/cpi/`

**New code:**

| File | Role |
|---|---|
| `gas_cashflow/valuation.py` | Constant-dollar baseline, escalation, long-run capacity, nominal PV |
| `gas_cashflow/adapter.py` | Backend adapter, not wired in |
| `gas_cashflow/valuation_example.py` | Worked example and sensitivities |
| `gas_cashflow/reference/cpi_u_annual_v1.csv` | CPI index |
| `tests/test_gas_valuation.py` | 15 tests |

**Rerun:** `py -m pytest research/financial_layer/tests -q` from the repo root, and `py -c "from gas_cashflow import valuation_example as v; v.run()"` from `research/financial_layer/`.

## 1. Updated PPL financial example (hypothetical 600 MW combined cycle)

**Inputs:**

| Input | Value | Source |
|---|---|---|
| Zone, MW, technology, service type | PPL (pnode 51299), 600 MW, Gas, NRIS | My Projects fields |
| Price scenario | `average_2019_2025` | Developer |
| Capacity eligibility | capacity rights (from NRIS) | Developer |
| Nominal discount rate | 8% | Developer |
| Reference COD | 2029Q1 | Developer |
| Forecast origin | 2025Q4, so the valuation date is the start of 2026Q1 | Simulation |
| Escalation | 2.5% | Model default |
| Long-run capacity | `lr_cp_history` | Model default |
| Life | 25 years | Model default |

**(a) Baseline in constant 2025 dollars** (the 2019–2025 annual results, each deflated with CPI-U, then averaged):

| Component | $/kW-yr (2025$) | Project $/yr (2025$) |
|---|---|---|
| Electricity revenue | 231.59 | $139.0M |
| − Fuel expense | 133.66 | $80.2M |
| − Variable O&M | 20.59 | $12.4M |
| **= Energy contribution margin** | **77.33** | **$46.4M** |
| + Capacity revenue (hypothetical long-run, real) | 32.70 | $19.6M |
| − Fixed O&M ($12.12 in 2023$ → 2025$) | 12.81 | $7.7M |
| **= Operating cash flow (long-run steady state, 2025$)** | **97.22** | **$58.3M** |

- Capacity factor 0.695; about 3,650 GWh a year.
- The Phase 3 nominal figure ($89.0/kW-yr) is unchanged, because the historical audit stays in nominal dollars. The 2025-dollar baseline is higher because 2019–2022 dollars are restated to 2025 prices.

**(b) Projected nominal cash flows** (per kW; × 600,000 for the project):

| Operating year | Escalation | Revenue | Fuel | VOM | Energy margin | Capacity (cleared + long-run) | Fixed O&M | Operating CF | Discount factor | PV |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 (2029) | 1.104 | 255.63 | 147.54 | 22.73 | 85.36 | 38.28 + 21.27 | 14.14 | **130.77** | 0.735 | 96.12 |
| 2 (2030) | 1.131 | 262.02 | 151.23 | 23.30 | 87.50 | 0 + 37.00 | 14.49 | **110.00** | 0.681 | 74.87 |
| 5 (2033) | 1.218 | 282.17 | 162.86 | 25.09 | 94.22 | 0 + 39.84 | 15.60 | **118.46** | 0.540 | 64.00 |
| 10 (2038) | 1.380 | 319.25 | 184.26 | 28.39 | 106.60 | 0 + 45.08 | 17.65 | **134.03** | 0.370 | 49.28 |
| 25 (2053) | 1.999 | 462.37 | 266.86 | 41.11 | 154.40 | 0 + 65.28 | 25.57 | **194.11** | 0.123 | 22.50 |

**First operating year for the project (nominal):**
- electricity revenue $153.4M;
- fuel $88.5M;
- variable O&M $13.6M;
- **energy margin $51.2M**;
- **capacity $35.7M** ($23.0M cleared for Jan–May 2029 + $12.8M long-run for Jun–Dec);
- **fixed O&M $8.5M**;
- **operating cash flow $78.5M**.

**PV at the valuation date** (nominal flows at 8% nominal): **$688.3M** ($1,147/kW).

**COD-delay valuation**, using an illustrative COD distribution (2028Q3 / 2029Q1 / 2030Q2 with conditional shares 1/6, 1/3, 1/2):

| Simulated COD | Delay | PV | PV loss vs reference |
|---|---|---|---|
| 2028Q3 | −0.5 yr | $719.8M | −$31.5M |
| 2029Q1 | 0 | $688.3M | $0 |
| 2030Q2 | +1.25 yr | $635.1M | **+$53.2M** |

Conditional mean loss $21.4M; one more quarter of delay at the reference costs about **$15.1M**.

**Checks performed:**

| Check | How |
|---|---|
| Units | Everything is $/kW-yr internally and × MW × 1,000 for the project; components add up every year (tested) |
| Inflation | One deflation (CPI-U to 2025$) and one escalation (2025.5 → each operating year's mid-point); cleared capacity prices are never escalated |
| Discounting | End-of-operating-year flows at t = COD + k − valuation date; matches `financial_impact.core` exactly when escalation is 0 (tested) |
| No double counting | When escalation equals the nominal rate, every year's PV is identical, i.e. real flows at a 0% real rate (tested) |
| Start friction | $320/MW-start shapes dispatch only; never in any cash-flow line (tested) |
| Reproducibility | Rerunning gives byte-identical output |
| Phase 3 regression | The Phase 3 nominal estimate is still $89.01/kW-yr |

## 2. Inflation and escalation methodology

1. **Historical observations keep their nominal values** (`nominal_audit` in each baseline).
   - Example for PPL energy margin, nominal → 2025$:

     | Year | Nominal | 2025$ | CPI factor |
     |---|---|---|---|
     | 2019 | $29.1 | $36.7 | 1.259 |
     | 2022 | $162.7 | $179.0 | 1.100 |
     | 2025 | $98.6 | $98.6 | 1.000 |

2. **Conversion to constant 2025 dollars** uses BLS **CPI-U, U.S. city average, all items, not seasonally adjusted** (CUUR0000SA0), annual averages of the monthly values (BLS public API).
   - My computed annual averages match BLS's published ones (for example 2022 = 292.655, 2024 = 313.689).
   - **2025 uses 11 months:** BLS did not publish October 2025 (data-collection lapse); documented in the CSV.
3. **The baseline** (energy components, fixed O&M, long-run capacity) is in 2025 dollars.
4. **Projection:** nominal CF in an operating year = 2025$ baseline × (1 + g)^(operating-year mid-point − 2025.5).
   - 2025.5 is the mid-point of the 2025 annual-average price level.
   - Default **g = 2.5%**, configurable (`_escalation`).
   - This escalates consistently from the base date, through the valuation date, across all 25 operating years.
5. **Discounting** uses the developer's **nominal** rate. Developers never compute a real rate.
6. **Uniform escalation is a simplifying assumption, not a forecast.** Electricity, gas, capacity and O&M costs can escalate at different rates; one g is applied to all baseline components.

**Sensitivity** (PV at reference, $M):

| Escalation | PV |
|---|---|
| 0% | 505 |
| 2.5% | 688 |
| 4% | 837 |

## 3. Long-run capacity-revenue assumptions

Three kinds of capacity payment, always separate in the schedule (`capacity_cleared` vs `capacity_long_run`):

| Type | Used for | Value |
|---|---|---|
| **Historical** (observed auctions) | Audit tables and the historical-pairing view (Phase 3) | Calendar-year blend of cleared BRA prices × 78% |
| **Cleared forward** (observed auctions, 2025/26–2028/29) | Operating months inside those delivery years | Cleared nominal price × days × that year's gas-CC ELCC (79 / 74 / 74 / 78%), **not escalated** |
| **Long-run** (HYPOTHETICAL) | Every month after May 2029 | 2025$ value × (1 + g)^(t − 2025.5) |

**Long-run cases** (2025$ per kW-yr of nameplate at 78%):

| Case | Definition | PPL | DOM | BGE | PSEG | COMED | AEP |
|---|---|---|---|---|---|---|---|
| `lr_cp_history` (**default**) | Mean Capacity Performance price of DY 2018/19–2024/25 for the zone's LDA, CPI-adjusted, held flat in real terms | 32.7 | 28.7 | 38.7 | 45.1 | 45.5 | 28.7 |
| `lr_forward_cleared_level` | The 2025/26–2028/29 cleared level persists in real terms (most of it at the auction price cap) | 85.3 | 97.5 | 99.1 | 85.3 | 85.3 | 85.3 |
| `lr_none` | Nothing after the last cleared delivery year | 0 | 0 | 0 | 0 | 0 | 0 |

- **No cleared price is assumed to continue** for 25 years. After 2028/29 every value is labelled hypothetical, and the default uses the longer, pre-cap history.
- **ERIS** projects get $0 in every period. The eligibility input defaults from My Projects' service type; an ERIS project marked as having capacity rights produces a warning.

**PPL PV sensitivity** (long-run case):

| Case | PV |
|---|---|
| `lr_none` | $467M |
| `lr_cp_history` | $688M |
| `lr_forward_cleared_level` | $1,044M |
| ERIS | $450M |

## 4. Nominal present-value calculation

```
PV(COD) = Σ_{k=1..25}  CF_k(nominal) × (1 + r_nominal)^−(COD + k − valuation date)
CF_k    = [EM_2025 + LRcap_2025 − FOM_2025] × (1+g)^(mid_k − 2025.5)  + cleared capacity_k (nominal)
          (LRcap applies only to months after May 2029; cleared capacity only to months up to May 2029)
PV loss = PV(reference COD) − PV(simulated COD)     (each COD gets its own schedule)
```

- **Timing conventions** are identical to `financial_impact.core`: COD at the start of its quarter; valuation date = start of the quarter after the forecast origin; end-of-year flows; paths without a COD in the horizon excluded.
- **Why the core annuity isn't reused:** gas cash flows are not level (escalation, plus cleared vs long-run capacity). The adapter rebuilds the schedule for each simulated COD instead.
- **Effect of escalation on delay cost:** a later COD shifts cash flows later; they are discounted more but also escalated more. That is why higher g lowers the cost of a quarter of delay ($13.8M at 4% vs $16.0M at 0%).

**Sensitivity** (PV $M, loss per quarter of delay $M):

| Case | PV | Loss per quarter |
|---|---|---|
| Nominal rate 6% | 889 | 14.1 |
| Nominal rate 8% | 688 | 15.1 |
| Nominal rate 10% | 544 | 15.2 |
| Scenario low 2020 | 373 | 11.0 |
| Scenario recent 2024 | 621 | 14.2 |
| Scenario high 2022 | 1,397 | 24.3 |

**Dispatch-model uncertainty** (out-of-sample residuals carried through): $558M (model over-predicts, P90) to $734M (under-predicts, P10).

## 5. Geographic and technology restrictions

- **Zones** (unchanged from Phase 3):
  - 18 supported;
  - COMED and EKPC limited (single-year scenarios only, with a warning);
  - **DPL refused** (`unsupported_region`: "Henry Hub is not substituted").
  - Pricing nodes outside the 21 zones (including PJM-RTO) are refused.
- **Mode:** local research mode only. Outside it the adapter returns `unavailable` because the PJM LMP copy is local.
- **Technology:**
  - `Gas` only, interpreted as a **new combined cycle**;
  - CT/peaker, cogeneration and repowering are not modeled;
  - projects under 100 MW get a warning;
  - solar and wind keep their existing path, and the existing `compute()` still returns "disabled" for Gas.
- **Excluded from cash flow:** RGGI CO2 cost (DE, MD, NJ from 2020, VA 2021–23), property tax and insurance, firm transport, ancillary and real-time revenue, capacity-performance penalties, financing, tax and capex.

## 6. Integration readiness and outstanding limitations

**Ready (backend):**
- `gas_cashflow.adapter.compute_gas(project, inputs, simulation, research_mode)` accepts the four developer inputs: scenario, capacity eligibility, nominal discount rate, reference COD.
- It reuses MW, technology, pricing zone and service type from My Projects.
- It returns the same PV-loss structure as the solar/wind path, plus the component schedule, warnings and exclusions.

**Not done, by instruction:**
- not called from `financial_impact/__main__.py`;
- no Next.js route change;
- no UI;
- gas still disabled.

**Activation would need:**
1. a dispatch branch in `financial_impact.__main__.handle` for technology Gas, research mode only;
2. a UI that shows the three components, the hypothetical long-run capacity label and the dispatch-error band;
3. the energy table built locally (`py -m gas_cashflow energy`).

**Outstanding limitations:**
- Uniform 2.5% escalation is illustrative.
- The long-run capacity case is a labelled hypothesis and moves PV by −$222M to +$356M for the example.
- Historical-price scenarios are not forecasts.
- Fixed O&M is an engineering estimate.
- Dispatch is validated only at annual and fleet level (pooled out-of-sample CF MAE 0.09; energy-margin band −$19 to +$7/kW-yr).
- The 2025 CPI uses 11 months.
- RGGI and other excluded items bias cash flow upward in affected zones.

## Tests run (2026-12-01)

| Suite | Result |
|---|---|
| Financial layer (all suites, including 15 new valuation tests and the updated import guard) | **168 passed** |
| Web compare tests | pass |
| Reproducibility | Valuation example byte-identical on rerun |
| Phase 3 regression | Nominal PPL estimate unchanged ($89.01/kW-yr) |

The PJM forecasting engine, the simulation, the solar and wind calculations and the web code are unmodified (`git diff` against HEAD is empty for tracked files).

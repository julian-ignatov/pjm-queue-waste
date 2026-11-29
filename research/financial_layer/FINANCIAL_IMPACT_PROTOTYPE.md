# Local Financial Impact prototype: launch, results, tests and limitations

**Status:** local research prototype, not deployed and not committed.

**Update (2026-11-26):**
- **G9 lifted for local research mode.** The user approved it: with `AMPLYTICO_LOCAL_RESEARCH=1` the PV-loss distribution is shown.
- **Historical PJM prices are withheld in every mode (superseded 2026-11-27, below).** The constant `PJM_PRICE_DISPLAY_CONFIRMED = False` in `financial_impact/__main__.py` controls this; it is not an environment switch. Only the developer's hypothetical price is used.
- **Update (2026-11-27): PJM prices enabled.** The project owner confirmed PJM Data Miner usage rights, so `PJM_PRICE_DISPLAY_CONFIRMED = True`. In local research mode the Waste Estimator now defaults to the validated zonal day-ahead LMP average for the project's pricing zone (hour-weighted, 2019–2025, `benchmark.zonal_benchmark`); "My own price" stays available. Outside research mode (any hosted deployment) the PJM price is unavailable, and the raw and validated price data stay git-ignored under `data/raw/pjm_lmp/`.
- **Windows tip.** If PowerShell blocks `npm` (script execution policy), start the site with:
  ```powershell
  $env:AMPLYTICO_LOCAL_RESEARCH = "1"; npm.cmd --prefix web run dev
  ```
**Date:** 2026-11-26
**Branch:** `pjm-beta-engine-compare-financial`

**What it answers.** For a solar or wind project in `/compare`, how much present value of *illustrative* operating cash flow is gained or lost when the simulated COD differs from the developer's reference COD?

**How it works:**
- The developer supplies the capacity factor, operating margin, discount rate and reference COD.
- Simulation V1 supplies how simulated paths are spread across COD quarters.
- Solar S1/S2 are **not** used.
- No forecasting or simulation code was changed: `model/pjmq`, `research/pjm_quarterly/engine/` and the price datasets are untouched.

## Demonstration set (`/compare?demo=financial`)

Three **hypothetical** IA-signed projects (not real PJM records) that pass the engine's existing operation-timing rule. They are in `web/src/app/compare/demoProjects.ts`, with prefilled illustrative inputs (hypothetical prices, reference COD 2027Q1).
- The demo uses its own browser storage key (`pjm-compare-projects-demo-financial-v1`), so saved projects under `pjm-compare-projects-v1` are never read or changed.
- Plain `/compare` shows your own projects.
- To reset the demo, clear that one key in the browser's developer tools.
- Financial inputs are now kept per project when switching projects in the panel.

## Launch locally

Run from the repository root.

1. Start the Python engine service (optional; without it the site starts one Python process per request, which is slower):
   ```powershell
   py research/pjm_quarterly/engine/service.py
   ```
2. Start the website:
   ```powershell
   npm --prefix web run dev
   ```
3. Open `http://localhost:3000/compare`.
4. Set up the project:
   - Add 2–5 projects. A solar or wind project also needs a **pricing zone**, set in the project form.
   - Choose **Run comparison**, then **Simulate projects** → **Run simulation**.
   - The **Financial impact** section appears under the simulation results.
5. Fill in the financial section:
   - pick the project;
   - enter capacity factor %, operating margin %, discount rate % and reference COD (e.g. `2027Q2`);
   - enter an illustrative price;
   - choose **Calculate financial impact**.

**Local research mode** is off by default. It reveals the PJM-derived price benchmark and the PV-loss distribution, and **must not be turned on until guardrail G9 has been approved** (see "Blocked" below). Turn it on only on this machine, before starting the site:

```powershell
$env:AMPLYTICO_LOCAL_RESEARCH = "1"; npm --prefix web run dev
```

The server reads it; the browser cannot switch it on. It is always off when a `VERCEL` environment variable is present.

## What is calculated, hypothetical, conditional or blocked

| Output | Label | Rule |
|---|---|---|
| Annual generation (MWh) | calculated | MW × 8,760 × developer capacity factor. Flat: no degradation or leap year |
| Price, user-entered | hypothetical | Developer's illustrative $/MWh. Not PJM data. Negative and zero values are allowed and shown as entered |
| Price, historical zonal DA benchmark | calculated, **research mode only** | Hour-weighted mean of the validated zonal day-ahead LMP, 2019–2025, read through `PriceStore` for the selected pricing zone. Unavailable if any year is not fully covered. PJM-RTO is never substituted. Not a captured price, not a forecast |
| Annual market revenue | hypothetical | Generation × price. Labelled illustrative, never actual or contractual |
| Annual operating cash flow | hypothetical | Revenue × operating margin. Not forced positive |
| Reference COD and valuation date | input / calculated | **Valuation date:** end of the simulation's forecast-origin quarter, which is the start of its first simulated quarter. The same date is used for both streams |
| PV-loss distribution | conditional, **blocked by default** | PV(reference COD) − PV(simulated COD) for each COD quarter, weighted by its share of the paths that reach operation within 12 quarters. Shows p10, median, p90, mean and a per-quarter table. Negative = earlier than the reference |
| Paths without COD in the horizon (censored) | blocked as a number | Excluded from the dollar distribution; no completion date is invented and no zero loss is assigned. Their share is shown **only as the existing coarse operation band**. A lower bound (loss if COD were the first quarter after the horizon) is shown and labelled as a bound |
| Natural gas, storage, hybrid, offshore wind | disabled | Gas waits for a validated dispatch model. The others are out of scope |
| Planned (pre-queue) projects, and projects whose simulated operation timing is not shown | unavailable | The engine keeps their operation timing internal, so there is no COD distribution to value |

**Timing conventions:**
- COD falls at the start of its quarter.
- The 25 operating years are fixed. Each year's cash flow arrives at the end of that year (t_COD + 1 … t_COD + 25).
- t is measured in fractional years: quarter difference ÷ 4.
- PV = CF × annuity(r, 25) × (1 + r)^(−t_COD). Loss = PV(t_ref) − PV(t_sim), with generation and price unchanged.

**What reaches the browser.** Only per-quarter COD counts reach the calculation. The returned table shows *conditional* shares (share of paths reaching operation), never absolute counts, so no numeric P(operation) is displayed.

## Blocked pending your decisions

1. **G9 (delay/value outputs suppressed in the beta).**
   - The PV-loss calculation runs locally and is tested.
   - Outside research mode the server returns only `status: "blocked"` with no values.
   - Turning research mode on is the explicit approval step.
2. **PJM Data Miner terms.** The repo already records that non-members may not republish Data Miner data. I could not confirm that displaying a derived benchmark (or the revenue computed from it) is covered by those terms, even on a local screen. So the historical benchmark is offered **only in local research mode**. The default path uses a user-entered illustrative price.

## Reproducible example

This uses a synthetic COD histogram, not real simulation output; the bridge returns the raw (unrounded) dollar values.

Input: 100 MW solar, CF 22%, margin 60%, discount 8%, reference COD 2027Q1, illustrative $40/MWh, forecast origin 2025Q4 (valuation at the start of 2026Q1). Synthetic paths reaching COD: 10 in 2026Q3, 20 in 2027Q1, 30 in 2028Q2.

| Quantity | Value |
|---|---|
| Annual generation | 192,720 MWh |
| Revenue | $7.71M |
| Operating cash flow | $4.63M |
| PV at reference COD | $45.72M |
| Loss if COD 2026Q3 (−0.5 yr, earlier) | −$1.79M |
| Loss if COD 2027Q1 (0) | $0 |
| Loss if COD 2028Q2 (+1.25 yr) | $4.19M |
| Conditional mean / p10 / median / p90 | $1.80M / −$1.79M / $0 / $4.19M |
| Lower bound for censored paths (COD ≥ 2029Q1) | $6.52M |

Reproduce from `research/financial_layer`:

```powershell
'{"project":{"technology":"Solar","mw":100},"assumptions":{"capacity_factor_pct":22,"operating_margin_pct":60,"discount_rate_pct":8,"reference_cod_quarter":"2027Q1","price_basis":"user_entered","user_price_per_mwh":40},"simulation":{"forecast_origin":"2025Q4","horizon_quarters":12,"quarter_axis":{"labels":["2026Q1","2028Q4"]},"operation_timing":{"shown":true,"histogram":[{"quarter":"2026Q3","count":10},{"quarter":"2027Q1","count":20},{"quarter":"2028Q2","count":30}]}},"research_mode":true}' | py -m financial_impact
```

**End-to-end check in the local site** (default mode, 2026-11-26):
- **Setup:** a temporary demo project (150 MW solar, IA signed 2024Q3, pricing zone DOM) was compared and simulated. The inputs were CF 22%, margin 60%, rate 8%, reference COD 2026Q4 and $40/MWh.
- **What the section showed:**
  - 289,080 MWh, with the $40 price labelled hypothetical;
  - $11.56M illustrative revenue and $6.94M operating cash flow;
  - the reference COD and valuation date;
  - PV loss **blocked (G9)**;
  - the censoring note with the coarse operation band.
- **Readiness messages** appeared for a project without a pricing zone and for one whose operation timing is under 10%.
- **Server checks:**
  - a reference COD before the valuation date is rejected;
  - gas is disabled;
  - the historical benchmark is withheld outside research mode.
- **Cleanup:** the demo project was removed and the saved project list restored.

## Tests

| Suite | Result |
|---|---|
| `research/financial_layer/tests/test_financial_impact.py` | 21 pass |
| All of `research/financial_layer/tests` | 50 pass (includes the 07/08 suites) |
| `npm --prefix web run test:compare` | 12 pass (8 existing + 4 new in `financialModel.test.ts`) |
| `tsc --noEmit` and `eslint` on the changed files | Clean |
| Engine regression: `py -m engine.tests` (A–H), `py -m engine.sim_tests` (T, A–J), `py -m engine.fast_tests` (R1–R6) | All pass |

What `test_financial_impact.py` covers:
- MW → MWh conversion;
- annuity and 25-year life, including r = 0;
- fractional-year timing;
- earlier, later and identical COD;
- unresolved paths excluded, not zero;
- consistent valuation date, and a reference COD before it rejected;
- negative price, zero price and negative margin;
- G9 blocking outside research mode;
- gas disabled;
- input validation;
- hour-weighted benchmark years;
- missing or partial coverage with no RTO substitution;
- the real-store DOM vs PSEG selection;
- no engine imports;
- the CLI round trip.

What the four new web tests cover:
- readiness rules (solar/wind only, pricing zone, operation timing shown, pre-queue blocked);
- the request carries only per-quarter counts;
- **`toPayload` for the forecast is unchanged by financial inputs**;
- currency formatting.

## Files

**New:**
- `research/financial_layer/financial_impact/` (`core.py`, `benchmark.py`, `__main__.py`)
- `research/financial_layer/tests/test_financial_impact.py`
- `web/src/lib/financialImpact.ts` (server bridge; research-mode switch)
- `web/src/app/api/compare/financial/route.ts`
- `web/src/app/compare/financialModel.ts`
- `web/src/app/compare/FinancialImpactPanel.tsx`
- `web/src/app/compare/tests/financialModel.test.ts`

**Modified (small):**
- `web/src/app/compare/SimulationPanel.tsx`: optional `projects` prop; renders the panel after a passed simulation.
- `web/src/app/compare/CompareApp.tsx`: passes `projects`.
- `web/package.json`: `test:compare` also runs the new test file.

## Limitations

- **Generation:** the capacity factor is the developer's. There is no degradation, curtailment or year-to-year variation.
- **Price:** one flat price for 25 years. No captured-price (shape) discount, no nodal basis, no real-time prices, no inflation or future price path. The historical benchmark is a 2019–2025 average, which includes high-price 2022.
- **Excluded revenues and costs:** PPAs, capacity payments, RECs, ancillary services, tax credits and their deadlines, capex and its timing, interconnection cost changes, and financing.
- **The margin is a single percentage of revenue.** It is not an engineering or cost model.
- **Timing uncertainty is understated:**
  - Simulation V1 carries process uncertainty only (fixed coefficients) and follows each path for at most 12 quarters.
  - The dollar distribution is conditional on reaching operation in that window; censored paths are not valued.
  - The coarse operation band is the only information on how many paths that is.
- **Correlation:** none is assumed between COD timing and prices or generation.
- **Narrow scope:** only in-queue solar or wind projects whose simulated operation timing passes the engine's display rule (P(operation within 12 quarters) ≥ 10%) get a COD distribution.

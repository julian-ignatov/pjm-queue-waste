# Natural gas Phase 3: annual operating cash-flow model for a new combined-cycle plant

**Research only (2026-11-30).** Nothing here changes the PJM forecasting engine, the Monte Carlo simulation, the solar or wind calculations, or the Waste Estimator, and gas is not enabled anywhere.

Data locations (all git-ignored):
- Price-derived outputs: `research/financial_layer/outputs/gas_cashflow/`
- Raw data: `data/raw/`

```
operating cash flow ($/kW-yr) = energy contribution margin + capacity revenue − fixed O&M
project cash flow ($/yr)      = operating cash flow × project MW × 1,000
```

The three components are always computed and shown separately. Historical price years are **scenarios, not forecasts**.

## Reproduce

Run from `research/financial_layer/`, after `py -m gas_spread prices`:

| Command | What it does |
|---|---|
| `py -m gas_cashflow all` | Builds everything (about 9 minutes) |
| `py -m pytest tests/test_gas_cashflow.py -q` | 12 tests on synthetic data |

| Code | Role |
|---|---|
| `gas_cashflow/reference/dispatch_spec_v1.json` | Frozen M1+M3 dispatch spec |
| `gas_cashflow/reference/assumptions_v1.json` | Accreditation, fixed O&M and exclusions, with sources |
| `energy.py` | Energy contribution margin |
| `capacity.py` | Capacity revenue |
| `cashflow.py` | Scenarios, geographic support, uncertainty, project scaling |

## 1. Frozen dispatch specification (M1 + M3, validated in Phase 2)

| Item | Value | Meaning |
|---|---|---|
| Dispatch rule | Hourly self-schedule maximising Σ on·(LMP − gas × heat rate − VOM) − friction × starts, with a 12 h minimum run | Exact dynamic programme; no trading, no unit-commitment model |
| Availability by month | 0.87, 0.93, 0.80, 0.65, 0.64, 0.72, 0.72, 0.71, 0.72, 0.56, 0.59, 0.98 (Jan–Dec) | Observed net output ÷ modeled run hours on train plants × 2019–22. Combines outages, part load and ambient derate |
| Start friction | $320/MW-start | Effective commitment friction fitted to observed on/off behaviour. **It shapes when the plant runs and is never booked as an expense** |
| Heat rate (new plant) | 6.693 MMBtu/MWh | Median EIA annual operating-average heat rate of 2018+ train plants. Includes start and part-load fuel |
| Variable O&M (dispatch) | $3.00/MWh | Phase 1 assumption. Sargent & Lundy's $3.41 is an expense sensitivity |
| Prices | PJM zonal DA hourly LMP; EIA monthly delivered gas price for the zone's states (published months only) | Same bases as Phase 1 and 2 |

**Out-of-sample validation** (Phase 2; 61 plant-years from plants and/or years not used to fit):
- capacity factor: MAE 0.092, bias +0.017;
- energy margin: MAE $8.3/kW-yr, bias +$3.7/kW-yr;
- residual P10 / P90 (model − observed): −$6.6 / +$18.8 per kW-yr.

**Why no separate start expense:**
- start fuel is already inside the operating-average heat rate;
- Sargent & Lundy place CC major maintenance in variable O&M (operating-hours based).

Treating the $320 friction as cash would double count, and it has no engineering basis.

## 2. Energy contribution margin

For each hour, dispatched MWh per MW of nameplate = on × availability[month].

| Component | Formula |
|---|---|
| Energy revenue | Σ MWh × zonal DA LMP |
| Fuel expense | Σ MWh × heat rate × gas price |
| Variable O&M | Σ MWh × $3/MWh |
| **Energy contribution margin** | revenue − fuel − variable O&M |

- **Coverage rule:** a zone-year is computed only when its gas basis has a price for every hour. Otherwise it is unsupported for that basis.
- **Dispatch profile:** a new plant runs 8,200–8,700 hours a year with 1–5 starts. That gives a capacity factor of about 0.69–0.74 once availability is applied, consistent with the observed 0.70–0.77 of 2018+ pilot plants.

## 3. Capacity revenue (separate calculation)

```
capacity revenue ($/kW-yr of nameplate) = BRA price ($/MW-day UCAP) × days ÷ 1,000 × gas-CC accreditation
```

- **Prices:** `reference/pjm_bra_prices.csv`, Base Residual Auction only, rows with `verified = Y`, Capacity Performance where both products exist.
  - The zone uses the most specific LDA the auction priced separately, for example PSEG → PS → EMAAC → MAAC; otherwise the RTO price.
  - A calendar year blends delivery year (y−1)/y for Jan–May with y/(y+1) for Jun–Dec, by days.
- **Observed vs future:**
  - Every price used comes from a **cleared auction**. That includes the forward 2025/26–2028/29 auctions, which have already been held.
  - **No price is assumed for 2029/30 or later.** A delivery year without a cleared auction returns "no cleared auction" (tested).
- **Accreditation (gas CC ELCC class ratings, PJM):**

  | Delivery year | Rating | Source |
  |---|---|---|
  | 2025/26 | 79% | E3, p.6 |
  | 2026/27 | 74% | E5 |
  | 2027/28 | 74% | E7 |
  | 2028/29 | 78% | E8 |

  - Historical-price scenarios value a *new* plant under current rules: base 78% (latest rating), sensitivity 74% and 79%.
  - Forward-cleared years use each delivery year's own rating.
- **Two capacity bases**, both reported:
  - **Historical, same year:** paired with the energy scenario's year. 2019–2025 averages are about $27–41/kW-yr.
  - **Forward cleared, 2025–2029:** the average of the four cleared forward auctions. About $87/kW-yr RTO-wide, $100 for DOM and $102 for BGE (their 2025/26 LDA prices were $444 and $466/MW-day). The 2026/27–2028/29 prices sit at the auction price cap.
- **ERIS:** energy-only interconnection projects get **$0** capacity revenue (no Capacity Interconnection Rights).

## 4. Fixed operating costs

- **Data available:** none. The repository, EIA-923 and CAMPD contain no plant-level fixed-cost data, so fixed O&M **cannot be estimated** and is an explicit assumption:
  - **base:** $12.12/kW-yr (2023$), EIA AEO2025 capital cost study (Sargent & Lundy, Dec 2023), Case 5, CC 2x2x1 H-class, 1,227 MW;
  - **alternative:** $15.51/kW-yr, Case 6, 1x1x1 single shaft, 627 MW.
- **Included:** labor, materials, contracted services, G&A.
- **Excluded:** property tax, insurance, firm gas transport.
- **Shown separately:** every result is also available before fixed O&M (energy margin + capacity).

## 5. Historical-price scenarios

Each scenario replays an actual year's zonal LMPs, delivered gas prices and (for the historical capacity basis) that year's capacity prices.

| Scenario | Years | Why |
|---|---|---|
| `low_2020` | 2020 | Lowest gas and power prices of 2019–25 |
| `recent_2024` | 2024 | Recent, moderate year |
| `high_2022` | 2022 | Highest gas and power prices |
| `average_2019_2025` | 2019–2025, mean of annual results | Central reference. Needs at least 5 published years |

The full 2013–2025 replay by zone and year is in `energy_replay_2013_2025.csv`.

**Median across supported zones ($/kW-yr, historical same-year capacity, 78% accreditation, $12.12 fixed O&M):**

| Scenario | CF | Energy revenue | Fuel | VOM | **Energy margin** | **Capacity** | **Fixed O&M** | **Operating cash flow** |
|---|---|---|---|---|---|---|---|---|
| low_2020 | 0.73 | 127 | 73 | 19 | **31** | **26** | **12** | **52** |
| recent_2024 | 0.68 | 192 | 87 | 18 | **82** | **14** | **12** | **82** |
| high_2022 | 0.69 | 435 | 251 | 18 | **164** | **32** | **12** | **181** |
| average_2019_2025 | 0.70 | 236 | 124 | 18 | **89** | **30** | **12** | **105** |

**By zone: operating cash flow, average_2019_2025 scenario ($/kW-yr)**

| Zone | Energy margin | Capacity (hist.) | OCF (hist. capacity) | Capacity (fwd cleared) | OCF (fwd cleared) |
|---|---|---|---|---|---|
| BGE | 115 | 41 | 143 | 102 | 204 |
| DOM | 113 | 31 | 132 | 100 | 201 |
| PEPCO | 103 | 30 | 122 | 87 | 179 |
| APS | 100 | 27 | 115 | 87 | 175 |
| DAY | 99 | 27 | 114 | 87 | 174 |
| PENELEC | 95 | 30 | 114 | 87 | 171 |
| DEOK | 93 | 32 | 113 | 87 | 168 |
| ATSI | 90 | 28 | 106 | 87 | 166 |
| METED | 88 | 30 | 106 | 87 | 163 |
| DUQ | 90 | 27 | 105 | 87 | 165 |
| AEP | 86 | 27 | 101 | 87 | 161 |
| OVEC | 83 | 27 | 97 | 87 | 158 |
| RECO | 71 | 38 | 96 | 87 | 146 |
| PECO | 64 | 38 | 89 | 87 | 139 |
| PPL | 71 | 30 | 89 | 87 | 146 |
| PSEG | 59 | 39 | 86 | 87 | 134 |
| JCPL | 57 | 38 | 82 | 87 | 132 |
| AECO | 55 | 38 | 80 | 87 | 130 |

COMED and EKPC have results only for the single-year scenarios (2022 and 2024). DPL is unsupported.

## 6. Worked example: hypothetical 600 MW combined cycle, PPL zone (PA)

Inputs:
- 600 MW nameplate with Capacity Interconnection Rights;
- frozen M1+M3 dispatch;
- PA delivered gas (published every month 2019–25);
- base accreditation and fixed O&M.

| Component | Low 2020 | Recent 2024 | High 2022 | **Average 2019–25** | Average, fwd-cleared capacity |
|---|---|---|---|---|---|
| Capacity factor | 0.74 | 0.69 | 0.69 | **0.69** | 0.69 |
| Generation (GWh/yr) | 3,887 | 3,622 | 3,599 | **3,655** | 3,655 |
| Energy revenue | $70.7M | $98.8M | $253.6M | **$125.1M** | $125.1M |
| − Fuel expense | $43.5M | $48.4M | $145.1M | **$71.7M** | $71.7M |
| − Variable O&M | $11.6M | $10.9M | $10.8M | **$11.0M** | $11.0M |
| **= Energy contribution margin** | $15.5M | $39.6M | $97.6M | **$42.4M** ($70.7/kW-yr) | $42.4M |
| + Capacity revenue | $15.7M | $8.5M | $19.5M | **$18.2M** ($30.4/kW-yr) | $52.4M ($87.4/kW-yr) |
| − Fixed O&M | $7.3M | $7.3M | $7.3M | **$7.3M** ($12.1/kW-yr) | $7.3M |
| **= Operating cash flow** | **$23.9M** | **$40.8M** | **$109.8M** | **$53.4M** ($89.0/kW-yr) | **$87.6M** ($146.0/kW-yr) |

**Sensitivity of operating cash flow** (average 2019–25, historical capacity; base $89.0/kW-yr):

| Case | Change ($/kW-yr) |
|---|---|
| Price scenario: high 2022 / low 2020 | +94.1 / −49.1 |
| Energy-only (ERIS, no capacity) | −30.4 (forward-cleared basis: −87.4) |
| Dispatch error: model over-predicts (P90 residual) / under-predicts (P10) | −18.8 / +6.6 |
| Fuel basis: Henry Hub instead of PA delivered | −11.8 |
| Heat rate +0.5 / Sargent & Lundy H-class full load 6.27 | −8.5 / +7.6 |
| Fixed O&M $15.51 (1x1) | −3.4 |
| Variable O&M expense $3.41 | −2.5 |
| Accreditation 74% / 79% | −1.6 / +0.4 (forward basis: −2.4 / +3.3) |
| Fuel basis: modeled-fill delivered | 0.0 (PA has no gaps) |

**Unsupported example:** a DPL (Delaware) request returns:

> "DPL: no published delivered gas price for scenario average_2019_2025 (years with full coverage: []). Henry Hub is not substituted."

## 7. Uncertainty

Ranked by size for the worked example:
1. **Price scenario:** $40–183/kW-yr across low and high years. This is the dominant uncertainty, and it is why results are shown as scenarios.
2. **Capacity basis or interconnection type:** historical capacity revenue averaged about $30/kW-yr; the cleared 2025–29 auctions give about $87. An ERIS project gets none.
3. **Dispatch error** (empirical, out of sample): −$19 to +$7 per kW-yr on the energy margin (P90/P10 residuals). Every estimate carries this band.
4. **Fuel basis and heat rate:** about ±$8–12/kW-yr.
5. **Fixed O&M, VOM and accreditation:** each under $4/kW-yr.

**Not included** (the totals are too high by these amounts where they apply):
- RGGI CO2 cost (DE, MD, NJ from 2020, VA 2021–23): roughly a few $/MWh in those zones;
- property tax and insurance;
- firm gas transport;
- capacity-performance penalties.

**Not included** (the totals are too low by these amounts):
- ancillary-service and real-time revenue.

**Dollars:** energy and capacity are nominal dollars of each historical year; fixed O&M is 2023 dollars, not escalated.

## 8. Geographic support

Based on published EIA delivered gas prices (`support_by_zone.csv`):

| Status | Zones | Rule |
|---|---|---|
| **Supported** (18) | AECO, AEP, APS, ATSI, BGE, DAY, DEOK, DOM, DUQ, JCPL, METED, OVEC, PECO, PENELEC, PEPCO, PPL, PSEG, RECO | 2020, 2022 and 2024 all published, and at least 5 of 2019–2025 |
| **Limited** (2) | COMED (2022–25 only), EKPC (2022–24 only) | Single-year scenarios only; no 2019–25 average |
| **Unsupported** (1) | DPL | Delaware delivered price withheld in every year |

- **Partial-history zones:** BGE and PEPCO (MD gaps in 2019 and 2021) average 5 years; DOM averages 2020–25.
- **Zones without a sample CC plant** (BGE, DAY, EKPC, OVEC, RECO) price gas from one documented state.
- **Two options are never used by default:**
  - the modeled city-gate fill needs an explicit opt-in and is flagged "MODELED";
  - Henry Hub is never substituted for a regional price.

## 9. Ready for restricted, local Waste Estimator integration?

**Yes, for a restricted local research-mode integration, under conditions.**

- **Why it fits:**
  - The Waste Estimator's delay valuation (`financial_impact/core.py`) discounts a **level annual operating cash flow** from the simulated COD.
  - This model provides exactly that: one operating cash flow per kW for a chosen scenario and capacity basis, scaled by the developer's MW.
  - It also provides the separate components and an empirical dispatch-error band.
- **Conditions for integration** (none of this has been implemented):
  1. Local research mode only. The PJM LMP data stays local; hosted deploys get no gas result.
  2. Supported zones only. Limited zones offer single-year scenarios; DPL is refused.
  3. The developer chooses the scenario and the capacity basis (historical vs forward-cleared) and the ERIS/CIR status. No default forecast is implied.
  4. Show energy margin, capacity revenue and fixed O&M as separate lines with the dispatch-error band, and label the start friction as non-cash.
  5. Keep the exclusions visible (RGGI, property tax, insurance, ancillary revenue).
- **Not ready for:**
  - hourly or plant-specific use;
  - forecasting future prices;
  - capacity revenue beyond the 2028/29 delivery year, which has no cleared auction and would need an explicit, labelled developer assumption.

**Outputs** (git-ignored, under `outputs/gas_cashflow/`):

| File | Contents |
|---|---|
| `energy_zone_year_v1.parquet` | Energy results by zone, year and basis |
| `energy_replay_2013_2025.csv` | Full historical replay |
| `scenarios_by_zone.csv` | Scenario table |
| `support_by_zone.csv` | Geographic support |
| `capacity_forward_cleared.csv` | Forward-cleared capacity |
| `worked_example.json` | Worked example and sensitivities |

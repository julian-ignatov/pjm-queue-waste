# Natural gas Phase 2: combined-cycle dispatch validation pilot (EPA CAMPD)

**Research only (2026-11-30).** Nothing here changes the PJM queue model, the Monte Carlo engine, the solar or wind calculations, or the Waste Estimator, and gas is not enabled anywhere.

Data locations (all git-ignored):
- Raw EPA data: `data/raw/campd/`
- Gas prices: `data/raw/gas_prices/`
- Plant-level outputs: `research/financial_layer/outputs/gas_dispatch/`

**Question.** Can the Phase 1 spark-spread rule, with a few targeted fixes, predict combined-cycle (CC) utilization well enough to support **annual operating cash-flow** estimates, without building a trading simulator?

**Short answer: yes, at the annual and fleet level. Not hourly, and not plant by plant.** Phase 1 plus two calibrated parameters gives:

| Measure | Out-of-sample result | Phase 1 rule |
|---|---|---|
| Annual capacity-factor bias | +0.02 | +0.13 |
| Annual capacity-factor MAE | 0.05–0.09 | — |
| Energy-margin error vs observed dispatch | about $8/kW-yr (on about $81/kW-yr) | $42/kW-yr |

The two parameters are a monthly availability profile and an effective start cost. Hourly on/off prediction stays weak, and plant-specific errors of about ±0.15 CF persist. Capacity-market revenue, which is missing, is now as large as the energy margin.

## Reproduce

Run from `research/financial_layer/`:

| Command | What it does |
|---|---|
| `py -m gas_dispatch freeze` | Selects the pilot plants (already done; refuses to overwrite) |
| `py -m gas_dispatch fetch` | Streams CAMPD hourly data |
| `py -m gas_dispatch all` | Runs data checks, models and report tables |
| `py -m pytest tests/test_gas_dispatch.py` | Unit tests |

- **Phase 1 dependency:** this reuses Phase 1 prices (`py -m gas_spread all`).
- **Run time:** about 30 minutes for four model runs.

## 1. Pilot plants (frozen before any CAMPD data was read)

The list is in `gas_dispatch/reference/pilot_plants_v1.csv` (fingerprint `8be2a7089ff813f3`). The selection rule is in `gas_dispatch/select.py`.

**Eligibility:**
- heat-rate-eligible CC plants from the step-07 sample;
- at least 5 eligible years in 2019–2025;
- a CAMPD facility with only combined-cycle units.

**Selection:** regional quotas (MAAC East 4, MAAC West 4, West 4, DOM 3, COMED 2, MAAC SW 1), picked at evenly spaced utilization ranks within each region.

**Result:**
- 18 plants in 12 zones and 7 states.
- Vintages: 3 from 1991–2000, 5 from 2001–10, 4 from 2011–17, 6 from 2018+.
- 2019–2025 EIA capacity factors from 0.01 to 0.87.

**Holdout:**
- 5 **test plants** are never used to fit anything.
- Parameters are fitted on 13 train plants × 2019–2022 only.
- Evaluation uses test plants × 2023–25 (primary), train plants × 2023–25, and test plants × 2019–22.

**Plant data rule:** in the primary "new plant" mode, no plant's own history is used. The heat rate is the vintage-class median of the train plants, because Amplytico projects are new plants. An "existing plant" sensitivity uses each plant's own 2019–22 EIA heat rate.

## 2. CAMPD access, coverage and mapping

- **Access:**
  - The CAMPD API needs an api.data.gov key; the demo key allows only about 10 requests an hour.
  - The **public state-year bulk files need no key.**
  - 49 files (7 states × 2019–2025, about 10.6 GB) were streamed and only the pilot facilities' rows were kept: 30 MB, with a manifest of source sha256, rows seen and rows kept.
  - No full state file was stored.
- **Coverage:** every pilot plant reports for every year, except plant 50799, which has no records in 2024–25 (also absent from EIA). That gives 124 plant-years and 338 unit-years; 97.8% of plant-hours have a record.
- **EPA ↔ EIA mapping:** CAMPD Facility ID = EIA plant code for all 18 plants.
  - CAMPD's "associated generators" list attaches the steam turbine to every combustion-turbine unit. Summing it double-counts capacity (ratio to EIA nameplate up to 1.9), so EIA nameplate is used.
- **Time:** CAMPD hours are local *standard* time all year. They are converted to UTC (+5 h Eastern, +6 h Illinois) before joining to PJM LMPs.

## 3. Data validation

| Check | Result |
|---|---|
| Unit classification | All 338 unit-years are "Combined cycle"; 115 also burn diesel (dual fuel) |
| Heat input vs EIA-923 electric fuel | Median ratio **1.000**, p10–p90 0.95–1.02. CAMPD fuel data is reliable |
| Gross MWh vs EIA net MWh | Median 1.02 (steam turbine included); p10 **0.69**. Gross MWh is **not** used as net (detail below) |
| Missing rows | 1 unit-year (60589 CT-2, 2019, commissioning) |
| Operating with no load | 5,038 unit-hours (3,764 at Hay Road 7153); treated as off |
| Substitute heat input | 12,723 unit-hours (7,923 at 59773); kept, flagged |

**Gross vs net in detail:**
- Some plants report combustion-turbine output only: 55710 all years (0.68), 55231 through 2022 (0.65), 56846 through 2023 (0.84), 7153 in 2019–20.
- 55701 changed reporting in 2024.
- Hourly observed output is therefore rescaled each plant-year so that its sum equals EIA-923 annual net generation.
- On/off status comes straight from CAMPD.

## 4. Models compared (`gas_dispatch/model.py`)

Every model predicts each hour's on/off status and net output as a fraction of nameplate. Shared inputs:
- zone day-ahead LMP;
- the plant state's delivered gas price (monthly, published months only);
- the heat rate described above;
- $3/MWh variable O&M.

| Model | Rule | Parameter (fitted on train plants × 2019–22) |
|---|---|---|
| M0 Phase 1 | Run whenever net spread > 0, at full output | none |
| M1 Seasonal availability | M0 × monthly factor a[m] | a[m] = observed net output ÷ modeled run hours |
| M2 Minimum run | Exact self-schedule with minimum up time | L chosen from {1,2,4,6,8,12} h by hourly balanced accuracy → 12 h |
| M3 Start cost | Exact self-schedule with start cost | S chosen from {0…1280} $/MW-start by hourly balanced accuracy → **$320** |
| M4 Observed heat-rate variation | Full-load **net** heat rate from CAMPD hourly data × monthly ambient shape | Vintage-class medians from train plants |
| Combined | M1 + M3 (a 12 h minimum run was selected but never binds at S = $320, so M2 drops out) | joint |

- **Self-schedule method:** an exact dynamic programme, verified against brute force in the tests.
- **Start cost meaning:** $320/MW per start is far above an engineering start cost. It acts as an **effective commitment friction**: it absorbs minimum-run, risk and contract behaviour, not a measured cost.
- **Fitted availability profile** (combined model):

  | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | 0.87 | 0.93 | 0.80 | 0.65 | 0.64 | 0.72 | 0.72 | 0.71 | 0.72 | 0.56 | 0.59 | 0.98 |

  The spring and fall dips are the maintenance seasons that Phase 1 could not see.

## 5. Results: actual vs modeled

**Metrics:**
- **Capacity factor:** predicted annual net CF vs EIA-923 annual net CF.
- **Margin:** annual energy margin in $/kW-yr. Modeled dispatch vs **observed dispatch**: CAMPD hourly output scaled to EIA net, valued at the same hourly net spread.
  - This isolates dispatch error. It is not realized revenue.
- **Hourly classification:** CAMPD plant on/off (any unit generating).
- **Coverage:** only plant-years with a gas price for every hour. Hay Road (DE, a test plant) has no published delivered gas price, so it is evaluable only on the Henry Hub basis.

**Primary holdout (4 test plants × 2023–25, 12 plant-years):**

| Model | CF MAE | CF bias | Margin MAE $/kW-yr | Margin bias | Hourly accuracy | Balanced accuracy | F1 (on) |
|---|---|---|---|---|---|---|---|
| M0 Phase 1 | 0.096 | +0.096 | 39.3 | +39.3 | 0.73 | 0.55 | 0.84 |
| M1 Seasonal availability | 0.051 | +0.020 | 27.0 | +27.0 | 0.73 | 0.55 | 0.84 |
| M2 Minimum run | 0.111 | +0.111 | 38.5 | +38.5 | 0.74 | 0.56 | 0.84 |
| M3 Start cost | 0.240 | +0.240 | 33.5 | +33.5 | 0.82 | 0.53 | 0.90 |
| M4 Heat-rate variation | 0.106 | +0.106 | 39.3 | +39.3 | 0.73 | 0.55 | 0.84 |
| **M1 + M3** | **0.046** | **−0.010** | **4.8** | **+0.7** | 0.82 | 0.53 | 0.90 |

Observed-dispatch margin in this set: $84.9/kW-yr.

**Per plant (primary holdout), CF observed → M0 → M1+M3:**

| Plant (zone, vintage) | 2023 | 2024 | 2025 |
|---|---|---|---|
| 55183 (COMED, 2011–17) | 0.52 → 0.70 → 0.69 | 0.58 → 0.64 → 0.62 | 0.55 → 0.60 → 0.55 |
| 55939 (DOM, 2011–17) | 0.66 → 0.70 → 0.62 | 0.73 → 0.73 → 0.67 | 0.67 → 0.78 → 0.66 |
| 59773 (AEP, 2018+) | 0.76 → 0.93 → 0.74 | 0.73 → 0.88 → 0.73 | 0.72 → 0.89 → 0.74 |
| 60368 (PPL, 2018+) | 0.74 → 0.84 → 0.68 | 0.72 → 0.84 → 0.69 | 0.79 → 0.81 → 0.68 |

**All out-of-sample plant-years pooled** (61 plant-years, 17 plants). The 90% interval is a plant-cluster bootstrap of the MAE change vs M0.

| Model | CF MAE | CF bias | CF MAE change vs M0 (90% CI) | Margin MAE | Margin change (90% CI) | Decision |
|---|---|---|---|---|---|---|
| M0 Phase 1 | 0.142 | +0.130 | — | 41.5 | — | baseline |
| M1 Seasonal availability | 0.098 | +0.052 | −0.044 (−0.060, −0.025) | 29.5 | −12.0 (−13.5, −10.5) | **accept** |
| M2 Minimum run | 0.154 | +0.145 | +0.012 (+0.008, +0.016) | 40.8 | −0.8 | **reject** (worse CF) |
| M3 Start cost, alone | 0.267 | +0.267 | +0.125 (+0.109, +0.140) | 36.1 | −5.4 | reject alone (removes dispatch without rescaling output) |
| M4 Heat-rate variation | 0.146 | +0.136 | +0.004 (+0.001, +0.007) | 41.5 | 0.0 | **reject** (no gain) |
| M1 + M4 | 0.096 | +0.051 | −0.045 | 28.5 | −13.0 | reject (M4 adds nothing over M1) |
| **M1 + M3** | **0.092** | **+0.017** | **−0.049 (−0.083, −0.017)** | **8.3** | **−33.2 (−38.2, −28.5)** | **accept** |

Observed-dispatch margin across these plant-years: $81.4/kW-yr.

**Sensitivities** (pooled out-of-sample, M0 → M1+M3):

| Case | CF MAE | Margin MAE |
|---|---|---|
| Existing-plant heat rate | 0.127 → 0.090 | $41.1 → $8.7 |
| Henry Hub gas (adds Hay Road; 71 plant-years) | 0.157 → 0.105 | $37.0 → $7.2 |
| State gas with modeled fill (65 plant-years) | 0.145 → 0.102 | $40.5 → $8.7 |

The same two improvements win in every case, and M2 and M4 never help. The fitted start cost moves ($320 to $1,280; the Henry case sits on the edge of the grid), which confirms it is a friction term, not a cost.

**Decision rule and its caveat:**
- The rule: accept an improvement when its pooled out-of-sample CF-MAE change has a 90% CI below zero and margin error does not get worse.
- It was applied after seeing the primary results.
- It is supported by the same ranking in all three out-of-sample cells and all four basis or heat-rate variants.

## 6. What the simplified model does and does not capture

- **Fleet-level annual energy:** good after calibration. Bias is about +0.02 CF, and margin error about 10% of the observed-dispatch margin.
- **Plant-specific level:** weak. Across out-of-sample plant-years, correlation with observed CF is 0.55 (0.60 for M0); calibration fixes the level, not the ranking. Persistent plant errors:
  - observed CF below prediction: 50799 (old, retired after 2023) +0.49, PSEG 2411 +0.17, ATSI 55701 +0.13, COMED 55131 +0.13;
  - observed CF above prediction: APS 55710 −0.18, PPL 58426 −0.15.

  Likely drivers: plant-specific gas cost and contracts, nodal congestion vs the zonal price, and ancillary or real-time revenue. None of these is visible in public data.
- **Hourly on/off:** poor. Balanced accuracy is 0.53–0.57 out of sample, and correctly predicted off hours are only 13–36%.
  - Plants run (at least one unit) in about 80% of hours, including many hours with a negative monthly-gas spread.
  - The model predicts "on" well but cannot tell *when* a plant will be off (outages, cheap-gas days hidden inside monthly averages, commitment decisions).
  - That is acceptable for annual cash flow; it rules out hourly or intraday use.
- **Observed heat-rate variation (M4):** adds nothing. CAMPD full-load heat rates vary little by month (±1%), and the class median is close to the EIA operating average once gross is converted to net.

## 7. Regional gas-price limitations

- **Primary basis:** EIA monthly state delivered price (Phase 1). Monthly averages hide daily price spikes and cheap days, which likely explains part of the poor off-hour prediction.
- **Hay Road (DPL, DE):** cannot be evaluated on delivered gas. DE prices are withheld, so it appears only in the Henry Hub sensitivity.
- **Illinois:** 2019–21 months are partly withheld.
- **Henry Hub:** gives similar *pooled* accuracy here (CF MAE 0.105, margin $7.2) only because the start-cost and availability parameters absorb the level difference. It is still a national reference, not a regional price; regional basis matters for plant ranking.
- **No public daily Appalachian or Transco hub prices after 2017** (Phase 1 finding). A licensed daily hub history is the most likely improvement to plant-level and hourly accuracy. It is a data purchase, not model complexity.

## 8. Effect of missing capacity-market revenue

Capacity revenue (RPM Base Residual Auction, `reference/pjm_bra_prices.csv`) is **not** in any spread. For the pilot zones, the calendar-year capacity price (per kW of accredited capacity, LDA-specific, blended across delivery years) compares with the observed-dispatch energy margin as follows:

| Year | Capacity $/kW-yr (UCAP) | Observed energy margin $/kW-yr | Capacity share of the total |
|---|---|---|---|
| 2019 | 46 | 25 | 65% |
| 2020 | 34 | 22 | 60% |
| 2021 | 43 | 59 | 42% |
| 2022 | 42 | 161 | 20% |
| 2023 | 18 | 54 | 27% |
| 2024 | 11 | 74 | 17% |
| 2025 | 65 | 109 | 38% |

Medians across pilot plants.

- **Forward prices:** the 2025/26 to 2028/29 auctions cleared at about $270–330/MW-day RTO-wide; DOM and BGE were near $450 in 2025/26.
  - At PJM's **74% ELCC class rating for gas CC** (2026/27 and 2027/28 class ratings), that is **about $73–90/kW-yr of nameplate** RTO-wide, or about $120–126 in DOM and BGE for 2025/26.
  - That is the same order as a typical recent CC energy margin.
  - Before ELCC (pre-2025/26), accreditation was EFORd-based and is not yet in the repository.
- **Implication:** an operating cash flow without capacity revenue would understate the total by roughly a third to a half at current prices. Capacity revenue must be added as a separate, labelled stream: BRA price by LDA and delivery year × class accreditation.

## 9. Recommendation

**The simplified model is sufficient for Amplytico's annual operating cash-flow estimates for a typical new CC in a zone, provided four conditions are met:**

1. **Use M1 + M3:**
   - the Phase 1 hourly spark-spread rule;
   - × the fitted monthly availability profile;
   - with the effective start cost, solved by the small exact self-schedule already written (no unit-commitment simulator).
2. **Report a band, not a point.** Out-of-sample annual CF error is about ±0.05 (primary holdout) to ±0.09 (pooled), and energy margin about ±$8/kW-yr around a fleet-unbiased estimate. Plant-specific deviations of ±0.15 CF are normal.
3. **Add capacity revenue separately** (BRA × ELCC 74% for gas CC), and keep it labelled apart from energy margin.
4. **Label the gas basis.** Monthly state delivered price is the default. Where the state withholds prices (DE, parts of IL and KY), the estimate should be marked unsupported, not filled with Henry Hub.

**Do not build** minimum-run constraints, part-load or monthly heat-rate curves, or a trading or unit-commitment simulator. They did not improve out-of-sample accuracy here.

**If more accuracy is needed later, in priority order:**
1. licensed daily regional gas prices;
2. a larger pilot (more plants for the availability and start-cost parameters, and per-region availability profiles);
3. real-time prices and ancillary revenue.

**Main caveats:**
- small sample: 17 plants and 61 out-of-sample plant-years; the primary cell has 4 plants;
- the margin benchmark is observed *dispatch* valued at modeled spreads, not settled revenue;
- the fitted start cost is a behavioural friction, not a measured cost.

**Files** (all under `outputs/gas_dispatch/`, git-ignored):

| File | Contents |
|---|---|
| `qa_*.csv`, `crosswalk*.csv` | Data checks and EPA↔EIA mapping |
| `plant_hours_v1.parquet` | Plant-hour panel |
| `run_*.pkl` | Model runs |
| `report_*.csv` | All tables above |

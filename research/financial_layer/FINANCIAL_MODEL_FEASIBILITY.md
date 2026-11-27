# Financial model feasibility: PV erosion from COD delay (solar, wind, natural gas)

**Status:** research only, read-only audit. No model fitted, no dataset downloaded, no engine, `model/pjmq`, Simulation V1 or `/compare` code touched.
**Date:** 2026-11-26
**Content rule:** EIA-derived aggregates only. No PJM price values or series, no plant-level rows, no project or plant names.

**Question.** How much present value does a developer lose when a project's commercial operation date (COD) slips because of PJM interconnection uncertainty?

**Intended chain.** Project characteristics → annual generation → zonal market revenue → developer operating margin → operating cash flow → shift by simulated COD → discount at the developer's rate → PV erosion.

Every revenue figure in this chain is **modeled market revenue at a zonal price**. It is never actual, contractual or settled revenue.

Sources audited:
- scripts `01`–`06`;
- `BUILD_01_REPORT.md`, `FEASIBILITY_STUDY.md`, `lmp_ingest/README.md`, `pjm_pricing/README.md`;
- `outputs/eia_pjm_matched_panel_v1.parquet` and `outputs/panel_plant_tech_year.parquet`;
- the cached EIA-923 gas rows;
- the local EIA-860 3_2 (wind) and 3_3 (solar) sheets;
- EIA-923 Page 1 fuel-input fields and Page 5 fuel-cost fields, read for 2015, 2019 and 2024;
- `research/pjm_quarterly/engine/README.md` (Simulation V1 outputs).

The new descriptive numbers in this report come from scratch scripts. Nothing was written to the repo except this file.

---

## 0. Bottom line

| | Solar | Wind | Gas |
|---|---|---|---|
| Generation model | **Feasible now.** About 2,030 clean plant-years, 333 plants | **Feasible, thin.** 847 plant-years, 82 plants, 7 zones; new vintages unidentified | **Not a regression problem.** Generation is dispatch, so it is decided jointly with price |
| Captured price | Zonal hourly LMP is ready. The **quantity shape is missing**: only a regional ratio is possible (PJM `solar_gen`, 2019+) | Same (PJM `wind_gen`, 2011+) | Needs a dispatch rule (heat rate, gas price) or observed hourly output (CEMS) |
| Fuel economics | n/a | n/a | Heat rates **are computable locally** from EIA-923 elec-fuel MMBtu. **No regional gas price** is on this machine |
| Ready for a defensible $ estimate? | After the captured-price factor and a price scenario exist | Same, with wide intervals | Only after a dispatch backtest passes |

**Five findings drive the design:**

1. **The share of PV lost depends on the timing assumptions, not on the revenue model.** If operating cash flows are level in real terms and the whole stream shifts, then loss share = 1 − (1+r)^−d. Here d is the delay in years and r is the discount rate. The revenue model only scales the dollar figure.
   - **Consequence:** V1 can report the loss *share* from Simulation V1 timing and the developer's rate before any revenue model is validated.
   - Dollars need the generation and price models.
2. **Prices are historical only (2013–2025). Every simulated COD is in the future.** Revenue for future years therefore needs an explicit **price scenario**: for example, the empirical distribution of historical zone-year captured prices in real dollars. No forward curve is available, since those are proprietary. This is an economic assumption that the data cannot remove, and it must be shown to the user.
3. **Simulation V1 censors COD at 12 quarters.** `cod_q = -1` means "not reached", and withdrawal and P(unresolved) are suppressed. So PV loss can only be reported **conditional on COD within the horizon**, plus a labelled lower bound for the rest.
   - The simulation fixes its coefficients, so it carries process uncertainty only. COD dispersion is therefore understated.
   - Guardrail G9 (delay/value suppressed in the beta) still applies. Any user-facing output needs explicit approval.
4. **For gas, a developer margin applied to gross revenue is not economically meaningful.** Gross gas revenue moves with fuel cost. Gas needs an energy-margin (spark-spread) formulation, so it is a different model from solar and wind.
5. **"PV of operating cash flow lost" is not "project value lost."** Capex, holding costs and tax-credit deadlines also move with COD:
   - deferred capex partly *offsets* the loss;
   - missed credit deadlines can dwarf it.

   These are out of the requested scope but must be stated wherever the number appears.

---

## 1. Plant characteristics available, by technology

Panels are EIA-860 (annual, generator level) and EIA-923 (plant × prime mover × fuel × month).

| Characteristic | Solar | Wind | Gas | In matched panel v1? | Known for a queue project? |
|---|---|---|---|---|---|
| Nameplate AC MW (sum of generators) | ✓ | ✓ | ✓ (NG-primary generators only) | ✓ `plant_capacity_mw` | ✓ queue MW. This is injection MW, not nameplate; see §5 |
| Summer / winter capacity | ✓ | ✓ | ✓ | ✗ (in `panel_plant_tech_year` for solar/wind) | ✗ |
| COD (first / weighted generator op. year) and age | ✓ | ✓ | ✓ (`op_year` in 860) | ✗ (in `panel_plant_tech_year`) | Planned COD |
| State, county, lat/lon | ✓ (100%) | ✓ (100%) | ✓ | state/county only | state/county ✓; lat/lon usually ✗ |
| Pricing zone (high/medium confidence) | ✓ | ✓ | ✓ | ✓ `price_zone`, `price_pnode_id` | Developer-entered |
| Grid voltage, transmission owner | ✓ | ✓ | ✓ | owner only | POI kV mostly |
| Number of generators | ✓ | ✓ | ✓ | ✗ | ✗ |
| **Solar:** single/dual-axis/fixed/E-W/bifacial, azimuth, tilt, **DC net MW** (→ DC/AC ratio), cell material, net metering | ✓ in 3_3; all ≥ 5 MW sample plants present, DC MW filled 100% (2016, 2024) | – | – | ✗ (needs join) | ✗ (proxy: vintage, or developer input) |
| **Wind:** turbine count, manufacturer, model, **hub height**, design wind speed, wind quality class | – | ✓ in 3_2; hub height and model filled 100% for the sample (2016, 2024) | – | ✗ (needs join) | ✗ (developer input possible) |
| Rotor diameter / specific power | – | ✗ (not in EIA-860; would need an external turbine-model table) | – | – | – |
| **Gas:** prime mover (CT/CA/CS/GT/ST/IC) → class (CC, CT peaker, steam, IC) | – | – | ✓ in 860 | ✗ (**dropped in 06**; recomputed here) | ✓ (queue fuel/type, coarsely) |
| **Gas:** fuel input MMBtu (total and for electricity), monthly | – | – | ✓ EIA-923 Page 1 (`Elec_MMBtu`, `Elec Fuel Consumption MMBtu`) | ✗ (**06 caches net generation only**) | ✗ |
| **Gas:** CHP flag | – | – | ✓ Page 1 | ✗ | ✗ |
| **Gas:** delivered fuel cost | – | – | Page 5. **Withheld for most merchant plants** (§6) | ✗ | ✗ |
| Multi-technology site (e.g. + battery) | ✓ flag | ✓ flag | – | ✗ | partly |
| Generation: annual net MWh, months reported, respondent frequency (A/M/AM), `gen_monthly_observed` | ✓ | ✓ | ✓ | ✓ | – (target) |
| Realized CF | ✓ | ✓ | **✗ (NaN for gas in v1)** | ✓ solar/wind | – (target) |

**Gaps in the matched panel before any estimation:**
- solar tracking and DC/AC;
- wind hub height and turbine model;
- COD vintage and age;
- the gas prime-mover class, fuel MMBtu and CF.

All of these exist in local EIA files. None needs a download.

---

## 2. Usable sample sizes after filtering

Start: matched panel, high + medium zone confidence, 2013–2025. Filters are applied in order.

| Filter | Solar rows / plants / zones | Wind rows / plants / zones |
|---|---|---|
| Matched (high + medium) | 6,582 / 1,056 / 18 | 1,059 / 101 / 10 |
| Nameplate ≥ 5 MW | 2,403 / 376 / 18 | 890 / 84 / 7 |
| Full year (not first or partial year) | 2,052 / 334 / 18 | 849 / 82 / 7 |
| `gen_status == ok` and net generation > 0 | 2,042 / 333 / 18 | 847 / 82 / 7 |
| No > 10% MW change vs prior year | 2,042 / 333 / 18 | 847 / 82 / 7 |
| CF screen (solar 0.05–0.35; wind 0.05–0.60) | **2,032 / 333 / 18** | **847 / 82 / 7** |
| … of which observed months (M/AM respondents) | **1,003 / 332 / 18** | **581 / 82 / 7** |

**Shape of the clean samples:**

| | Solar | Wind |
|---|---|---|
| CF p5 / median / p95 | 0.130 / 0.190 / 0.244 | 0.187 / 0.301 / 0.402 |
| MW p10 / median / p90 | 5.0 / 8.5 / 65 | 30 / 100 / 213 |
| Zones with ≥ 10 plants / ≥ 3 plants | 6 / 16 | 4 / 6 |
| Largest zone shares (rows) | DOM 53%, JCPL 17%, PSEG 10% | COMED 36%, PENELEC 23%, AEP 18%, APS 13% |
| Plants by COD vintage | 11–14: 44; 15–17: 94; 18–20: 75; 21–23: 82; 24+: 36 | ≤ 2010: 36; 11–14: 17; 15–17: 9; 18–20: 13; **21–23: 6; 24+: 1** |
| Plants with ≥ 3 years | 255 | 78 |
| Respondent frequency (rows) | A 51%, AM 31%, M 18% | M 57%, A 31%, AM 12% |
| Observed-month rows by year | 2013–2022: 136 in total; **2023–2025: 867** | Every year; dips in 2017–2019 (10–14 per year) |

How the CF screen behaves:
- It barely binds once the ≥ 5 MW / full-year / gen-ok filters are on (10 solar rows removed, 0 wind).
- BUILD_01's "< 3%" flag mostly catches small or partial plant-years that are already gone.
- A robust 3-MAD rule computed **within training folds** (§8) should replace fixed thresholds as the documented screen. The fixed range is a sanity bound.

**Gas.** Filters: matched; ≥ 25 MW (aligns with the EPA CEMS reporting threshold); full year; generation ok; net generation > 0.

| Class (from EIA-860 prime movers) | Rows | Plants | Zones | CF p5 / median / p95 | Median MW | Observed-month share | Plants by vintage (≤90 / 91–00 / 01–10 / 11–17 / 18+) |
|---|---|---|---|---|---|---|---|
| Combined cycle | 770 | 81 | 16 | 0.04 / 0.61 / 0.82 | 715 | 0.90 | 7 / 15 / 20 / 17 / 22 |
| CT peaker (GT only) | 847 | 76 | 17 | 0.002 / 0.04 / 0.30 | 333 | 0.39 | 19 / 19 / 34 / 2 / 2 |
| Steam (NG ST only) | 162 | 25 | 12 | 0.004 / 0.12 / 0.75 | 348 | 0.91 | 24 / 1 / 0 / 0 / 0 |
| IC | 0 at ≥ 25 MW | – | – | – | – | – | – |
| Mixed / CC + other | excluded (202 matched rows, 26 plants) | | | | | | |

Gas reading:
- **CC** is the only class with a credible sample of recent vintages. That matters because queue gas projects are overwhelmingly new CC or CT.
- **New CTs** (2011+ COD) number **4 plants**. A new peaker is an out-of-sample extrapolation.
- **NG steam** units are legacy units, often converted coal plants: 3 rows have CF > 1 because the NG-generator nameplate understates the plant. Exclude this class from the queue-project model.

---

## 3. Variables that could predict generation or utilization

**Never as regressors:** same-year CF, generation or LMP; zone × year fixed effects (they absorb price); anything observed only after COD when the model will be applied to queue projects.

**Solar.** Target: log(annual net MWh / MW_AC).
- **Location:** zone fixed effects, pooled to LDA or region for sparse zones. Latitude, which is continuous and available for all EIA plants, is an irradiance proxy. Developers can supply it, but queue records do not carry it.
- **Technology and design:** tracking share and DC/AC ratio. These are the strongest physical drivers; BUILD_01 measured +0.03 R² on top of zone + vintage + size.
  - Unknown for queue projects, so either let the developer enter them or use a **vintage proxy**. Single-axis share in the sample rose from 31% of generators (2016) to 55% (2024).
- **Size:** log MW. Within-zone variance is large (88%), so it is identified. It acts as a proxy for utility-scale siting and trackers.
- **Vintage bins and degradation:** age = year − COD, so age, vintage and year are collinear. Use vintage bins + year (nuisance), and either impose degradation (for example a fixed −0.5%/yr, labelled as an assumption) or estimate it from within-plant variation only.
- **Year effects:** a nuisance for weather. They explain about 1% of variance. For prediction, integrate over them (use their distribution) rather than pick one.

**Wind.** Target: log(MWh / MW).
- **Hub height** and **COD vintage**: proxies for rotor size and specific power. Hub height is 100% filled; rotor diameter needs an external model table.
- **Region:** COMED/western vs Pennsylvania ridge vs AEP/APS. Seven zones, of which only 4 have ≥ 10 plants, so pool.
- Log MW, and design wind speed / wind quality class (EIA-860 3_2, to be checked for variance).
- Year effects: a wind-resource nuisance.
- Curtailment is embedded in observed generation and is regionally persistent (COMED/west). It is captured by region effects, not separately.

**Gas.** **Do not** regress utilization on characteristics plus prices as a causal or predictive model.
- Utilization is the outcome of dispatch: hours where LMP > heat rate × gas price + VOM, net of outages and commitment constraints.
- Predictors enter through a dispatch rule:
  - class (CC/CT);
  - **heat rate**, as a class × vintage value from EIA-923;
  - regional gas price;
  - the zonal hourly LMP distribution (spark-spread hours);
  - availability.
- A **calibration regression** comes after the rule: observed CF on dispatch-implied CF + class + vintage.

---

## 4. From hourly prices to defensible technology-specific captured prices

Definition: captured price P^c = Σ_h g_h·LMP_h / Σ_h g_h. Quantities available:
- **Prices:** validated DA hourly LMP for the 21 zone aggregates, 2013–2025. Ready.
- **Plant generation:** monthly at best. It is real only for M/AM respondents.

**Recommended decomposition (solar and wind).** Write P^c = P̄_zone,year × K, where K is a capture factor with two parts.
1. **Monthly component K_m**, from EIA-923 monthly generation × zonal monthly mean LMP.
   - Compute it on **observed-month rows only** (solar 1,003, wind 581).
   - Use it to check how much seasonal timing alone moves revenue versus a flat annual average.
2. **Intra-month (hourly) component K_h**, from a technology shape × hourly zonal LMP.
   - The shape source is PJM Data Miner `solar_gen` (2019+) / `wind_gen` (2011+) hourly by PJM area. These feeds were verified live but have not been downloaded. They are small: one technology × a few areas × hours, which is a specific identified need.
   - K_h = (Σ_h shape_h·LMP_h / Σ_h shape_h) ÷ (monthly mean LMP), within each month.
   - Area → zone mapping must be documented, and it is coarse.
3. Report K and its components **by technology × area/zone × year**, then apply it to the scenario price level.
   - Keep variant labels separate: "flat zonal average", "monthly-weighted" and "monthly × hourly-shape".
   - Never blend a variant into an observed series.

**What makes it defensible:**
- **Validation.** For M/AM rows, compare the monthly aggregate of the area shape to each plant's reported monthly profile. This is the only plant-level check available. Report the dispersion of plant profiles around the area shape as a K uncertainty.
- **Solar before 2019 has no PJM shape.** Either restrict K to 2019–2025, or use NSRDB/PVWatts modelled shapes (not downloaded, separate licence check) as a labelled alternative. For a forward price scenario, 2019–2025 is arguably the relevant regime anyway.
- **Negative-price hours.** Plants may self-curtail when LMP < 0 (or < −PTC for wind). Computing K with the uncurtailed shape understates captured price slightly and overstates generation. Make it a sensitivity check: drop or zero negative hours.
- **Known biases, stated not fixed:**
  - **DA vs RT.** Renewables settle substantially in real time; DA is the declared basis.
  - **Zonal vs nodal basis.** Unknown. Likely material for western/COMED wind. Only about 7% of solar and 11% of wind plant-years have a resolvable node designation.
  - **Bilateral and PPA revenue, RECs/SRECs, ancillary services.** Excluded.
  - **Nominal dollars.** LMPs need a deflator (public CPI or GDP deflator, not yet on disk) to build real-dollar scenarios.

**Gas.** A captured price is an output of dispatch.
- With a dispatch rule: P^c_gas = Σ_h 1[run_h]·LMP_h / Σ_h 1[run_h] on zonal hourly DA LMP. This is feasible now except for the gas price.
- With **EPA CAMPD hourly gross load** (units ≥ 25 MW; facility ID ≈ EIA plant code, to be verified), P^c can be measured for existing plants. That turns the dispatch rule into something **testable**.
- Using an annual average LMP for a peaker is badly wrong: CT median CF is 4%, concentrated in the highest-price hours.

---

## 5. Limitations from EIA-imputed generation

- **What is imputed.** For annual ("A") respondents, EIA-923 *monthly* values are EIA's imputation. Annual totals are reported. Across rounded monthly shapes, only 5% of A-respondent solar plants are distinct, against 100% for M/AM.
- **Annual-target models are unaffected.** The quantity model uses annual MWh/MW, so all 2,032 / 847 / gas rows are valid observations.
- **Monthly work only on M/AM rows** (K_m, seasonality, monthly validation). This introduces **selection and time confounding:**
  - **Solar.** 86% of observed-month rows are 2023–2025, because AM only exists from 2023. Monthly capture evidence therefore rests on three price years and excludes 2021–2022. Pre-2023 M respondents are a selected subset, likely larger and utility-filed.
  - **Wind.** Better spread, but thin in 2017–2019.
  - **Gas.** CC and steam are 90% observed; CT peakers only 39%, which is the class where timing matters most. CEMS fixes this.
- **Never treat imputed months as data.** This rules out monthly fixed effects estimated from A rows, monthly residual bootstraps on A rows, and monthly-weighted prices on A rows labelled "observed".
- **Related measurement limits:**
  - EIA nameplate is AC at the generator, while queue MW is POI injection. Solar DC/AC and auxiliary load differ, so the per-MW scaling has a definitional gap. Document a convention (predict per EIA AC MW, apply to queue MW, flag).
  - Gas generation in v1 counts NG-fuel rows only. Dual-fuel and co-fired output is excluded, while nameplate counts NG-primary generators, which explains the CF > 1 steam rows.
  - Curtailment, outages and partial reporting all sit inside "generation". They cannot be separated.

---

## 6. What is missing for gas dispatch and fuel economics

| Input | Status | Gap / recommendation |
|---|---|---|
| **Heat rate** | **Computable now**, but not cached: EIA-923 Page 1 elec-fuel MMBtu ÷ net MWh. Sample medians (Btu/kWh): CC 7,420 (2015) → 7,100 (2019) → 7,130 (2024), p10–p90 about 6,400–9,900. CT 11,600–12,300, p90 15,000–16,600 | Annual and monthly plant averages only. They include start-up and part-load inefficiency, so they are higher than a full-load incremental heat rate. **CHP plants** (19–24 per year in the sample) allocate fuel to thermal output, and steam HR p10 ≈ 4,400 is implausible. Exclude CHP and steam |
| **Fuel price (regional)** | **Not on this machine.** Henry Hub monthly is cited in FEASIBILITY as a GridProject file, not found here | Henry Hub alone misses PJM basis (Appalachian discounts, eastern winter spikes), which is the dominant gas error source. Public options: Henry Hub daily/monthly and EIA state electric-power delivered price (monthly) as a regional proxy. **Plant delivered cost (923 Page 5)** is non-withheld for only **14–17%** of the sample's plants, so use it only as a check. Daily regional hub prices are proprietary |
| **Hourly production** | **None local.** `gen_by_fuel` is system-wide only | EPA CAMPD hourly gross load for PJM NG units ≥ 25 MW. Analytical need: validate the dispatch rule and measure captured prices. A targeted pull (about 190 plants × 2013–2025) needs the user's approval and a licence/provenance check |
| VOM, start costs, min run, ramp | ✗ | Use NREL ATB (GridProject, not here) VOM; ignore start costs in V1 and say so. This biases CT dispatch upward in marginal hours |
| Availability / outages | ✗ (EFORd not public by unit) | Class-level derate assumption |
| Capacity revenue | `reference/` BRA prices verified 2014/15–2028/29 (DOM FRR before 2025/26) | For CTs capacity is likely most of the value. A V1 energy-only gas estimate will badly understate CT value. Label it, or add capacity as a separate line (thermal UCAP needs EFORd or ELCC class values) |
| Carbon (RGGI states) | ✗ | Material for PJM-RGGI zones in some years. Omit in V1 and state it |

**Economic consequence.** For gas, the developer's "operating margin %" should be applied to the **modeled energy margin** Σ g_h(LMP_h − HR·P_gas − VOM), or the gas mode should ask for a heat rate and fuel basis. Applying it to gross revenue makes PV loss scale with fuel prices.

---

## 7. Regression specifications to test, per technology

All estimated **separately by technology**, with plant-clustered SEs. Report point estimates, PIs and out-of-sample metrics (§8).

**Solar** (n ≈ 2,032 / 333 plants). Target y = log(MWh/MW_AC), annual.
- **S0 (benchmark):** y = zone/LDA FE + year FE. Diagnostic R² ≈ 0.17 (BUILD_01).
- **S1 (queue-usable):** y = pooled-zone FE + vintage bins + log MW + year FE (nuisance).
- **S2 (developer-detail):** S1 + tracking share + DC/AC ratio. Used only when the developer supplies them; otherwise S1.
- **S3 (location-continuous):** replace zone FE with latitude (+ longitude) and a coarse region. Tests whether resource rather than zone drives it.
- **Estimators:** OLS on the screened sample vs Huber/median regression, given the long low tail (skew −5). A **plant random-effects (mixed) version** of the chosen spec gives the predictive variance components σ²_plant (persistent) and σ²_year (transitory). Both are needed for PV (§9).
- Degradation: within-plant age slope (plant FE + year FE) as a separate estimate. Use it as an assumption in S1–S3.

**Wind** (n ≈ 847 / 82 plants). Same target.
- **W1:** region FE (3–4 pooled regions) + vintage bins (≤2010 / 11–17 / 18+) + log MW + year FE.
- **W2:** W1 with hub height replacing vintage bins (one continuous physical regressor, fewer parameters).
- **W3:** W2 + wind quality class or design wind speed, if they vary enough.
- Hold specs to ≤ 6 slope parameters. With 82 plants and 7 post-2020 plants, **new-wind predictions are extrapolations.** PIs must widen accordingly; compare to the LBNL Wind Market Report vintage curves as an external sanity check, not as data.

**Gas.** A two-stage structural approach, no single regression.
- **G-dispatch:** for each class, hourly run = 1[LMP_z,h > HR_class,vintage × P_gas,region,month + VOM] × availability. Modeled CF and captured price come from the 2013–2025 zonal hourly LMPs.
- **G-calibration:** CF_obs = α + β·CF_dispatch + class + vintage, on the ≥ 25 MW CC and CT samples. Test β ≈ 1, α ≈ 0 by class. CC and CT are separate, and steam is excluded.
- **G-HR:** heat rate ~ class + vintage + CF (part-load penalty), from EIA-923, CHP excluded. This supplies HR for new projects.
- **Validation:** with CEMS, hourly hit rate and captured price; without CEMS, annual and monthly CF only (and monthly only on M rows).

**Revenue identity (all three):** revenue = MW × (MWh/MW)^ × P^c_scenario, plus, for gas, the margin terms. Revenue is **not** regressed on characteristics directly. Price variation is zone × year and would be absorbed by any fixed-effect structure that controls for location and time.

---

## 8. Train/test and out-of-sample validation

The use case is a **new plant, in a future year**. Validation has to test both dimensions separately.

| Design | Tests | Use for |
|---|---|---|
| **Grouped K-fold by plant** (all years of a plant in one fold, K = 5–10, stratified by zone/region) | New-plant prediction: the primary metric | All quantity models; PI coverage |
| **Vintage holdout** (train on COD ≤ 2019, test on 2020+ plants) | Extrapolation to newer technology, since queue projects are newer than the panel | Solar (118 plants in 2021+); wind (7 plants: report, don't trust) |
| **Leave-one-year-out / rolling origin** (train through year T, test T+1…) | Weather and price-regime shocks | Year-effect distribution; captured-price factor stability; gas dispatch calibration |
| **Leave-one-zone-out** | Whether pooling sparse zones is valid | Solar zones with < 10 plants; wind regions |
| **Gas class-specific plant holdout** | Dispatch calibration transfers across plants | CC vs CT separately |

**Leakage risks to block:**
1. The same plant in train and test across years: use plant-grouped folds.
2. Screening thresholds (MAD outlier rule, CF bounds) computed on the full sample: compute them within the training fold.
3. Same-year CF, generation or LMP as regressors, or zone × year fixed effects.
4. Post-COD design attributes (tracking, DC/AC, hub height) in a "queue-usable" spec: keep S1 and S2 apart.
5. EIA-imputed months used as observed: M/AM only for monthly targets.
6. Gas: CEMS or monthly generation from the test plant's own test year used to calibrate its heat rate. Estimate HR from training years only.
7. Captured-price factors validated against the same years used to build the price scenario: time-split them.
8. Pooling zones or choosing specs *after* looking at test-fold errors: pre-register the spec list in this report and the fold assignment in a frozen file.

**Metrics:**
- RMSE and MAE of log(MWh/MW), bias by zone and vintage;
- empirical coverage of 80% and 90% PIs (must be within ±5 points);
- for gas, CF error by class and captured-price error (CEMS).

---

## 9. How prediction uncertainty should flow into the PV-loss model

**Simulation output available** (read-only): per path, `cod_q` (quarter index, −1 = not reached within ≤ 12 quarters).
- Process uncertainty only, under a named scenario.
- The six IA-date variants form a separate deterministic data-sensitivity band.

**Recommended structure** (Monte Carlo over joint draws). For each path s = 1…S:
1. **COD.** τ_s = simulated COD quarter. The delay is d_s = τ_s − τ_ref, where τ_ref is the developer's reference COD.
   - Early CODs (d < 0) are kept and labelled.
   - **Censored paths** (no COD within the horizon) are counted and reported as a share. They get either no PV value or a **lower bound** at d = horizon − τ_ref. Never invent a COD for them, and never display P(unresolved) or withdrawal (guardrail).
2. **Generation level.** Draw the plant's persistent effect u_plant ~ N(0, σ²_plant) and the parameter uncertainty from the fitted model (bootstrap over plants). Draw annual shocks ε_t ~ σ²_year.
   - The **persistent component does not average out over a 20–30-year life**, so it dominates $ uncertainty.
3. **Price.** Draw a price-scenario path: resample historical real zone-year captured prices (block bootstrap by year, so all zones move together), or use a fixed real-flat level as the central case.
4. **Cash flow.** CF_t = MW × gen_t × P^c_t × margin, over the operating life L starting at τ_s. Discount at the developer's r to a fixed valuation date.
5. **Loss.** Loss_s = PV(τ_ref) − PV(τ_s) on the **same** generation and price draw. This is common random numbers: only timing differs, so the loss is not polluted by revenue noise.

**Decomposition** (keep the two statistical sources separate, per standing guardrails):
- **Timing uncertainty:** the distribution of d_s from Simulation V1, conditional on COD within the horizon.
- **Revenue-level uncertainty:** the PI of the PV of on-time cash flows.
- With level real cash flows and a full-stream shift, Loss_s = PV_ontime × (1 − (1+r)^−d_s). The two sources then multiply and can be shown separately: a loss-share band from timing and a $ band from revenue.
- **Correlation between COD timing and revenue** (zone congestion, queue cohort, price regime) is assumed zero in V1. State this.
- Coefficient uncertainty in the queue model is absent from Simulation V1, so the COD band is too narrow. Show the IA-date variant band alongside it, not merged into it.

**Real vs nominal.** The developer rate must match the cash-flow basis. Recommend real cash flows with a real rate, or ask which the developer entered.

---

## 10. Smallest defensible financial-model V1

**Scope:** solar and wind, plus CC gas only after its dispatch backtest passes. CT gas is "not yet supported" in V1 because it is dominated by capacity value and dispatch extremes. Energy-only market revenue at the developer-selected pricing zone.

**V1 components:**
1. **Timing (no revenue model needed).** Distribution of the PV loss share 1 − (1+r)^−d from Simulation V1 COD paths. It is conditional on COD within the horizon, with the censored share shown. This is defensible now, given approval to surface delay/value under G9.
2. **Generation:**
   - solar S1 (S2 when the developer supplies tracking and DC/AC);
   - wind W1/W2;
   - median MWh/MW with an 80% PI from the mixed model, validated by plant-grouped CV.
3. **Price.** Zonal DA average × capture factor K (monthly × area-hourly, 2019–2025 for solar). The central case is the real-flat recent-years mean. The band is the historical year resample. Clearly labelled "modeled zonal market price, not realized or contractual".
4. **Operating cash flow** = modeled revenue × developer margin. Fixed operating life L (developer default, e.g. 25–30 years, labelled), and a full-stream shift.
5. **$ PV loss** = PV_ontime × loss share, with the timing and revenue bands shown separately.

**Excluded from V1, stated on the page:** capacity revenue, RECs, PPAs, tax credits and their deadlines, capex timing offsets, nodal basis, RT settlement, curtailment beyond history, battery.

**Gas V1.1:** CC dispatch with an EIA-923 heat rate, regional gas price, VOM and margin applied to the energy margin. It needs a gas price series and, ideally, a CEMS validation.

---

## Statistical and economic limitations that would block defensible revenue estimates

1. **No forward prices.** Any future revenue is a scenario. Without an explicit, displayed scenario the $ figure is not defensible.
2. **Captured-price shape is regional, not plant-level.** Plant timing and basis error are unquantified, beyond the M/AM monthly check.
3. **Persistent plant heterogeneity.** Plant fixed effects explain 47% (solar) and 66% (wind) of variance, and observables recover about half or less. Single-project PIs will be wide and must be shown.
4. **Wind new-vintage extrapolation** (7 plants with COD 2021+). New CTs: 4 plants.
5. **Monthly evidence is time-confounded** (solar observed months are mostly 2023–2025).
6. **Gas without a regional fuel price** cannot produce a margin. Without hourly output, the dispatch rule cannot be validated.
7. **COD censoring at 12 quarters**, and process-only simulation uncertainty, understate delay tails.
8. **Operating-cash-flow PV loss ≠ project value loss** (capex deferral, tax-credit deadlines, interconnection cost changes).
9. **Licensing:** PJM Data Miner-derived values (LMPs, captured prices, K factors by zone) may not be committed or published row-level. The UI design must respect that before any price-derived number is shown on the site.

---

## Exact next implementation step

**`07_estimation_samples.py` (research only, no fitting).** It should:
- freeze the per-technology estimation samples defined in §2;
- join EIA-860 3_3 (tracking, DC MW) and 3_2 (hub height, turbine model, design wind speed) for solar and wind;
- add the gas prime-mover class, CHP flag, EIA-923 elec-fuel MMBtu, plant heat rate and gas CF;
- assign and save the **pre-registered validation folds** (plant-grouped K-fold, vintage holdout, rolling-origin years);
- write a sample manifest with filter counts. All outputs go to git-ignored `outputs/`.

**After review, small targeted data pulls**, each with a stated need:
- PJM `solar_gen` / `wind_gen` hourly by area (capture factor K_h);
- a public gas price series (Henry Hub plus EIA state electric-power price);
- a deflator;
- then, with the user's approval, EPA CAMPD hourly load for PJM NG units ≥ 25 MW (gas dispatch validation).

Fitting starts only after those, in the §7 order: solar S1 → wind W1 → gas dispatch backtest.

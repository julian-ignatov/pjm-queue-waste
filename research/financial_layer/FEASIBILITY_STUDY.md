# Layer 3 (Financial Analysis): revenue-data feasibility study

**Status:** research only, read-only. No production files changed, no datasets downloaded, no model fitted.
**Date:** 2026-11-20
**Question:** can we build a defensible project × year dataset for annual PJM power-project revenue (preferably $/MW-year), and for which technologies?

Where a fact comes from documentation rather than data we have inspected, the report says so. Items marked **(verify)** have not been confirmed against a primary source and must be checked before they are used.

---

## 0. Decision summary

| Technology | Public-data revenue model? | Recommended form |
|---|---|---|
| **Solar** | **Yes, good feasibility** | Monthly generation × zonal LMP + accredited capacity value. Large sample, and LBNL has a published PJM benchmark. |
| **Onshore wind** | **Yes, moderate** (small PJM sample, roughly 100–150 plants) | Same as solar. Generation timing matters more, so Method B (monthly) is the minimum. |
| **Natural gas** | **Conditional.** Gross revenue alone is **not** sufficient | Energy *margin* = Σ month (MWh × LMP − fuel MMBtu × gas price) + capacity. Feasible, but gas basis and dispatch add error. Second priority. |
| **Battery storage** | **No** under the generation × price framework | A different model is needed: a price-based arbitrage/capacity valuation, not a regression on historical revenue. There are 37 operational PJM queue batteries (373 MW), mostly built for the old regulation market. Defer. |

**Short answer:** yes for **solar and wind** as *estimated market revenue* (not actual revenue). Gas is feasible as a separate margin model. Battery needs a fundamentally different approach and should be kept out of the first beta.

Three findings shape the design:

1. **Actual project revenue is not publicly observable** in usable form. Everything we build is a *modeled* market-revenue estimate and must be labelled that way.
2. **The estimation sample does not need the LBNL match.** The revenue model can be fit on *all* PJM operating plants in EIA-860/923. The LBNL ↔ EIA link is needed only to validate it and to apply it to queue projects. This removes the matching quality as a hard constraint on feasibility.
3. **Constructed revenue is close to an accounting identity:** revenue/MW ≈ CF × 8,760 × realized price + capacity value. A regression of constructed revenue on contemporaneous CF and LMP would recover the identity. It would be tautological, not a model. The regression is only useful if it predicts revenue from **characteristics known at forecast time** (technology, zone, vintage, size), with prices entering as a **scenario input** (§11–12).

---

## 1. Is actual project revenue publicly observable?

**No, not broadly.**

| Source | What it shows | Why it is not "actual project revenue" |
|---|---|---|
| FERC Electric Quarterly Reports (EQR) | Transaction-level sales by market-based-rate sellers, including RTO sales (product, quantity, price, total charge, delivery location) | Seller-level, not unit-level. Location strings are inconsistent. QFs and non-MBR sellers are missing. Very large files. PPA prices appear only where the project LLC is the seller. **Best use: validating a subsample of single-asset LLC solar/wind projects**, via the EIA-860 "location designation for reporting wholesale sales to FERC" field (2013+). |
| FERC Form 1 | Utility financials | Regulated utilities only, not merchant projects |
| SEC filings | Segment revenue | Not project-level |
| PJM settlements | Actual unit settlements | Confidential |
| IMM State of the Market, Sec. 7 | Net revenue for *theoretical* new-entrant units by zone, 2014–2025, plus quartiles for actual units by technology | A modeled benchmark, not project data. Useful for validation. |
| LBNL Utility-Scale Solar data | Energy + capacity *value* ($/MWh) by EIA plant ID, 2012–2024, including PJM | Modeled (simulated hourly generation × nearest-node RT LMP). Excludes AS and RECs. Licensed CC BY 4.0. **The closest external benchmark for solar.** |

**Conclusion:** use an **estimated market revenue** variable, named so it cannot be mistaken for booked revenue. The recommended name is `est_market_rev`, with component columns kept separate.

## 2. Recommended definition

```
est_market_rev[p, y] = est_energy_rev[p, y] + est_capacity_value[p, y]
```

- **`est_energy_rev`**: Method B (monthly), §7.
  - Uses EIA-923 net generation by plant × prime mover × month.
  - Priced at the PJM monthly average **real-time** LMP for the assigned pricing location (zone by default, node where verified).
- **`est_capacity_value`**: §8. Computed as:
  - nameplate MW × class accreditation factor for the delivery year × BRA clearing price for the LDA ($/MW-day UCAP) × days in the delivery year;
  - then blended to calendar years (Jan–May from the prior delivery year, Jun–Dec from the current one).
- **Gas only:** `est_energy_margin` = Σ month (MWh × LMP − fuel MMBtu × gas price), kept alongside gross revenue.

**Included:** day-ahead/real-time energy at a zonal or nodal proxy, and RPM base-auction capacity value.

**Excluded, and stated in every output:**
- ancillary services;
- RECs/SRECs;
- PPAs, hedges and tolls (the estimate is a merchant-equivalent valuation);
- tax credits;
- Capacity Performance bonuses and penalties;
- incremental auctions;
- uplift/make-whole payments and reactive payments;
- congestion and loss differences between the zonal price and the plant's node (when the zonal proxy is used);
- whether the unit actually cleared the capacity auction.

The capacity term is therefore **capacity value** (what accredited MW would have earned at the clearing price), not capacity revenue actually received.

---

## 3. Existing-data inventory (LBNL *Queued Up* through 2025, PJM)

PJM has 7,666 queue rows in total: 5,226 withdrawn, 1,192 operational, 1,134 active and 114 suspended. Coverage is the share of non-blank values.

| Field | Column | All PJM | Operational (n = 1,192) | Active (n = 1,134) | Use in financial layer |
|---|---|---|---|---|---|
| Project ID | `q_id` | 100% | 100% | 100% | Key |
| Project name | `project_name` | 32.9% | **95.7%** | 43% | Primary matching key |
| Developer | `developer` | 11.6% | **0.0%** | 25% | **Unusable for matching operational projects** |
| Region / ISO | `region` | 100% | 100% | 100% | Filter |
| State | `state` | 99.3% | 99.6% | — | Matching, fixed effects |
| County / FIPS | `county`, `fips_code` | 98.0% | 98.4% | 98.1% | Matching |
| Substation / POI | `poi_name` | 98.3% | 100% | 99.8% | 82% contain a kV value, which can be checked against the EIA-860 grid-voltage field. EIA has no POI-name field. |
| Transmission zone | `utility` (TO code: Dominion, AEP, ComEd, …) | 100% | 100% | 100% | **Direct PJM zone → LDA assignment.** The key bridge to zonal LMP and capacity prices. |
| MW | `mw_1` | 100% | 100% | — | Incremental MW per request; uprates are small rows |
| Technology | `type_clean` / `type_1..3` | 100% | 100% | 100% | Hybrids recorded as Solar+Battery etc. |
| Service | `service` (NRIS/ERIS) | 100% | 100% | — | ERIS projects have no capacity rights, so capacity value = 0 |
| Queue date | `q_date` | 99.4% | 100% | — | Vintage |
| COD | `on_date` | 15.6% | **99.4%** | n/a | Matching, age |
| Proposed COD | `prop_date` | 96.9% | 99.9% | 97.5% | Delay scenarios |
| IA date | `ia_date` (+ `data/pjm_ia_patch.csv`) | 3.2% | 16.4% | 1.6% | Not needed for revenue |
| Status | `q_status`, `IA_phase_clean` | 100% | 100% | 100% | Filter |

**Other repo and GridProject data:**

| Item | Where | Status for Layer 3 |
|---|---|---|
| Capacity factor inputs | None project-level. ATB `CF` by technology/vintage in `Downloads/GridProject/national_research/ATB_combined_2019_2025.csv` and the repo's `research/ercot/.../atb_insight/data/ATB_annual_baseline_panel.csv` | National representative values only, not PJM-specific |
| ATB cost variables | Raw ATBe2019–2025 CSVs (GridProject, not in Git): CAPEX, OCC, Fixed O&M, Variable O&M, Fuel, Heat Rate, CF, WACC, FCR, CRF, debt fraction, tax rate, round-trip efficiency | Available for the NPV cost side (§12) |
| NREL technology assumptions | Same ATB files (UtilityPV, LandbasedWind, NaturalGas_FE, Utility-Scale Battery Storage, PV-plus-battery) | Available |
| Market-price data | ERCOT DAM settlement point prices 2019–2026 (ERCOT only); Henry Hub monthly 1997-01 to 2026-08 (`Stage 1/RawData/henry_hub_monthly_spot_prices.csv`) | **No PJM LMP, capacity-price or regional gas-price data has been collected yet** |
| EIA-860/923 | None | Must be downloaded |

**Operational PJM queue projects with COD 2010+, for the four technologies** (aggregates only):

| Tech | Records | MW | Share < 1 MW | Share sharing a name with another `q_id` | Share ambiguous without a name* | COD 2010–17 / 2018–25 |
|---|---|---|---|---|---|---|
| Solar (incl. 7 small hybrids) | 371 | 13,760 | 4% | 21% | **30%** | 128 / 243 |
| Wind | 67 | 8,582 | 1% | 16% | 1% | 40 / 27 |
| Gas | 260 | 43,575 | 1% | **53%** | 17% | 145 / 115 |
| Battery | 37 | 373 | 5% | 16% | 8% | 21 / 16 |

\*Another operational project of the same technology in the same county, with COD within ±1 year and MW within ±25%. This is the ambiguity rate if names fail.

Interpretation:
- **Gas:** 61% of records are under 50 MW but make up only 7% of MW. These are uprates and phases. Gas queue records are **not plants**: group them to plant level before matching.
- **Solar:** 21% of records are under 5 MW, and 33% are in New Jersey (6% of MW). These are small distribution-level projects.

---

## 4. External-data inventory

| Dataset | Content | Grain / years | Access | License | Raw in Git? | Aggregates in Git? |
|---|---|---|---|---|---|---|
| **EIA-860** (annual) | Plant: county, lat/long (2012+), BA code (2013+), transmission/distribution owner (2007+), grid voltage (2011+). Generator: nameplate/summer MW, prime mover, energy source, technology (2014+), operating month/year, status, retirement, **RTO/ISO LMP node designation and FERC EQR location (2013+, generator file)**. Owner file for joint/non-operator owners only. Storage sheet (2016+): MWh, charge/discharge rates, use flags; hybrid links (2023+) | Generator × year, 2001–2025 | Zip/xls from eia.gov, or PUDL | Public domain (credit EIA) | No (size, keeps repo clean) | Yes |
| **EIA-860M** | Monthly inventory, planned and actual operating month | Generator × month, 2015-07 to 2026-09 | eia.gov | Public domain | No | Yes |
| **EIA-923** | Net generation and fuel consumed (MMBtu). Page 1 by plant × prime mover × fuel × month; Page 4 by generator (steam/CC only) | 2001–2026 | eia.gov, or PUDL | Public domain | No | Yes |
| **PUDL** (Catalyst Cooperative) | Cleaned, harmonized 860/923/EQR, including an allocation of generation to generators | Same | Parquet/SQLite download | CC BY 4.0 | No | Yes (with attribution) |
| **PJM Data Miner 2** | `da_hrl_lmps`, `rt_hrl_lmps` (energy, congestion and loss components) for zone, hub, aggregate and GEN/bus pnodes; `pnode` feed (id, name, type, zone) | Hourly; about 2 years live plus a historic archive (start year **verify**) | Free API key; non-members limited to **6 calls/min** and 50k rows per call | **Non-members may not republish data**; user indemnifies PJM for derivatives | **No, never** | Only derived revenue aggregates, and only after legal sign-off (§13) |
| **PJM RPM BRA reports / results XLS** | Clearing prices by LDA and delivery year 2007/08–2028/29; cleared UCAP by fuel type and LDA (not by unit) | LDA × delivery year | pjm.com PDF/XLS | Public documents; reuse terms **verify** | Small table OK after review | Yes |
| **PJM ELCC class ratings** and pre-2025 accreditation rules | Class accreditation by delivery year, e.g. tracking solar 14% (2025/26), 11% (26/27), 10% (28/29); onshore wind 35/41/34%; 4-hr storage 59/50/59%; gas CC 74–78%. Before 2023/24: class capacity factors (values **verify**); thermal UCAP = ICAP × (1 − EFORd) | Class × delivery year | pjm.com, Manual 21 | Public documents | Small table | Yes |
| **EPA CAMPD + EPA–EIA crosswalk** | Hourly gross load for fossil units | Unit × hour | API / bulk | Public; crosswalk license unstated | No | Yes |
| **EIA natural gas prices** | Henry Hub (have); state city-gate/electric-power prices (EIA-923/NGM) | Monthly | eia.gov API | Public domain | No | Yes |
| **FERC EQR** | Seller transactions | Quarterly | FERC / PUDL | Public | No | Aggregates only |
| **IMM State of the Market** | Zonal net-revenue benchmarks; load-weighted zonal LMP | Zone × year | PDF | Copyright Monitoring Analytics; cite, don't redistribute | No | Cite figures only |
| **LBNL Utility-Scale Solar data** | Energy/capacity value by EIA plant, 2012–2024 | Plant × year | data.openei.org | CC BY 4.0 | No | Yes (attribution) |

---

## 5. Proposed project-year schema

Grain: **EIA plant × technology group × calendar year**, called the *operating asset-year*. A queue project is linked to it many-to-one or one-to-one (§6).

| Column | Type | Source | Notes |
|---|---|---|---|
| `asset_id` | str | built | `eia_plant_id` + tech group |
| `eia_plant_id`, `eia_generator_ids` | int, list | EIA-860 | |
| `lbnl_q_ids` | list / null | match | Null for unmatched assets; they stay in the estimation sample |
| `match_tier` | cat | match | exact / probable / ambiguous / none |
| `year` | int | | |
| `tech_group` | cat | EIA-860 prime mover + energy source | solar_pv, wind_onshore, gas_cc, gas_ct, battery, … |
| `nameplate_mw_ac`, `summer_mw` | float | EIA-860 | Capacity at mid-year; flag uprates |
| `storage_mwh` | float | EIA-860 3_4 | Battery only |
| `state`, `county_fips`, `lat`, `lon` | | EIA-860 | |
| `pjm_zone`, `lda` | cat | TO owner / county → zone; zone → LDA | Record method in `zone_method` |
| `pricing_location`, `pricing_level` | str, cat | EIA LMP-node field ↔ PJM pnode list, else zone | node / zone / hub |
| `cod_year`, `cod_month`, `age` | int | EIA-860 operating date | |
| `service_type` | cat | LBNL (matched only) | NRIS/ERIS |
| `partial_year_flag` | bool | | COD or retirement within the year; exclude from estimation or annualize |
| `net_gen_mwh` | float | EIA-923 Page 1 | Sum over the plant × prime mover rows of the tech group |
| `gen_attribution` | cat | | single_gen_plant / prime_mover_allocated / capacity_allocated |
| `gen_imputed_flag` | bool | EIA-923 respondent frequency | Annual respondents' monthly values are EIA regression imputations (**verify** flag column) |
| `cf_realized` | float | derived | net_gen / (MW × hours) |
| `fuel_mmbtu`, `heat_rate` | float | EIA-923 | Gas only |
| `lmp_avg_unweighted` | float | PJM | Annual average at the pricing location |
| `lmp_gen_weighted_monthly` | float | derived | est_energy_rev / net_gen |
| `est_energy_rev` | float | Method B | |
| `accred_factor`, `bra_price_dy` | float | PJM | Delivery-year blended |
| `est_capacity_value` | float | derived | 0 for ERIS |
| `gas_price`, `est_fuel_cost`, `est_energy_margin` | float | EIA + derived | Gas only |
| `est_market_rev`, `est_market_rev_per_mw` | float | derived | **Estimated, not actual** |
| `qa_flags` | str | | Negative generation, CF > technology maximum, MW mismatch, etc. |

---

## 6. LBNL ↔ EIA matching feasibility (no match executed)

**Fields available on both sides:**

| Field | LBNL (operational) | EIA-860 | Quality |
|---|---|---|---|
| Name | 95.7% | plant and generator name | Good for wind/large solar/gas; poor for "Lightfoot 34.5 kV II"-style POI-named and small NJ solar |
| Developer / owner | **0%** | operator name, owner file | **Not usable** |
| State, county | ~98% | 100% | Strong blocking keys |
| MW | 100% (incremental, injection basis) | Nameplate AC per generator | Moderate. Uprates and phases mean queue MW ≠ plant MW. Compare at plant level with ±15–25% tolerance. |
| Technology | 100% | prime mover / energy source | Strong |
| COD | 99.4% | operating month/year | Strong (±12 months; queue dates can be in-service or COD) |
| POI / zone | POI name 100%, kV 82%, TO zone 100% | grid voltage, transmission owner, lat/long | Useful **tie-breakers**; no direct POI join |

**Expected matching quality** (an expectation to be measured on a pilot, not a result):

| Tech | Expected high-confidence auto-match | Expected ambiguous / manual review | Main problem |
|---|---|---|---|
| Wind | ~85–90% | ≤10% | Phases (Phase 1/2) map to one EIA plant or two |
| Solar | ~60–75% | ~20–30% | Small NJ/MD projects, POI-style names, several projects per county in the same year (30% ambiguous without names) |
| Gas | ~70–80% **at plant level** | ~20% | 53% of records share a name with other `q_id`s (uprates, phases). Match request groups to plants, not individual requests. |
| Battery | ~60–70% | ~30% | Tiny, co-located units; storage added at existing plants |

Overall ambiguous rate to expect: **about 15–30% of records, concentrated in solar and gas uprates.** Matching is **feasible** with a tiered, rules-first approach:
1. Block on state + technology.
2. Score on name, county, COD window and plant-level MW.
3. Use voltage and zone as tie-breakers.

No aggressive fuzzy matching is needed. Because the revenue model is estimated on the full EIA universe (§0, point 2), unmatched queue projects reduce only the **validation** sample, not the estimation sample.

---

## 7. Energy revenue construction

**Generation grain (EIA-923):**
- Steam and combined-cycle generators report at generator level (Page 4). Even then, the CA/CT split reflects the plant's metering.
- **Solar, wind, GT/IC and batteries report only by plant × prime mover × fuel (Page 1).** PUDL notes that the generator table holds only about 39% of total MWh.
- So for solar/wind/battery, **plant × prime mover is the finest reliable grain.** For single-generator renewable plants (most solar/wind) this equals the project.
- Multi-phase plants, and plants with solar plus storage, cannot be cleanly split by generator. Allocation by capacity is an assumption and must be flagged.
- Annual EIA-923 respondents have monthly values *imputed by EIA regression* in older years. Current instructions require renewable/storage annual respondents to report months separately; the start year is **(verify)**.
- **Recommendation:** use the plant × tech-group × year grain. Do not force generator-level.

**Pricing location:**

| Level | How to assign | Expected accuracy |
|---|---|---|
| Node | EIA-860 "RTO/ISO LMP Node Designation" (generator file, 2013+) → match to PJM `pnode` names | Unknown until fill is measured. The form note may limit it to CT/CC; free-text quality varies. Expect it to be usable for a minority of renewables. **Do not assume it.** |
| Zone | LBNL `utility` (100% for matched), or EIA transmission owner / county → TO zone | High (>90% correct zone). Error = node–zone basis: typically a few $/MWh, but tens of percent for congested wind/solar in western PJM or ComEd (**verify** with node data where available) |
| Hub / RTO | Western Hub, AEP-Dayton, etc. | Robust, but loses zonal variation. Use only as a fallback or sensitivity check. |

**Methods:**
- **A (annual gen × annual average LMP):** simple, but it ignores timing. For solar it overstates revenue as solar penetration grows (midday price suppression). For wind it overstates revenue because wind is off-peak-weighted. Fallback only.
- **B (monthly gen × monthly average LMP): recommended for the beta.** It captures seasonality, and it uses only observed data.
  - Bias remaining: the **within-month hourly capture** error is uncorrected.
  - Solar, which produces at higher-priced daytime hours: likely under-stated.
  - Wind: likely over-stated.
  - Measure this bias against the LBNL solar values and the IMM Sec. 7 benchmarks.
- **C (hourly):** **infeasible at generator level** for solar, wind and battery, since there is no public hourly generation. Do not fabricate profiles.
  - Exceptions: fossil units, using hourly gross load from EPA CAMPD (a later gas refinement).
  - **Separate, later refinement (B+):** a technology × zone *capture-factor adjustment* from standardized hourly shapes (e.g. NREL SAM/WTK, or LBNL's de-biased solar profiles) × hourly zonal LMP, applied as a multiplier to Method B. Report it as a separate variant, never blended into the observed series.
- **DA vs RT:** use RT as primary (LBNL convention; most renewables settle deviations in RT) and DA as a sensitivity check.

## 8. Capacity value construction

```
est_capacity_value[p, y] = Σ_dy  MW_nameplate × accred_factor[tech, dy] × BRA_price[LDA, dy] × days_in_y∩dy
```

| Input | Public? | Source / proxy |
|---|---|---|
| BRA clearing prices by LDA and delivery year | **Yes** | BRA reports. RTO prices: 2017/18 $120.00, 2018/19 $164.77, 2019/20 $100.00, 2020/21 $76.53, 2021/22 $140.00, 2022/23 $50.00, 2023/24 $34.13, 2024/25 $28.92, 2025/26 $269.92, 2026/27 $329.17 (cap), 2027/28 $333.44 (cap), 2028/29 $325.00 (cap). LDA splits differ in many years: pull each report's LDA table; 2025/26 BGE/DOM values **(verify)**. |
| Capacity zone (LDA) | **Yes** | Zone → LDA nesting (EMAAC, SWMAAC, MAAC, rest of RTO, plus sub-LDAs) from each BRA's planning parameters. Nesting changes by year. |
| Unit accredited UCAP | **No (confidential)** | Proxy: technology-class accreditation × nameplate |
| Accreditation rules | **Yes** | ELCC class ratings 2025/26+; 2023/24–2024/25 ELCC for intermittent/limited resources; earlier class capacity factors (**verify** values from Manual 21 history); thermal: 1 − class-average EFORd |
| Whether the unit cleared or sold capacity bilaterally | **No** | Assume full accredited MW is valued; label as capacity *value* |
| Delivery-year mapping | **Yes** | June 1 – May 31; blend 5/12 and 7/12 into calendar years |

The **technology-year accreditation proxy is defensible for a beta**, provided:
- it is labelled as a proxy;
- ERIS projects are set to zero;
- the 2025/26+ price spike is treated as a structural regime break. It is a capped administrative price, not a stable expectation, and it dominates recent capacity value.

Keep capacity separate from energy in every table.

---

## 9. Technology-specific limitations

**Solar.** Generation × LMP + capacity is reasonable.
- RECs/SRECs are large in NJ, MD and PA, and omitting them understates true revenue. NJ distribution-scale projects especially rely on SRECs and net metering, not wholesale prices. Consider excluding projects under 5 MW or behind-the-meter projects.
- The ELCC collapse (14% → 7–10%) means capacity value per MW is shrinking.
- Within-month capture bias is growing with penetration.

**Wind.** Reasonable, but the PJM sample is small: about 67 matched queue records and roughly 100–150 EIA plants, mostly in IL, IN, OH, PA and WV.
- Curtailment and congestion at western nodes make zonal prices optimistic.
- RECs are around 35% of revenue in the IMM's reference wind case.
- Treat the wind results as wide-uncertainty.

**Gas.** **Gross revenue alone is not sufficient.** Gross energy revenue scales with fuel cost (high gas price → high LMP → high gross revenue, with no change in profitability), so a margin assumption applied to gross revenue is not economically meaningful. Requirements:
- **Heat rate:** observable as EIA-923 fuel MMBtu / net MWh.
- **Fuel price:** plant fuel costs are withheld for merchant plants. Use Henry Hub (have) or EIA state electric-power gas prices. The PJM regional basis (Appalachian discounts, Transco Z6 spikes) is a known error source, and the daily hub prices that would fix it are proprietary.
- Estimate `est_energy_margin` and use it, not gross revenue, in the NPV.
- Uprate rows must be aggregated to plants.
- CC vs CT need separate models: different capacity factors, prices captured and accreditation.

**Battery.** **A fundamentally different model is needed.**
- Battery revenue comes from charge/discharge spreads, capacity and ancillary services. Annual MWh × average LMP is wrong in sign and magnitude, since EIA net generation is negative.
- The PJM regulation market requires only about 525–800 MW and is already saturated (offered supply 1.2–1.8× the requirement), while about 11 GW of storage is queued. Historical regulation revenue does not generalize.
- The historical sample is 37 projects (373 MW), mostly 2012–2016 regulation units.
- Recommended future approach: an **ex-ante valuation**, not a regression. It would combine:
  - a perfect-foresight arbitrage bound on hourly zonal LMP, discounted by an assumed foresight factor;
  - plus ELCC × BRA capacity value;
  - plus small, capped AS revenue.
- Keep it out of the first beta.

**Hybrids (Solar+Battery).** Model only the solar component until the battery model exists. Flag hybrids.

## 10. Missing revenue streams

| Stream | Classification | Note |
|---|---|---|
| Ancillary services (regulation, reserves) | Publicly estimable (prices public) but **technology-specific**. Safe to omit for solar, wind and gas; material for battery | Saturated market |
| RECs / SRECs | **Important but unavailable** at project level; state REC price indices are partly proprietary | Large for NJ/MD/PA solar; about 35% for IMM's wind. Report as a known downward bias. |
| Bilateral PPAs | Important but unavailable (partly visible in EQR) | Estimate is merchant-equivalent |
| Capacity contracts / bilateral capacity | Unavailable | |
| Hedges, tolls, revenue puts | Unavailable | Change risk, not expected value. Omit. |
| Tax credits (ITC/PTC, 45Y/48E) | **Publicly estimable** from rules, but this is a cash-flow item, not market revenue | Belongs in the NPV layer. Likely the **largest delay-value channel** (placed-in-service and begin-construction deadlines under 2025 legislation, **verify** current rules). |
| Capacity Performance bonuses/penalties | Unavailable (unit-level settlement) | Safe to omit for the beta; risk for gas/battery |
| Uplift / make-whole, reactive payments | Partly estimable; small | Safe to omit |
| Storage charging cost / arbitrage | Technology-specific | Requires the battery model |
| Curtailment (economic/negative-price) | Embedded in observed generation | Captured implicitly |
| Congestion/loss vs zone | Estimable where the node is matched | Error term under the zonal proxy |

## 11. Regression target

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| `annual_market_revenue` ($) | Directly what NPV needs | Dominated by scale: MW explains most of the variance; extreme heteroskedasticity; a 500 MW CC and a 5 MW solar plant are not comparable | Reject as the regression target; recover it as predicted $/MW × MW |
| `annual_market_revenue_per_MW` ($/MW-yr) | Economically interpretable (revenue intensity); removes scale; can be zero or negative (gas margin) without problems | Right-skewed; variance scales with price level (2022 spike, 2025+ capacity) | **Preferred for gas margin**, with robust SE |
| `log(revenue_per_MW)` | Stabilizes variance across years with very different price levels; coefficients are % effects; a multiplicative structure matches revenue = CF × price × hours | Undefined at ≤ 0; retransformation bias on the way back to $ (Duan smearing) | **Preferred for solar and wind** |

Recommendation:
- **Solar/wind:** `log(est_market_rev_per_mw)`, with energy and capacity also modeled separately as a check.
- **Gas:** `est_energy_margin_per_mw` in levels.
- Estimate **by technology**, not pooled with technology dummies. The revenue mechanics differ.

## 12. First regression specification (proposal only)

Within each of solar and wind:

```
log(rev_per_MW)[p,y] = α_zone(or LDA) + β·log(MW) + Σ γ_k·1[COD-vintage bin k]
                       + δ·age + θ·log(zonal_price_index[y]) + λ·log(cap_price[LDA,y]·accred[y]) + ε
```

| Regressor | Why it affects revenue | Source | Coverage | Known at forecast time? |
|---|---|---|---|---|
| Zone / LDA fixed effect | Resource quality (irradiance, wind), basis, capacity price region | LBNL `utility` / EIA | ~100% | **Yes** (queue gives the zone) |
| log(MW) | Scale economies in siting (larger projects are sited at better resources, are transmission-connected, and have trackers); not a mechanical effect | EIA / LBNL | 100% | Yes |
| COD vintage bins | Technology improvement (trackers, taller hubs → higher CF) | EIA operating year | ~100% | Yes (planned COD) |
| Age | Degradation (~0.5%/yr solar, more for older wind) | derived | 100% | Yes (deterministic) |
| Zonal price index (annual average RT LMP) | Energy price level | PJM | 100% of years | **No, it's a scenario input.** Not leakage if forecasts are conditional on a stated price path (futures, IMM forward, flat-real). Never use realized future prices in validation. |
| Capacity price × accreditation | Capacity value | PJM | 100% | Known for delivery years already auctioned (through 2028/29); scenario beyond that |
| State | Already absorbed by zone; add only if REC policy is later modeled | | | |

**Deliberately excluded:**
- Realized CF and realized LMP for the same year. They are mechanically part of the dependent variable, which makes the model an identity.
- Developer (0% coverage).
- Queue-position variables (the guardrails keep them out).

**Gas** (margin, levels, CC and CT separately): same structure, plus spark spread (zonal LMP − heat-rate class × gas price) as the scenario price variable. Heat-rate class is derived from vintage and type, not same-year realized values.

**Validation design:**
- leave-one-year-out and rolling-origin forecasts;
- benchmark against LBNL solar values (plant-level) and IMM Sec. 7 zone values;
- report prediction intervals, not just R².

**An alternative to consider** (often better than a single revenue regression): a two-part structural decomposition:
- (a) a CF model by technology/zone/vintage/age;
- (b) a capture-ratio model (generation-weighted price / average price) by technology/zone/year;
- (c) prices as scenarios.

Revenue = (a) × (b) × price × 8,760 + capacity. Each piece is interpretable, and price scenarios enter explicitly.

## 13. NPV bridge (design only; not built)

```
predicted est_market_rev_per_MW (tech, zone, vintage | price scenario)
  × MW
  − operating costs  → annual operating cash flow
  over project life (ATB: solar/wind 30 yr, gas 30 yr, battery 15–20 yr) (verify per ATB vintage)
  discounted at a WACC (ATB real WACC by tech and financial case, or a stated assumption)
  → base NPV at planned COD
  → delayed-COD NPV (shift the cash-flow start by d quarters; re-evaluate time-varying prices,
     capacity regime and tax-credit eligibility; capex timing)
  → value loss = NPV_base − NPV_delayed, in $ and as % of NPV_base
```

**Margin assumption vs ATB costs:**
- **Solar/wind:** an ATB cost-based cash flow is **more defensible than a flat margin**. Costs are almost entirely fixed (ATB Fixed O&M $/kW-yr; VOM is about zero for PV), so cash flow = revenue − FOM × MW is transparent and sourced. The margin would be an output, not an assumption. Caveats:
  - ATB FOM is national and representative, and its coverage of land lease, property tax and insurance varies by vintage **(verify)**;
  - present it as a stated assumption with a sensitivity range.
- **Gas:** use the estimated energy margin (already net of fuel) − VOM × MWh − FOM × MW. A flat margin on gross revenue is not defensible (§9).
- **Battery:** n/a until the battery model exists.
- Keep any residual margin or cost uplift as an **explicit, labelled assumption**, and never present it as estimated.

**Relationship to the approved beta:**
- Delay and value outputs are currently **suppressed (G9)**.
- Layer 3 output stays research-only until its own approval.
- The delay inputs (COD timing distributions) should come from the validated operation-timing outputs, not from the suppressed project-level withdrawal path.

## 14. Major methodological risks

1. **The identity trap:** constructed revenue regressed on its own components. Mitigated by the regressor rules in §12.
2. **Estimated ≠ actual:** the omitted RECs, PPAs and AS bias revenue down for NJ/MD solar and wind, and up where PPA prices are below merchant prices. Labelling and the EQR validation subsample address this.
3. **Zonal proxy basis error:** large for congested renewables. Measure it where node assignment can be verified.
4. **Capacity regime break:** 2025/26+ capped prices dominate recent capacity value and are administratively set. Treat them as a scenario, not a trend.
5. **Capacity value ≠ capacity revenue:** clearing status, bilateral sales and CP penalties are unobserved.
6. **Generation attribution:** multi-phase plants, hybrids and EIA monthly imputation for annual respondents.
7. **Selection:** operating plants are survivors. Queue projects that withdrew may have had worse resource or price locations, so applying the model to active queue projects assumes similar siting.
8. **Small samples:** wind (about 100–150 plants) and battery (unusable). Gas CC and CT each have modest PJM counts.
9. **Gas fuel basis:** Henry Hub misprices PJM gas by a time-varying basis.
10. **Licensing:** PJM Data Miner terms prohibit non-member republication. Publishing LMP-derived revenue on the public site needs sign-off.
11. **Matching error** propagating into validation, mitigated by match tiers and excluding ambiguous matches.
12. **Dollar-year consistency** across ATB vintages, LMPs and BRA prices. Deflate everything to one base year.

## 15. Git and licensing rules for Layer 3

- All raw downloads go to `data/raw/` (already git-ignored) or an external folder set by environment variable: EIA zips, PUDL databases, PJM LMP pulls, EQR, CAMPD.
- Parquet and pickle outputs are already ignored.
- **Never commit** PJM Data Miner data or anything near-raw derived from it (hourly or monthly LMP series by node or zone).
- Revenue *aggregates* by technology × zone × year may be committed only after confirming the reuse position.
- EIA and PUDL aggregates may be committed, with attribution: EIA is public domain; PUDL is CC BY 4.0.
- Do not commit project-level LBNL-linked rows (project names, POIs), per the existing rule. Asset-level EIA tables are public-domain, but link tables to LBNL `q_id` stay out of Git.
- PJM API keys go in `.env`/`.Renviron` (ignored) and are never committed.
- Small hand-built reference tables (BRA prices by LDA × delivery year, ELCC class ratings, zone → LDA map) can be committed with a source URL per row, like `pjm_ia_patch.csv`.

## 16. Exact next data-building step

**Build the EIA operating-asset panel for PJM solar and wind, and measure field fill. Still no revenue regression.**

1. Download EIA-860 (2013–2025) and EIA-923 (2013–2025) into `data/raw/eia/`, or use the PUDL release instead. **This needs your approval to download.**
2. Filter to balancing authority = PJM. Build plant × tech-group × year rows for solar and wind with nameplate, COD, county, lat/long, transmission owner and net generation (Page 1). Flag partial years and multi-generator plants.
3. Report:
   - counts by technology × year;
   - fill rate of `rto_iso_lmp_node_id` by technology;
   - share of plants that can be assigned a PJM zone from transmission owner / county;
   - distribution of realized CF, checked against ATB and IMM.
4. Pilot the LBNL match for **wind (all) plus a 100-project solar sample**, rules-based only. Measure the actual auto-match and ambiguity rates against the expectations in §6.
5. In parallel: hand-build the small public reference tables (BRA by LDA × delivery year, accreditation factors by class × delivery year, zone → LDA). Request a PJM Data Miner key for zonal monthly RT LMPs. Raw LMPs stay outside Git.

The decision after step 3/4: confirm Method B at zonal pricing for solar/wind, or whether nodal pricing is attainable for enough plants to matter.

# Natural gas Phase 1: regional gas prices and historical PJM combined-cycle spark spreads

**Research only (2026-11-27).** Nothing here changes the pjm_beta_v1 engine, the Monte Carlo simulation, My Projects, Compare Projects or the Waste Estimator. No interface was built.

All price records and plant-level outputs are local and git-ignored:
- downloaded and parsed gas prices: `data/raw/gas_prices/`;
- spreads, plant-month tables and validation: `research/financial_layer/outputs/gas/`.

The tables in this report are zone × period averages.

**What the numbers mean.** Every spread below is a **dispatch opportunity** at a zonal day-ahead price. It is not observed plant operation, realized revenue or settled margin. "Potential generation" assumes 1 MW is available in every hour with a positive net spread: no outages, start costs, minimum run times or ramps. It is an upper bound.

## How to reproduce

Run from `research/financial_layer/`:

| Command | What it does |
|---|---|
| `py -m gas_spread download` | Fetches the public EIA files listed in `gas_spread/config.py` and writes `source/manifest.json` (URL, bytes, sha256) |
| `py -m gas_spread all` | Parses prices, builds spreads, plant validation, summary tables and validation checks |
| `py -m pytest tests/test_gas_spread.py -q` | 14 unit tests on synthetic data |

- **Inputs reused, not downloaded again:**
  - validated hourly zonal DA LMP, 2013–2025, through `pjm_pricing.PriceStore`;
  - `pricing_zones_v1`;
  - EIA-923 workbooks in `data/raw/eia/923`;
  - `outputs/gas_cc_estimation_sample_v1.parquet` from `07_estimation_samples.py`.
- **Extra dependency:** `xlrd` (reads EIA's `.xls` files).
- **Reproducibility:** two full runs gave byte-identical outputs.

## 1. Gas-price datasets acquired

| Dataset | Publisher / origin | Frequency | Coverage obtained | Licensing / use |
|---|---|---|---|---|
| ICE next-day gas, **TETCO-M3**, **Chicago Citygates**, Henry | EIA *Wholesale Electricity and Natural Gas Market Data* (ICE data republished with permission) | Daily trading days, with explicit delivery windows | First gas day 2014-03-18, last 2017-12-31 | Third-party (ICE) data. Cite and keep local; do not redistribute records |
| Henry Hub spot (RNGWHHD) | EIA (from a third-party price reporter) | Daily trading days | 1997–2026, used for 2013–2025 | Treat like ICE: cite, keep local |
| Price of gas delivered to electric power consumers, by state (N3045xx3) | EIA (EIA-923 survey) | Monthly | 2013–2025, 14 PJM states. Many months withheld ("W") | EIA survey data, public. Cite EIA |
| City-gate price, by state (N3050xx3) | EIA | Monthly | 2013–2025, almost complete | Public. Used only for a labelled, modeled gap-fill |
| EIA-923 Page 5 fuel receipts (gas) | EIA (already local) | Monthly, plant level | 2013–2025 | Public. Gives heat content for every plant; **cost only for regulated plants** |

**Not available publicly:**
- **Dominion South, other Appalachian hubs (TETCO M2, Columbia TCO), Transco Z5/Z6:** no free daily history for 2013–2025. NGI, Platts and ICE sell them.
- **TETCO-M3 and Chicago after 2017:** EIA's 2018–2025 ICE files contain **only electricity hubs**. That was checked file by file; the files are kept in `source/` as evidence.
- **Before March 2014:** no regional hub data at all.

Third-party sites offering "regional prices" were rejected:
- one computes prices from typical basis differentials;
- another has implausible values.

## 2. Coverage and missing periods

**State delivered price: published months out of 156 (2013–2025)**

| State | Months | Withheld (main gaps) |
|---|---|---|
| NJ, PA, TN | 156 | none |
| MI | 150 | 2025 Mar–Jun |
| OH | 147 | 2013 |
| MD | 138 | scattered 2013–2021 |
| VA | 112 | 2014–2017 |
| IL | 108 | scattered 2013–2020 |
| WV | 97 | 2018–2021 |
| IN | 87 | 2013–2017 |
| NC | 80 | 2013–2017 |
| KY | 46 | 2013–2021; all of 2025 |
| DE | 2 | almost entirely withheld |
| DC | 0 | no gas-fired power plants reported |

**What this means for zones** (state-delivered basis, zone-years where every hour has a gas price):

| Coverage | Zones |
|---|---|
| All 13 years | AECO, APS, DUQ, JCPL, METED, PECO, PENELEC, PPL, PSEG, RECO |
| 10–11 years | AEP, ATSI, DAY, DEOK |
| 6–8 years | BGE, PEPCO, DOM, OVEC |
| 3–4 years | COMED, EKPC |
| None | **DPL (no supported year)** |

- **Multi-state zones** (weights below) drop a withheld state and renormalise only if the published states still carry at least 75% of the zone's weight. That case is flagged; otherwise the zone-month is missing.
- **Gaps are never zero-filled and never filled with Henry Hub.**
- **Optional modeled fill (separate column).** A withheld month can be filled with the state's city-gate price × that state's median ratio of delivered to city-gate price. The ratio needs at least 24 overlapping months.
  - Leave-one-year-out error: MAE $1.02/MMBtu, median absolute error 21%.
  - This is too imprecise for primary results. It appears only in `summary_state_delivered_filled_*`.
  - DE has no ratio, so **DPL stays unsupported** on both delivered bases.
- **LMP coverage:** complete for every zone-year except EKPC 2013 (from June) and OVEC (from December 2018). These are real start dates, documented in `pricing_zones_v1`.

## 3. Gas-hub-to-PJM-zone mapping (`gas_spread/reference/gas_zone_map_v1.csv`)

There are three price bases. They are reported separately and never mixed.

1. **State delivered (primary, 2013–2025).**
   - The zone price is a weighted average of state prices. The weights are the zone's sample CC capacity by state, fixed over time.
   - AEP: OH 69%, IN 19%, MI 11%. ATSI: OH 79%, PA 21%. DOM: VA 98%, NC 2%. All other zones with CC plants are single-state.
   - Zones without sample CC plants use one documented state: BGE MD, DAY OH, EKPC KY, OVEC OH, RECO NJ.
2. **Regional hub (sensitivity, 2014-03-18 to 2017-12-31).** Assigned only where the hub fits the zone.

   | Hub | Fit | Zones |
   |---|---|---|
   | Chicago Citygates | assigned | COMED |
   | TETCO-M3 | assigned | AECO, DPL, JCPL, PECO, PSEG, RECO |
   | TETCO-M3 | with caveat | BGE, PEPCO, METED, PPL (also served by Transco Z5 or Appalachian supply priced below M3) |
   | none public | — | AEP, APS, ATSI, DAY, DEOK, DOM, DUQ, EKPC, OVEC, PENELEC |

   DOM was deliberately **not** given TETCO-M3.
3. **Henry Hub (national reference only).** Applied to every zone, always labelled national. It is never a regional value.

**How a gas price is applied to each hour:**
- **Daily prices** apply over their gas day (10:00–10:00 EPT).
  - ICE rows use their published delivery window; a weekend package covers Saturday to Monday.
  - EIA Henry Hub is dated by **trade date**: it matches ICE trade dates to within 3¢ on average (correlation 0.998). It therefore flows from the following day until the next trade.
- **Monthly prices** apply over the calendar month.
- No price is described as an hourly gas observation.

## 4. Heat-rate assumptions

- **Source:** EIA-923 annual heat rate = electric-generation fuel ÷ NG net generation for NG prime movers. Taken from the frozen CC sample in step 07.
  - 81 plants; 622 plant-years are heat-rate eligible (71 plants).
  - Excluded plant-years: CHP fuel allocation (105), mixed fuel (17), implausible for class (7).
  - Plant-year percentiles p10 / p50 / p90: 6.63 / 7.16 / 8.87 MMBtu/MWh.
  - Median by vintage: 2018+ 6.66; 2011–17 6.99; 2001–10 7.19; 1991–2000 8.63.
- **Zone-year heat rate:** fuel-weighted (Σ fuel ÷ Σ generation) when a zone-year has at least 2 eligible plants. Otherwise the PJM-wide value for that year (124 of 273 zone-years, flagged).
  - PJM median fell from 7.47 (2013) to 6.96 (2025) as newer plants entered.
- **This is an operating average.** It includes starts and part-load hours, so it is above full-load efficiency and understates the margin of a unit running flat out.
- **Reference case:** a fixed 6.5 MMBtu/MWh (an efficient modern CC at full load; an assumption).
- **Variable O&M:** assumed $3.00/MWh nominal, with sensitivities at $2 and $5. **CO2 cost (RGGI) is not included.**

## 5. Spark-spread results

Definitions:
- fuel cost = gas × heat rate;
- spark spread = LMP − fuel cost;
- net spread = spark spread − VOM;
- "net-positive hours" = hours with net spread > 0;
- margin = Σ positive net spread, in $/kW-yr, as an upper bound.

**Basis for all tables:** state-delivered gas, zone heat rate, $3 VOM, and only zone-years with a gas price for every hour (published months only).

**PJM medians across zones**

| Period | DA LMP $/MWh | Gas $/MMBtu | Heat rate | Mean spark $/MWh | Spark p10 / p90 | Net-positive share | Potential MWh per MW | Margin $/kW-yr |
|---|---|---|---|---|---|---|---|---|
| 2013–15 | 41.1 | 3.93 | 7.38 | 11.9 | −4.3 / 28.1 | 0.70 | 6,150 | 109 |
| 2016–19 | 29.2 | 2.66 | 7.14 | 10.2 | −0.9 / 23.0 | 0.72 | 6,270 | 73 |
| 2020–22 | 43.0 | 3.87 | 7.00 | 15.5 | −1.8 / 37.5 | 0.77 | 6,710 | 128 |
| 2023–25 | 35.0 | 2.65 | 6.95 | 16.3 | −0.1 / 35.4 | 0.83 | 7,270 | 126 |

**By year:** the margin ranged from **$43/kW (2020)** to **$214/kW (2022**, when gas averaged $6.08 and DA LMP $69). In 2025 it was $168/kW.

**Sensitivities (median zone-year):**
- VOM $2 / $3 / $5: margin $100 / $93 / $82 per kW; net-positive share 0.80 / 0.76 / 0.67.
- 6.5 heat rate: net-positive share 0.81–0.86 and margin $83–137/kW, depending on period.

## 6. Regional and historical differences

**Margin ($/kW-yr) and net-positive share by zone, start vs end of the period**

| Zone | 2013–15 margin | 2023–25 margin | 2013–15 share | 2023–25 share |
|---|---|---|---|---|
| PENELEC | 101 | 158 | 0.73 | 0.93 |
| APS | 104 | 157 | 0.74 | 0.91 |
| DAY | 114 | 144 | 0.93 | 0.90 |
| ATSI | 113 | 141 | 0.91 | 0.91 |
| DUQ | 78 | 137 | 0.65 | 0.88 |
| DEOK | 109 | 135 | 0.93 | 0.88 |
| AEP | – | 129 | – | 0.85 |
| BGE | – | 175 | – | 0.78 |
| DOM | – | 168 | – | 0.74 |
| PEPCO | – | 155 | – | 0.75 |
| METED | 110 | 118 | 0.70 | 0.84 |
| RECO | 123 | 115 | 0.70 | 0.85 |
| PPL | 106 | 100 | 0.68 | 0.82 |
| PECO | 112 | 91 | 0.71 | 0.76 |
| AECO | 109 | 91 | 0.64 | 0.77 |
| COMED | – | 88 | – | 0.65 |
| JCPL | 107 | 87 | 0.62 | 0.76 |
| PSEG | 96 | 87 | 0.55 | 0.76 |

"–" means no complete delivered-price year in that period. DPL, EKPC and OVEC are covered in the per-period CSVs; they have only a few full years.

- **Western and Appalachian zones** (PENELEC, APS, ATSI, DAY, DEOK, DUQ) have the most profitable hours: about 90% of hours in 2023–25. Their delivered gas is cheap (PA median $2.47, OH $2.73 per MMBtu over 2013–2025).
- **Eastern MAAC zones** (PSEG, JCPL, AECO, PECO) have the fewest profitable hours, and their margins **fell** from 2013–15. They pay more for delivered gas (NJ $2.71) and see lower LMPs.
- **BGE, PEPCO and DOM** combine high LMPs with recent margins of $155–175/kW. Their delivered gas costs more (MD $3.33, VA $3.42).
- **Over time:** profitable-hour shares rose almost everywhere, from a 0.70 median to 0.83. Two drivers: the fleet heat rate fell by about 0.5 MMBtu/MWh, and LMPs held up relative to gas after 2022.

**Gas basis matters, 2015–17** (zone heat rate):

| Zone group | Gas basis | Mean gas $/MMBtu | Net-positive share | Margin $/kW |
|---|---|---|---|---|
| TETCO-M3 zones | TETCO-M3 daily | 2.24 | 0.83–0.94 | 83–166 |
| TETCO-M3 zones | State delivered | 2.36–3.41 | 0.62–0.78 | 70–89 |
| COMED | Chicago Citygates daily | 2.70 | 0.64 | 50 |
| COMED | Henry Hub | 2.71 | 0.63 | 51 |

- Delivered prices sit above the hub: by $0.16 (PA), $0.50 (NJ) and $1.45 (MD) on average.
- Hub and delivered prices move together: correlation 0.95–0.99 for TETCO-M3 vs NJ/PA and Chicago vs IL.
- Henry Hub correlates poorly with eastern delivered prices (about 0.55). It is a poor regional proxy.

**Gas-price frequency matters, but less** (same hub, daily vs monthly mean of the same daily prices):
- Daily prices give **3–4 points more** profitable hours but **about 5% less** margin, because high-gas days coincide with high-LMP days.

## 7. Economic validity and key limitations

**Opportunity vs observed operation:**
- **Zone-year level:** potential capacity factor averages **0.74** against an observed **0.54** for sample CC plants. Correlation across zone-years: 0.32.
- **Plant level** (own heat rate, own state's delivered gas, zone LMP; 520 plant-years with full gas coverage):
  - potential CF 0.70 vs observed CF 0.56;
  - **annual correlation 0.78**;
  - 17% of plant-years run *more* than the opportunity count suggests (contracts, cheaper-than-state gas, real-time or ancillary revenue, must-run).
- **Within a year** (5,564 plant-months from monthly EIA-923 respondents): pooled correlation 0.27, but **0.02 within plant-year**.
  - Shoulder months (April, October) show the most opportunity (0.82–0.87) but the least observed output (0.52–0.56). That is planned maintenance.
  - Winter shows low opportunity (monthly gas includes cold-snap spikes) while plants keep running.

| Issue | Effect on the opportunity measure | Handling now |
|---|---|---|
| Heat-rate variation | Annual average includes starts and part load. Plant spread p10–p90 of 6.6–8.9 is wide | Zone-year fuel-weighted value; 6.5 reference case. No part-load curve |
| Regional gas basis | Eastern delivered gas costs $0.2–1.5 more than TETCO-M3; Henry Hub is wrong for the East | State delivered primary; hub only where it fits; Henry labelled national |
| Withheld state prices | DPL unsupported; COMED, EKPC, DOM, BGE, PEPCO partial | Published months only; filled variant kept separate |
| Outages and availability | Counts every hour as available, so opportunity is overstated (0.74 vs 0.54) | Not modeled. Needs an outage or maintenance profile |
| Start-up / shutdown and minimum run | Short positive windows counted as dispatch | Not modeled |
| Part-load efficiency | Ignored (one heat rate per year) | Not modeled |
| Day-ahead vs real-time | DA zonal only. RT spikes and RT/DA differences ignored | Not modeled |
| Capacity market (RPM) | Not in the spread. It is a separate, often large revenue stream | Not included. `reference/pjm_bra_prices.csv` exists for Phase 2, with accreditation still needed |
| CO2 (RGGI: DE, MD, NJ from 2020, VA 2021–23) | Overstates net spread by roughly a few $/MWh in those zones | Not included; documented |
| Zonal vs nodal LMP | Congestion at the plant's node ignored | Zonal proxy (as in the solar work) |
| Gas transport and contracts | State delivered price is an average; firm transport and hedges differ by plant | 11 regulated sample plants with published costs: median gap to state price $0.28/MMBtu. VA plants pay $0.89 more on average |

**Is EIA-923 enough for an initial validation?**
- **Annual data: yes.** It ranks plants and years well (annual correlation 0.78).
- **Monthly data: no.** It cannot validate dispatch within the year, because maintenance seasonality dominates.
- **Targeted EPA CAMPD hourly unit data would materially improve validation.** It reports gross load and heat input every hour for each unit, which gives:
  - observed hourly dispatch to compare against spread hours;
  - start counts;
  - part-load heat-rate curves;
  - outage identification.

  Recommended scope: about 15–20 of the 71 heat-rate-eligible CC plants, 2019–2025. CAMPD needs a free api.data.gov key. Nothing was downloaded.

## 8. Recommended next step: a combined-cycle dispatch model

1. **Simplified unit-commitment dispatch per zone.**
   - Hourly DA LMP; daily gas at the relevant basis; part-load heat-rate curve; minimum run and down times; start cost (fuel + $/start).
   - Solved as a daily self-schedule.
   - Report dispatch hours and margin alongside the Phase 1 opportunity upper bound, so the gap is visible.
2. **Calibrate against CAMPD hourly data for a targeted plant set.** Use it to estimate start costs, minimum run, part-load curves and seasonal maintenance windows.
   - Validate on held-out plant-years, using annual EIA-923 generation as a second check.
3. **Availability.** A planned-outage season (spring and fall) plus a forced-outage rate, estimated from CAMPD zero-output spells. No assumed constant.
4. **Add revenue and cost streams separately, each labelled:**
   - RPM capacity revenue (BRA by LDA × accreditation);
   - RGGI CO2 cost for the years and states it applies to;
   - real-time vs day-ahead as a sensitivity.
5. **Gas data decision.**
   - Public data cannot supply daily Appalachian or Transco prices after 2017. The DOM, western-zone and DPL results depend on monthly state data.
   - If daily regional basis matters for the product, budget for a licensed hub history (Dominion South, Transco Z5/Z6, TETCO M2/M3, Chicago). Otherwise keep the monthly delivered basis and label it.

**Outputs** (all git-ignored, under `outputs/gas/`):

| File | Contents |
|---|---|
| `spark_zone_year_v1.parquet` | Zone-year spreads by gas basis and heat-rate case |
| `spark_zone_month_v1.parquet` | Zone-month spreads |
| `heat_rate_zone_year_v1.parquet` | Zone-year heat rates |
| `plant_month_opportunity_v1.parquet` | Plant level |
| `summary_*.csv` | Zone × period tables |
| `validation_v1.json` | Validation checks (overall: pass, with the warnings above) |

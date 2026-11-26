# pjm_pricing: PJM pricing zones, price access and the EIA × PJM research panel

**Research only.** Nothing here changes the `pjm_beta_v1` engine, `model/pjmq`, the Monte Carlo simulation or any fitted coefficient.
- No revenue regression has been fitted.
- No column is plant revenue.
- PJM-derived row-level files stay git-ignored under `data/raw/pjm_lmp/` and `research/financial_layer/outputs/`.

## Two locations, kept apart

| Field | Meaning | Used by | Values |
|---|---|---|---|
| `zone` (queue zone) | The LBNL "utility" label of the transmission owner, used by the pjm_beta_v1 **support check** (location: in, limited or out of support). It is not a model covariate | Forecast, comparison, simulation (unchanged) | 29 labels such as `Dominion`, `ComEd`, `AEC`, `ODEC` |
| `pricing_pnode_id` (pricing zone) | The official PJM transmission-zone aggregate pricing node | Historical financial prices only | The 21 IDs in `reference/pricing_zones_v1.csv` |

How `pricing_pnode_id` is kept out of the engine:
- **Web:** `toPayload` in `web/src/app/compare/projectModel.ts` builds the engine request from an explicit field list that leaves out `pricing_pnode_id`. Because the comparison staleness check and the Simulation panel key are built from that payload, changing a pricing zone can't mark a comparison stale or re-seed a simulation.
- **Engine:** it would ignore the field even if it were sent. A test passes it explicitly and checks the outputs are byte-identical.

## Canonical lookup (`reference/pricing_zones_v1.csv`)

`py -m pjm_pricing.build_lookup` (run from `research/financial_layer/`) rebuilds this file, the crosswalk and the web copy `web/src/app/compare/pricingZones.ts`.

- **Columns:**
  - identity: `canonical_zone_id` (the PJM zone code, e.g. `DOM`), `display_name`, `utility_name`;
  - the PJM node: `pricing_pnode_id`, `pjm_pnode_name`, `pjm_pnode_type`, `pjm_pnode_subtype`;
  - coverage: `price_coverage_start`, `price_coverage_end`, `validated_hours_in_window`, `first_price_day`;
  - provenance: `source`, `lookup_version`, `known_limitations`.
- **Where the IDs and names come from:** `../lmp_ingest/reference/pnode_lookup_v1.csv`, which is official PJM data verified live. PJM-RTO and MID-ATL/APS are excluded because they are system or regional aggregates.
- **Coverage:** taken from the validated hourly files. Every zone runs 2013-01-01 to 2025-12-31, except EKPC (from 2013-06-01) and OVEC (from 2018-12-01). Those two gaps are real historical limits, not failures.
- **Utility names** are descriptive: the transmission-owner operating companies in `../02_zone_assignment.py`. The PJM pnode name is the identifier.

## Queue-zone crosswalk (`reference/queue_zone_crosswalk_v1.csv`)

- **`exact_alias` (21 labels):** the same transmission zone under LBNL spelling. Each maps one-to-one, for example `Dominion→DOM`, `ComEd→COMED`, `AEC→AECO`, `DL→DUQ`, `ME→METED` and `Dayton→DAY`.
- **`confirm_required` (8 labels):** `Duke`, `UGI`, `ODEC`, `SMECO`, `AMPT`, `Essential Power`, `ITCI` and `RE`. None of them is a PJM pricing zone, or the label is not documented, so they are never mapped automatically. `research_candidate` shows what `02_zone_assignment.py` uses as county evidence, for transparency only.

How the form uses it:
- **Hypothetical projects:** the developer picks the pricing zone from a searchable list. When the queue zone is an exact alias, the form offers a one-click "use …" suggestion but never fills it in on its own. Nothing is inferred from state or county.
- **Existing PJM records:** they keep their source queue zone. An exact alias gives the pricing zone (provenance `queue_zone_crosswalk`); anything else shows "confirm a pricing zone" with an inline picker.
- **Missing or unconfirmed pricing zone:** this blocks only financial analysis. The queue forecast always runs.

## Price access (`prices.py`, read-only, no API calls)

```python
from pjm_pricing.prices import PriceStore
s = PriceStore()
s.hourly(34964545, "2020-01-01", "2020-12-31")   # validated hourly rows, UTC key, EPT kept
s.monthly(34964545, 2020, 3)                       # monthly zonal statistics (observed/expected hours)
s.annual(34964545, 2020)                           # annual: avg, median, std, negative share, coverage_status
s.coverage(34964545); s.provenance(34964545)
s.system_benchmark_annual()                        # PJM-RTO, labelled "system_benchmark_not_a_zone"
```

| Situation | What happens |
|---|---|
| `pricing_pnode_id` missing, malformed, or not one of the 21 zones (including PJM-RTO, MID-ATL/APS and hubs) | `PricingZoneError` |
| Hourly request outside validated coverage | `CoverageError` |
| Annual or monthly period with no overlap | `CoverageError` |
| Partly covered year (EKPC 2013) | Returned with `coverage_status = complete_since_location_began` |

PJM-RTO is never substituted for a missing zone.

## EIA × PJM matching (`../06_eia_pjm_match.py`)

| Run from `research/financial_layer/` | Purpose |
|---|---|
| `py 06_eia_pjm_match.py gas923` | One-time read of the EIA-923 natural-gas rows, 2013–2025 |
| `py 06_eia_pjm_match.py build` | Zone assignment, matched panel and `outputs/06_match_summary.txt` |

Location fields available in EIA-860:
- State, county, latitude/longitude and balancing authority.
- Transmission/distribution system owner (name and ID).
- The generator-level `RTO/ISO LMP Node Designation` (blank for 84–92% of solar/wind plant-years).
- The FERC location field.

Assignment evidence, with no zone ever taken from the state alone:

| Evidence | Confidence |
|---|---|
| **M1:** the LMP-node field names a PJM zone | high |
| **M2:** the transmission owner is a PJM transmission-owner operating company, consistent across all years. Plus M3 agreement | high |
| M2 alone | medium |
| **M3:** single-zone county (≥ 95% of ≥ 3 PJM queue records) alone | low_provisional (excluded from the panel) |
| Conflicting evidence, a non-PJM owner, or a multi-zone county | unassigned (no zone; any earlier candidate kept only as `zone_candidate_unconfirmed`) |

Solar and wind reuse `outputs/zone_assignment.parquet` (from script 02, built with the full LBNL file). Gas is new: plants whose operable generators are NG-fueled CT/CA/CS/GT/ST/IC units with BA = PJM. Its county evidence comes from the pjm_beta_v1 records snapshot, because the LBNL workbook is not on this machine.

Match rates over plant × technology × year rows, 2013–2025 ("defensible" means high or medium):

| Technology | Plant-years | High | Medium | Defensible (plant-years / MW-years) | Provisional (county only) | Unassigned |
|---|---|---|---|---|---|---|
| Solar | 7,602 | 46.1% | 40.5% | **86.6% / 90.3%** | 7.2% (76 plants) | 6.2% (128 plants: 84 review, 44 ambiguous) |
| Wind (onshore) | 1,229 | 60.9% | 25.2% | **86.2% / 90.3%** | 5.5% (6 plants) | 8.4% (10 plants) |
| Gas | 3,557 | 43.2% | 42.6% | **85.8% / 93.6%** | 6.9% (25 plants) | 7.3% (25 plants: 8 review, 17 ambiguous) |

### Matched panel (`outputs/eia_pjm_matched_panel_v1.parquet`)

The panel has one row per plant × tech × year, high or medium confidence only, 2013–2025.

| Tech | Plant-years | Plants | Zones | 923 generation present | Months reported, not imputed (M/AM respondent) | Median MW |
|---|---|---|---|---|---|---|
| Solar | 6,582 | 1,056 | 18 | 89.8% | 43.8% | 2.6 |
| Wind | 1,059 | 101 | 10 | 94.1% | 62.9% | 80 |
| Gas | 3,053 | 299 | 18 | 98.1% | 51.9% | 157 |

- **Price coverage:** every matched row is `complete`. No matched plant sits in EKPC, OVEC or RECO.
- **Column groups:**
  - `plant_*`: EIA-860 characteristics;
  - `gen_*`: EIA-923 observations, including `gen_monthly_observed`;
  - `price_*`: PJM DA zonal statistics with `price_basis`;
  - `match_*`: zone provenance and confidence.
- **Gas generation** sums only the NG-fuel EIA-923 rows of NG prime movers. Co-fired generation from other fuels is not included.

## Captured-price feasibility (assessment only, nothing implemented)

**What the existing data supports:**
- **EIA-923 is monthly at best.** For "A" (annual) respondents, the monthly values are EIA-imputed: 55% of solar, 36% of wind and 46% of gas matched rows. Monthly-weighted prices are defensible only on M/AM rows. Within-month timing (daylight hours, night wind, peaker dispatch) is invisible in EIA data.
- **PJM hourly zonal LMPs exist** (validated, 2013–2025). So the price side of captured prices is ready. The quantity side is missing.

**Public PJM shape sources** (checked live 2026-11-26 through the Data Miner API metadata):

| Feed | Contents | Hourly since | Limitation |
|---|---|---|---|
| `solar_gen` | Solar generation by PJM area | 2019 | Area level, not zone. Front-of-meter only. Includes an "Other" area |
| `wind_gen` | Wind generation by PJM area | 2011 | Area level, not zone |
| `gen_by_fuel` | Generation by fuel type, systemwide | 2016 | No location |

These give technology-wide shape factors (a regional captured-price ratio). They don't give plant-specific shapes.

**Candidate external sources** (not verified here; each needs its own provenance and licence check before use):
- **Gas:** EPA CAMPD (CEMS) hourly unit gross load. This would give plant-specific hourly dispatch for most units of 25 MW or more, so captured prices from actual dispatch. It is the strongest option of the three technologies.
- **Solar:** NREL NSRDB irradiance with a PV model (e.g. PVWatts), by plant latitude/longitude and the EIA-860 tracking fields.
- **Wind:** reanalysis wind speeds (ERA5 or the NREL WIND Toolkit) with a power curve.
- Solar and wind profiles would be modelled shapes, so they must be labelled as estimates and validated against the EIA-923 monthly totals on M/AM rows.

**Verdict:**

| Technology | Captured price feasible? | Basis |
|---|---|---|
| Solar | Not plant-level from current data | Regional shape ratio feasible from 2019 (PJM `solar_gen`). Plant-level needs NSRDB modelling |
| Wind | Not plant-level from current data | Regional shape ratio feasible from 2011 (PJM `wind_gen`). Plant-level needs reanalysis modelling |
| Gas | Not from current data | Feasible with CEMS hourly load. An annual average LMP is especially misleading for dispatchable plants |

## Regression readiness (no fitting done)

- **Solar:** ready for descriptive work, generation per MW against the zonal price level, with zone and year fixed effects across 18 zones. The BUILD_01 sample rules still apply: at least 5 MW (median plant is 2.6 MW), full years only, a low-CF screen, and M/AM-only rows for monthly work. Not ready for a revenue regression until captured prices exist.
- **Wind:** usable but thin: 101 plants in 10 zones, so zone fixed effects are weakly identified. The same captured-price gap applies.
- **Gas:** characteristics, zones and generation are ready, but price and generation are jointly determined (dispatch), so a revenue regression needs a dispatch or hourly approach (CEMS) first.

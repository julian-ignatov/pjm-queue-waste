# Layer 3, build 1: PJM solar and wind operating-project panel

**Status:** research only.
- No production files changed; G9 still in force.
- No PJM LMP data has been downloaded yet: the API needs a key, see §6.
- Raw EIA files are in `data/raw/eia/` (git-ignored). Row-level outputs are in `research/financial_layer/outputs/` (git-ignored by its own `.gitignore`).

This report contains EIA-derived and LBNL-derived **aggregates only**: no project names, no LMP values.

**Date:** 2026-11-20

| Script | Does |
|---|---|
| `01_build_eia_panel.py` | EIA-860 + EIA-923 → plant × technology × year panel (transformations T1–T11, logged in `outputs/01_build_log.txt`) |
| `02_zone_assignment.py` | PJM transmission-zone assignment (methods M1–M3) |
| `03_pilot_match.py` | LBNL ↔ EIA pilot match |
| `04_energy_revenue_prototype.py` | Zonal RT LMP fetch + revenue prototype + annual-vs-monthly test. **Ready, not run (needs `PJM_API_KEY`)** |
| `05_regression_readiness.py` | Sample, distribution and fixed-effect variance diagnostics |
| `reference/` | Verified BRA prices, accreditation factors and sources (public PJM documents) |

Source: original EIA workbooks, 2013–2025 (2025 = final release). PUDL was not used, so every column traces directly to an EIA-860 or EIA-923 field name (see `TRANSFORMS` in script 01).

---

## Decision

**The solar/wind panel is clean enough to start estimating, under conditions. It is not yet a revenue regression.**

| | Solar | Wind |
|---|---|---|
| Ready to estimate the **quantity side** (log generation/MW)? | **Yes**: 362 plants ≥ 5 MW, 2,196 clean plant-years, 18 zones | **Yes, with small-sample caveats**: 87 plants ≥ 5 MW, 901 plant-years, 7 zones |
| Ready to estimate **log(estimated market revenue/MW)**? | **No**: needs zonal LMPs (blocked on the API key) and outlier rules | **No**: same |
| Capacity value usable? | Partly: verified 2016/17–2028/29 except DOM before 2025/26 (FRR) and missing LDA rows in 2012/13, 2013/14 and 2015/16 | Same |

Three conditions before the first fit:
1. **Get zonal LMPs** (§6).
2. **Fix the sample rules:** ≥ 5 MW; full years only; robust low-CF outlier screen; drop "review"-class zones.
3. **Restrict the monthly method to observed months.** Most 2013–2022 monthly generation for solar and much for wind is **EIA-imputed**, not reported (§7).

---

## 1. Solar plant-year panel

| Item | Value |
|---|---|
| Plant-years / unique plants | 7,602 / 1,260 (BA = PJM, prime mover PV) |
| Years | 2013–2025. Rows grow from 150 (2013) to 1,244 (2025) |
| MW (latest year per plant) | Median 2.5; p90 20; max 577. Total 18.1 GW. **811 plants < 5 MW**, 269 at 5–20, 124 at 20–100, 56 ≥ 100 |
| States | NJ 348, IL 223, MD 192, VA 141, NC 116, OH 76, PA 75, other 89 |
| Generation completeness | ok 89.7%; partial months 6.6%; non-positive annual 2.0%; no EIA-923 row 1.8% |
| EIA-923 respondent frequency | Annual 54%, annual-with-monthly-detail ("AM", 2023+) 36%, monthly 9%, missing 2% |
| Partial years (first year / MW change) | 12.9% |
| Realized CF, full-year rows (n = 6,451) | p5 0.089, median 0.173, p95 0.237. Flagged: 305 implausibly low (< 3%), 29 high (> 35%) |
| Missing state / county | 0% / 0% |
| Plants with other technologies on site | 20 (battery 9, "other" 8, solar + wind + battery 1) |
| Plants with > 10% MW change between years | 56 (66 plant-years) |

## 2. Wind plant-year panel

| Item | Value |
|---|---|
| Plant-years / unique plants | 1,229 / 117 (prime mover WT; offshore WS excluded) |
| Years | 2013–2025, 69 → 113 plants |
| MW | Median 80; p90 210; max 588. Total 11.7 GW. 20 plants < 5 MW, 7 at 5–20, 37 at 20–100, 53 ≥ 100 |
| States | IL 33, PA 28, OH 23, IN 14, WV 8, MD 6, other 5 |
| Generation completeness | ok 94.3%; partial months 3.1%; non-positive 1.5%; no EIA-923 row 1.1% |
| Respondent frequency | Monthly 51%, annual 36%, AM 12% |
| Partial years | 4.6% |
| Realized CF (n = 1,143) | p5 0.133, median 0.293, p95 0.394. 20 implausibly low |
| Missing state / county | 0% / 0% |
| Multi-technology plants | 4 (wind + battery) |
| > 10% MW change | 3 plants |
| Transmission/distribution owner name changed across years | 23% of plants. Mostly renamings (e.g. FirstEnergy subsidiaries); zone unchanged in all but the "review" cases |

## 3. Zone assignment

Methods, in priority order. No zone was invented, and no manual lookups were made.

- **M1:** the EIA-860 node field names a PJM zone.
- **M2:** the EIA-860 transmission/distribution owner is a PJM transmission-owner operating company. PJM zones are transmission-owner territories; the 21-zone map is in the script.
- **M3:** county → zone from LBNL PJM queue records, counted single-zone at ≥ 95% of ≥ 3 records.

| | Solar plants (MW share) | Wind plants (MW share) |
|---|---|---|
| auto: M1 direct node field | 3 (0.2%) | 0 |
| auto: M2 transmission owner | 1,053 (87.9% of MW) | 101 (90.8%) |
| auto: M3 county fallback | 76 (3.1%) | 6 (0.9%) |
| **Assigned automatically** | **89.8% of plants / 91.2% of MW** | **91.4% / 91.7%** |
| **Ambiguous** (county spans zones, no transmission owner) | 3.5% / 2.8% | 2.6% / 0.8% |
| **Review** | 6.7% / 6.0% | 6.0% / 7.4% |
| M2 vs M3 agreement where both exist | 94.4% (n = 646) | 94.6% (n = 74) |

**Review reasons:**
- **Solar:**
  - 48 plants list a **non-PJM transmission owner**, mostly Ameren Illinois, despite BA = PJM. This is a possible BA mislabel; the plants may be in MISO.
  - 36 plants have a transmission-owner zone that **conflicts** with a single-zone county.
- **Wind:** 3 non-PJM owners and 4 conflicts.

**Ambiguous counties** sit on zone borders: AEP|ATSI, AEP|DAY, AEP|DOM, APS|DOM, METED|PENELEC.

**Expected accuracy:**
- M2 is a documented operating-company mapping; disagreement with independent queue-county evidence is about 5%.
- Plants connected to co-ops or municipal utilities (Choptank, ODEC, SMECO, Vineland, Richmond IN, etc.) fall to M3.

## 4. Pricing-node field (EIA-860 "RTO/ISO LMP Node Designation", 2013+)

| | Solar | Wind |
|---|---|---|
| Plant-years with any node value | 7.6% (1% in 2013, peaking around 10% in 2018–20) | 13.8% |
| Value types (share of all node entries) | blank 92.4%; numeric pnode ID 3.3%; bus name ("… 34 KV") 2.9%; zone name 0.5%; other text 0.9% | blank 83.7%; bus name 7.1%; pnode ID + bus 3.8%; "PJM" only 3.8%; other 1.6% |

**Not usable as the primary pricing location.** About 7% of solar and 11% of wind plant-years carry a resolvable node (an ID or bus name). Turning those into a pricing location needs PJM's pnode list, which also needs the API key. Node pricing can only be a sensitivity check on a small subset. **Zone pricing is the beta default.**

## 5. LBNL ↔ EIA pilot match

Pilot covers:
- all 105 operational PJM wind records;
- 100 operational solar records, random seed 20261120.

Candidates are EIA solar/wind generators in the same state, any BA.

| Class | Wind n (%) | Solar n (%) | Typical reason |
|---|---|---|---|
| exact / deterministic | 32 (30.5%) | 23 (23.0%) | Normalized name + county + MW ≤ 10% + COD ≤ 1 yr, unique |
| high-confidence fuzzy | 24 (22.9%) | 13 (13.0%) | Name similarity ≥ 0.80 + county + MW ≤ 25% + COD ≤ 2 yr, unique. Plus two rules: a unique strong name where county differs but MW/COD fit (wind 11, solar 4), and queue phases that sum to the plant's MW (wind 7) |
| ambiguous | 44 (41.9%) | 50 (50.0%) | "Name hit but MW off" (wind 12, solar 16): the queue record is one **slice** of a larger plant (uprate, phase or split request). "Weak name, county + MW + COD fit" (solar 18): POI-style names such as "<substation> 13 kV Solar". Repowered plants where COD is off (wind 8) |
| unmatched | 5 (4.8%) | 14 (14.0%) | Wind: pre-2013 projects (COD 2003–2014) whose EIA record is renamed or retired. Solar: median 10 MW, no candidate |

**Totals and EIA consistency:**
- **High-confidence total:** wind 53%, solar 36%. The strict first pass alone gave wind 36% and solar 32%.
- **Every** high-confidence match lands on an EIA plant with BA = PJM.

**Manual-review burden:**
- At about 5 minutes per ambiguous record: about 4 hours for all operational wind, and about 15 hours for all about 370 operational solar records with COD 2010+.
- **Most solar ambiguity is structural.** Queue requests are MW slices of one plant. Grouping all requests that share a name or POI *before* matching (a full-queue step, outside this pilot) should resolve much of the "MW off" class.
- POI-named small NJ solar needs location data that the queue does not carry.

**Implication:** the regression does not depend on matching, because it is estimated on all EIA plants. Matching matters only for applying and validating the model on queue projects. For wind the matching is adequate now. For solar it needs the request-grouping step first.

## 6. Energy-revenue prototype: **not run (blocked)**

- `04_energy_revenue_prototype.py` is written and does the following:
  - fetches hourly zonal RT LMPs (`rt_hrl_lmps`, type ZONE) at the non-member limit of 6 calls/min into `data/raw/pjm_lmp/` (ignored);
  - builds monthly and annual zone averages;
  - computes, as separate columns: `est_energy_rev_monthly` = Σ month gen × monthly zone LMP, `est_energy_rev_annual_approx`, `gen_weighted_price`, `est_energy_rev_per_mw_yr` and `pct_err_annual_vs_monthly`.
- PJM's API returns 401 without a subscription key.
- Getting a free key requires the user to register at PJM's API portal; I did not create an account.

**The panel is join-ready.** All assigned zone codes are standard PJM transmission-zone pnode names: AECO, AEP, APS, ATSI, BGE, COMED, DAY, DEOK, DOM, DPL, DUQ, EKPC, JCPL, METED, PECO, PENELEC, PEPCO, PPL, PSEG, RECO. They join on (zone, year, month). The script logs any zone that fails to match. This join is proven by construction, not yet against live data.

## 7. Monthly vs annual comparison: **new limit found before any prices**

EIA-923 marks plants as annual respondents ("A"), monthly ("M"), or annual-with-monthly-detail ("AM", which first appears in 2023).

| Grain | Share of ≥ 5 MW full-year plant-years |
|---|---|
| Solar 2013–2022 | **About 95% annual respondents** |
| Solar 2023–2025 | AM 73%, M 27% |
| Wind 2017–2022 | About 45–75% annual |

**For annual respondents the monthly values are EIA regression imputations, not reports.**
- Rounded monthly shapes of annual-respondent solar plants are identical across plants: only 5% are distinct, against 100% for M/AM.

**Consequences for the comparison:**
- Method B (monthly) adds real information only for **M respondents (all years) and AM respondents (2023+)**.
- For 2013–2022 annual respondents, Method B just applies EIA's imputed seasonal shape, which is close to an annual approximation with a generic profile.
- The annual-vs-monthly test must be run on observed-monthly plant-years only:
  - solar about 1,000 plant-years (2023–25 plus M);
  - wind about 650.
- The script needs a `freq in {M, AM}` filter; it is noted in the script's subset rule.

## 8. Capacity-value data verification

Verified tables are in `reference/` (BRA prices by LDA group × delivery year; solar/wind accreditation). Sources are listed per row in `reference/SOURCES.md`.

| Item | Status |
|---|---|
| BRA clearing prices | **Verified** 2014/15–2028/29, RTO + every separated LDA, except 2015/16 sub-LDAs. 2012/13 and 2013/14: RTO/MAAC/SWMAAC/EMAAC only. The older reports are no longer on pjm.com (`verified = N` rows; do not use) |
| Product for solar/wind | Annual (2014/15–2017/18); **Base** (2018/19–2019/20: solar cleared 334.6 MW Base vs 0.4 MW CP in 2019/20); CP from 2020/21 |
| Zone → LDA | Verified nesting: EMAAC (AECO, DPL ⊃ DPL-SOUTH, JCPL, PECO, PSEG ⊃ PS-NORTH, RECO); SWMAAC (BGE, PEPCO); MAAC adds METED, PENELEC, PPL; rest of RTO. Sub-LDA modeling changes by year |
| **DOM** | **Under FRR (outside RPM) before 2025/26.** No BRA price applies to DOM plants before 2025/26, and DOM is the largest solar zone (1,115 of 2,196 clean ≥ 5 MW rows). FRR start date UNVERIFIED |
| AEP / DEOK / EKPC | Partly or wholly FRR, or not integrated, in early years: ATSI from 2013/14, DEOK 2014/15, large AEP/DEOK load into RPM from 2015/16, EKPC 2016/17 |
| Accreditation, solar/wind | **Verified:** class defaults wind 13% / solar 38% for immature units through 2022/23 (mature units use unit-specific factors, not public); ELCC 2023/24 wind 15 / fixed 38 / tracking 54; 2024/25 21/33/50; marginal ELCC 2025/26 35/9/14, 2026/27 41/8/11, 2027/28 41/7/8, 2028/29 34/7/10 |
| Not verified, **not to be used** | Wind 14.7% and solar 42%/60% (no primary source found). The feasibility study's "wind 13%/solar 38%" was right only for immature units |
| Energy-only (ERIS) | Verified: no capacity rights → no RPM participation (Manual 14H §9.4.2) → capacity value 0 |
| Delivery year | Verified June 1 – May 31. Calendar-year blend: Jan–May from the prior delivery year, Jun–Dec from the current one |
| Must-offer | Solar and wind were **exempt** until 2026/27. So "capacity value" ≠ capacity revenue before then |
| Accredited UCAP cap | Lesser of capacity rights and nameplate × ELCC × performance adjustment. Older wind capacity rights are often 13% of nameplate, so the cap can bind. Unit capacity rights are not public |

**Usable for the beta with labels:** delivery years 2016/17 onward, non-DOM zones, ELCC years exact, pre-2023/24 solar/wind as the immature-unit default (a known approximation). Fixed vs tracking can be taken from EIA-860 3_3 Solar.

**Items still marked "verify" in FEASIBILITY_STUDY.md:**

| Line | Item | Status now |
|---|---|---|
| 134 | Data Miner historic LMP start year | Still open; check at the first fetch |
| 135 | BRA document reuse terms | Still open; only small cited tables committed |
| 136, 254 | Pre-2023/24 class capacity factors | **Resolved**: 13% / 38%, immature units only |
| 167, 220 | EIA-923 imputation flag / start of monthly detail | **Resolved**: "Respondent Frequency" A/M/AM; AM from 2023 |
| 228 | Node-vs-zone basis magnitude | Open; needs node data |
| 251 | 2025/26 BGE/DOM prices | **Resolved**: 466.35 / 444.26 |
| 307 | Tax-credit deadlines | Open (NPV layer; G9) |
| 371, 381 | ATB project life and FOM coverage | Open (NPV layer) |

## 9. Regression readiness

Recommended sample: full year, generation ok, automatic zone, nameplate ≥ 5 MW. The outcome's quantity part is log(net generation / MW). Revenue adds log(generation-weighted zonal price), a zone × year term.

| | Solar ≥ 5 MW | Wind ≥ 5 MW |
|---|---|---|
| Plant-years / plants / zones | 2,196 / 362 / 18 | 901 / 87 / 7 |
| Plants with ≥ 3 years | 274 | 82 |
| CF p1 / median / p99 | 0.082 / 0.190 / 0.257 | 0.106 / 0.298 / 0.446 |
| sd log(gen/MW); skew | 0.26; **−5.1** (long low tail) | 0.27; −1.8 |
| Robust outliers (> 3 MAD) | 2.7% | 4.7% |
| Zero / negative annual generation | Excluded before logs (all-plant panel: 150 rows) | Excluded (18 rows) |
| Zone concentration | **DOM 51%**, JCPL 15%, PSEG 10%; 7 zones < 10 rows | COMED 34%, PENELEC 25%, AEP 17%, APS 15% |
| Vintage spread | 2011–14: 519; 15–17: 887; 18–20: 459; 21–23: 265; 24+: 40 | ≤ 2010: 488; 11–14: 244; 15–17: 80; 18–20: 71; **21–23: 17; 24+: 1** |
| Zone × vintage cells with ≥ 5 plants | 15 of 57 | 6 of 24 |
| Within-zone share of log-MW variance | 0.88 (size is identifiable) | 0.57 |
| corr(age, year) / corr(age, COD) | 0.40 / −0.57 | 0.48 / −0.71 |

**Variance decomposition of log(gen/MW)** (R² of fixed-effect sets; diagnostic only):

| Spec | Solar | Wind |
|---|---|---|
| Year FE | 0.012 | 0.020 |
| Zone FE | 0.151 | 0.098 |
| Zone + year | 0.166 | 0.119 |
| Zone × year | 0.203 | 0.183 |
| Zone + year + vintage bins + log MW + age | **0.225** | **0.443** |
| (+ tracking share + DC/AC ratio, solar) | 0.258 | n/a |
| Plant FE | 0.475 | 0.663 |
| Plant + year FE | 0.513 | 0.700 |

**What this means:**
- **Plenty of cross-sectional variation, little year-to-year variation in quantity.** Year effects explain 1–2%. In revenue, the time variation will come almost entirely from prices (zone × year).
- **Zone × year fixed effects would absorb the price term entirely.** So a predictive spec cannot use them. Price must enter as an observed or scenario variable (or an offset), with zone fixed effects for location.
- **Persistent plant heterogeneity dominates.** Plant FE explain 47% (solar) and 66% (wind). Forecast-time observables recover about half of that for wind (0.44), driven by vintage, but only 0.23–0.26 for solar. The rest is site-specific: resource, shading, DC/AC, curtailment. Expect wide prediction intervals for a single new solar project.
- **Identification:**
  - **Size:** identifiable (most log-MW variance is within zone).
  - **Zone:** identifiable for about 7 solar and 4–5 wind zones; sparse zones need pooling to LDA or region.
  - **Vintage and age:** age = year − COD, so vintage bins + age + year is identified only through the bin coarsening. Use vintage bins + a degradation assumption, or vintage + year, not all three linearly.
  - **Wind vintage after 2020:** essentially unidentified (18 plant-years). New-wind predictions extrapolate.
- **Outliers:** the long low tail (curtailment, outages, partial reporting) needs a documented screen. Options are a robust loss or exclusion of CF < p1 with a QA list, applied before estimation.

**Regressors available at forecast time (for a queue project):**

| Regressor | Available at forecast time? | Source for queue projects |
|---|---|---|
| Technology | Yes | LBNL `type_clean` |
| Zone / LDA | Yes | LBNL `utility` (100%) |
| Log MW | Yes | LBNL `mw_1`, grouped by plant |
| COD vintage | Yes (planned COD) | LBNL `prop_date` |
| Age | Yes (deterministic over life) | — |
| State | Yes (absorbed by zone) | — |
| Zonal price level | **Scenario only** | Price path assumption |
| Capacity price × accreditation | Known through 2028/29; scenario after | `reference/` |
| Tracking / DC-AC | **No** for queue projects (EIA only once operating) | Use vintage as proxy |
| Same-year CF, generation, LMP | **Never** as regressors (circular). Used only to build the target, for description and for benchmarks | — |

## 10. Recommended next modeling step

1. **Get a PJM Data Miner API key** (free registration by the user) and put it in `.env` as `PJM_API_KEY`. Then:
   - run `04_energy_revenue_prototype.py fetch 2013 2025` and `build`, with the AM/M filter for the annual-vs-monthly test;
   - record the historic-data start year Data Miner actually serves.
2. **Lock the estimation sample:** ≥ 5 MW, full years, automatic zone, outlier screen, solar tracking/DC-AC as descriptive covariates.
3. **First estimation**, separately for solar and wind, quantity side first:
   - `log(gen/MW) ~ zone FE + vintage bins + log MW` (+ year FE as a nuisance, then replaced by a price variable for prediction);
   - plant-clustered SEs;
   - leave-one-year-out and rolling-origin validation.
4. Then the revenue target: `log(est_energy_rev/MW)` = quantity model + log(generation-weighted zonal price). Capacity value is added only for verified zone × delivery-year cells; DOM before 2025/26 is excluded.
5. **Separately:** queue request grouping (name/POI) before the full LBNL match, solar first.

## 11. New data-quality and licensing issues

1. **EIA-923 monthly imputation** for annual respondents (most solar 2013–22). It limits Method B; see §7.
2. **Possible BA mislabels:** 48 solar and 3 wind "PJM" plants list non-PJM transmission owners (Ameren Illinois etc.). They are excluded as "review" until checked.
3. **EIA owner-name encoding:** HTML entities such as "&amp;" appear in some years. They are normalized in zone mapping; raw values are kept.
4. **Node field:** sparse and heterogeneous (IDs, bus names, "PJM", hubs). It cannot be used without PJM's pnode list.
5. **DOM FRR before 2025/26:** the largest solar zone has no RPM price for most of the panel.
6. **PJM BRA reports for 2012/13, 2013/14 and 2015/16 are no longer online.** Their sub-LDA prices remain unverified.
7. **Licensing:**
   - EIA is public domain.
   - The LBNL-derived county → zone evidence and the match table contain queue project fields, so they stay in ignored `outputs/`.
   - PJM LMP files and any LMP-derived rows or summaries must stay in `data/raw/pjm_lmp/` and `outputs/`. They must not appear in commits or on the site.
   - The `reference/` tables are small cited extracts of public PJM auction and ELCC documents. Confirm PJM's reuse position before publishing them on the site; committing them to this private repo is low risk.
   - The repo is private (`julian-ignatov/pjm-queue-waste`), but treat commits as potentially shareable.

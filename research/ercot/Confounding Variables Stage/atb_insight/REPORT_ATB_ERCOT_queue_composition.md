# Do Changes in Expected Technology Economics Explain the Changing Composition of the ERCOT Interconnection Queue?

**An empirical study of NREL Annual Technology Baseline (ATB) vintages 2019–2025 against LBNL ERCOT queue entries, 2019Q1–2025Q4**

*Prepared 14 September 2026. All analysis code, data and figures are in `Confounding Variables Stage/atb_insight/`.*

---

## 1. Executive Summary

The ERCOT queue changed composition twice between 2019 and 2025: new-entry MW shifted from Solar (71% of new entries in 2019) to Battery (53% in 2023), and then toward Gas (29% in 2025; 39% in the second half of 2025). This report asks whether those shifts line up with changes in NREL's published expectations of technology economics, using every ATB variable that survives the comparability audit — CAPEX and its components, LCOE, capacity factor, O&M, the full financing block (WACC, debt fraction, interest, ROE, FCR/CRF), financial cases, tax-credit cases, scenarios and forecast horizons.

**Headline answer: only partly, and not through the channel the original hypothesis assumed.** Pooled across technologies, no ATB cost level, cost revision, relative-cost measure, financing revision or forecast-horizon measure predicts the next change in a technology's queue share with a consistent sign (Figure 10; n = 7–23 annual technology × vintage observations). Three specific components of expected economics *do* align with specific composition shifts, and one large shift (Gas) runs directly against every ATB cost measure.

**The five most consequential findings**

1. **The post-2022 "ATB reset" is roughly half physical cost, one quarter financing, and the rest definitional.** Between the 2022 and 2025 vintages, projected 2030 R&D-case LCOE rose 53 log points for Solar and 40 for Wind. Exact decomposition: CAPEX contributed 32.5 (Solar) / 37.6 (Wind) log points, financing (FCR) 13.6 / 5.7, fixed O&M 7.4 / −6.3, capacity factor −0.7 / +2.5. Of the CAPEX term, 16.3 log points is the change of dollar year from 2020$ to 2023$ (the ATB re-bases every year), and in 2024 NREL began reporting grid-connection cost (≈$100/kW) as a separate CAPEX component, which alone accounts for 39–70% of the 2023→2024 CAPEX increases. In constant 2023 dollars the 2022→2025 CAPEX increase is +31% (Solar), +46% (Wind), +28% (Gas), +17% (Battery), versus +55%, +72%, +51%, +37% as published. *(Data fact; n = 4 revisions per technology.)*

2. **The 2023 WACC shock was uniform across technologies but its LCOE impact was not, and the direction favours Gas.** ATB 2023 raised the real R&D-case WACC by 184 bp (Solar), 157 bp (Wind) and 163 bp (Gas). Holding all 2022 costs fixed, that financing change alone raises the 2030 LCOE by 20.2% for Solar and 12.9% for Wind, versus ≈6.3% for a constructed Gas benchmark. For Wind, the financing term (+13.5 log points) exceeded the entire net LCOE change (+11.3): without the WACC revision, Wind's 2030 LCOE would have *fallen* in the 2023 vintage. Financing is the single most under-recognised driver in the ATB series. *(Data fact for Solar/Wind; the Gas figure is a documented construction.)*

3. **Within the renewable pair, the queue tracks relative LCOE, not relative CAPEX.** The ATB Solar/Wind 2030 LCOE ratio went from 1.00 (2021–22) to 1.38 (2023), 1.32 (2024) and 1.13 (2025); Wind's share of new Wind+Solar queue MW went from 10–13% (2021–22) to 39%, 37% and 41%. Contemporaneous r = 0.82 (R&D LCOE ratio), 0.71 (policy-adjusted ratio), 0.06 (CAPEX ratio), n = 5. The reason CAPEX misses it: the relative LCOE move came from a 31% cut in Wind fixed O&M and Solar's larger financing exposure, not from CAPEX. *(Statistical association; n = 5; timing caveat below.)*

4. **Policy-adjusted economics moved far more than underlying economics, and the queue's timing follows the policy, not the ATB.** At the 2030 horizon the tax-credit wedge (policy-case minus R&D LCOE) was ≈0 in the 2021–22 vintages, −41% (Solar) / −60% (Wind) in 2023–24, and −2% in 2025. In the 2025 vintage the credit is present for commercial-operation years 2024–2029 (−28% Solar, −48 to −58% Wind) and disappears from 2030 onward — a cliff consistent with the July 2025 federal phase-out. Wind's queue surge (2.3 GW in 2023Q1, 4.7 GW in 2023Q2) occurred *after* the IRA (August 2022) but *before* ATB 2023 (24 July 2023) codified the credits. ATB vintages are a lagging record of information developers already had; they work as a contemporaneous description of expectations, not as a leading signal. *(Data fact + interpretation.)*

5. **The Gas surge contradicts every absolute ATB cost measure and most relative ones; the Battery decline is only weakly consistent.** Gas queue share rose from 6% (2023) to 29% (2025) — 39% in 2025H2 — while its projected 2030 CAPEX rose 51% nominal (28% real) and its WACC rose; the correlation between Gas share and its own CAPEX level is +0.82 (n = 7), the wrong sign. The one partial exception is *relative* $/kW: because Solar, Wind and Battery CAPEX rose faster in 2023–24, Gas moved from 4th-cheapest (2022) to 2nd-cheapest (2024) before falling back to 3rd in 2025 — directionally consistent with the 2024 surge but not with the larger 2025 one, and a $/kW ranking across a fuel-burning and three zero-fuel technologies is not a competitiveness measure. Battery's share fell after the 2024 vintage's +62% CAPEX jump (2022→2024, two-vintage gap) and fell further in 2025 despite a −15% CAPEX revision and a −17% OCC revision. Neither shift is explained by ATB economics; both are consistent with ERCOT-specific drivers outside the ATB (load-growth expectations, firming value, ancillary-service saturation), which this study cannot test. *(Data fact for the correlations; speculation for the drivers.)*

**Bottom line for the core question.** When ERCOT developers changed what they put into the queue, the changes corresponded to expected economics in one dimension — the *relative* and *policy-adjusted* cost of Wind versus Solar — and did not correspond in the two dimensions that dominate the 2024–25 composition shift (Gas up, Battery down). The components of expected economics most consistent with behaviour are relative LCOE and the tax-credit wedge; the components least consistent are absolute CAPEX levels and CAPEX revisions, at every horizon (2030, 2035, 2040).

---

## 2. Research Question

Do changes in NREL ATB expectations of technology economics help explain the changing technology composition of the ERCOT interconnection queue between 2019 and 2025? Sub-questions Q1–Q8 (revisions vs levels; relative vs absolute cost; the post-2022 reset; CAPEX-up / policy-LCOE-down; capacity factor; financing; Battery; forecast horizons) are answered in Sections 5–11.

The hypothesis under test throughout is the *cost hypothesis*: lower or improving expected cost for a technology → a subsequent gain in that technology's share of new queue MW. The expected sign of every correlation between a cost measure and a subsequent share change is therefore **negative**.

---

## 3. Data and Methodology

### 3.1 Sources

| Source | Content used | Frequency |
|---|---|---|
| `research_outputs/ATB_ercot_full.csv` (729,546 rows) | All ATB 2019–2025 rows for the four queue technologies incl. financing variables, `tax_credit_case`, all techdetails | Annual vintage × forecast year |
| `research_outputs/ATB_research_long.csv` (51,402 rows) | 8 metrics × representative configurations × 2021–2025 (cross-checked against the full file; used for validation) | Annual vintage × forecast year |
| `Stage 2.5/rawdata/ERCOT_stage1_queue_merged_quarterly.csv` | New ERCOT queue entries (MW) by technology, from LBNL queue data; DAM price, Henry Hub, firm headroom | 2019Q1–2025Q4 (28 quarters) |

### 3.2 Representative configurations (unchanged from the existing methodology)

Gas: CCAvgCF (2019–22) → F-Frame CC (2023) → NG 2-on-1 Combined Cycle (F-Frame) (2024–25). Solar: Class 5 Utility PV (2021–25). Wind: Class 4 Land-Based Wind (2021–25). Battery: 4-Hour Battery Storage (2019: single configuration; 2020–25: "4Hr Battery Storage"). Solar/Wind 2019–2020 (location / LTRG systems) are never mapped to Class 5/4 and appear nowhere in the quantitative analysis.

Two additions to the harmonisation, both documented here: (i) the 2019 ATB labels its central cost scenario "Mid" (with "Low"/"High"/"Constant") while labelling O&M "Moderate"; "Mid" is mapped to Moderate for 2019 only. (ii) Technology-level financing rows (techdetail `*`) are attached to each technology; where 2019–2020 publish CRP-specific values, the 30-year value is used.

### 3.3 Conventions

Horizon 2030 (2035 and 2040 in Section 11); Moderate scenario; 30-year CRP for LCOE, FCR and CRF; primary cross-vintage baseline = **R&D** financial case; the **policy case** is kept as a separate variable and is Market (2019–2024) or R&D + TC (2025). CAPEX, OCC, GCC and CFC are never pooled into one series. All ATB values are nominal as published unless labelled "2023$".

### 3.4 Outcome variables

Queue share = a technology's new-entry MW divided by the four-technology total. Three timings are used: the ATB vintage year itself (*contemporaneous*), the following calendar year (*t+1*, matching the earlier work), and a **release-aligned window** running from Q3 of the vintage year to Q2 of the next (ATBs are published mid-year: ATB 2023 on 24 July 2023, ATB 2024 on 24 June 2024). The 2025 release window contains only two quarters.

### 3.5 Statistical design

ATB values are annual; the primary inference unit is the technology × vintage observation (Solar/Wind: 5 comparable vintages, 4 revisions; Gas: 7 vintages, 6 revisions; Battery: 6 CAPEX vintages with a gap at 2023). Quarterly queue data are used descriptively and for timing; repeated quarterly ATB values are never treated as independent. Given n ≤ 23 pooled and ≤ 7 per technology, the evidence is organised around exact decompositions, effect magnitudes, sign consistency, rank correlations with n reported, and event-style timing. No multivariate regression is estimated; no p-values are reported as evidence.

### 3.6 Market controls

Average DAM price, Henry Hub and firm headroom are year-level variables common to all technologies. Because queue *shares* are a within-year allocation across technologies, a year-common variable cannot by itself explain composition; it can only do so through technology-specific interactions, which the sample cannot support. They are reported once as context (Section 9.4) and not modelled further, consistent with the earlier finding that they do not explain technology shares.

---

## 4. ATB Harmonization and Structural Breaks

Table 4.1 lists every break that affects a comparison in this report.

| Break | Vintages | Consequence for this study |
|---|---|---|
| Solar/Wind resource system (location/LTRG → classes) | 2019–20 vs 2021–25 | Solar/Wind quantitative analysis restricted to 2021–25 |
| Battery CAPEX schema | 2023 has OCC only | No 2023 CAPEX; 2022→2024 revision is a two-vintage gap and is labelled as such |
| Gas LCOE, CF, Fuel not published for the representative CC after 2020 | 2021–25 | Gas has no LCOE/CF series; a constructed fixed-cost benchmark is used only in Section 8.3 |
| Gas Fixed O&M definition | 2020→2021: 12.9 → 27.3 $/kW-yr (+112%) | Gas FOM revisions across 2020→21 are not interpreted |
| Gas scenario differentiation | Identical Conservative/Moderate/Advanced values before 2023 | Gas scenario spread is zero by construction before 2023 |
| Financial-case menu | Market/R&D (2019–22) → Market incl. IRA/R&D (2023) → Market + PTC flag/R&D (2024) → R&D, R&D + TC, Exp, Exp + TC (2025) | "Market" means different things by vintage; the policy case is always compared to the same-vintage R&D case, never across vintages as a level |
| GCC reported separately | from 2024 | CAPEX − OCC − CFC = 0 in 2023 and = GCC (≈$100/kW) in 2024–25; whether 2023 OCC embedded a connection cost is not determinable from the data |
| Dollar year | 2017$ … 2023$ (one step per vintage) | Every nominal cross-vintage change embeds 1.2–8.0% of pure rebasing; a 2023$ series is carried alongside |
| Financing variables | Battery has none until 2025 (and no WACC/debt fraction even then) | Financing analysis covers Gas, Solar, Wind |
| Round-Trip Efficiency (Battery), Heat Rate (Gas) | 2025 only / 2023+ only | Not used for revisions |

The LCOE identity **LCOE = (FCR × CAPEX + FOM) / (8760 × CF) × 1000** reproduces the published R&D-case Solar and Wind LCOE to within $0.05/MWh in every vintage (residual ≤ 0.3 log points in the decompositions). In the Market/TC cases the residual is the tax-credit term in $/MWh, which is how the policy wedge is decomposed in Section 8.

---

## 5. Evolution of Expected Technology Economics (Q3)

### 5.1 Levels

**Table 5.1 — Projected 2030 economics, R&D case, Moderate, nominal $ (CAPEX $/kW; LCOE $/MWh; FOM $/kW-yr)**

| Technology | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Gas CAPEX | 852 | 983 | 999 | 989 | 1,161 | 1,403 | 1,494 |
| Solar CAPEX | — | — | 776 | 752 | 1,038 | 1,193 | 1,164 |
| Wind CAPEX | — | — | 950 | 950 | 1,150 | 1,408 | 1,631 |
| Battery CAPEX | 810 | 817 | 784 | 895 | *(OCC 1,204)* | 1,451 | 1,229 |
| Solar LCOE | — | — | 20.7 | 20.6 | 32.2 | 35.4 | 34.9 |
| Wind LCOE | — | — | 20.8 | 20.8 | 23.3 | 26.8 | 30.9 |
| Solar CF | — | — | 0.282 | 0.270 | 0.276 | 0.276 | 0.272 |
| Wind CF | — | — | 0.471 | 0.471 | 0.475 | 0.475 | 0.459 |
| Wind FOM | — | — | 38.95 | 38.95 | 27.0 | 29.3 | 35.1 |
| Battery FOM | 32.9 | 20.4 | 19.6 | 22.4 | 30.1 | 32.5 | 43.4 |

Gas LCOE is published for the representative CC only in the 2019 and 2020 vintages ($41.3 and $39.1/MWh at 2030, R&D, 30-yr CRP) and is not shown as a series. Full table: `tables/T_levels_revisions.csv`.

![F03](figures/F03_capex_reset_nominal_vs_real.png)

### 5.2 How much of the post-2022 reset is real?

- **Dollar year.** Vintages 2022→2025 move from 2020$ to 2023$ (CPI-U +17.7%, 16.3 log points). This accounts for 37% of Solar's nominal CAPEX log-change 2022→2025, 30% of Wind's, 40% of Gas's and 51% of Battery's (Figure 3).
- **Grid-connection cost.** 2024 is the first vintage reporting GCC; CAPEX − OCC − CFC equals exactly 0 in 2023 and exactly GCC in 2024–25 (Gas/Wind/Battery $100.0 → $104.1; Solar $108.5 → $149.0). Of the 2023→2024 CAPEX increases, GCC is $108.5 of Solar's +$155 (70%), $100 of Wind's +$258 (39%), $100 of Gas's +$242 (41%). The 2025 Solar GCC increase to $149 is the only reason Solar CAPEX fell less (−2.5%) than Solar OCC (−6.3%) in 2025.
- **Physical cost (OCC).** OCC is the cleanest cross-vintage hardware series from 2023: Solar +4.1% then −6.3%; Wind +13.4% then +17.4%; Gas +11.5% then +8.3%; Battery +8.0% then −16.6%. In OCC terms the 2024–25 story is "Wind and Gas still rising, Solar and Battery already reversing".
- **Term structure.** Later vintages raised the whole cost curve but steepened its slope (Figure 9). The expected 2030→2040 CAPEX decline went from −9% to −26 … −31% for Solar, −10% to −20% for Wind (2025), −4% to −8% for Gas, −12.5% to −19% for Battery. The 2040 Solar projection rose only +22% between the 2022 and 2025 vintages against +55% at 2030. NREL treated the shock as partly transitory — a fact developers using ATB would also have read.
- **Uncertainty.** The Conservative–Advanced spread at 2030 narrowed sharply for Solar (70% of Moderate in 2021–22 → 25–28% in 2023–24) and Wind (32% → 15–17%), then re-widened for Solar in 2025 (40%; 71% at 2040) and appeared for Gas for the first time in 2023 (3%) and tripled in 2025 (10%; 18% at 2040) — Figure 11. ATB 2025 is the first vintage to express meaningful uncertainty about Gas costs.

*Data facts throughout; n = 4–6 revisions per technology.*

---

## 6. Forecast Revisions (Q1)

**Table 6.1 — One-vintage revisions of projected 2030 values (R&D, Moderate), %**

| Technology | Metric | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Solar | CAPEX | — | — | −3.1 | +38.2 | +14.9 | −2.5 |
| Solar | CAPEX (2023$) | — | — | −4.3 | +32.0 | +6.4 | −6.3 |
| Solar | LCOE | — | — | −0.4 | +56.3 | +10.0 | −1.4 |
| Solar | CF | — | — | −4.5 | +2.3 | 0.0 | −1.5 |
| Solar | FOM | — | — | −8.5 | +18.1 | 0.0 | +13.4 |
| Wind | CAPEX | — | — | 0.0 | +21.1 | +22.4 | +15.8 |
| Wind | CAPEX (2023$) | — | — | −1.2 | +15.6 | +13.4 | +11.3 |
| Wind | LCOE | — | — | 0.0 | +12.0 | +15.0 | +15.4 |
| Wind | FOM | — | — | 0.0 | −30.7 | +8.4 | +19.9 |
| Gas | CAPEX | +15.4 | +1.6 | −1.0 | +17.5 | +20.8 | +6.5 |
| Gas | CAPEX (2023$) | +12.6 | −0.2 | −2.2 | +12.2 | +11.9 | +2.2 |
| Battery | CAPEX | +0.9 | −4.1 | +14.1 | *n/a* | +62.2 (2-yr gap) | −15.3 |
| Battery | OCC | — | — | — | — | +8.0 | −16.6 |
| Battery | FOM | −38 | −4.1 | +14.1 | +34.6 | +8.0 | +33.4 |
| All | Real WACC (bp) | see §8 | | | | | |

Notes: the Wind 2022 row is an exact carry-forward of the 2021 values (0.0% on every metric), so the 2022 Wind "revision" is not informative. The Battery 2024 CAPEX revision spans two vintages and is excluded from all one-year revision statistics.

**Do revisions matter more than levels?** Pooled across technologies (Figure 10, `tables/T_association_summary.csv`):

| Predictor (expected sign −) | vs share change t+1 | vs share change, release window |
|---|---|---|
| CAPEX level (within-tech z) | ρ = +0.04 (n = 19) | +0.05 (n = 23) |
| CAPEX revision, nominal | −0.26 (n = 15) | −0.09 (n = 19) |
| CAPEX revision, 2023$ | −0.35 (n = 15) | −0.13 (n = 19) |
| R&D LCOE revision | +0.36 (n = 7) | −0.17 (n = 9) |
| Fixed O&M revision | −0.30 (n = 16) | −0.32 (n = 20) |
| CF revision | −0.19 (n = 7) | +0.22 (n = 9) |

Revisions do carry marginally more (correctly signed) information than levels — the nominal and real CAPEX revisions and the FOM revision are the only pooled measures with the expected sign at both timings — but the magnitudes are small (|ρ| ≤ 0.35) and the CAPEX-revision result is carried by one observation (Battery 2024→2025). With that observation removed the pooled CAPEX-revision correlation is positive. **Verdict on Q1: weakly supportive at best; not a robust finding.** *(Statistical association; n = 7–23.)*

---

## 7. Relative Technology Competitiveness (Q2)

### 7.1 Relative CAPEX (all four technologies)

**Table 7.1 — CAPEX relative to Gas, 2030 R&D**

| Vintage | Solar/Gas | Wind/Gas | Battery/Gas |
|---|---|---|---|
| 2020 | — | — | 0.83 |
| 2021 | 0.78 | 0.95 | 0.79 |
| 2022 | 0.76 | 0.96 | 0.91 |
| 2023 | 0.89 | 0.99 | — |
| 2024 | 0.85 | 1.00 | 1.03 |
| 2025 | 0.78 | 1.09 | 0.82 |

Relative-to-Gas CAPEX moved against Wind every year (0.95 → 1.09) while Wind's queue share tripled; it moved against Solar in 2023–24 and back in 2025 while Solar's share fell then stabilised; Battery's relative CAPEX peaked in 2024 (1.03) the year before its share collapsed and then improved (0.82) while its share collapsed further. CAPEX rank within each vintage: Solar is rank 1 in every vintage; Gas moves 2 (2020) → 4 (2021–22) → 3 (2023) → 2 (2024) → 3 (2025). Gas's relative position therefore *improved* in 2023–24 — not because Gas got cheaper but because the others got dearer faster (the 2024 GCC addition of $100–108/kW to every technology and the larger renewable increases) — and this is directionally consistent with Gas's 2024 share gain (Gas relative-to-median CAPEX change vs next-year share change: ρ = −0.60, n = 5). It is not consistent with 2025, when Gas's relative CAPEX worsened (median ratio 1.00 → 1.10) while Gas entries reached their maximum. Pooled correlations of relative-CAPEX changes with subsequent share changes are −0.26 (t+1, n = 14) and −0.12 / +0.14 (release window). **CAPEX-based relative measures do slightly better than absolute CAPEX for Gas in 2024, and no better overall.** A $/kW ranking across a fuel-burning and three zero-fuel technologies is in any case not a competitiveness measure; it is reported because the prompt asked for it.

### 7.2 Relative LCOE within the renewable pair — the strongest positive finding

![F06](figures/F06_wind_solar_pair.png)

| Vintage | Solar/Wind LCOE (R&D) | Solar/Wind LCOE (policy) | Solar/Wind CAPEX | Wind share of Wind+Solar entries (same year) |
|---|---|---|---|---|
| 2021 | 1.00 | 0.96 | 0.82 | 9.7% |
| 2022 | 0.99 | 0.95 | 0.79 | 12.6% |
| 2023 | 1.38 | 2.03 | 0.90 | 38.6% |
| 2024 | 1.32 | 1.76 | 0.85 | 37.0% |
| 2025 | 1.13 | 1.13 | 0.71 | 40.7% |

Contemporaneous Pearson r: 0.82 (R&D ratio), 0.71 (policy ratio), 0.06 (CAPEX ratio), 0.09 (CAPEX per expected MWh ratio); Spearman 0.60 / 0.60 / −0.10 / 0.00; n = 5. At t+1 and in release windows the Pearson correlations fall to 0.5–0.6 with Spearman 0 — the alignment is contemporaneous, not leading (see Section 9.2 on timing).

**Why LCOE and not CAPEX.** The Solar/Wind CAPEX ratio barely moved (0.79 → 0.90); the LCOE ratio jumped because (a) ATB 2023 cut Wind fixed O&M from $38.95 to $27.0/kW-yr (−31%, worth −13.4 log points of Wind LCOE) and (b) Solar's financing exposure is larger (Section 8.3), so the uniform WACC increase raised Solar LCOE by 18.8 log points and Wind's by 13.5. A "CAPEX-only" view of competitiveness would have missed the entire relative move. *(Economic interpretation of a data fact.)*

**Limitation.** Five points, one large step (2022→2023); the association is also consistent with a common cause — the IRA — that changed both the ATB policy wedge and developer behaviour at the same time. It cannot distinguish "developers read the ATB" from "developers and NREL both reacted to the same information".

---

## 8. Financing and Policy Effects (Q4, Q6)

### 8.1 Financing assumptions across vintages

![F07](figures/F07_financing.png)

**Table 8.1 — Real WACC assumed for 2030 projects (%), R&D case; policy case in parentheses**

| Vintage | Gas | Solar | Wind |
|---|---|---|---|
| 2019 | 3.62 (3.62) | 3.30 (3.30) | 3.30 (3.30) |
| 2020 | 3.07 (3.07) | 2.13 (2.13) | 2.68 (2.68) |
| 2021 | 3.94 (3.34) | 1.71 (2.57) | 2.39 (2.96) |
| 2022 | 3.94 (3.34) | 1.71 (2.57) | 2.39 (2.96) |
| 2023 | 5.58 (5.58) | 3.55 (4.55) | 3.97 (5.77) |
| 2024 | 5.36 (5.36) | 3.43 (4.38) | 3.66 (5.19) |
| 2025 | 4.28 (4.16) | 3.06 (2.89) | 3.16 (2.99) |

Debt fraction (R&D): Gas 55% from 2021; Solar 73.5–75.3%; Wind 67–72%. Real interest rate: 1.46% (Solar/Wind, 2021–22) → 4.39% (2023–24) → 3.90% (2025); Gas 2.44% → 5.37% → 4.88%. Real ROE: Solar 5.2% → 6.2% → 5.4%; Wind 6.3% → 7.3% → 5.4%; Gas 7.3% → 8.3% → 5.9%. Full table: `tables/T_financing.csv`.

Three facts: (i) the 2023 shock is essentially a uniform +160–180 bp real-WACC revision driven by the interest-rate term, not by technology-specific risk premia; (ii) the R&D case has consistently assumed cheaper capital for Solar and Wind than for Gas (a technology-specific structure that predates 2023); (iii) the *policy-case* WACC is *higher* than R&D for Solar and Wind in 2021–24 (tax-equity financing is dearer) and lower in 2025. Nominal WACC, real WACC, interest rate and ROE are mechanically linked and are never entered together; FCR/CRF are used as the single summary of financing cost.

### 8.2 Why CAPEX can rise while policy-adjusted LCOE falls (Q4)

![F05](figures/F05_policy_wedge.png)

**Table 8.2 — Decomposition of the 2030 policy wedge, $/MWh** (`tables/T_policy_wedge_decomposition.csv`)

| Technology | Vintage | R&D LCOE | Policy LCOE | of which: higher policy WACC | of which: tax credit | Wedge (% of R&D) |
|---|---|---|---|---|---|---|
| Solar | 2022 | 20.59 | 20.69 | +0.04 | 0 | +0.5% |
| Solar | 2023 | 32.20 | 18.85 | +3.37 | −16.71 | −41.4% |
| Solar | 2024 | 35.43 | 21.26 | +3.68 | −17.85 | −40.0% |
| Solar | 2025 | 34.93 | 34.29 | −0.61 | 0 | −1.8% |
| Wind | 2022 | 20.77 | 21.77 | +0.93 | 0 | +4.8% |
| Wind | 2023 | 23.26 | 9.31 | +4.12 | −18.08 | −60.0% |
| Wind | 2024 | 26.76 | 12.11 | +4.17 | −18.83 | −54.8% |
| Wind | 2025 | 30.89 | 30.35 | −0.49 | 0 | −1.7% |

In the 2023 vintage Solar CAPEX rose 38% and R&D LCOE 56%, yet policy LCOE *fell* from $20.7 to $18.9/MWh because a $16.7/MWh production-credit term more than offset both the underlying increase (+$11.6) and the dearer tax-equity capital (+$3.4). For Wind the credit term ($18.1/MWh) took policy LCOE to $9.3/MWh — the cheapest 2030 generation option in any ATB vintage examined.

**The 2025 cliff.** In the 2025 vintage the credit is worth −28% (Solar) and −48% to −58% (Wind) for commercial-operation years 2024–2029 and −2% from 2030 onward (Figure 5B). The 2023 and 2024 vintages carried the credit to 2040 and beyond. This is a data fact; the interpretation that it reflects the July 2025 federal phase-out of the wind/solar credits for later in-service dates is consistent with the timing but is not verified from ATB documentation (the ATB site was not reachable during this study).

**Which economics does the queue follow?** Wind's 2023 share jump lines up with the policy-adjusted ranking (Wind ≪ Solar), not the R&D ranking (Wind < Solar by 30–40%). Solar's share stopped falling only in 2024–25. Gas's rise from 2024 is consistent with neither. On the evidence, *policy-adjusted* economics are more consistent with the renewable-pair behaviour than underlying economics; for the Gas/Battery shifts neither is consistent. Note that the queue response to the IRA preceded the ATB that encoded it (Section 9.2).

### 8.3 Differential financing exposure (Q6)

Same shock, unequal impact (`tables/T_financing_exposure.csv`; Figure 7B): holding every 2022 cost fixed and applying only the 2023 FCR, 2030 LCOE rises 20.2% (Solar, exact), 12.9% (Wind, exact) and 6.3% (Gas — constructed at 55% CF, ATB 2023 heat rate 6.24 MMBtu/MWh, $3.50/MMBtu, FCR ≈ CRF(WACC, 30) × the 2020 project-finance factor 1.071). A uniform interest-rate increase is therefore not composition-neutral: it moves the *relative* economics against capital-intensive, zero-fuel technologies by roughly 3:2:1 (Solar:Wind:Gas). This is an economically coherent mechanism by which the 2023–24 financing revisions could favour Gas in the queue; the queue data are consistent with it (Gas share rises from 2024) but cannot confirm it (the same period saw the Texas load-growth narrative, and the 2025 vintage reversed the WACC increase while Gas entries accelerated further).

Pooled correlations of WACC/FCR revisions with subsequent share changes are ≈0 (|ρ| ≤ 0.18), as expected when the revision is common to all technologies: a common shock cannot show up in a cross-technology share correlation unless interacted with exposure, which the sample cannot support.

---

## 9. Relationship to ERCOT Queue Composition

### 9.1 What changed in the queue

![F01](figures/F01_queue_composition_annual.png)

**Table 9.1 — Share of new ERCOT queue entries (MW-weighted, calendar year)**

| Year | Battery | Gas | Solar | Wind | Total new entries (GW) |
|---|---|---|---|---|---|
| 2019 | 4.4% | 9.3% | 70.8% | 15.4% | 34.8 |
| 2020 | 26.6% | 10.2% | 59.7% | 3.5% | 33.5 |
| 2021 | 41.6% | 7.2% | 46.2% | 4.9% | 41.5 |
| 2022 | 49.1% | 6.6% | 38.7% | 5.6% | 52.5 |
| 2023 | 52.7% | 6.2% | 25.2% | 15.8% | 69.8 |
| 2024 | 48.2% | 16.6% | 22.2% | 13.0% | 84.6 |
| 2025 | 30.9% | 28.6% | 24.0% | 16.5% | 80.1 |
| 2025 Q3–Q4 only | 18.8% | 38.9% | 28.3% | 14.0% | 42.3 |

### 9.2 Timing

![F02](figures/F02_queue_quarterly_events.png)

- Wind: 0.4–0.5 GW/quarter through 2022Q2; 1.4 GW in 2022Q3 (the IRA quarter); 2.3 and 4.7 GW in 2023Q1–Q2 — *before* ATB 2023 (24 July 2023).
- Gas: ≤2.7 GW/quarter through 2023; 3.4 GW (2024Q1), 6.9 GW (2024Q3), 5.3 and 11.1 GW (2025Q3–Q4). No ATB vintage shows an absolute Gas cost improvement over this period.
- Battery: 5.7–12.8 GW/quarter from 2023Q1 to 2025Q1 (median 10.2); 2.6 GW in 2025Q3.

### 9.3 Association summary

![F10](figures/F10_association_summary.png)

Across 23 pooled predictors × 2 timings, no pooled correlation with the expected (negative) sign exceeds |ρ| = 0.35; those with the expected sign (CAPEX revisions, FOM revision) are small and fragile; those with |ρ| ≥ 0.5 (policy LCOE revision, change in tax-credit wedge at t+1: +0.54 to +0.57, n = 7) have the *wrong* sign at the t+1 timing because the 2023 response was contemporaneous and the 2024 "unfavourable" policy revision was followed by rising Solar and Wind shares in 2025.

Per technology (`tables/T_association_by_technology.csv`), the only pattern with a consistent, expected sign is Battery: CAPEX level, CAPEX revision and CAPEX rank versus the next year's share change, ρ = −0.70 / −0.80 / −0.95 (n = 4–5). Gas shows the opposite sign on every absolute level and revision measure (CAPEX level ρ = +0.60, n = 6; share vs own CAPEX r = +0.82, n = 7), with the single exception of the change in its CAPEX relative to the cross-technology median (ρ = −0.60, n = 5), which captures the 2024 episode only. Solar and Wind show no consistent within-technology pattern.

### 9.4 Market controls (context only)

Gas share against year-level Henry Hub r = −0.17, DAM price −0.41, firm headroom −0.67 (n = 7). Headroom is the only market variable with a notable correlation with the Gas surge and, being a scarcity signal, it points to a reliability/firming driver rather than to ATB cost economics. Battery share against DAM +0.30 (n = 6). None of these changes the ATB conclusions; they are not modelled further.

---

## 10. Battery Case Study (Q7)

![F08](figures/F08_battery.png)

**What can be learned across the schema break** (`tables/T_battery.csv`):

| Vintage | CAPEX | OCC | CFC | GCC | FOM | CAPEX (2023$) | Battery/Gas CAPEX | Share (same year) |
|---|---|---|---|---|---|---|---|---|
| 2019 | 810 | — | — | — | 32.9 | 1,007 | 0.95 | 4.4% |
| 2020 | 817 | — | — | — | 20.4 | 992 | 0.83 | 26.6% |
| 2021 | 784 | — | — | — | 19.6 | 935 | 0.79 | 41.6% |
| 2022 | 895 | — | — | — | 22.4 | 1,053 | 0.91 | 49.1% |
| 2023 | *none* | 1,204 | — | — | 30.1 | — | — | 52.7% |
| 2024 | 1,451 | 1,300 | 51.2 | 100.0 | 32.5 | 1,511 | 1.03 | 48.2% |
| 2025 | 1,229 | 1,084 | 40.3 | 104.1 | 43.4 | 1,229 | 0.82 | 30.9% |

1. **2019–2022 (comparable CAPEX schema):** projected 2030 CAPEX was flat-to-falling in real terms (−7% 2019→2021, +13% in 2022) while Battery's queue share rose from 4% to 49%. The share growth coincided with *stable and low* expected cost — Battery was the cheapest or second-cheapest $/kW option in every vintage — but cannot be attributed to *improving* expectations, because they were not improving after 2021.
2. **2023 (OCC only):** OCC of $1,204/kW is 35% above the 2022 CAPEX; since CFC alone would add ≈4% (2024–25 CFC/OCC = 3.7–3.9%), the 2023 vintage implied a large upward reset even though no CAPEX was published. Share peaked this year.
3. **2024–2025:** CAPEX (= OCC + CFC + GCC) $1,451 → $1,229; the 2025 revision is the largest favourable CAPEX revision for any technology in the sample (−15.3%; OCC −16.6%), and the 2030→2040 expected decline steepened to −19%. Fixed O&M, however, rose in every vintage (2021→2025: +121%). Battery share fell to 31% in 2025 and to 19% in 2025H2.
4. **Verdict:** the growth in Battery share coincided with low but not improving forward economics (2020–22); the decline coincided with the 2024 upward reset (consistent) and then continued through the 2025 favourable revision (inconsistent). ATB economics are not sufficient to explain the Battery trajectory. *Plausible omitted drivers — ERCOT ancillary-service price compression as storage saturated, the shift of developer attention to firm capacity under load-growth expectations, and interconnection-process changes — are speculation, not findings of this study.*
5. Battery has no LCOE or CF in the ATB sense (its "CF" of 0.167 is 4 h/24 h); no storage-cost-per-MWh metric is constructed, and no comparison of Battery with generation LCOE is made.

---

## 11. Robustness and Alternative Forecast Horizons (Q5, Q8)

### 11.1 Capacity factor (Q5)

Solar CF revisions are within ±4.5% (0.270–0.282); Wind within ±3.5% (0.459–0.475). Their LCOE contributions are the smallest term in every decomposition (|contribution| ≤ 4.6 log points; Figure 4). CAPEX per expected MWh of annual output (CAPEX/(8760·CF)) rose 2022→2025 from $318 to $489 (Solar, +54%) and $230 to $406 (Wind, +77%): technologies became more capital-intensive without becoming more productive. CF neither offsets nor amplifies the CAPEX story; it is not a driver in this period. Gas CF is not published after 2020 and Battery CF is not a CF; neither is used.

### 11.2 Forecast horizons (Q8)

`tables/T_horizons.csv`. Comparable 2030/2035/2040 forecasts exist for all four technologies in every vintage that has CAPEX. Correlations of the one-vintage CAPEX revision with the next share change, pooled (n = 20): 2030 horizon ρ = −0.03, 2035 +0.16, 2040 +0.28 (release-window timing: +0.02, +0.17, +0.14). Longer horizons do *worse*, not better. The term-structure slope (2040−2030) is likewise uninformative pooled (ρ ≈ 0.0–0.15) and has the wrong sign within Gas and Solar (technologies whose expected improvement steepened lost or did not gain share). **The queue is not better explained by long-run than by near-term ATB expectations.**

### 11.3 Sensitivity of the main findings

| Finding | Alternative specification | Result |
|---|---|---|
| Decomposition (Findings 1–2, 4) | 20-year CRP LCOE instead of 30-year (FCR implied from the identity, which reproduces the published 20-yr FCR exactly where both exist) | Solar 2023: net +41.4 log points, financing 14.7 (35% vs 42% at 30-yr); Wind 2023: net +12.0, financing 10.8 (90% vs 120%). Ordering unchanged |
| Reset in real terms | GDP deflator instead of CPI-U | Not run; CPI-U is ATB's own deflator |
| Pair LCOE ratio (Finding 3) | Policy ratio instead of R&D; release window instead of calendar year | r = 0.71 / 0.54 vs 0.82; Spearman 0.6 → 0 |
| Association summary | Mean-of-quarterly shares instead of MW-weighted shares | Not re-run; the earlier package used mean-of-quarterly shares and reached the same null on CAPEX |
| Gas financing exposure | CF 45–60%, fuel $2.50–4.50/MMBtu (nine combinations) | Gas effect 5.2–8.1% (6.3% at the base case); Solar:Wind:Gas ordering unchanged |

---

## 12. Limitations

1. **Sample size.** Five comparable vintages for Solar/Wind; four revisions. Every correlation in this report is descriptive and can be overturned by one observation; none is presented as statistically significant.
2. **ATB as a proxy for developer expectations.** ATB is one public forecast published mid-year; developers use proprietary cost curves, PPA prices and interconnection studies. The Wind timing evidence shows ATB lagging the information developers acted on.
3. **Common causes.** The IRA (2022), the interest-rate cycle (2022–24), the Texas load-growth narrative (2024–25) and federal policy reversal (2025) each moved the ATB and the queue at the same time; no design here can separate "ATB caused" from "both responded".
4. **Definitional drift inside the ATB.** Dollar-year rebasing, GCC reporting, the changing meaning of "Market", and the Gas O&M redefinition are handled explicitly, but any residual undocumented method change would appear here as a "revision".
5. **Queue data.** New-entry MW from the LBNL file measure proposals, not outcomes; 2025Q3–Q4 may be revised in later LBNL releases; the four-technology share ignores other technologies.
6. **Gas.** No LCOE, CF or fuel-price series after 2020; the Gas financing benchmark is a construction with stated assumptions.
7. **Battery.** No cost-per-MWh metric exists in the ATB for storage; the 2023 break is bridged only qualitatively.
8. **2025 vintage documentation.** The 2025 dollar year and the meaning of the "Exp" case are assumed from pattern and from the data; the ATB website was unreachable during the study. "Exp" is empirically a cost trajectory ~4% above R&D for Solar (identical for Wind/Gas) with identical financing, and is not used.

---

## 13. Conclusions

**When ERCOT developers changed what they were putting into the interconnection queue, did those changes correspond to changes in the expected economics of the competing technologies?**

Partly. The evidence supports three specific correspondences and rejects the general one:

- *Supported:* the shift within the renewable pair toward Wind (2023) corresponds to a large change in Wind's expected LCOE relative to Solar — driven by O&M and financing terms rather than CAPEX — and to an even larger change in policy-adjusted LCOE. Battery's share peaked and fell as its expected CAPEX reset upward (2024).
- *Not supported:* absolute CAPEX levels, CAPEX revisions (nominal or real), CAPEX-based relative measures, cost ranks, capacity-factor revisions, financing revisions and longer-horizon or term-structure measures have no consistent relationship with subsequent queue-share changes. The largest composition change of the period — Gas from 6% to 29–39% of new entries — occurred while every absolute ATB Gas cost measure worsened; the only consistent relative measure (Gas's $/kW rank, which improved in 2023–24 because the other technologies' CAPEX rose faster) reversed in 2025 while Gas entries peaked.

**Which components of expected economics are most consistent with developer behaviour?** Relative LCOE within a technology class, and the tax-credit wedge, with the caveat that the queue moved on the policy itself before the ATB reflected it. **Which are least consistent?** Absolute CAPEX at any horizon, and any Gas cost measure. The most important analytical lesson from the ATB side is that between 2022 and 2025 the published cost reset was roughly half hardware, one quarter financing, and the remainder dollar-year and reporting-definition changes — and that the uniform 2023 financing shock had a technology-differentiated effect (Solar ≈ 3 × Gas) that a CAPEX-only reading of the ATB cannot see.

---

## Key Empirical Findings

| # | Finding | Type | Magnitude | Direction vs cost hypothesis | n | Primary limitation |
|---|---|---|---|---|---|---|
| 1 | 2022→2025 R&D LCOE change decomposes into CAPEX 32.5/37.6, financing 13.6/5.7, FOM 7.4/−6.3, CF −0.7/+2.5 log points (Solar/Wind); 16.3 log points of the CAPEX term is dollar-year rebasing | Data fact | +53 / +40 log points net | n/a | 3 steps × 2 tech | 2025 dollar year assumed |
| 2 | GCC first reported in 2024 (≈$100/kW): 39–70% of 2023→2024 CAPEX increases | Data fact | $100–108/kW | n/a | 4 tech | Whether 2023 OCC embedded GCC unknown |
| 3 | 2023 real-WACC revision +157 to +184 bp for all technologies; LCOE effect 20.2% Solar, 12.9% Wind, ≈6.3% Gas at fixed costs | Data fact (Gas constructed) | 3:2:1 exposure | Consistent with Gas gaining share; untestable | 3 tech | Gas FCR approximated |
| 4 | Wind 2023 LCOE increase: financing +13.5 > net +11.3 log points; without WACC revision Wind LCOE would have fallen | Data fact | +13.5 vs +11.3 | n/a | 1 step | — |
| 5 | Solar/Wind LCOE ratio 1.00 → 1.38 → 1.13; Wind share of pair 10% → 39% → 41%; r = 0.82 (LCOE), 0.06 (CAPEX) | Association | Δ ratio +0.38; Δ share +26 pp | Supports (relative LCOE); CAPEX does not | 5 | Contemporaneous only; IRA common cause |
| 6 | Policy wedge at 2030: ≈0 (2021–22) → −41%/−60% (2023–24) → −2% (2025); 2025 vintage removes credit for COD ≥ 2030 | Data fact | −17 to −19 $/MWh | Supports for Wind timing | 5 vintages | Interpretation of 2025 cliff unverified |
| 7 | Wind queue surge (2023Q1–Q2) after IRA, before ATB 2023 | Data fact | 0.4 → 4.7 GW/quarter | ATB lags developers | quarterly | — |
| 8 | Gas share vs own CAPEX level r = +0.82; share up 6% → 29% while CAPEX +51% nominal / +28% real; Gas $/kW rank 4th → 2nd (2022→24) then 3rd (2025) | Association | +23 pp | Contradicts (absolute); relative rank consistent for 2024 only | 7 | Omitted drivers; $/kW rank is not a competitiveness measure |
| 9 | Battery: share fell after +62% CAPEX reset (2022→2024) but fell further after −15% revision (2025) | Association | −22 pp | Mixed | 5 | Schema break; 2025 window 2 quarters |
| 10 | Pooled: no ATB measure has a correctly-signed correlation with the next share change stronger than \|ρ\| = 0.35 at either timing; the two stronger ones (0.54–0.57, n = 7) are wrong-signed; longer horizons (2035/2040) do worse than 2030 | Null result | — | Does not support | 7–23 | Small n |
| 11 | ATB scenario spread: Solar 2030 CAPEX 70% → 25% → 40%; Gas 0 → 3% → 10% | Data fact | — | n/a | — | Not testable vs queue |

## What the Evidence Does Not Show

- It does **not** show that developers respond to ATB CAPEX levels or CAPEX revisions, at any horizon, in any dollar basis. Pooled and per-technology correlations are small, unstable, and for Gas and Solar wrong-signed.
- It does **not** show that ATB is a *leading* indicator of queue behaviour. Where alignment exists (Wind 2023) the queue moved first.
- It does **not** establish causation for the renewable-pair finding: a five-point contemporaneous correlation with one dominant step is consistent with a common cause (IRA).
- It does **not** explain the Gas surge or the 2025 Battery decline; no absolute ATB measure moves in the right direction for either, and the one relative measure that does (Gas's $/kW rank in 2023–24) reverses in 2025. Candidate drivers named in Sections 9–10 are untested speculation.
- It does **not** show that financing revisions predict share changes; it shows a mechanism (differential exposure) that is economically coherent and directionally consistent with 2024–25, nothing more.
- It does **not** show that the 2023 "cost reset" was mostly transitory or mostly permanent; it shows NREL's own term structure treats it as partly transitory.
- It does **not** show that market prices (DAM, Henry Hub) or headroom explain composition; they were not modelled beyond context, in line with the earlier work.
- It does **not** compare Battery economics with generation economics on a $/MWh basis, because the ATB provides no valid storage LCOE.

---

## Appendix A — Methodology: derived variables and exclusions

See `METHODOLOGY_APPENDIX.md` (same directory) for the full variable dictionary, exclusion list, dollar-year table and reproduction steps.

## Appendix B — Files

| Path | Content |
|---|---|
| `scripts/01_build_rich_atb.R` | Builds `data/ATB_rich_long.csv` (173,480 rows) and `data/atb_dollar_years.csv` from the full audit file |
| `scripts/02_build_panels.R` | Builds `data/ATB_case_panel_2030_2035_2040.csv`, `data/ATB_annual_baseline_panel.csv`, `data/ERCOT_queue_*.csv`, `data/ATB_ERCOT_annual_merged.csv` |
| `scripts/02b_analysis_tables.R` | Builds all `tables/T_*.csv` and the figure inputs |
| `scripts/03_figures.R` | Renders `figures/F01`–`F11` |
| `EXECUTIVE_SUMMARY.md` | One-page summary |
| `METHODOLOGY_APPENDIX.md` | Variable dictionary and exclusions |

Sources consulted for ATB conventions: [ATB 2024b financial cases](https://atb.nrel.gov/electricity/2024b/financial_cases_&_methods), [ATB 2023 changes (dollar year 2020→2021, +4.7%)](https://atb.nrel.gov/electricity/2023/changes_in_2023), [ATB 2024 definitions (2022 USD, CPI-U)](https://atb.nrel.gov/electricity/2024/2023/definitions), [2023 ATB launch (webinar 24 July 2023)](https://www.nrel.gov/news/detail/program/2023/informing-energy-transitions-the-2023-electricity-annual-technology-baseline), [2024 ATB data release (24 June 2024)](https://data.openei.org/submissions/6006).

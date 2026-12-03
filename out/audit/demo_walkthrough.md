# Demo walkthrough: Queue → Project → Cost (pjm_beta_v2dp)

Start: `scripts/demo_v2dp.sh`, then open http://localhost:3000 (it lands on Queue). Branch `demo-simplify`.

Every number on the three screens is listed below in screen order. For each one:
- **Means:** what it says, in one sentence.
- **From:** where the site gets it (engine route + field, a committed file, or user input).
- **How:** how the model produces it.
- **AG2-411:** the value for the demo project (Solar, 63 MW, PENELEC/PA, TC2 non-RRI, in studies).

## The model in five lines (what "How" refers to)

- **v2 base hazard.** `pjmq.model_v2` gives, for every project and quarter, the chance of each one-quarter move: withdraw, sign an IA, reach COD, or stay. Inputs are technology, size, service, entry year, stage, time in stage and queue position (the project's actual MW and count ahead at 2025Q4). It was fit on the v2q panel through 2025Q4. Withdrawal after IA uses observed 2021+ rates.
- **DP layer (TC1/TC2 projects in studies only).** In a cycle's decision-point (DP) quarter, the chance of withdrawing is set to that DP's pooled share: TC2 DP3 = 33.1% (43/130), RRI projects 10% (9/90). Before the cycle's final DP, IA is capped at a small floor (0.06% per quarter).
- **IA lag.** After the final DP, survivors sign their IA on a measured lag: 12.9% in the DP quarter, 75.3% one quarter later, 11.8% two quarters later (weights from TC1's 85 final-DP survivors, Ticket 13d).
- **Known 2026Q3 status.** PJM's export is known through 2026Q3 (the forecast origin stays 2025Q4):
  - projects withdrawn by then get withdrawal with probability 1 in that quarter;
  - projects in service by then get COD with probability 1;
  - projects still active are conditioned on not withdrawing in 2026Q1–Q3;
  - 509 projects in closed queues (moved to Cycle 1) get no forecast.
- **Exact chain vs Monte Carlo.** Chaining the per-quarter tables gives the exact cumulative probabilities in `outcomes.quarters[]`. The Monte Carlo draws 10,000 random paths from the *same* tables, which adds path-level timing (the COD histogram that the Cost screen values). The two must agree within 4 Monte Carlo standard errors (the parity badge).

Horizons are counted from the end of 2025Q4: 1 year = 4 quarters (by 2026Q4), 2 years = 8 (by 2027Q4), 3 years = 12 (by 2028Q4).

---

## Screen 1: Queue (`/queue`)

**Source for every number on this screen:** `web/data/queue_overview_v2dp.json`, written by `research/export_queue_overview_v2dp.py`.
- The script runs the engine in process on the same path as `/api/compare/outcomes`, over all 1,259 active records.
- It sums per-project outputs: `outcomes.quarters[k]` for counts, × `project.mw` for GW, and `outcomes.next_dp`.
- An expected count is a sum of probabilities, so 80.4 means "about 80 projects".
- The page is static: it does not call the engine.

### a) Population tiles

| Shown | Means | From / how | Value |
|---|---|---|---|
| Active in the queue | Projects active in LBNL data at the end of 2025Q4. | Records snapshot `pjm_v2q_tc1patch_thru2025_v2`, `final_event == censored` | **1,259 · 141.2 GW** |
| Forecast | Projects the model forecasts; everything below is about these. | `outcomes.available == true` | **736 · 78.0 GW** |
| Queue closed | Projects in queues PJM closed and moved to Cycle 1; no forecast. | `population_flag == closed_queue` (artifact `project_status.csv`) | **509 · 54.7 GW** |
| Outside model support | Too large for their technology, or more than 40 quarters in stage; no forecast. | `support.level == OUT_OF_SUPPORT` | **14 · 8.5 GW** |

The tiles add up: 736 + 509 + 14 = 1,259. These 736 are the engine's numbers. The "750" status-doc headline included the 14 not-supported projects (Ticket 16).

### b) "What happens to the 736 forecast projects": one stacked bar per horizon

| Segment | Means | How | 1y / 2y / 3y (count) | GW at 1y / 2y / 3y |
|---|---|---|---|---|
| Withdraw before IA (red) | Projects expected to leave before signing an IA. | v2 base hazard + DP layer (DP3 2027Q1 drives the jump) + known 2026Q3 withdrawals | **80 / 125 / 125** | 7.3 / 11.9 / 11.9 |
| Withdraw after IA (amber) | Projects expected to leave after signing. | Observed 2021+ post-IA rates + known 2026Q3 withdrawals | **66 / 114 / 156** | 4.2 / 9.5 / 14.3 |
| Reach COD (green) | Projects expected to come online. | v2 COD hazard (from studies or after IA) + known 2026Q3 in-service | **66 / 108 / 147** | 7.0 / 11.6 / 16.0 |
| Still waiting (gray) | Still in studies or holding an IA. | Remainder: 736 − the three above | **523 / 389 / 308** | 59.5 / 44.9 / 35.7 |

- **Signed IA line.** New IAs signed, cumulative: **43 / 148 / 148** (7.0 / 20.7 / 20.7 GW).
  - This is a separate line, not a segment. A project that signs is still "waiting" or later reaches COD or withdraws after IA.
  - The 1-year figure is mostly TC1 (43 of 43). The 2-year jump is TC2 signing after DP3, on the IA lag.
  - Nothing is added in year 3, because TC2 is fully resolved by 2027Q3 and non-cycle projects already hold IAs.
- **"beyond validated horizon"** (2- and 3-year rows; hover for the list):
  - Withdrawal before IA and still waiting were backtested to 4 quarters only.
  - IA, COD and withdrawal after IA were backtested to 12 quarters.
  - Source: `outputs.*.validated_horizon_quarters`.
- **Table view** (expand): the same numbers with GW.

### c) By group (same bars, one card per group)

| Group | Projects · GW | WD before IA 1/2/3y | WD after IA | COD | Still waiting | Signed IA |
|---|---|---|---|---|---|---|
| TC1 | 84 · 13.4 (50 in studies, 34 IA) | 7 / 7 / 7 | 3 / 11 / 17 | 5 / 9 / 14 | 70 / 58 / 46 | 43 / 43 / 43 |
| TC2 (non-RRI) | 201 · 18.4 (all in studies) | 72 / 115 / 115 | 0 / 4 / 13 | 0 / 2 / 6 | 129 / 80 / 68 | 0 / 86 / 86 |
| TC2 RRI | 23 · 6.5 (all in studies) | 1 / 4 / 4 | 0 / 1 / 3 | 0 / 1 / 2 | 22 / 18 / 15 | 0 / 20 / 20 |
| Non-cycle IA holders | 428 · 39.7 (all hold an IA) | 0 / 0 / 0 | 64 / 98 / 123 | 61 / 96 / 126 | 304 / 234 / 179 | already signed |

Group is `outcomes.cycle_group` (artifact `project_status.csv`). All 428 non-cycle forecast projects hold an IA, so the label is exact.

What drives each group:
- **TC2 non-RRI.** 68 of the 72 withdrawals in year 1 are known 2026Q3 (DP2) withdrawals from the export. The next 43 are DP3 (2027Q1).
- **Non-cycle.** These have no DP. Base hazards only; the engine warns these withdrawals are under-predicted (`dp_warnings`).

### d) Next decision point: TC2 DP3, 2027 Q1

| Shown | Means | From / how | Value |
|---|---|---|---|
| Projects expected to face it | Expected number of TC2 projects still in studies when DP3 opens. | Σ `next_dp.p_exposed` (each project's chance to still be in studies at the start of 2027Q1) | **150** (18.4 GW) = non-RRI 128.3 + RRI 21.6 |
| Expected withdrawals there | Expected withdrawals at DP3 itself. | Σ `next_dp.p_withdraw_at_dp` = Σ p_exposed × DP share | **45** (4.6 GW) = non-RRI 42.4 + RRI 2.2 |
| Per-group lines | The same split by RRI, with the DP share. | `next_dp.withdrawal_share` (33.1% / 10%) | as above |

`next_dp.n_exposed` in the API is 132.2 for non-RRI. It is larger than 128.3 because it also counts the 4 unsupported TC2 projects (Ticket 16).

Footer: model, data version, artifact manifest hash (`f884dbdccd58…`, built 2026-12-02 from b06f67b), origin, and generated date.

---

## Screen 2: Project (`/projects`)

**Source:** `POST /api/compare/forecast {profile: {label, source: "existing", project_id}}`. This returns the forecast record; all v2dp fields are in its `outcomes` block.

**Picker:**
- Searches meta's 1,259 PJM records (`GET /api/compare/meta → existing_projects.items`) by queue ID, zone, state or county.
- Tags ("Queue closed", "Not supported", "Withdrawn by 2026 Q3", "In service by 2026 Q3") come from the git-ignored `web/data/project_tags_v2dp.json`, written by the same export script.
- Project names are not in the data (the records snapshot has no name column), so the card shows the queue ID only.

### Project card

| Shown | From | AG2-411 |
|---|---|---|
| Queue ID | `project.queue_id` | AG2-411 |
| Technology | `project.technology` | Solar |
| Size | `project.mw` | 63 MW |
| Zone / state | `project.zone`, `project.state` (LBNL transmission owner) | PENELEC / PA |
| Queue group | `outcomes.cycle_group` (+ "RRI" if `outcomes.rri`) | TC2 non-RRI |
| Stage | `project.current_stage` / `ia_status` | In studies |
| Time in queue | `project.quarters_in_queue` (to 2025Q4) | 20 quarters (entered 2021 Q1) |

### Outcome outlook (stacked bars, each sums to 100%)

From `outcomes.quarters[3]`, `[7]` and `[11]` (exact chain, cumulative). All values are whole-number percentages.

| Segment | Means | How | AG2-411 1y / 2y / 3y |
|---|---|---|---|
| Withdraw before IA | Chance it withdraws before signing. | Base hazard, conditioned on no withdrawal through 2026Q3 (known active); then DP3 in 2027Q1 removes 33.1% of whoever is still in studies | **3% / 35% / 35%** (0.031 / 0.352 / 0.352) |
| Withdraw after IA | Chance it signs, then withdraws. | Observed 2021+ post-IA hazard after the signing quarter | **0% / 2% / 7%** (0.000 / 0.019 / 0.067) |
| Reach COD | Chance it is online. | v2 COD hazard (direct from studies, or after IA) | **0% / 2% / 5%** (0.002 / 0.019 / 0.045) |
| Still waiting | In studies or holding an unbuilt IA. | Remainder | **97% / 61% / 54%** |

Rows marked "beyond validated horizon" follow the same rule as on Queue.

### Lines under the bars

- **Chance of signing an IA** (`outcomes.quarters[k].ia`, shown only for projects still in studies): **0% / 65% / 65%**.
  - How: P(in studies at DP3) × (1 − 33.1%) ≈ 0.965 × 0.669 = 0.646. Survivors then sign on the IA lag in 2027Q1–Q3.
  - Before DP3, only the tiny pre-final-DP floor applies (0.3% by 1 year).
  - The old site showed this as "40%+". The cap is gone here.
- **Next decision point** (`outcomes.next_dp`):
  - Shown as: "TC2 DP3, 2027 Q1: chance this project withdraws there **32%**".
  - The 32% is `p_withdraw_at_dp` = `p_exposed` 0.965 × DP3 share 0.331 = 0.319.
  - This line is omitted when `next_dp` is null: IA holders, non-cycle, closed and unsupported projects.
- **IA timing, if it signs** (`timing.ia.p10 / p50 / p90`, among paths that sign within 3 years): most likely **2027 Q2**, 80% range **2027 Q1 – 2027 Q3**. That range is exactly the IA-lag window after DP3 (12.9% / 75.3% / 11.8%).
- **Note lines**:
  - `outcomes.ia_undated_note`: for the 98 executed IAs with no date, which start as IA holders at 2025Q4.
  - `outcomes.dp_warnings[].text`: for AG2-411, "Agreement lag measured on one cycle…" (the lag comes from TC1 only).
  - Non-cycle projects get the under-prediction warning instead.

### Status handling (other demo projects)

| Project | What the screen shows | From |
|---|---|---|
| AC2-186 (non-cycle IA holder, Solar 10 MW) | Bars 1y/2y/3y: WD after IA 2% / 8% / 13%; COD 21% / 36% / 47%; still waiting 77% / 56% / 40%. IA line says "already signed". No DP line. Under-prediction note. | `outcomes.quarters`, `dp_warnings` |
| AH2-010 (closed queue) | "Queue closed (moved to Cycle 1). Not forecast." No bars, no Monte Carlo, no cost button. | `outcomes.population_flag == closed_queue` |
| AC1-164 (not supported) | "Outside model support" with the reason "320 MW is outside the 1st–99th percentile of PJM Solar projects (1–305.3 MW)". | `support.level`, `support.reasons` |
| AC1-043 (withdrawn by 2026Q3) | Badge plus the note "withdrawal with probability 1 in 2026Q1". The bars are 100% withdraw after IA from year 1. | `outcomes.known_status_2026q3`, `known_status_note` |

### Simulated futures (Monte Carlo), collapsed section

This is the existing `SimulationPanel`, calling `POST /api/compare/simulate`.
- **Default settings:** scenario `pjm.v2dp.default`, seed 12345, 10,000 paths, 40 quarters. All four can be changed.
- **How:** paths are drawn from the same per-quarter tables as the bars.

| Shown | Means | From | AG2-411 |
|---|---|---|---|
| Parity badge | The simulation agrees with the exact chain within 4 Monte Carlo standard errors. | `validation.status`, `projects[].parity` | ✓ reconciles |
| IA timing (80% of IA paths) | When simulated paths that sign do so. | `ia_timing.p10/p50/p90` | 2027 Q1 – 2027 Q3, median 2027 Q2 |
| Reach IA within 40q | Share of paths that sign. Whole %, no 40%+ cap on this screen. | `ia.p_ia[-1].simulated` | **65%** (6,462 of 10,000) |
| Operation timing | When simulated paths reach COD. | `operation_timing.p10/p50/p90` | 2027 Q4 – 2034 Q2, median 2030 Q3 |
| Operation within 40q | Share of paths that reach COD. | `operation_timing.event_count / n_paths` | **19%** (1,911 of 10,000) |
| IA histogram | Share of all paths signing in each quarter. | `ia_timing.histogram` | tall bar at 2027 Q2 |
| Representative paths (20) | Paths at evenly spaced quantiles; ● IA, ■ COD. | `representative_paths` | e.g. "IA in 2027Q2; operation in 2029Q1" |

On "Operation within 40q": the old site showed the coarse band "under 5%" here. That band is the 12-quarter value, so it was mislabeled for 40 quarters.

Button **"See the cost for this project"** → `/waste-estimator?queue_id=AG2-411`. The Monte Carlo run above is cached in the browser session and reused there.

---

## Screen 3: Cost (`/waste-estimator`)

Header: "Cost of delay: value lost if this project comes online later than planned." Under it: "Withdrawal costs (deposits, time held) are not included yet."

| Shown | Means | From | AG2-411 |
|---|---|---|---|
| Project line | The selected PJM record and its pricing zone. | `?queue_id=` → meta record; pricing zone from the queue-zone crosswalk | AG2-411 · Solar · 63 MW · PENELEC (pnode 51300) |
| COD distribution ready | The simulated COD histogram to value. | Cached simulate result (`operation_timing.histogram`) | reused from the Project screen; 10,000 paths, 40 q, seed 12345 |
| Simulated operation timing | Median and 80% range of COD among paths that reach it, plus the share reaching COD. | `operation_timing` | 2030 Q3 (2027 Q4 – 2034 Q2) · 19% within 40q |
| Inputs | Developer assumptions (user input). | form | own price $40/MWh, CF 22%, margin 60%, discount rate 8%, reference COD 2027Q1 |
| Annual operating cash flow | One year of operating cash flow at full output. | `revenue.annual_operating_cash_flow` | **$2.91M** |
| Operating cash-flow PV at reference COD | 25 years of cash flow valued today, if online in the reference quarter. | `pv_loss.pv_reference` | **$28.80M** |
| Expected PV loss from delay | Average value lost vs the reference COD, over the paths that reach COD by 2035Q4. | `pv_loss.mean` | **$7.00M** (over 1,911 of 10,000 paths) |
| Loss per quarter of delay | Value lost per quarter of delay just past the reference. | `pv_loss.loss_per_quarter_of_delay` | **$549k** (1.9% of PV) |
| Value by COD quarter table / charts | PV and loss for each simulated COD quarter, with each quarter's share of valued paths. | `pv_loss.by_quarter[]` | e.g. 2027 Q3: 4.4% of paths, PV $27.71M, loss $1.09M |
| Detailed analysis: p10 / p50 / p90 | Spread of the loss across valued paths. | `pv_loss.p10/p50/p90` | $1.62M / $6.80M / $12.32M |
| Later paths: loss at least | Lower bound for paths with no COD by 2035Q4. | `pv_loss.censored_lower_bound` | ≥ $14.39M if COD were 2036Q1 |

### Cost formula, worked for AG2-411

Code: `research/financial_layer/financial_impact/core.py`.

1. **Generation:** 63 MW × 8,760 h × 0.22 = **121,413.6 MWh/yr**.
2. **Revenue:** 121,413.6 × $40 = **$4,856,544/yr**. Cash flow = revenue × 60% margin = **$2,913,926/yr**.
3. **Annuity factor** (25 years, 8%): A = (1 − 1.08⁻²⁵) / 0.08 = **10.6748**.
4. **Timing:** valuation date = end of 2025Q4 (start of 2026Q1). Reference COD 2027Q1 → t_ref = 4 quarters / 4 = **1.0 year**.
5. **PV at reference COD:** $2,913,926 × 10.6748 × 1.08⁻¹·⁰ = **$28.80M**.
6. **Loss for each simulated COD quarter q:** t_q = (q − 2026Q1) / 4 years, and loss(q) = $2,913,926 × 10.6748 × (1.08⁻¹·⁰ − 1.08^(−t_q)). Example: COD 2030Q3 (the median COD) gives t = 4.5, a PV of $22.00M and a loss of **$6.80M**. That equals the p50 loss, because loss rises with COD quarter.
7. **Expected loss:** the weighted average of loss(q) over the histogram, weighted by path counts, over the 1,911 paths that reach COD by 2035Q4 = **$7.00M**.

Notes on step 7:
- Paths that withdraw or are still waiting at 40 quarters are **excluded, not counted as zero**. So this is a loss *conditional on reaching COD*, not an unconditional expected loss.
- One quarter of delay costs $28.80M × (1 − 1.08⁻⁰·²⁵) ≈ **$549k**.

### Price and status handling

- **No local PJM prices.** This machine has no `data/raw/pjm_lmp`.
  - `GET /api/compare/financial` reports `pjm_prices_available: false`, so "My own price" is selected by default.
  - If "PJM zonal price" is picked anyway, the calculation returns "PJM price data isn't on this machine. Use your own price."
- **Closed queue (AH2-010) / not supported (AC1-164).** The screen shows "Queue closed (moved to Cycle 1). No forecast, so there is no cost of delay to compute." (or the "Outside model support" version) instead of revenue.

---

## Monte Carlo vs exact outcomes: AG2-411

Exact values: `outcomes.quarters[k]` (forecast record).
Simulated values: `simulate → projects[0].outcomes.quarters[k]` (10,000 paths, seed 12345, 40 quarters).
Cumulative probabilities.

| Quarter (k) | Signed IA | Withdraw before IA | Withdraw after IA | COD | Still waiting |
|---|---|---|---|---|---|
| 4 (2026Q4) | 0.0029 / 0.0035 | 0.0307 / 0.0287 | 0.0000 / 0.0002 | 0.0017 / 0.0023 | 0.9675 / 0.9688 |
| 8 (2027Q4) | 0.6460 / 0.6462 | 0.3521 / 0.3512 | 0.0191 / 0.0194 | 0.0191 / 0.0203 | 0.6096 / 0.6091 |
| 12 (2028Q4) | 0.6460 / 0.6462 | 0.3521 / 0.3512 | 0.0665 / 0.0672 | 0.0451 / 0.0479 | 0.5363 / 0.5337 |
| 40 (2035Q4) | 0.6460 / 0.6462 | 0.3521 / 0.3512 | 0.2848 / 0.2869 | 0.1908 / 0.1911 | 0.1724 / 0.1708 |

Each cell is **exact / simulated**. The largest gap is 0.003 (COD at 12 quarters), within Monte Carlo noise.

The badge checks this formally: for example, P(IA, 2 years) is 0.6460 exact vs 0.6462 simulated, a difference of 0.04 standard errors against a tolerance of 4.

**Why have both?** The exact chain gives the probabilities on the Project screen. The simulation gives *paths*, which supply the COD-quarter histogram, and the Cost screen values that histogram. COD at 40 quarters = 0.1911 simulated is the 1,911 paths behind the $7.00M.

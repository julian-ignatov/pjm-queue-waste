# ERCOT Interconnection Queue Analysis — Package for Individual-Project Dashboard

This document consolidates all available ERCOT-specific data from the LBNL queue analysis and ERCOT public sources. Organized by the 7 sections requested.

---

## 1. Project-Level Completion Probability Inputs

### Completion Rate by Technology (ERCOT resolved projects only)

| Technology     | Completed | Total | Completion Rate |
|---------------|-----------|-------|----------------|
| Other          | 137       | 270   | 50.7%          |
| Coal           | 17        | 37    | 45.9%          |
| Gas            | 88        | 201   | 43.8%          |
| Wind           | 185       | 508   | 36.4%          |
| Battery        | 45        | 182   | 24.7%          |
| Solar          | 118       | 538   | 21.9%          |
| Solar+Battery  | 13        | 13    | 100.0% (tiny n)|

### Completion Rate by Size Bucket

| Size (MW)   | Completion Rate | n   |
|------------|----------------|-----|
| 0–10       | 82.5%          | 97  |
| 10–50      | 32.3%          | 198 |
| 50–100     | 30.9%          | 278 |
| 100–250    | 36.1%          | 807 |
| 250–500    | 26.0%          | 273 |
| 500+       | 17.9%          | 117 |

### Completion Rate by Entry Period

| Entry Period | Completion Rate | n   |
|-------------|----------------|-----|
| 2000–2010   | 31.6%          | 389 |
| 2011–2015   | 37.2%          | 290 |
| 2016–2020   | 39.7%          | 575 |
| 2021–2025   | 25.6%          | 410 |

### National Model (Random Forest, AUC = 0.834)

A Random Forest model was trained on ~20,000 nationally resolved projects (2000–2020 cohort, operational vs withdrawn). The model is national, not ERCOT-specific — ERCOT is one of its input features. Top features by importance:

1. **log_mw** (project size, log-transformed) — most important by far
2. **mw_relative** (size relative to regional median)
3. **q_year** (entry year — later = worse)
4. **cohort_size** (queue congestion at entry)
5. **entity_freq** (how many projects the transmission operator handles)
6. **service type**, **resource type**, **region**, **utility**

ERCOT-specific effect: ERCOT has the highest average predicted success probability of any region (0.59 out-of-fold), compared to national average ~0.37 and CAISO at 0.28.

**Template project predictions (Random Forest, entry year 2020):**

| Project             | ERCOT | National Avg | CAISO |
|--------------------|-------|-------------|-------|
| 100 MW Solar       | 52.4% | 17.0%       | 15.0% |
| 100 MW Battery     | 61.5% | 17.6%       | 15.5% |
| 200 MW Gas         | 70.4% | 37.5%       | 36.1% |

**Caveat:** The model is trained on historical resolved projects. Probabilities reflect "resemblance to historically successful projects," not a calibrated forecast. Mean predicted probability is 0.37 vs actual base rate of 0.21 due to class-weight balancing. Use for relative ranking, not absolute probability.

---

## 2. Time-to-Resolution (Kaplan-Meier, ERCOT)

### Solar (n=924)
- Median time in queue: **70.9 months** (~5.9 years)
- Median time to OPERATION (completed only): **52.2 months**
- Median time to WITHDRAWAL: **39.9 months**
- Of resolved: 23.0% reached operation, 77.0% withdrew

| Years in Queue | % Still in Queue | % Exited |
|---------------|-----------------|----------|
| 1 yr (12 mo)  | 92.7%           | 7.3%     |
| 2 yr (24 mo)  | 85.7%           | 14.3%    |
| 3 yr (36 mo)  | 77.9%           | 22.1%    |
| 4 yr (48 mo)  | 67.2%           | 32.8%    |
| 5 yr (60 mo)  | 57.0%           | 43.0%    |

### Battery (n=867)
- Median time in queue: **>10 years** (curve never crosses 50% — most are still active)
- Median time to OPERATION (completed only): **47.2 months**
- Median time to WITHDRAWAL: **30.8 months**
- Of resolved: 23.2% reached operation, 76.8% withdrew

| Years in Queue | % Still in Queue | % Exited |
|---------------|-----------------|----------|
| 1 yr (12 mo)  | 98.8%           | 1.2%     |
| 2 yr (24 mo)  | 95.7%           | 4.3%     |
| 3 yr (36 mo)  | 91.2%           | 8.8%     |
| 4 yr (48 mo)  | 84.1%           | 15.9%    |
| 5 yr (60 mo)  | 71.5%           | 28.5%    |

Note: Battery KM median is "infinity" because battery is a newer technology — most ERCOT battery projects entered recently and haven't resolved yet (heavily censored). The 47-month median for completed ones and 31-month for withdrawals are more useful.

### Gas (n=294)
- Median time in queue: **>10 years** (heavily censored — many gas projects linger)
- Median time to OPERATION (completed only): **53.5 months**
- Median time to WITHDRAWAL: **139.6 months** (gas withdrawals are very slow)
- Of resolved: 42.5% reached operation, 57.5% withdrew

| Years in Queue | % Still in Queue | % Exited |
|---------------|-----------------|----------|
| 1 yr (12 mo)  | 93.4%           | 6.6%     |
| 2 yr (24 mo)  | 86.5%           | 13.5%    |
| 3 yr (36 mo)  | 76.7%           | 23.3%    |
| 4 yr (48 mo)  | 69.8%           | 30.2%    |
| 5 yr (60 mo)  | 64.2%           | 35.8%    |

### Wind (n=681)
- Median time in queue: **>10 years** (many older wind projects still active/lingering)
- Median time to OPERATION (completed only): **63.3 months**
- Median time to WITHDRAWAL: **198.9 months** (wind withdrawals are extremely slow)
- Of resolved: 36.8% reached operation, 63.2% withdrew

| Years in Queue | % Still in Queue | % Exited |
|---------------|-----------------|----------|
| 1 yr (12 mo)  | 98.5%           | 1.5%     |
| 2 yr (24 mo)  | 94.8%           | 5.2%     |
| 3 yr (36 mo)  | 89.3%           | 10.7%    |
| 4 yr (48 mo)  | 82.3%           | 17.7%    |
| 5 yr (60 mo)  | 76.3%           | 23.7%    |

---

## 3. Peer Group Lookup Table

Technology × Size × Entry Era → Completion Rate, Sample Size, Median Resolution Time

### Solar
| Era       | Size (MW) | Comp Rate | n   | Median Resolution |
|-----------|----------|-----------|-----|-------------------|
| 2011–2015 | 25–100   | 16%       | 56  | 53 months         |
| 2011–2015 | 100–250  | 39%       | 31  | 44 months         |
| 2016–2020 | <25      | 8%        | 12  | 23 months         |
| 2016–2020 | 25–100   | 22%       | 64  | 31 months         |
| 2016–2020 | 100–250  | 33%       | 155 | 43 months         |
| 2016–2020 | 250–500  | 47%       | 43  | 41 months         |
| 2016–2020 | 500+     | 17%       | 12  | 48 months         |
| 2021–2025 | 25–100   | 5%        | 20  | 16 months         |
| 2021–2025 | 100–250  | 5%        | 66  | 22 months         |
| 2021–2025 | 250–500  | 5%        | 21  | 23 months         |

### Battery
| Era       | Size (MW) | Comp Rate | n   | Median Resolution |
|-----------|----------|-----------|-----|-------------------|
| 2016–2020 | 25–100   | 30%       | 10  | 57 months         |
| 2016–2020 | 100–250  | 47%       | 15  | 58 months         |
| 2021–2025 | <25      | 60%       | 20  | 20 months         |
| 2021–2025 | 25–100   | 14%       | 28  | 40 months         |
| 2021–2025 | 100–250  | 16%       | 69  | 32 months         |
| 2021–2025 | 250–500  | 5%        | 19  | 29 months         |

### Gas
| Era       | Size (MW) | Comp Rate | n   | Median Resolution |
|-----------|----------|-----------|-----|-------------------|
| 2000–2010 | 25–100   | 73%       | 11  | N/A               |
| 2000–2010 | 250–500  | 33%       | 18  | 68 months         |
| 2000–2010 | 500+     | 32%       | 22  | 83 months         |
| 2011–2015 | 25–100   | 55%       | 11  | 40 months         |
| 2011–2015 | 100–250  | 47%       | 17  | 38 months         |
| 2011–2015 | 500+     | 11%       | 18  | 52 months         |
| 2016–2020 | 25–100   | 67%       | 15  | 35 months         |
| 2016–2020 | 100–250  | 41%       | 17  | 31 months         |

### Wind
| Era       | Size (MW) | Comp Rate | n   | Median Resolution |
|-----------|----------|-----------|-----|-------------------|
| 2000–2010 | 25–100   | 22%       | 50  | 64 months         |
| 2000–2010 | 100–250  | 37%       | 153 | 93 months         |
| 2000–2010 | 250–500  | 11%       | 47  | 92 months         |
| 2011–2015 | 100–250  | 56%       | 81  | 46 months         |
| 2011–2015 | 250–500  | 39%       | 23  | 66 months         |
| 2016–2020 | 100–250  | 39%       | 51  | 42 months         |
| 2016–2020 | 250–500  | 42%       | 33  | 37 months         |

**Peer group logic:** Match on technology + size bucket + entry era. Cells with n < 5 are omitted (unreliable). For a dashboard input, the user selects technology, enters MW (auto-bucketed), and enters queue year (auto-bucketed to era). The lookup returns completion rate, sample size, and median resolution time. Flag any cell with n < 20 as "low confidence."

---

## 4. ERCOT Location Fields

### What's in the LBNL data for ERCOT

| Field      | Coverage | Unique Values | Dashboard Usability |
|-----------|----------|---------------|-------------------|
| state      | 77.3%    | 1 (TX)        | Useless — all Texas |
| county     | 77.3%    | 202           | **Best available** — maps to real geography |
| entity     | 100%     | 1 (ERCOT)     | Useless — all ERCOT |
| utility    | 0%       | 0             | Not available for ERCOT |
| service    | 0%       | 0             | Not available for ERCOT |
| cluster    | 0%       | 0             | Not available for ERCOT |
| poi_name   | 84.5%    | 2,527         | **Useful** — substation/node names with voltage level |

### What's NOT in the LBNL data

- ERCOT Load Zone (Houston, North, South, West, Far West) — **not directly in the data**
- Weather Zone — not in the data
- Transmission region — not in the data
- Nearest pricing hub — not in the data

### Realistic dashboard location input

**County is the best option.** 77% coverage, 202 unique values, and it can be mapped to ERCOT load zones or weather zones using a county-to-zone crosswalk (publicly available from ERCOT or PUCT). The `poi_name` field (84.5% coverage) gives substation-level detail like "79005 Railhead 345kV" but is too granular for a lookup — it's useful for individual project identification, not for statistical grouping.

**Recommended approach:** Use county as the dashboard input, build a county → ERCOT load zone mapping, and aggregate peer group statistics by load zone. Top counties by project count: Brazoria (108), Wharton (74), Harris (74), Pecos (68), Hidalgo (61).

---

## 5. Dependable Capacity / Peak Contribution Values

Source: **ERCOT ELCC Study Final Report (February 2025)**, prepared by Astrapé Consulting for ERCOT. Study year: 2026.

### Summer Risk Period ELCCs (2025 penetration levels)

| Technology       | Nameplate MW | Afternoon ELCC | Evening ELCC |
|-----------------|-------------|---------------|-------------|
| Wind-Coastal     | 5,678       | 30.8%         | 16.4%       |
| Wind-Other       | 29,796      | 15.7%         | 8.3%        |
| Wind-Panhandle   | 4,669       | 33.6%         | 17.8%       |
| Solar Other      | 22,922      | 36.1%         | 7.3%        |
| Solar West       | 7,000       | 27.2%         | 5.5%        |
| Solar Far West   | 3,653       | 27.2%         | 5.5%        |
| Storage 1-hour   | 6,898       | 70.7%         | 13.7%       |
| Storage 2-hour   | 7,651       | 93.3%         | 27.4%       |
| Storage 3-hour   | 202         | 93.3%         | 41.1%       |
| Storage 4-hour   | 247         | 93.3%         | 54.9%       |
| Storage 5-hour   | 20          | 93.3%         | 68.2%       |

### Winter Risk Period ELCCs

| Technology       | Nameplate MW | Morning ELCC | Evening ELCC |
|-----------------|-------------|-------------|-------------|
| Wind-Coastal     | 5,678       | 32.6%       | 32.6%       |
| Wind-Other       | 30,296      | 29.9%       | 29.9%       |
| Wind-Panhandle   | 4,835       | 15.2%       | 15.2%       |
| Solar Other      | 24,867      | 2.0%        | 2.0%        |
| Solar West       | 7,934       | 2.6%        | 2.6%        |
| Storage 1-hour   | 7,847       | 25.5%       | 23.1%       |
| Storage 2-hour   | 10,239      | 60.5%       | 56.2%       |
| Storage 3-hour   | 202         | 86.1%       | 90.4%       |
| Storage 4-hour   | 401         | 93.4%       | 93.4%       |
| Storage 5-hour   | 20          | 93.4%       | 93.4%       |

### Simplified Dashboard Factors (recommended for the tool)

For a dashboard, use the **evening ELCC** as the conservative/scarcity-relevant value — evening is when reliability risk is highest in ERCOT (net load peak after solar drops off).

| Technology     | Summer Evening ELCC | Winter Evening ELCC | Suggested Dashboard Factor |
|---------------|--------------------|--------------------|---------------------------|
| Solar          | 5.5–7.3%          | 2.0–2.6%           | **7%** summer / **2%** winter |
| Wind           | 8.3–17.8%         | 15.2–32.6%         | **12%** summer / **26%** winter (varies by location) |
| Battery 1-hr   | 13.7%             | 23.1%              | **14%** summer / **23%** winter |
| Battery 2-hr   | 27.4%             | 56.2%              | **27%** summer / **56%** winter |
| Battery 4-hr   | 54.9%             | 93.4%              | **55%** summer / **93%** winter |
| Gas            | ~97% (EFOR ~11%)  | ~89% (cold weather) | **92%** year-round |
| Coal           | ~72% (EFOR ~28%)  | ~72%               | **72%** year-round |
| Nuclear        | ~98% (EFOR ~2%)   | ~98%               | **98%** year-round |

**Battery duration matters enormously.** 1-hour batteries contribute only 14% of nameplate during summer evening peaks vs 55% for 4-hour and 68% for 5-hour. The LBNL data does not include battery duration — this would need to be a dashboard user input.

Gas/Coal/Nuclear use Equivalent Forced Outage Rate (EFOR) from Table 3 of the ELCC study: Gas 11%, Coal 27.9%, Nuclear 2.1%. Dependable = Nameplate × (1 - EFOR).

---

## 6. ERCOT Future System Context

### Peak Load Forecast

| Year | Summer Peak (MW) | Source |
|------|-----------------|--------|
| 2023 | 85,508 (record) | Actual |
| 2026 | ~92,700         | ERCOT CDR/LTLF |
| 2028 | Growing rapidly  | CDR base scenario |
| 2032 | ~367,790 (incl. all large loads) | ERCOT LTLF April 2026 (very aggressive — includes unverified data center loads) |

Note: The 2032 figure of 368 GW is from ERCOT's preliminary long-term forecast and includes all reported large loads. Actual peak demand in 2023 was 85.5 GW. The gap reflects massive projected data center and industrial growth that is not yet certain.

### Reserve Margins (December 2025 CDR, base scenario)

| Season         | Reserve Margin |
|----------------|---------------|
| Summer 2026    | 18.3%         |
| Summer 2027    | ~9%           |
| Summer 2028    | **Negative** (-4.4%) |
| Summer 2029    | **Negative** (-10.1%) |
| Winter 2028-29 | **Negative** (-11.2%) |

Reserve margins cross to negative by 2028 in the base scenario, driven by high load growth and lower capacity contributions from renewables under ELCC methodology.

### ERCOT Active Queue by Technology (current)

| Technology     | Projects | Capacity (GW) |
|---------------|----------|---------------|
| Battery        | 724      | 133.4         |
| Solar+Battery  | 524      | 112.1         |
| Solar          | 417      | 96.8          |
| Wind           | 180      | 52.5          |
| Gas            | 104      | 45.7          |
| Other          | 37       | 6.8           |
| **TOTAL**      | **1,986**| **447.3**     |

447 GW in the queue vs ~150 GW currently installed. Roughly 3x overbuild in queue.

### Retirements
The CDR mentions unconfirmed planned retirements but specific unit lists are in the CDR Excel workbook tabs. Key reference: CenterPoint Energy's Braunig units have been under Reliability Must Run (RMR) consideration. No mass retirements announced, but coal fleet (EFOR 28%) is aging.

### Key Policy Context
- **FERC Order 2023:** Raised deposits and added withdrawal penalties nationally — but ERCOT is not FERC-jurisdictional for interconnection. Texas has its own rules.
- **Texas SB6 (2025):** New interconnection requirements for large loads, ERCOT authority to curtail large loads during emergencies.
- **Texas Energy Fund (TEF):** State funding for new dispatchable generation projects in the ERCOT queue.

---

## 7. Final Output — Dashboard Specification

### A. What data/results we already have
- Completion rates by technology, size, entry period (ERCOT-specific from LBNL)
- National success predictor model (RF, AUC 0.834) — can score ERCOT projects
- Kaplan-Meier survival probabilities at 1–5 years by technology (ERCOT-specific)
- Peer group lookup table: technology × size × era → completion rate + median time
- ERCOT county list (202 counties in data, 77% coverage)
- Point of interconnection names (84.5% coverage)

### B. What is ERCOT-specific vs all-regions
| Item                            | Scope          |
|---------------------------------|----------------|
| Completion rate tables          | ERCOT-specific |
| Peer group lookup               | ERCOT-specific |
| KM survival curves              | ERCOT-specific |
| Random Forest model             | National (ERCOT is one input feature) |
| ELCC / capacity factors         | ERCOT-specific (from ERCOT ELCC study) |
| System context (CDR, load forecast) | ERCOT-specific |

### C. What can directly feed a dashboard
- Peer group lookup (technology + size + era → rate + time) — ready now
- KM survival probabilities — ready now
- ELCC factors for dependable MW conversion — ready now
- RF model scoring — available but requires running the fitted model

### D. What still needs to be collected
- **County → ERCOT Load Zone crosswalk** — publicly available but not yet built
- **Battery duration** — not in LBNL data, must be a user input
- **ERCOT wholesale price data** — for connecting queue outcomes to price/scarcity analysis (separate dataset)
- **Individual project IA status / study phase** — `IA_phase_clean` exists in LBNL but coverage for ERCOT should be checked
- **TEF project list** — for identifying which queue projects have state funding

### E. Dashboard Input/Output Specification

**USER INPUTS:**

| Input              | Source/Method                                    |
|-------------------|--------------------------------------------------|
| Technology         | Dropdown: Solar, Battery, Gas, Wind, Solar+Battery|
| Project MW         | Numeric input → auto-bucketed to size group       |
| Battery Duration   | Dropdown: 1hr, 2hr, 4hr, 5hr (if battery)       |
| ERCOT County       | Dropdown of 202 counties → mapped to Load Zone    |
| Queue Entry Year   | Numeric → auto-bucketed to era                    |
| Queue Stage        | Dropdown: Application, Study, IA Executed, Under Construction (from IA_phase_clean if available) |
| Expected COD       | Date input                                        |

**MODEL OUTPUTS:**

| Output                           | Method                                      | Status     |
|---------------------------------|---------------------------------------------|------------|
| Historical completion rate       | Peer group lookup (tech × size × era)       | **Ready**  |
| Peer group sample size           | Same lookup                                  | **Ready**  |
| Median time to resolution        | Same lookup                                  | **Ready**  |
| KM survival probability at expected COD | KM curve by technology at (COD - entry) months | **Ready** |
| Probability-adjusted MW          | Nameplate × completion rate                  | **Ready**  |
| Dependable MW (ELCC-adjusted)    | Nameplate × ELCC factor (by tech + duration) | **Ready**  |
| Probability-adjusted dependable MW | Nameplate × completion rate × ELCC factor   | **Ready**  |
| ERCOT system context at COD      | CDR reserve margin trajectory                | **Ready (static)** |
| Model-predicted probability      | RF model scoring                             | **Needs model deployment** |
| Wholesale price/scarcity signal  | Emiliano's separate analysis                 | **Not yet available** |

---

## Data Sources Referenced

1. **LBNL Interconnection Queue Dataset (through 2025)** — project-level queue records, Sheet 03
2. **ERCOT ELCC Study Final Report (Feb 2025)** — Astrapé Consulting for ERCOT, Tables ES1/ES2 and Table 3
3. **ERCOT CDR December 2025** — Capacity, Demand and Reserves Report
4. **ERCOT Preliminary LTLF (April 2026)** — Long-Term Load Forecast for 2026–2032

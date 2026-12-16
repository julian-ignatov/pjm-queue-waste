---
title: "Appendix: Queue Outlook, a PJM Interconnection Queue Forecasting and Delay-Cost Tool"
subtitle: "GSB 5598 Collaborative Industry Project, Fall 2026. Client: Amplytico. Group 2: Julian Ignatov, Aaron Eliscu, Emiliano Grieco, Samantha Allen"
date: "December 2026"
---

# A0. About this appendix

This appendix supports the five-page report. It contains what the report has no room for: how to install, run and rebuild the tool, the annotated code, the data and model detail, the validation evidence, and how to maintain and extend the model. An analyst at Amplytico should be able to use it without help from the team.

Code repository: `https://github.com/julian-ignatov/pjm-queue-waste` (branch `main`). All paths below are relative to the repository root. The engagement ended in December 2026, and the repository is provided as-is.

# A1. Install and run

## A1.1 What gets installed

The tool runs locally. A Python forecasting engine runs as a small service on the user's machine, and a Next.js website calls it. The fitted model and every input file are committed to the repository, so the tool runs straight after a clone. No data download and no model fit are needed.

| Requirement | Version | Why |
|---|---|---|
| Python | 3.9.6 (pinned in `.python-version`) | The model was built and validated in this environment |
| Node.js | version in `.nvmrc` | Website |
| git, curl | any recent version | Clone, health checks |
| Operating system | Tested on macOS (Intel). Linux should work but was not tested. Windows: see `tools/v2dp_env/` | |

Python packages are pinned in `requirements-lock.txt` (pandas 2.3.3, numpy 2.0.2, statsmodels 0.14.6, scipy 1.13.1, pyarrow, openpyxl, pytest). Website packages are pinned in `web/package-lock.json`.

## A1.2 Install and start

```bash
git clone https://github.com/julian-ignatov/pjm-queue-waste.git
cd pjm-queue-waste
scripts/setup.sh      # creates .venv from requirements-lock.txt and installs web/ packages
scripts/run_demo.sh   # starts the engine (port 8765) and the website (port 3000)
```

Open `http://localhost:3000`. Ctrl-C in the terminal stops both processes.

Before printing the address, `run_demo.sh` checks that the model files are present, and that both the engine and the website report the model version `pjm_beta_v2dp`. If either check fails, it stops and says why.

## A1.3 Configuration

`run_demo.sh` sets these for you. The variables it reads are listed at the top of the script.

| Variable | Default | What it controls |
|---|---|---|
| `PJM_ENGINE_MODEL` | `pjm_beta_v2dp` | Model the engine serves. `pjm_beta_v2` and `pjm_beta_v1` select earlier models for comparison |
| `PJM_ENGINE_PORT`, `PJM_ENGINE_URL` | `8765`, `http://127.0.0.1:8765` | Where the website finds the engine |
| `PJM_ENGINE_FALLBACK` | on | If the engine service is not running, the website runs `python -m engine.api` for each request. `off` returns an error instead |
| `PJM_PYTHON` | `python3` | Python used by the website for the fallback and the cost calculation. `run_demo.sh` points it at the repository's `.venv` |
| `WEB_PORT` | `3000` | Website port |
| `LBNL_XLSX` | none | Path to the LBNL workbook, for the research scripts |

Cost inputs (price, capacity factor, margin, discount rate, target COD) are entered on the Cost screen, not in configuration.

# A2. Rebuild and verify

## A2.1 Rebuild everything from raw data

```bash
scripts/reproduce.sh
```

The script runs every step from the raw inputs to the website and stops at the first failure. The exact commands are in the script.

| Step | What happens | Main code | Output |
|---|---|---|---|
| 1 | Load the LBNL workbook, build the PJM project-quarter panel, apply the FERC IA-date repair | `model/pjmq/lbnl.py`, `build_panel.py` | panel |
| 2 | Apply the TC2 queue-date fix and the TC1 agreement dates | `out/dp/ticket13a.py`, `ticket13d.py` | `out/dp/panel_pjm_v2q.parquet` |
| 3 | Fit the two-stage hazard model | `model/pjmq/model_v2.py`, `fitting.py` | fitted coefficients |
| 4 | Build the decision-point inputs and the forecast population | `out/dp/ticket13f.py` to `ticket13h.py` | `out/dp/dp_production.json`, `dp_schedule.json`, `population.json` |
| 5 | Build the frozen model artifact | `research/pjm_quarterly/engine/v2dp.py` | `research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/` |
| 6 | Build the Queue screen data | `research/export_queue_overview_v2dp.py` | `web/data/queue_overview_v2dp.json` |
| 7 | Run the parity check, the test suites and the website build | `scripts/run_tests.sh` | pass or fail |

## A2.2 Check a rebuild against our results

```bash
.venv/bin/python scripts/check_reference.py
```

The script compares the current outputs with `docs/reference_outputs.json` and prints PASS or FAIL for each check. Counts must match exactly, and model outputs to within $10^{-9}$. `scripts/compare_rebuild.py` compares two builds file by file.

| Check | Expected |
|---|---|
| Active PJM projects / served by the engine / queue closed / not supported | 1,259 / 736 / 509 / 14 |
| Parity with the published forecast `out/dp/ticket13h_forecast_2025q4.csv` | 29,440 of 29,440 project-quarters match, maximum difference 0.0 |
| Decision-point withdrawal shares | DP0 0.1834, DP1 0.3689, DP2 0.3489, DP3 0.3308, RRI 0.100 |
| Queue forecast at 4, 8 and 12 quarters | Table A9.1 |
| Cost example (A10.2) | AG2-411: \$2.91M, \$28.25M, \$6.45M, \$538k. AC2-186: \$463k, \$4.48M, \$378k, \$85k |

We tested this on a fresh clone in a clean environment: every check passed. The rebuilt files that the engine and the website read were byte-identical to ours, apart from timestamps and commit hashes.

## A2.3 Tests

```bash
scripts/run_tests.sh
```

| Suite | What it checks | Result, December 2026 |
|---|---|---|
| Website lint, type-check, unit tests, build | Website code | pass |
| `research/financial_layer` (pytest) | Cost calculation and price handling | 152 passed, 21 skipped (the skipped tests need local EIA and price caches that are not in the repository) |
| `engine.fast_tests` | The fast forecast path equals the reference path, bit for bit | pass |
| `engine.tests`, `engine.sim_tests` | v1 engine parity and Monte Carlo validity | pass |
| `engine.v2_tests` | v2 tables equal the production model, outcomes sum to 1, Monte Carlo agrees with the exact calculation, outputs reproduce | pass |
| Parity | 29,440 project-quarters against the published output | maximum difference 0.0 |

# A3. Troubleshooting

| Problem | Fix |
|---|---|
| The website reloads in a loop | Stop it, delete `web/.next/dev`, start it again |
| The Project screen stays on "Loading the forecasting engine" | Open the site at `localhost` as printed, not `127.0.0.1` |
| `run_demo.sh` says a port is in use | Another engine or website is running. Stop it, or change the port (A1.3) |
| "artifact files changed since build" | A model file was modified, often by line-ending conversion. Clone again; do not edit artifact files by hand |
| Results differ slightly from the reference | Check the Python version and packages. Other versions can change floating-point results |

# A4. Repository map and architecture

| Folder | Contents |
|---|---|
| `model/pjmq/` | Core modelling library: LBNL loading, panel build, features, ridge fitting, v2 model, simulator |
| `research/pjm_quarterly/engine/` | Forecasting engine: artifact build and loading, forecast and simulation, decision-point layer (`v2dp.py`), local HTTP service, test suites |
| `research/financial_layer/financial_impact/` | Cost calculation used by the Cost screen |
| `research/pjm_quarterly/` | Validation and model-selection scripts (scorecards for Tickets 1 to 7b) with their recorded outputs |
| `out/dp/` | Decision-point analysis (Tickets 13a to 13h) and the inputs the artifact build reads |
| `research/ercot/`, `research/national/` | The team's ERCOT and national descriptive studies (R), with reports |
| `web/` | Next.js website (Queue, Project and Cost screens) |
| `data/` | Raw inputs, the FERC IA-date repair, and `MANIFEST.csv` (source, license and SHA-256 of every input) |
| `docs/` | This appendix, the model decisions log, validation notes, reference outputs |
| `scripts/` | `setup.sh`, `run_demo.sh`, `reproduce.sh`, `run_tests.sh`, `check_reference.py`, `compare_rebuild.py`, `data_manifest.py` (writes `data/MANIFEST.csv`). `demo_v2dp.sh` is the earlier demo launcher |
| `tools/v2dp_env/` | Windows setup and environment check for the engine |

How a request moves through the system:

```text
Browser: Queue, Project and Cost screens
   |
   v
Next.js API routes: web/src/app/api/compare/{meta, forecast, simulate, financial}
   |                                     |
   | forecasts: HTTP to 127.0.0.1:8765   | cost: runs research/financial_layer/financial_impact
   v                                     |      with PJM_PYTHON
Engine service: research/pjm_quarterly/engine/service.py
   |  loads the artifact once at start-up and checks the SHA-256 of every file
   v
Artifact: research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/
          (fitted coefficients, decision-point schedule and shares, population, project status)
```

# A5. Annotated code

## A5.1 Where each step lives

| Task | File | Main functions |
|---|---|---|
| Load the LBNL workbook | `model/pjmq/lbnl.py` | `load_lbnl` |
| Build the project-quarter panel, audit it | `model/pjmq/build_panel.py` | `build_panel`, `sanity_checks`, `audit` |
| Encode features | `model/pjmq/features.py` | design matrix, `AGE_BINS`, `TECH_GROUPS` |
| Fit the ridge multinomial logit | `model/pjmq/fitting.py` | `fit_stage_ridge`, `linear_predictor`, `intercept_shift` |
| Final v2 specification | `model/pjmq/model_v2.py` | v2 design and fit |
| Turn an LBNL record into a project profile | `research/pjm_quarterly/engine/profile.py` | `from_lbnl_record`, `derive_state` |
| Build and load the artifact | `research/pjm_quarterly/engine/artifact.py`, `v2dp.py` | `load_artifact`, `v2dp.load_extras` |
| Decision-point layer | `research/pjm_quarterly/engine/v2dp.py` | `dp_mods`, `dp_tables`, `known_event_tables`, `exact_chain_tv`, `run_paths_tv` |
| Forecast | `research/pjm_quarterly/engine/forecast.py` | `forecast_project`, `_forecast_many`, `outcomes_v2`, `outcome_warnings` |
| Monte Carlo paths | `research/pjm_quarterly/engine/simulate.py` | `simulate_projects` |
| Engine HTTP service and API | `research/pjm_quarterly/engine/service.py`, `api.py` | `/health`, `/meta`, forecast and simulation actions |
| Cost of delay | `research/financial_layer/financial_impact/core.py` | annual cash flow, PV, delay cost, expected loss |

The excerpts below are lightly abridged from the repository. Comments marked `# [A]` were added for this appendix.

## A5.2 Loading the frozen model (`engine/artifact.py`)

The model is fitted once and saved as an artifact. Every request reads the same files, and the loader stops if any file changed after the build.

```python
@lru_cache(maxsize=4)                      # [A] each model version is loaded once per process
def load_artifact(model_version=MODEL_VERSION, verify=True):
    d = ARTIFACTS / model_version
    man = json.loads((d / "manifest.json").read_text())
    if verify:                             # [A] the manifest stores a SHA-256 for every file
        bad = [f for f, h in man["files"].items() if sha256_file(d / f) != h]
        if bad:                            # [A] an edited, corrupted or re-encoded file stops here
            raise RuntimeError(f"artifact files changed since build: {bad}")
    rd = lambda f: json.loads((d / f).read_text())
    A = {"manifest": man, "config": rd("config.json"), ...}
    if man["model_version"] == MODEL_VERSION_V2DP:   # [A] v2dp adds the decision-point layer
        from engine import v2dp
        A["dp"] = v2dp.load_extras(d)                 # [A] DP shares and dates, IA lag, project status
    for v in man["variants"]:              # [A] fitted coefficients, one file per IA-date variant
        A["fits"][v] = pickle.load(open(d / f"fits_{v}.pkl", "rb"))
    return A
```

## A5.3 Forecasting projects (`engine/forecast.py`)

A single forecast is a batch of one, so the website, the API and batch exports use the same code path.

```python
def forecast_project(profile, model_version="pjm_beta_v1", forecast_origin=None,
                     scenarios=None, generated_at=None):
    # [A] the API passes model_version explicitly (pjm_beta_v2dp by default, A5.4)
    return _forecast_many([profile], model_version, forecast_origin, scenarios, generated_at)[0]

def _forecast_many(profiles, model_version, forecast_origin, scenarios, generated_at):
    A = load_artifact(model_version)
    origin = q(forecast_origin or A["manifest"]["data_asof"])    # [A] 2025Q4 for v2dp
    plans = [_plan(p, A, origin) for p in profiles]   # [A] stage, age, cycle group, DP exposure
    runs = _simulate_many(A, plans, scenarios)        # [A] quarter-by-quarter transition chain
    return [_assemble(A, pl, r, origin, scenarios, generated_at)  # [A] five outcome curves,
            for pl, r in zip(plans, runs)]                        #     warnings, horizon flags

OUTCOME_KEYS = ["ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"]
# [A] withdraw_pre_ia + withdraw_post_ia + cod + still_waiting = 1 for every project
#     and quarter (checked by engine.v2_tests V4)
```

## A5.4 Choosing the model the engine serves (`engine/api.py`)

```python
# [A] v2dp is the default; PJM_ENGINE_MODEL=pjm_beta_v2 or pjm_beta_v1 selects an earlier model
MODEL_VERSION = os.environ.get("PJM_ENGINE_MODEL", MODEL_VERSION_V2DP)
HORIZON_OPTIONS_BY_MODEL = {MODEL_V1: (4, 8, 12),                       # [A] quarters ahead
                            MODEL_VERSION_V2: (4, 8, 12, 20, 40),
                            MODEL_VERSION_V2DP: (4, 8, 12, 20, 40)}
```

## A5.5 Parity check (method used by `scripts/check_reference.py`)

The check confirms that the engine reproduces the published forecast for every project and quarter.

```python
A = load_artifact("pjm_beta_v2dp")
man = A["manifest"]
profiles = active_profiles(man["data_version"], man["data_asof"])  # [A] all 1,259 active projects
recs = _forecast_many(profiles, "pjm_beta_v2dp", man["data_asof"], None, GEN)
rows = []
for r in recs:
    o = r.get("outcomes")
    if not o or not o.get("quarters"):     # [A] the 14 unsupported projects have no outcomes
        continue
    for k, qq in enumerate(o["quarters"], 1):
        rows.append({"queue_id": r["project"]["label"], "quarter_index": k,
                     **{c: qq[c] for c in OUTCOME_KEYS}})
E = pd.DataFrame(rows)
# [A] round_trip parsing is needed: the default float parser differs by about 1e-16
P = pd.read_csv("out/dp/ticket13h_forecast_2025q4.csv", float_precision="round_trip")
M = P.merge(E, on=["queue_id", "quarter_index"], how="outer",
            suffixes=("_pub", "_eng"), indicator=True)
# [A] pass: 29,440 matched rows (736 projects x 40 quarters), none unmatched,
#     maximum absolute difference 0.0 on all five outcomes
```

## A5.6 Starting the demo (`scripts/run_demo.sh`, abridged)

```bash
export PJM_ENGINE_MODEL="pjm_beta_v2dp"     # [A] the same model for the engine and the website
export PJM_PYTHON="$PY"                     # [A] the repository's .venv Python
( cd research/pjm_quarterly && exec "$PY" engine/service.py ) &     # [A] engine service
# [A] wait for /health, then stop unless /meta reports pjm_beta_v2dp
( cd web && exec npm run dev -- --port "$WEB_PORT" ) &              # [A] website
# [A] confirm /api/compare/meta reports the same model through the website, then print the URL
```

# A6. Data

## A6.1 Sources and why each was added

Every input file and its SHA-256 hash is listed in `data/MANIFEST.csv`.

| Source | What we use | Why we added it | License |
|---|---|---|---|
| LBNL and GridTracker, *Queued Up: 2026 Edition* (data through 2025) | Project records: queue date, status, technology, MW, IA, withdrawal and COD dates | Base dataset for the project | CC BY 4.0 |
| FERC eLibrary filings | IA dates for PJM projects missing them in LBNL; TC1 agreement filings | Only 247 of the 2,623 PJM projects that reached an IA had an IA date in LBNL, and IA status is the strongest predictor of COD | Public records, collected by hand |
| PJM queue exports (Serial and Cycle), November 2026 | Status at 2026Q3 (withdrawn, in service, active) and cycle groups | Updates the LBNL snapshot by three quarters | PJM data, included as retrieved |
| PJM transition rules (FERC docket ER22-2110) and PJM cycle materials | Decision-point dates for Transition Cycles 1 and 2 | Withdrawals cluster at these dates | Public |
| EIA Forms 860 and 923 | Plant data for financial-layer research | Explored for price and capacity-factor benchmarks; not used by the Cost screen | Public domain |

Two inputs cannot be re-downloaded in the same form. The PJM exports change daily, and the FERC IA-date repair was collected by hand. Both are kept as frozen copies. A rebuild with a newer PJM export produces a newer forecast, not ours.

## A6.2 Loading and cleaning

| Step | Rule | Reason |
|---|---|---|
| Load | `pd.read_excel(xlsx, sheet_name="03. Complete Queue Data", header=1)` | The column names are on the sheet's second row |
| Scope | PJM only | PJM has near-complete withdrawal and COD dates, and the IA-date repair makes a stage model possible there |
| Unit of analysis | One row per project per quarter, from queue entry to exit or censoring | Uses information that changes over time and keeps projects still in the queue |
| Outcome coding | 0 stay, 1 withdraw, 2 sign IA, 3 reach COD | Competing outcomes in each quarter |
| Censoring | Active projects are censored at 2025Q4, the LBNL data date | Their outcome is unknown |
| Feature timing | Only information known at the start of each quarter | Prevents look-ahead bias |
| Dropped records | Withdrawn with no withdrawal date, operational with no COD date, exit before entry, no queue date | The model cannot place these events in time |
| IA-date repair | For each queue number, the effective date of the original Interconnection Service Agreement or Wholesale Market Participation Agreement (WMPA) from FERC eLibrary. WMPAs count as IAs. Filings that give only a date range are excluded | Adds 1,228 day-precision dates and cuts the missing share from 91% to 44%. The recorded dates were unrepresentative: 79% of projects with one were operational, against 45% of all PJM projects that reached an IA |
| IA-date variants | `base_observed` (observed dates only) is the central case. Remaining gaps were also filled by multiple imputation (20 draws), and alternative date variants are kept in the artifact, for sensitivity checks only | Shows how much the missing dates could change results |
| TC2 queue dates | Corrected in Ticket 13a | Details in `out/dp/ticket13a_report.md` |
| Closed queues | AH2, AI1, AI2 and AJ1 closed when PJM moved to Cycle 1 (inferred from the export pattern): 509 projects, 54.7 GW, not forecast | They can no longer proceed through the old process |
| Undated IAs | 98 projects marked "IA Executed" with no date (23 TC1, 75 non-cycle) start 2025Q4 holding an IA, with time since IA set to 0 | Keeps them in the correct stage. The zero age is a stated limitation |

## A6.3 Forecast population

| Group | Projects | GW |
|---|---|---|
| Active PJM projects in LBNL at 2025Q4 | 1,259 | 141.1 |
| Queue closed (moved to Cycle 1), not forecast | 509 | 54.7 |
| Forecast population | 750 | 86.4 |
| of which outside the model's support (no forecast shown) | 14 | |
| Served by the engine and the tool | 736 | |

The PJM export shows that by 2026Q3, 131 forecast projects had withdrawn and 18 were in service. These outcomes are treated as known. Every other project's forecast is conditioned on its still being active at 2026Q3. After the start-state rules in A6.2, no non-cycle project is still in studies: all non-cycle projects hold an IA.

## A6.4 Descriptive context

| Fact | Value |
|---|---|
| LBNL project records, all regions, 1995 to 2025 | about 38,000 |
| Share withdrawn / operational, all regions | about 63% / 12.5% |
| Median project size, all regions | about 100 MW |
| Median time from request to commercial operation (LBNL) | about 61 months |
| PJM requests reaching COD within 12 years of entry | about 20% |
| Requests reaching COD within 5 years, CAISO, MISO and PJM: entrants 2000-2010 vs 2016 onward | 20% vs 3.6% |
| PJM projects: historical COD delay against earlier stated dates (LBNL editions) | median 8.8 quarters, 94% late (n = 204) |

## A6.5 Data limitations

- Projects from closed queues that re-applied in Cycle 1 cannot be told apart from true withdrawals (about 44 approximate matches).
- 98 IA holders have no IA date, so their time since IA is set to zero.
- The lag from the final decision point to a signed IA is measured on one cycle (TC1, 83 filings), whose agreements were all tendered on the same day.
- LBNL may under-report 2025 operational dates because of reporting lag.
- MW ahead in the queue means less under cluster studies than under the old serial process.

# A7. Model specification

## A7.1 What is modelled

Each active project moves through the queue one quarter at a time. In each quarter it can stay, withdraw, sign an interconnection agreement (IA), or reach commercial operation (COD). The model estimates the probability of each event per quarter. Chaining the quarters gives each project's cumulative probability of five outcomes in every future quarter: IA, withdrawal before IA, withdrawal after IA, COD, and still waiting.

## A7.2 Discrete-time competing-risks hazard model

For project $i$ in quarter $t$ and stage $s \in \{\text{studies}, \text{post-IA}\}$, with covariates $x_{it}$ known at the start of the quarter:

$$
P(Y_{it}=k \mid x_{it}, s) = \frac{\exp\left(x_{it}^\top \beta_k^{(s)}\right)}{1 + \sum_{j} \exp\left(x_{it}^\top \beta_j^{(s)}\right)}, \qquad P(Y_{it}=\text{stay} \mid x_{it}, s) = \frac{1}{1 + \sum_{j} \exp\left(x_{it}^\top \beta_j^{(s)}\right)}
$$

In the studies stage the outcomes $k$ are withdraw, IA and COD. In the post-IA stage the modelled outcome is COD; withdrawal after IA uses observed rates (A7.3). "Stay" is the base outcome. Within a stage, the cumulative probability of outcome $k$ by quarter $h$ is

$$
S_i(h) = \prod_{t=1}^{h} P(Y_{it}=\text{stay}), \qquad F_i^{(k)}(h) = \sum_{t=1}^{h} S_i(t-1)\, P(Y_{it}=k)
$$

The engine chains the two stages: a project that signs an IA moves to the post-IA probabilities in the following quarter.

Estimation: ridge-penalised multinomial logit with $\lambda = 3$, fitted separately for each stage on the project-quarter panel, 2005Q1 to 2025Q4, using `base_observed` IA dates and long-run intercepts.

| Component | Studies stage | Post-IA stage |
|---|---|---|
| Base features | Time in stage, technology, size, service type (NRIS or ERIS), entry cohort, queue position (MW and number of projects ahead) | Same base features, with time since IA as the time in stage |
| Transition-cycle group | TC1, TC2 or neither | not used |
| Deadline-wave quarter dummies | One set per cycle group, used in fitting only and set to 0 when forecasting | not used |
| Storage x entry 2016 onward | yes | yes |
| Post-reform flag | tested and rejected (A11) | not used |
| Withdrawal after IA | | observed rates (A7.3) |

The exact design columns are recorded in the artifact's `config.json` and built in `model/pjmq/features.py` and `model_v2.py`.

## A7.3 Withdrawal after IA

The historical fit cannot reproduce how often recent IA signers withdraw, so withdrawal after IA uses observed quarterly rates for projects that signed in 2021 or later:

| Technology | Year 1 | Year 2 | Year 3 |
|---|---|---|---|
| Solar | 1.5% | 2.6% | 2.4% |
| Storage | 4.2% | 3.3% | 3.6% |
| Hybrid (solar + storage) | 6.0% | 8.2% | 12.6% |
| Other technologies | all-signer rate | all-signer rate | all-signer rate |

## A7.4 Decision-point layer (v2dp)

Under PJM's interconnection reform (approved by FERC in November 2022, docket ER22-2110), projects in Transition Cycles 1 and 2 are studied in clusters with fixed decision points. At each decision point a project must post additional security or withdraw. Withdrawals therefore cluster on these dates, and a hazard fitted on history cannot predict that. For TC1 and TC2 projects, in each scheduled decision-point quarter, one pooled withdrawal share replaces the model's withdrawal probability.

![Withdrawal share at each decision point, pooled across TC1 and TC2 (production values).](img/fig4_dp_shares.png){width=85%}

Two further rules apply ("variant B"). Cycle projects cannot sign an IA before the final decision point (probability floor 0.00057 per quarter). Projects that survive the final decision point sign on the lag measured from TC1 filings: 12.9% in the same quarter, 75.3% one quarter later and 11.8% two quarters later (83 filings).

The shares, dates and lag are stored in `out/dp/dp_schedule.json` and `out/dp/dp_production.json`. They can be changed without code changes, but the artifact keeps its own copies, so it must be rebuilt afterwards (A13.1).

## A7.5 Simulation

The engine calculates the five outcome curves exactly from the transition chain, for up to 40 quarters from 2025Q4. A Monte Carlo simulation with a fixed seed and path count produces the COD timing distribution and the paths used by the Cost screen, so results reproduce exactly. Each run is checked against the exact calculation: probabilities must agree within 4 Monte Carlo standard errors, and timing within the DKW bound at $\alpha = 10^{-4}$. A run that fails the check is not shown.

## A7.6 Cost of delay

For a project of capacity $MW$, the user enters a price $p$ (\$/MWh), capacity factor $c$, operating margin $m$, discount rate $r$ and target COD $T$. The valuation date is the start of the quarter after the forecast origin (2026Q1).

$$
C = MW \times 8{,}760 \times c \times p \times m \qquad (\text{annual operating cash flow})
$$

$V$, shown as "value at target COD", is the present value at the valuation date of 25 years of operating cash flow starting at $T$. Here $t_{ref}$ is the time in years from the valuation date to $T$:

$$
V = C \, A \, (1+r)^{-t_{ref}}, \qquad A = \frac{1-(1+r)^{-25}}{r}
$$

A delay of one quarter moves the whole cash-flow stream back by a quarter:

$$
\text{Cost per quarter of delay} = V\left(1 - (1+r)^{-1/4}\right)
$$

For each simulated path that reaches COD within 40 quarters, $D$ is the number of quarters between its COD and $T$. $D$ is negative for a path that finishes early, and that path's loss is then negative. The expected loss is the mean over these paths:

$$
\text{Expected loss if built} = \mathbb{E}\left[V\left(1-(1+r)^{-D/4}\right) \,\middle|\, \text{COD reached}\right]
$$

This is a net figure: early paths offset late ones. The p10, p50 and p90 values shown with it include negative values. The screen labels it "if built" and shows the share of paths that reach COD beside it, because a withdrawn project has no operating value to lose. A negative price or margin makes $C$ negative and reverses the sign of all three figures; the tool adds a note when that happens. Cost estimates cover onshore solar and wind only (`FINANCIAL_TECHNOLOGIES` in `core.py`). Storage, hybrid and offshore wind projects show "out of scope", and gas projects show "not available", because gas value depends on dispatch, which these inputs do not capture. No estimate is shown when the model's probability of reaching COD within the horizon is below 10% (`operation_timing` threshold in `engine/artifact.py`, applied in `engine/simulate.py`).

Implementation: `research/financial_layer/financial_impact/core.py` (annual energy at line 57, cash flow at lines 204-205, delay cost at lines 229-230, expected loss at line 149, as of December 2026).

## A7.7 Why this model

- The earlier static classifiers (random forest AUC 0.834, logistic regression AUC 0.741, trained on 2000-2020 resolved projects) predict whether a project succeeds but not when, and they exclude projects still in the queue. The client needed timing.
- A discrete-time hazard model on a project-quarter panel handles censoring, changing covariates and competing outcomes together. Its quarterly outputs feed the cost calculation directly.
- IA status is the most useful single variable. In an early CAISO backtest, knowing which projects held an IA reduced the COD forecast error from -80% to -26%. This is why we repaired the PJM IA dates.
- The ridge penalty keeps estimates stable where events are rare, such as post-IA withdrawals for some technologies.
- Decision-point withdrawals follow a rule, not a trend, so they are set by the schedule instead of being learned from history.

# A8. Validation

Rule used throughout the project: a model output that failed validation was improved or removed from the tool. The calibration ratio is predicted count divided by observed count; 1.00 is perfect.

## A8.1 Decision-point layer

![Predicted withdrawals as a percentage of observed withdrawals, final model (v2dp) against the same model without the decision-point layer (v2).](img/fig2_validation.png){width=90%}

| Test | v2dp | v2 |
|---|---|---|
| TC2 DP2 (2026Q3) withdrawals, using data through 2025 only | 74.3 predicted, 68 observed (109%) | 6 predicted |
| Backtest from 2024Q4, 4 quarters: withdrawal before IA | 73% of observed | 22% |
| Backtest from 2024Q4: log loss against a trailing-average baseline | 20.9% better | 41% worse |
| Backtest from 2024Q4: TC1 projects only | 93-98% of observed | |
| Backtest from 2025Q4, 3 quarters, closed queues excluded: withdrawals | 136 predicted, 131 observed (104%) | 52% |
| IA timing skill against the baseline, from 2024Q4 | +39% | |

Most of the 2024Q4 shortfall comes from TC2's one-time application screen, where about twice as many projects withdrew as in TC1.

## A8.2 COD timing over long horizons

![Predicted divided by observed cumulative COD count for IA holders, by backtest origin.](img/fig3_cod_calibration.png){width=90%}

| Origin | 12 q | 16 q | 20 q | 28 q | 40 q |
|---|---|---|---|---|---|
| 2015Q4 | 0.90 | 0.99 | 1.04 | 1.13 | 1.17 |
| 2017Q4 | 1.30 | 1.40 | 1.48 | 1.50 | |
| 2019Q4 | 0.94 | 0.97 | 0.90 | | |
| 2020Q4 | 1.52 | 1.33 | 1.18 | | |

For projects that signed an IA in 2021 or later (147 projects, fully out of sample), the ratio is 5.0 at 4 quarters, 1.36 at 12 and 1.09 at 16. These recent signers took a median of 9-10 quarters to reach COD, while the model predicted 5-6, so the model is 3-4 quarters too early for recent cohorts. All misses for recent cohorts are in that direction, so the delay losses on the Cost screen are more likely understated than overstated.

As a check on the 736 served projects, the model's median COD is 7 quarters later than each project's current stated COD (median; 84% of projects later; for IA holders, 5 quarters and 77%). Historically, PJM projects finished a median of 8.8 quarters late, and 94% were late.

## A8.3 Validated horizons

| Output | Validated to | Beyond that |
|---|---|---|
| Withdrawal before IA | 4 quarters | Shown with an extrapolation flag |
| Still waiting | 4 quarters | Shown with an extrapolation flag |
| IA | 12 quarters | Shown with an extrapolation flag |
| Withdrawal after IA | 12 quarters | Shown with an extrapolation flag |
| COD | 12 quarters | Directionally consistent, likely early |

## A8.4 Known calibration issues

| Group | Issue |
|---|---|
| Storage | Withdrawal before IA under-predicted (0.25-0.7 times observed); COD over-predicted (1.6-1.9 times) |
| Hybrid | IA over-predicted (about 1.8 times); withdrawal before IA under-predicted |
| Recent IA signers | COD in the first year over-predicted (about 2.6 times); they catch up by year 3 |
| Non-cycle projects | Withdrawal after IA and IA under-predicted (about half of observed in backtests, measured before the final start-state change) |
| RRI and TC1 | Few events, so their rates are uncertain |

The storage x 2016 term was accepted with a tolerance of +0.01 on the other technologies. The storage error fell from 1.30 to 0.90, and no other technology's error rose by more than 0.0096. The tool attaches these issues as warnings to every affected forecast.

# A9. Forecast for the current queue

## A9.1 Expected outcomes for the 736 served projects, cumulative from 2025Q4

![Expected state of the 736 served projects. Still waiting includes projects that hold an IA but have not reached COD.](img/fig1_queue_forecast.png){width=90%}

| Outcome | 4 quarters | 8 quarters | 12 quarters |
|---|---|---|---|
| Withdraw before IA | 80.4 | 125.3 | 125.3 |
| Sign IA | 43.4 | 148.4 | 148.4 |
| Withdraw after IA | 66.3 | 113.6 | 155.7 |
| Reach COD | 65.9 | 108.1 | 147.0 |
| Still waiting | 523.4 | 389.0 | 308.0 |

Withdrawal before IA and new IAs stop after 8 quarters. Only cycle projects are still in studies; TC1 is fully resolved by 2026Q3, and every TC2 project has withdrawn or signed by 2027Q3. At TC2's final decision point (DP3, 2027Q1), about 42 of about 128 non-RRI projects and 2.2 of about 22 RRI projects are expected to withdraw.

## A9.2 The same projects without the decision-point layer (v2)

| Outcome | 4 quarters | 8 quarters | 12 quarters |
|---|---|---|---|
| Withdraw before IA | 55.4 | 86.0 | 119.3 |
| Sign IA | 11.8 | 19.6 | 26.0 |
| Reach COD | 30.5 | 58.2 | 81.6 |

Without the decision-point layer, the model misses most cycle IAs. These come in a wave after the final decision point, which a hazard fitted on history does not anticipate.

# A10. The tool

## A10.1 Screens

| Screen | Question it answers | What it shows |
|---|---|---|
| Landing | What does the PJM queue look like now? | Map of all 1,259 active projects by status (forecast, queue closed, not supported, status unknown); capacity withdrawn against capacity built |
| Queue | What will the queue as a whole do? | Expected withdrawals, IAs, CODs and projects still waiting, by quarter |
| Project | What are this project's odds, and when is its next decision point? | Five outcome curves to 40 quarters, the next decision point and its withdrawal share, the COD distribution, warnings and extrapolation flags. Two projects can be compared side by side (`/projects?ids=A,B`) |
| Cost | What would delay cost this project? | From the user's inputs: annual cash flow, value at target COD, expected loss if built, share of paths reaching COD, cost per quarter of delay, and loss charts, labelled "preliminary estimate" |

A project is selected by its PJM queue ID, in the search box or with "Browse projects". "Estimate cost" on the Project screen opens the Cost screen for the same projects.

## A10.2 Worked example

Inputs for both projects: target COD 2027 Q2, price \$40/MWh, capacity factor 22%, margin 60%, discount rate 8%. Address: `/cost?ids=AG2-411,AC2-186`.

| | AG2-411 (PENELEC zone) | AC2-186 (DPL zone) |
|---|---|---|
| Model median COD | 2030 Q3 | 2028 Q1 |
| Share of simulated paths reaching COD | 19% | 72% |
| Annual operating cash flow | \$2.91M | \$463k |
| Value at target COD | \$28.25M | \$4.48M |
| Expected loss from delay, if built | \$6.45M | \$378k |
| Cost per quarter of delay | \$538k | \$85k |

AG2-411 is more likely to withdraw than to be built: only 19% of paths reach COD. If it is built, its median COD is 13 quarters after the target, and the expected net loss across the paths that reach COD is \$6.45M in present value, about \$538k for each quarter of delay. AC2-186 is likely to be built, with a median COD 3 quarters after the target, so its expected loss is small. Some paths for both projects reach COD more than 3 years out. Those dates are extrapolated and probably early (A8.2), so these losses are conservative.

# A11. What we tried and rejected

| Stage | Idea | Result | Decision |
|---|---|---|---|
| Sep-Oct | Static success classifiers (random forest, logistic regression) | AUC 0.834 and 0.741, but no timing and no active projects | Replaced by the hazard model |
| Oct | Three-region exit model (CAISO, MISO, PJM) without the IA stage | Beat a constant-rate baseline, but COD 1.5-2 times too high and withdrawal timing wrong | Moved to a PJM stage model after the IA-date repair |
| Oct | Heckman or other bias correction for missing IA dates | Bias analysis and multiple imputation completed | Correction not pursued; IA-date variants kept as a sensitivity band |
| v1 | Project-level withdrawal forecasts beyond one quarter | No skill beyond the next quarter (AUC 0.43-0.57 at 1-5 years); timing driven by deadlines | Led to the decision-point layer |
| Ticket 2 | Calendar deadline flag | Failed: TC2's withdrawal wave was 6 times TC1's, so one flag could not fit both | Rejected |
| Ticket 2 | Recency weighting | Failed on the scorecard | Rejected |
| Ticket 3 | Deadline-wave quarter dummies, fit only | Removed distortion in the age and cohort coefficients | Kept |
| Ticket 3 | 2017+ era flag | Failed | Rejected; training starts in 2005 |
| Tickets 4-5 | Early post-IA era terms; recalibration to 2021+ signers | Failed: the slowdown begins with 2021 signers | Rejected |
| Ticket 6 | Shift COD later for 2021+ signers | Best shift was zero | Rejected; COD uses the historical pace, with a warning |
| Ticket 6b | Extend the panel with PJM exports to 2026Q3 | Added only 42 post-IA withdrawals and 5 CODs, and no IA dates | Used for known status at 2026Q3 |
| Tickets 6c-6d | Hybrid and storage fixes | Storage-only era term passed the checks on other technologies | Kept (A8.4) |
| Tickets 13a-13h | Decision-point layer | DP2 out of sample within 9%; withdrawal backtests 73-104% of observed, against 22-52% for v2 | Adopted as v2dp |

# A12. Limitations

The model is most reliable:

- for IA, COD and withdrawal after IA up to 12 quarters ahead, and withdrawal before IA up to 4 quarters ahead;
- for projects without a calibration warning (A8.4);
- for cycle projects facing a scheduled decision point.

It is least reliable:

- for COD more than 3 years out, where it is extrapolated and probably early;
- for storage and hybrid projects;
- if PJM changes decision-point rules or the cycle calendar, since the shares are pooled from TC1 and TC2;
- for Cycle 1 and later projects, which are not yet in the data;
- for small groups such as RRI.

The cost estimate holds price, capacity factor and margin constant for 25 years. It counts only the time value of delay, not withdrawal costs such as forfeited deposits and study fees, and it does not value gas projects.

# A13. Maintaining and evolving the model

## A13.1 Routine updates

| Update | Steps |
|---|---|
| Newer PJM queue export (new known status) | 1. Replace the files in `data/pjm_live/`. 2. Run `scripts/data_manifest.py` to update `data/MANIFEST.csv`. 3. Run `scripts/reproduce.sh`. 4. Run `scripts/check_reference.py`: differences are expected, so review them. 5. Rerun the backtests in `out/dp/` (Tickets 13c and 13d) and check that the ratios stay close to 1. 6. Update `docs/reference_outputs.json` and record why the numbers changed in the commit message |
| A decision point has passed | Add its withdrawals and at-risk counts to the decision-point inputs, check the new share against the forecast (as in A8.1), then rebuild from step 4 of A2.1 |
| New LBNL edition (published yearly) | Replace the workbook, check that the sheet name and header row are unchanged (A6.2), then follow the same steps as for a PJM export. The forecast origin comes from the LBNL data date, so a new edition moves the origin forward |
| Cycle 1 reaches its decision points | Add the Cycle 1 dates to `out/dp/dp_schedule.json` and check the support rules in `research/pjm_quarterly/engine/support.py`, so Cycle 1 projects can be forecast |

## A13.2 Rules that keep the model trustworthy

- Do not edit files in the artifact folder. The hash check will stop the engine. Change the inputs and rebuild.
- Treat `docs/reference_outputs.json` as the record of the current model. Change it only together with a rebuild and a written reason.
- Give a changed model a new version name, for example `pjm_beta_v3`, so the current model stays available through `PJM_ENGINE_MODEL` for comparison. Version names are defined in `engine/artifact.py` and registered in `engine/api.py`.
- Score every change on the validation scorecard before using it. The scorecard is `07_waste_scorecard.py` in `research/pjm_quarterly/`, and the decision-point backtests are in `out/dp/`. A change that fails is not released.
- Keep the pinned environment. Upgrading Python, pandas or numpy can change results; if you upgrade, rebuild and rerun all checks.

## A13.3 Extending the model

| Goal | Where to start |
|---|---|
| Add a predictor | Add it in `model/pjmq/features.py` and `model_v2.py`, refit, score it on the scorecard, then rebuild the artifact and run the engine tests |
| Another region (for example CAISO or MISO) | Region filter in `model/pjmq/lbnl.py`. The region needs usable IA dates (about 80% in CAISO in the LBNL data) and its own cycle and decision-point rules |
| Better delay cost | Add withdrawal costs (deposits, study fees) and price scenarios in `research/financial_layer/financial_impact/core.py` |
| Value gas projects | The dispatch and spread research in `research/financial_layer/gas_*` is the starting point |
| A challenger model | A tree-based hazard model can be scored on the same scorecard harness as v2 |
| Interconnection cost as a withdrawal driver | LBNL's PJM interconnection cost data (emp.lbl.gov/interconnection_costs). A cost is known only after its study finishes, so it must enter the panel at that date |

## A13.4 Hosting

The tool currently runs on one machine. Hosting it would need a server that runs both the Node.js website and the Python engine process; the website alone cannot produce forecasts. This was not done.

# A14. Glossary and attribution

| Term | Meaning |
|---|---|
| Interconnection queue | The list of generation projects that have requested connection to the grid |
| IA | Interconnection agreement, signed when studies are complete. In PJM: GIA (generation interconnection agreement), ISA (interconnection service agreement) or WMPA (wholesale market participation agreement) |
| COD | Commercial operation date: the project is built and operating |
| Withdrawal | The project leaves the queue |
| Cluster study | Projects studied together as a group instead of one at a time |
| TC1, TC2 | PJM's Transition Cycles 1 and 2 under its interconnection reform |
| Cycle 1 | The first regular cycle after the transition |
| Decision point (DP) | A fixed date in a cycle when a project must post more security or withdraw |
| RRI | Reliability Resource Initiative, a one-time PJM process that fast-tracked selected reliability projects |
| Hazard | The probability that an event happens in a quarter, given that it has not happened yet |
| Calibration ratio | Predicted count divided by observed count |
| Project-quarter | One project in one quarter, the unit the model is fitted on |

Interconnection queue data: Lawrence Berkeley National Laboratory and GridTracker, *Queued Up: 2026 Edition* (CC BY 4.0), modified with IA dates recovered from FERC filings. PJM queue data are PJM Interconnection's, included as retrieved in November 2026. EIA data are in the public domain. The code is released under the MIT License (`LICENSE`); each data source keeps its own license (`DATA_ATTRIBUTION.md`).

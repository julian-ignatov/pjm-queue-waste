# PJM Queue Waste

A three-screen tool for the PJM interconnection queue, built on the `pjm_beta_v2dp` model:

- **Queue** (`/queue`): the whole active queue's expected outcomes (withdrawal before and after an interconnection agreement, COD, still waiting) over the next 40 quarters.
- **Project** (`/projects`): one or two projects' odds and their next decision point.
- **Cost** (`/cost`): what a delay to commercial operation costs, from a Monte Carlo COD distribution and the developer's own price.

The landing page (`/`) is a PJM map with realized withdrawal history.

## Run the demo

Everything the demo needs is in the repository: the raw data, the built engine artifacts and the pinned environment. You need Python 3.9 (3.9.6 tested, `.python-version`) and Node 20 (`.nvmrc`). Tested on macOS (Intel x86_64).

```bash
scripts/setup.sh        # .venv from requirements-lock.txt, npm ci, artifact check (about 2-3 min)
scripts/run_demo.sh     # engine on 127.0.0.1:8765, site on http://localhost:3000 (ENGINE_PORT / WEB_PORT override)
```

On Windows, `tools/v2dp_env/setup.ps1` builds the same Python environment.

## Checks and full rebuild

| Command | What it does |
|---|---|
| `scripts/run_tests.sh` | Web lint, build, type-check and unit tests; financial-layer tests; the four engine suites; reference checks; data manifest |
| `.venv/bin/python scripts/check_reference.py` | The reference numbers (population, Queue headline, DP shares, 29,440 project-quarter parity, Cost cases for AG2-411 and AC2-186) against `docs/reference_outputs.json` |
| `scripts/reproduce.sh` | Rebuilds everything from the raw data (panel, v1/v2 fits, decision-point inputs, v2dp artifact, Queue screen data), checks the rebuild matches the commit, then runs every check (about 25 min) |

## Repo layout

| Folder | Holds |
|---|---|
| `web/` | Next.js site (Queue / Project / Cost) |
| `research/pjm_quarterly/engine/` | The forecasting engine: v2dp layer, Monte Carlo simulation, local HTTP service, test suites |
| `research/financial_layer/financial_impact/` | The Cost screen's calculation |
| `model/` | `pjmq`, the production pipeline the engine imports (panel build, fits, v2 model) |
| `out/dp/` | Decision-point schedule work (Tickets 13a–13h) and the v2dp build inputs |
| `research/` | The research behind the report: validation, scorecards, delay research, financial layer, national and ERCOT studies |
| `data/` | Data the site and the model build read (see `data/README.md` for sources and terms) |
| `docs/` | Methodology, model decisions, validation, cleanup inventory |
| `scripts/`, `tools/` | Setup, demo, tests, rebuild and reference checks; Windows environment setup |

`out/audit/demo_walkthrough.md` explains every number on the three screens and where it comes from.

## Data

The model uses LBNL's *Queued Up* interconnection queue dataset (https://emp.lbl.gov/queues, CC BY 4.0), committed under `data/raw/lbnl/` with the PJM queue exports and the FERC IA repair. `data/MANIFEST.csv` lists every data file with its source, licence and SHA-256; `data/README.md` explains the frozen snapshots and what stays outside Git.

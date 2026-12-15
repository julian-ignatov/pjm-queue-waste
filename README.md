# PJM Queue Waste

A three-screen tool for the PJM interconnection queue, built on the `pjm_beta_v2dp` model:

- **Queue** (`/queue`): the whole active queue's expected outcomes (withdrawal before and after an interconnection agreement, COD, still waiting) over the next 40 quarters.
- **Project** (`/projects`): one or two projects' odds and their next decision point.
- **Cost** (`/cost`): what a delay to commercial operation costs, from a Monte Carlo COD distribution and the developer's own price.

The landing page (`/`) is a PJM map with realized withdrawal history.

## Run the demo

The site calls a local Python engine. You need:

1. **The Python environment** (`model/.venv`, Python 3.9):

   ```bash
   python3 -m venv model/.venv
   model/.venv/bin/pip install -r model/requirements.txt
   ```

   On Windows, `tools/v2dp_env/setup.ps1` builds the same environment.

2. **The v2dp artifact and data snapshot** under `research/pjm_quarterly/outputs/engine/`. They are LBNL derivatives, so they are git-ignored and never committed. Build them from the LBNL workbook (see `research/pjm_quarterly/engine/README.md`), or get them from someone who has them (`tools/v2dp_env/FILES_FROM_JULIAN.md` lists the folders).

3. **Node.js** for the site: `cd web && npm install`.

Then, from the repo root:

```bash
scripts/demo_v2dp.sh        # engine on 127.0.0.1:8765, site on http://localhost:3000
```

## Checks

| What | Command (from the folder shown) |
|---|---|
| Web lint, types, unit tests, build | `web/`: `npm run lint`, `npx tsc --noEmit`, `npm run test:compare`, `npm run build` |
| Engine suites | `research/pjm_quarterly/`: `python -m engine.fast_tests`, `engine.tests`, `engine.sim_tests`, `engine.v2_tests` |
| Cost calculation and financial research | `research/financial_layer/`: `python -m pytest tests lmp_ingest/tests pjm_pricing/tests` |

Use `model/.venv/bin/python` for the Python commands (pytest is not in `model/requirements.txt`; install it separately).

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
| `scripts/`, `tools/` | Demo launcher; Windows environment setup |

`out/audit/demo_walkthrough.md` explains every number on the three screens and where it comes from.

## Data

The model uses LBNL's *Queued Up* interconnection queue dataset (https://emp.lbl.gov/queues, CC BY 4.0). The workbook is not committed. `data/README.md` lists every input, where to get it, and what must never be committed.

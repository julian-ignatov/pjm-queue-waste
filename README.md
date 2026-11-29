# PJM Queue Waste

A dashboard that measures what the PJM interconnection queue wastes when projects withdraw: time spent waiting, money forfeited, and study effort consumed. It reports realized waste across PJM, estimates expected waste for a single project, explains why projects withdraw, and forecasts queue activity over the next 4–8 quarters. All four pages show real data. Dollar amounts aren't estimated yet.

## Run the site

```bash
cd web && npm install && npm run dev
```

Then open http://localhost:3000.

### Compare projects (local only)

The `/compare` page (project comparison and Monte Carlo simulation) calls a local Python engine. It needs the pinned Python environment (`research/pjm_quarterly/engine/requirements.txt`) and locally generated, git-ignored model artifacts built from the LBNL workbook. Start the engine service from the repo root before using the page:

```bash
py research/pjm_quarterly/engine/service.py   # 127.0.0.1:8765
```

A Vercel deployment cannot supply the Python service or the artifacts, so `/compare` shows "engine not available" there. See `research/pjm_quarterly/engine/README.md` ("Deployment").

## Data

The model uses LBNL's "Queued Up" interconnection queue dataset. Download the data file from https://emp.lbl.gov/queues. The xlsx is not committed; `model/run.py` takes its path with `--xlsx` (see `model/README.md`).

## Repo layout

```text
model/   Python pipeline: build_panel → stage_model → simulate → export
web/     Next.js dashboard, reads data/ at build time
data/    JSON the site reads, plus small CSVs
```

The model code was ported from a separate local working folder. To run the pipeline, point `--xlsx` at your own copy of the LBNL file.

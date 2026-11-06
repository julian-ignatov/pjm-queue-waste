# PJM Queue Waste

A dashboard that measures what the PJM interconnection queue wastes when projects withdraw: time spent waiting, money forfeited, and study effort consumed. It reports realized waste across PJM, estimates expected waste for a single project, explains why projects withdraw, and forecasts queue activity over the next 4–8 quarters. Overview and Drivers show real data. Estimator and Forecast still show placeholder data and carry a "Placeholder data" badge.

## Run the site

```bash
cd web && npm install && npm run dev
```

Then open http://localhost:3000.

## Data

The model uses LBNL's "Queued Up" interconnection queue dataset. Download the data file from https://emp.lbl.gov/queues. The xlsx is not committed; `model/run.py` takes its path with `--xlsx` (see `model/README.md`).

## Repo layout

```text
model/   Python pipeline: build_panel → stage_model → export
web/     Next.js dashboard, reads data/ at build time
data/    JSON the site reads, plus small CSVs
```

The model code was ported from a separate local working folder. To run the pipeline, point `--xlsx` at your own copy of the LBNL file.

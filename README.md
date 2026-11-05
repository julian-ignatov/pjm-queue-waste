# PJM Queue Waste

A dashboard that measures what the PJM interconnection queue wastes when projects withdraw: time spent waiting, money forfeited, and study effort consumed. It reports realized waste across PJM, estimates expected waste for a single project, explains why projects withdraw, and forecasts queue activity over the next 4–8 quarters. The site currently shows placeholder data; each page carries a "Placeholder data" badge until the model pipeline produces the real export.

## Run the site

```bash
cd web && npm install && npm run dev
```

Then open http://localhost:3000.

## Data

The model uses LBNL's "Queued Up" interconnection queue dataset. Download the data file from https://emp.lbl.gov/queues. The xlsx is not committed; `model/` takes its path as a CLI argument.

## Repo layout

```text
model/   Python pipeline (stubs for now): build_panel → stage_model → export
web/     Next.js dashboard, reads data/ at build time
data/    JSON the site reads, plus small CSVs
```

`amplytico/` is a local working folder. It is gitignored and is not in the repo.

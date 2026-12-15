# Data

What lives in `data/`, where everything comes from, and what stays outside Git.

Since Ticket 29 the repository carries every input the demo and its rebuild need: the raw workbooks, the PJM exports, the hand repairs and the built engine artifacts. `data/MANIFEST.csv` lists every tracked data file (here, in `out/dp/`, in `research/pjm_quarterly/outputs/` and in `web/data/`) with its SHA-256, size, source, URL, retrieval date, licence and notes. Regenerate it with `.venv/bin/python scripts/data_manifest.py`; `scripts/run_tests.sh` checks it.

## Raw inputs (in Git)

| File | What it is | Source | Licence |
|---|---|---|---|
| `raw/lbnl/LBNL_Ix_Queue_Data_File_thru2025.xlsx` | LBNL *Queued Up: 2026 Edition* (data through 2025): input of the whole pipeline | https://emp.lbl.gov/queues | CC BY 4.0; attribute LBNL and GridTracker (site footer) |
| `raw/lbnl/editions/*.xlsx` | Earlier editions (data through 2020–2024), for the TC2 queue-date fix (Ticket 13a) | https://emp.lbl.gov/queues | CC BY 4.0 |
| `pjm_live/PlanningQueues_1.xlsx`, `pjm_live/CycleProjects-All.xlsx` | PJM Serial and Cycle Service Request Status exports, Nov 2026 (known status as of 2026Q3) | https://www.pjm.com/planning/service-requests | pjm.com Terms of Use; redistribution not confirmed (see below) |
| `pjm_ia_patch.csv` | IA execution dates recovered by hand from FERC eLibrary for 1,228 PJM projects with blank LBNL IA dates (docket and accession number per row) | https://elibrary.ferc.gov | Public FERC records |

**Frozen snapshots.** The PJM exports, the FERC hand repair and the agreement dates read from the GIA PDFs (`out/dp/ticket13d_gia_pdf_dates.csv`) come from live sources that change. Re-downloading them will not reproduce our numbers; the committed copies are the inputs of record. The decision-point calendar (`out/dp/dp_schedule.json`) is a hand-edited input.

## Built data the site reads (in Git)

| File | What it is | Built by |
|---|---|---|
| `realized_waste.json` | Realized withdrawal history (landing page: withdrawn vs built) | `model/run.py` |
| `../web/data/queue_overview_v2dp.json` | Queue screen aggregates | `research/export_queue_overview_v2dp.py` |
| `../research/pjm_quarterly/outputs/engine/` | The pjm_beta_v1 / v2 / v2dp artifacts, their records snapshots and the v1 export the engine tests read | `engine.artifact`, `engine.v2dp`, `engine.export` |

Also written by `model/run.py`, kept for research: `drivers.json` (withdrawal-equation odds ratios and descriptive shares), `estimator_lookup.json` and `forecast.json` (not read by the site or any script; open question in `docs/cleanup_inventory.md`). `estimator_track.json` (per-track IA odds, Manual 14H deposits) is written by `research/export_estimator_track.py`.

`scripts/reproduce.sh` rebuilds all of it from the raw inputs and checks it matches the committed bytes (`scripts/compare_rebuild.py`).

## Not in Git

| Input | Source | Used by | Why it stays out |
|---|---|---|---|
| PJM Day-Ahead hourly LMPs (`data/raw/pjm_lmp/`) | PJM Data Miner 2 API, feed `da_hrl_lmps` | `research/financial_layer/lmp_ingest`, `pjm_pricing`, `06_eia_pjm_match.py` | PJM Data Miner terms bar redistribution without a PJM Redistribution License. Needs `PJM_API_KEY` in the git-ignored `.env` (`.env.example`); `py -m lmp_ingest pull --zones --from 2013-01-01 --to 2025-12-31`, then `annual` and `audit` (from `research/financial_layer`). Not used by the demo. |
| EIA-860 / EIA-923 workbooks (`data/raw/eia/860`, `923`) | EIA | `research/financial_layer/01_build_eia_panel.py`, `06_eia_pjm_match.py` | About 1 GB. Download the annual zips for 2013–2025 and unzip in place. Not used by the demo. |
| NREL ATB CSVs (`ATBe2019.csv` … `ATBe2025.csv`) | NREL Annual Technology Baseline | `research/ercot/Confounding Variables Stage/2019-2025ATBMerged.R` (`ATB_RAW_DIR`) | 26–321 MB each. |
| ERCOT day-ahead settlement point price reports (`DAMLZHBSPP_*.xlsx`) | ERCOT MIS public reports | `research/ercot/Stage 1/R Scripts/DAMPriceData.R` (`ERCOT_PRICE_DIR`) | Terms unverified. |
| EIA demand series, Henry Hub spot prices | EIA | ERCOT Stage 1 | Pulled with `EIA_API_KEY` in `~/.Renviron`. |
| ERCOT ELCC values (`ercot_elcc_exact_2024_2025.csv`) | Unknown | ERCOT Stage 1 | Provenance undocumented. |

Never commit credentials: `.env`, `.Renviron`, `PJM_API_KEY`, `EIA_API_KEY`.

## Licensing note

The repository now carries project-level LBNL derivatives (CC BY 4.0, which allows redistribution with attribution) and the PJM queue exports, whose redistribution under the pjm.com Terms of Use has not been confirmed. Review the PJM exports before the repository is made public. Older manifests and reports still say "never commit" for these files: that was the rule before Ticket 29.

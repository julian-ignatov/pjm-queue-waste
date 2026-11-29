# Data

What lives in `data/`, where everything else comes from, and what must never be committed.

## In Git (used by the site at build time or by the pipeline)

| File | What it is | Source | Notes |
|---|---|---|---|
| `realized_waste.json` | Realized withdrawal history (Queue history page) | `model/run.py` export | Aggregates only |
| `drivers.json` | Withdrawal-equation odds ratios and descriptive shares | `model/run.py` export | Associations in 2005–2020 training data; queue-position rows under review (G6) |
| `estimator_lookup.json` | Earlier profile grid for the waste estimator | `model/run.py` export | No longer read by the site; still written by the production pipeline |
| `estimator_track.json` | Waste estimator by process track: per-track IA odds (serial, TC1), cost if it fails, era and deadline history, Manual 14H deposits | `research/export_estimator_track.py` (research export, not production) | Aggregates and profile grid only |
| `forecast.json` | Aggregate queue forecast 2026–27 | `model/run.py` export | Aggregate forecast, under validation |
| `outlook_example.json` | Validated example project for the Project Outlook page | Beta generator (`research/pjm_quarterly/beta_generator.py`), values fixed by hand | Replaced by a generated export in Phase 2 (pending G6 review) |
| `pjm_ia_patch.csv` | IA execution dates recovered from FERC eLibrary for PJM projects with blank LBNL IA dates | Manually assembled from public FERC filings (docket and accession number per row) | 1,228 rows, day precision; WMPAs included; window estimates excluded |

## Not in Git: download or rebuild locally

Put raw inputs under `data/raw/` (git-ignored) or point the environment variables at them.

| Input | Source | Used by | How to get it | Redistribution |
|---|---|---|---|---|
| LBNL *Queued Up* workbook (`LBNL_Ix_Queue_Data_File_thru2025.xlsx`) | Lawrence Berkeley National Laboratory, https://emp.lbl.gov/queues | `model/run.py --xlsx`, `research/pjm_quarterly` (`LBNL_XLSX`), ERCOT panel builder | Download from LBNL | **Do not commit.** Terms not verified. Project-level derivatives (project names, developers, POIs) are also kept out of Git |
| NREL ATB CSVs (`ATBe2019.csv` … `ATBe2025.csv`) | NREL Annual Technology Baseline | `research/ercot/Confounding Variables Stage/2019-2025ATBMerged.R` (`ATB_RAW_DIR`) | Download each vintage from NREL ATB | Public; 26–321 MB each, so kept out of Git. Confirm licence before committing any derived tables beyond the small ones already included |
| ERCOT day-ahead settlement point price reports (`DAMLZHBSPP_*.xlsx`) | ERCOT MIS public reports | `research/ercot/Stage 1/R Scripts/DAMPriceData.R` (`ERCOT_PRICE_DIR`) | Download from ERCOT MIS | Terms unverified; not committed |
| EIA demand series | EIA Open Data API | `research/ercot/Stage 1/R Scripts/Ercot Demand.R` | Needs `EIA_API_KEY` in `~/.Renviron` | Public; **never commit the key** |
| Henry Hub monthly spot prices | EIA | Stage 1 audit | Download from EIA | Public; not committed (raw) |
| PJM Day-Ahead hourly LMPs (`data/raw/pjm_lmp/`) | PJM Data Miner 2 API, feed `da_hrl_lmps` | `research/financial_layer/lmp_ingest`, `pjm_pricing`, `06_eia_pjm_match.py` | Needs `PJM_API_KEY` in the git-ignored `.env` (see `.env.example`). `py -m lmp_ingest pull --zones --from 2013-01-01 --to 2025-12-31`, then `annual` and `audit` (run from `research/financial_layer`) | **Do not commit.** PJM Data Miner terms bar redistribution by non-members |
| EIA-860 / EIA-923 workbooks (`data/raw/eia/860`, `923`) | EIA | `research/financial_layer/01_build_eia_panel.py`, `06_eia_pjm_match.py` | Download the annual zip files for 2013–2025 from EIA and unzip in place | Public; about 1 GB, not committed |
| pjm_beta_v1 caches and artifacts (`research/pjm_quarterly/outputs/*.pkl`, `outputs/engine/`) | Built from the LBNL workbook | Engine, `/compare` | `00_build_cache.py`, `01_data_variants.py`, `py -m engine.artifact` (see the engine README) | **Do not commit**: project-level LBNL derivatives |
| ERCOT ELCC values (`ercot_elcc_exact_2024_2025.csv`) | Unknown | Stage 1 analysis | — | **Provenance undocumented: not committed until the source is recorded** |

## Never commit

`*.pkl`, `*.rds`, `.RData`, raw LBNL files, project-level LBNL-derived tables, full ATB files, browser profiles, local databases, logs, `.env` / `.Renviron` or any credential (including `PJM_API_KEY`), PJM price extracts, and anything under `data/raw/`. These are covered by `.gitignore`.

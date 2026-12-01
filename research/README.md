# Research

Research, validation and experimental work behind the Queue Outlook beta. **Nothing here is production.** Production code is `model/` (forecasting pipeline) and `web/` (site). Research scripts import the production model code; they never modify it.

| Folder | Contents | Language |
|---|---|---|
| `pjm_quarterly/` | Quarterly engine research: data variants, explanatory regime model, leakage-safe validation, G4/G6/G7/G8 investigations, peer benchmarks, beta generator | Python |
| `pjm_quarterly/engine/` | `pjm_beta_v1` project-profile engine, Simulation V1, fast path and the local engine service behind `/compare` (research only; see its README for the pinned environment and artifact rebuild) | Python |
| `financial_layer/` | Financial research layer: EIA-860/923 plant panels, PJM zone assignment, PJM DA LMP ingestion (`lmp_ingest/`), pricing-zone lookup and price access (`pjm_pricing/`), EIA x PJM matched panel. No revenue regressions | Python |
| `national/` | *What Moved the U.S. Interconnection Queue?* national descriptive study (scripts and reports) | R |
| `ercot/` | ERCOT Stage 1, Stage 2.5 and Confounding Variables (monthly NB2 models, ATB insight) work, plus the PDF reports | R |
| `archive/` | Earlier exploration that is not current methodology (early regime/anchor tests, delay decomposition, static dashboard prototype) | Python / HTML |

## pjm_quarterly: run order

Requires the LBNL workbook (see `data/README.md`) and the Python packages in `model/requirements.txt`. Caches go to `pjm_quarterly/outputs/*.pkl` (git-ignored); the `*_out.txt` files there are the recorded results the docs cite.

```
export LBNL_XLSX=/path/to/LBNL_Ix_Queue_Data_File_thru2025.xlsx
python research/pjm_quarterly/00_build_cache.py          # panel + production fit
python research/pjm_quarterly/01_data_variants.py        # 2 legacy x 5 IA-date variants (slow)
python research/pjm_quarterly/04_validation_snapshots.py # leakage-safe historical snapshots (slow)
python research/pjm_quarterly/05_validation_eval.py      # calibration, AUC, Brier, timing coverage
```

### Reproducibility note

The validation chain above (`00 → 01 → 04 → 05`) was re-run from this layout and `05_validation_eval.py` matched the recorded `outputs/q2_out.txt` exactly. That run used **pandas 3.0.5 and statsmodels 0.15**, while `model/requirements.txt` pins different versions (for example pandas 2.3.3, statsmodels 0.14.6). Results are confirmed only for the tested environment. Reconciling dependencies is a future reproducibility task; `requirements.txt` was deliberately left unchanged in this commit.

| Script | Purpose | Status |
|---|---|---|
| `00_build_cache.py` | Build the PJM panel and production fit | Support |
| `01_data_variants.py` | Legacy re-dating (G1) × IA imputation (observed, lag, midpoint, early, late) | Methodology |
| `02_driver_regime_model.py` | Explanatory regime/milestone model with placebo, trend, leave-one-year-out checks | Driver layer |
| `03_quarterly_precision.py` | Date precision and event counts (quarterly vs monthly) | Methodology |
| `04_validation_snapshots.py`, `05_validation_eval.py`, `06_validation_environments.py` | Historical validation and environment comparison | Validation |
| `07_g4_position_stability.py`, `07b_g6_training_window.py`, `07c_g6_backtest.py` | Queue-position stability and training-window evidence | G4 done; G6 in teammate review |
| `08_g7_withdrawal.py` | Why multi-quarter withdrawal fails; deadline events | G7 |
| `09_g8_recalibration.py` | Post-processing recalibration tests | G8 |
| `10_peer_benchmarks.py` | Peer-group thresholds and stability | Beta |
| `11_region_field_coverage.py` | Field coverage across LBNL regions | Generalization audit |
| `beta_generator.py`, `run_examples.py` | Scratch quarterly output generator (re-fits through 2025Q4 on six IA-date variants) | **Research only. Not production; Phase 2 needs G6 agreement** |

## national and ercot (R)

Paths use `here::here()` (repo root found via `.git`) or environment variables; install `here`. Raw inputs are not in Git:

- `LBNL_XLSX`: LBNL workbook (ERCOT monthly panel builder)
- `ATB_RAW_DIR`: folder of raw NREL ATB CSVs (`2019-2025ATBMerged.R`, run with the working directory set to `ercot/Confounding Variables Stage`)
- `ERCOT_PRICE_DIR`: ERCOT DAM price workbooks (`Stage 1/R Scripts/DAMPriceData.R`)
- `EIA_API_KEY`: in `~/.Renviron` (`Stage 1/R Scripts/Ercot Demand.R`)

The `national/` scripts expect the national data files built by `National_Research.R` from the LBNL workbook; those project-level files are not committed. Stage 1 `CLAUDEanalysis/` scripts run from their own folder. Large intermediate outputs (`.rds`, full ATB extracts) are not committed and must be rebuilt.

Known gaps: no `renv.lock` yet, so R package versions are not pinned.

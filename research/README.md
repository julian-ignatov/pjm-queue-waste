# Research

Research, validation and experimental work behind the Queue Outlook beta. **Nothing here is production.** Production code is `model/` (forecasting pipeline) and `web/` (site). Research scripts import the production model code; they never modify it.

| Folder | Contents | Language |
|---|---|---|
| `pjm_quarterly/` | Quarterly engine research: data variants, explanatory regime model, leakage-safe validation, G4/G6/G7/G8 investigations, peer benchmarks, beta generator | Python |
| `pjm_quarterly/engine/` | `pjm_beta_v1` project-profile engine, Simulation V1, fast path and the local engine service behind the site (`pjm_beta_v2dp` is the default; v1 and v2 stay selectable and are covered by the engine tests) (research only; see its README for the pinned environment and artifact rebuild) | Python |
| `financial_layer/` | Financial research layer: EIA-860/923 plant panels, PJM zone assignment, PJM DA LMP ingestion (`lmp_ingest/`), pricing-zone lookup and price access (`pjm_pricing/`), EIA x PJM matched panel. No revenue regressions | Python |
| `national/` | *What Moved the U.S. Interconnection Queue?* national descriptive study (scripts and reports) | R |
| `ercot/` | ERCOT Stage 1, Stage 2.5 and Confounding Variables (monthly NB2 models, ATB insight) work, plus the PDF reports | R |
| `archive/` | Earlier delay research kept as evidence for decision G9 (incremental delay, cohort delay decomposition, delay definitions); not current methodology | Python |

## pjm_quarterly: run order

Uses the committed LBNL workbook (`data/raw/lbnl/`; `LBNL_XLSX` overrides it) and the repo's `.venv` (`scripts/setup.sh`). Caches go to `pjm_quarterly/outputs/`: `cache.pkl` is committed and `variants10.pkl` is committed as `variants10.pkl.xz` (restored by `scripts/setup.sh`). The `*_out.txt` files there are the recorded results the docs cite. `scripts/reproduce.sh` runs the chain the demo needs (00, 01, the engine builds, 17 and the out/dp tickets).

```
python research/pjm_quarterly/00_build_cache.py          # panel + production fit
python research/pjm_quarterly/01_data_variants.py        # 2 legacy x 5 IA-date variants (slow)
python research/pjm_quarterly/04_validation_snapshots.py # leakage-safe historical snapshots (slow)
python research/pjm_quarterly/05_validation_eval.py      # calibration, AUC, Brier, timing coverage
```

### Reproducibility note

The validation chain above (`00 → 01 → 04 → 05`) was re-run from this layout and `05_validation_eval.py` matched the recorded `outputs/q2_out.txt` exactly. Historically that run used pandas 3.0.5 and statsmodels 0.15 (Windows). Since Ticket 29 the repo has one pinned environment, `requirements-lock.txt` (Python 3.9.6, pandas 2.3.3, statsmodels 0.14.6): the demo pipeline, every engine suite and the reference checks pass there; scripts 04 and 05 have not been re-run in it.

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
| `07_waste_scorecard.py` | Waste-estimator scorecard (Ticket 1): A–D cumulative outputs vs Aalen-Johansen observed, 14 origins, breakdown cells | Validation |
| `12_waste_scorecard_ticket2.py` | Ticket 2: calendar inputs (studies) and recency weighting (post-IA) scored on the waste scorecard, plus leave-one-deadline-out | Research only |
| `13_waste_scorecard_ticket3.py` | Ticket 3: 2005 training start, mix shift vs era effect, era indicator and TC-group wave dummies (fit only, 0 in forecasts), recent-origin view | Research only |
| `14_waste_scorecard_ticket4.py` | Ticket 4: mean-abs-log-ratio scoring, signer-cohort holdout, era x early post-IA quarters, early COD intercepts recalibrated to 2017+ signers | Research only |
| `15_waste_scorecard_ticket5.py` | Ticket 5: early post-IA COD recalibrated to 2021+ signers (recent / historical pace flag), post-IA wave dummies, leave-last-year-out, final V3 scorecard | Research only |
| `16_waste_scorecard_ticket6.py` | Ticket 6: COD delay shift for 2021+ signers (k by ML), post-IA fit on the extended panel, base_observed vs base_lag verdicts, observed post-IA withdrawal fallback; picks the final model | Research only |
| `18_waste_scorecard_ticket6c.py` | Ticket 6c: hybrid and storage calibration (tech x era, tech x stage age, rolling recalibration) with solar/wind/gas and pooled guard rails; restates the final model spec | Research only |
| `19_waste_scorecard_ticket6d.py` | Ticket 6d: storage-only era term (and storage x log MW) against the Ticket 6c guard rails; final model spec and hybrid/storage warning table | Research only |
| `20_ticket7_port_check.py` | Ticket 7: production `pjmq.model_v2` vs Ticket 6d V1s (design columns, coefficients, every scorecard cell); writes `outputs/warnings_v2.csv` | Port check |
| `21_ticket7_report.py` | Ticket 7: assembles `outputs/ticket7_report.txt` (V1s decision, merge notes, port check, warnings, `pjm_beta_v2` manifest, API example, UI spots) | Report |
| `22_ticket7b_checks.py` | Ticket 7b: validated-horizon evidence (withdraw before IA, COD) and the 2021+ cohort check on the production v2 fit; gate count on active records; writes `outputs/ticket7b_checks.json` (read by `engine.artifact --v2`) | Checks |
| `23_ticket7b_report.py` | Ticket 7b: assembles `outputs/ticket7b_report.txt` (horizons, cohort-gate decision, manifest pins, tests) | Report |
| `17_pjm_live_extend.py` | Ticket 6b: match PJM's live queue exports (Serial + Cycle, Nov 2026) to the panel, report disagreements, build `outputs/panel_ext2026q3.parquet` (exits through 2026Q3; committed) | Needs `data/pjm_live/*.xlsx` (committed frozen snapshot); read by out/dp/ticket13c |
| `beta_generator.py` | Scratch quarterly output generator; source of record for the PJM deadline history that `engine/registry.py` mirrors (re-fits through 2025Q4 on six IA-date variants) | **Research only. Not production; Phase 2 needs G6 agreement** |

## national and ercot (R)

Paths use `here::here()` (repo root found via `.git`) or environment variables; install `here`. Raw inputs are not in Git:

- `LBNL_XLSX`: LBNL workbook (ERCOT monthly panel builder)
- `ATB_RAW_DIR`: folder of raw NREL ATB CSVs (`2019-2025ATBMerged.R`, run with the working directory set to `ercot/Confounding Variables Stage`)
- `ERCOT_PRICE_DIR`: ERCOT DAM price workbooks (`Stage 1/R Scripts/DAMPriceData.R`)
- `EIA_API_KEY`: in `~/.Renviron` (`Stage 1/R Scripts/Ercot Demand.R`)

The `national/` scripts expect the national data files built by `National_Research.R` from the LBNL workbook; those project-level files are not committed. Stage 1 `CLAUDEanalysis/` scripts run from their own folder. Large intermediate outputs (`.rds`, full ATB extracts) are not committed and must be rebuilt.

Known gaps: no `renv.lock` yet, so R package versions are not pinned.

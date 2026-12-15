# Model pipeline

Builds the PJM panel, fits the final stage model, checks parity with the midpoint deck, backtests the simulator, and writes `realized_waste.json`, `drivers.json`, `estimator_lookup.json` and `forecast.json` to `../data/`.

Run order:

    build_panel → stage_model → parity check → simulator backtest → export

## Setup

The repo has one pinned environment: `scripts/setup.sh` creates `.venv` at the repo root from `requirements-lock.txt` (Python 3.9.6). `model/requirements.txt` points at that lock.

## Run

    .venv/bin/python model/run.py                  # the committed LBNL workbook (data/raw/lbnl/)
    .venv/bin/python model/run.py --xlsx <path>    # another copy

It takes under a minute. If any parity row or the backtest gate fails, the run stops and exports nothing. Intermediate files and the run report go to `model/out/`, which is gitignored.

Inputs:

- **LBNL "Queued Up" xlsx:** committed at `data/raw/lbnl/LBNL_Ix_Queue_Data_File_thru2025.xlsx` (the default); `--xlsx` points elsewhere. Source and licence: `data/MANIFEST.csv`.
- **FERC IA patch CSV:** `data/pjm_ia_patch.csv` by default, or set with `--patch`.

## Final model

`pjmq/final_model.py` is the entry point: `quarterly_reanchor_lam3`, a ridge multinomial logit (lambda 3) per stage, trained on 2005Q1–2020Q4 on the FERC-repaired panel, with intercepts re-anchored each test year on the previous year's actual counts.

The odds ratios in `drivers.json` come from the withdrawal equation. Re-anchoring moves only the intercepts, so it doesn't change them.

## Simulator

`pjmq/simulate.py` moves probability mass through the final model's quarterly probabilities, with no Monte Carlo and no re-fitting. Only quarters in stage change over time, and there are no new arrivals.

The backtest gate compares simulated IAs for 2022–24 with the one-step model on the same starting queue. The 1.53× in the parity check isn't comparable, because it includes new entrants the simulator doesn't have. Over 2021–25, the simulator ran high in years 1–2 and under-predicted IAs for the existing queue in years 3–5.

The estimator has two paces: today's is anchored on 2025 and historical has no anchoring. Forecast bands divide the forecast by the largest and smallest yearly predicted ÷ actual ratios for 2021–25.

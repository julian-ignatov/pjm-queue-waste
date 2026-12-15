# Model validation

Source scripts: `research/pjm_quarterly/04_validation_snapshots.py`, `05_validation_eval.py`, `06_validation_environments.py`, `08_g7_withdrawal.py`, `09_g8_recalibration.py`. Recorded results: `research/pjm_quarterly/outputs/q2_out.txt`, `q3_out.txt`, `g7_out.txt`, `g8_out.txt`.

## Design

- 14 forecast origins, 2011Q4–2024Q4. At each origin the production specification is re-fit on data up to that quarter only, active projects are simulated forward, and predictions are compared with what happened.
- Horizons: 1, 2, 3 and 5 years where follow-up allows (no censoring inside a horizon).
- Environments compared: production anchor (reference), recent window excluding abnormal quarters, 2015–19 baseline, long-run trained intercepts.
- Data variants: observed, lag and midpoint IA dates; base and re-dated legacy records.
- Caveat: the same project appears at several origins, so the effective sample is smaller than the counts.

## Reproduction

The validation summary was reproduced from the repository layout (`research/pjm_quarterly`, scripts `00 → 01 → 04 → 05`) and matched the recorded results exactly. That run used pandas 3.0.5 and statsmodels 0.15 (Windows). The repo now has one pinned environment, `requirements-lock.txt` (Python 3.9.6, pandas 2.3.3, statsmodels 0.14.6); the demo pipeline and every engine suite pass there, but scripts 04 and 05 have not been re-run in it (see `research/README.md`).

## Results (production-safe data, observed IA dates)

| Outcome | 1y AUC / BSS | 2y | 3y | 5y |
|---|---|---|---|---|
| IA | 0.76 / +0.06 | 0.73 / +0.07 | 0.67 / +0.05 | 0.56 / −0.05 |
| Operation | 0.85 / +0.05 | 0.84 / +0.09 | 0.81 / +0.10 | 0.67 / 0.00 |
| Withdrawal | 0.57 / −0.02 | 0.47 / −0.16 | 0.43 / −0.25 | 0.48 / −0.16 |

BSS = Brier skill score against the test-set average rate.

- **IA calibration:** good up to about 40% predicted; over-confident above.
- **Operation:** level calibrated, over-confident above about 40%; ranking comes mostly from stage.
- **Timing:** 84% of realized IAs and 86% of realized operation dates fell inside the predicted 80% range.
- **Environment:** long-run trained intercepts gave the best IA calibration on common origins; anchoring adds no skill.
- **Withdrawal (G7):** no model beat naive stage or technology rates beyond the next quarter. Withdrawal timing is administrative: predicted and realized 3-year rates across origins correlate at −0.69.
- **Recalibration (G8):** no gain for IA (raw calibration slope about 1.0 at 1–2 years). Isotonic recalibration improves operation Brier by 1–3% at a cost of about 0.02 AUC.

## Beta-safe outputs

| Shown | Rule |
|---|---|
| Next-quarter chance of IA and operation | Withdrawal not shown at project level |
| P(IA) within 1, 2, 3 years | Central (IA-data range); "40%+" display cap |
| P(operation) within 1–3 years | Coarse bands only |
| IA timing; operation timing | Quarter range (80%) + central quarter; operation only when P(operation within 5 years) ≥ 10% |
| Peer benchmark | ≥50 projects, ≥15 IA events, ≥4 quarters in stage |
| Scenarios | Long-run (default), recent processing, 2015–19 baseline |

**Suppressed:** multi-year withdrawal, every 5-year output, P(still unresolved), incremental delay, value impact.

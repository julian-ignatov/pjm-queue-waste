# Model decisions (G1–G9)

Status as recorded in the pre-push audit. **No research specification has been promoted into production.** The production model (`model/pjmq`, training window 2005Q1–2020Q4, observed and FERC IA dates, yearly re-anchoring) is unchanged.

| ID | Issue | Status | Where it lives |
|---|---|---|---|
| G1 | 387 AG2/AH1 records dated 2025 are legacy 2020–21 requests (likely re-dated at TC2 re-application) | **Teammate review.** Re-dated panel used only as the preferred sensitivity version | `research/pjm_quarterly/01_data_variants.py` |
| G2 | "Today's pace" 2025 anchor projects a deadline-wave year forward | **Approved:** scenario layer outside production (long-run default; recent and 2015–19 as scenarios); anchor kept as reference | Site, beta generator |
| G3 | Production IA handling | **Closed:** production stays on observed and FERC IA dates; imputation is retrospective only | — |
| G4 | Queue-position stability check | **Done:** direction stable in period-controlled and imputed fits; reversed only in the production observed-date fit | `07_g4_position_stability.py` |
| G5 | Simulator holds queue position fixed | **On hold** until G6 is resolved; not implemented | — |
| G6 | Production training window starts 2005; 2005–10 IA dates are sparse and reverse the queue-position sign; a 2011 start improves the IA backtest (1.53× → 1.33×) | **Teammate review.** The 2011+ fit is a scratch diagnostic only; queue position is not shown as a user-facing driver | `07b_g6_training_window.py`, `07c_g6_backtest.py` |
| G7 | Multi-quarter withdrawal has no out-of-sample skill | **Resolved as a product rule:** project-level withdrawal suppressed; historical base rate plus rules-based deadline-exposure flag instead | `08_g7_withdrawal.py` |
| G8 | Over-confidence above 40% predicted | **No recalibration for IA** (display cap instead); isotonic for operation optional, **not adopted** | `09_g8_recalibration.py` |
| G9 | The incremental-delay metric changes with the training window (≈0.3 vs ≈1.0 ratio) | **Lifted for user-entered prices (Dec 2026, Ticket 27).** The Cost screen shows the expected loss from delay, the cost per quarter of delay and the loss chart whenever the price is the developer's own, labelled "preliminary estimate". The training-window sensitivity itself is unchanged | `research/financial_layer/financial_impact/core.py`; `research/archive/pjm_quarterly_exploration/` |

## Pending decisions

- **Phase 2 export** (an interactive outlook for any project) needs agreement, because the beta generator re-fits through 2025Q4 on imputed IA-date variants. That is an alternative model configuration, not production.
- Backlog-vs-regime attribution of delay: not identifiable with current data.

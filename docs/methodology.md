# Methodology

Queue Outlook connects three layers: **queue drivers → quarterly project forecast → financial sensitivity**. The beta is calibrated on PJM. The architecture is meant to be region-agnostic; coefficients are not.

## Layer 1: Market & queue drivers (context)

What environment is the project operating in?

- **Processing environments.** The same project scored under three intercept environments of the forecasting model: long-run trained intercepts (default; best-calibrated in validation), recent processing (2023Q3 onward excluding the deadline-wave quarters 2024Q4 and 2025Q1), and the 2015–19 baseline. These describe environments, not causes.
- **Administrative deadlines.** A rules-based flag for projects in a group facing a documented PJM decision point (Transition Cycle 1: AE1–AG1; Transition Cycle 2: AG2/AH1). Historical deadline quarters: TC1 group 11% withdrew in 2023Q3; TC2 group 77% in 2024Q4; projects in neither transition cycle 2.9% (2023Q3) and 0.8% (2024Q4). Never converted into a withdrawal probability.
- **Peer context.** How 2015–19 entrants of the same technology (× size when at least 50 projects and 15 IA events) progressed by the same quarters in stage.
- **Explanatory regime model** (`research/pjm_quarterly/02_driver_regime_model.py`): an unpenalized competing-risks logit with documented milestones. The TC2 application deadline (2024Q4) is the sharpest effect (withdrawal odds about 6–8×, robust to placebo dates, trends and leave-one-year-out). Regime terms capture about 70% of what free quarter effects capture. Associational, not causal.
- **Prior econometric work** (`research/national`, `research/ercot`): administrative filing windows govern intake; ATB cost expectations do not explain queue composition; ERCOT mechanisms (IRA wind step, load-growth gas regime, battery saturation) describe entry, not project transitions.

## Layer 2: Quarterly project forecast (validated core)

- **State machine.** At the start of each quarter a project is *in studies* (outcomes: stay, withdraw, sign IA, or reach operation directly when no IA date exists) or *IA signed* (stay, withdraw, reach operation). Stage age resets at IA. Withdrawal and operation are terminal. Projects still active at 2025Q4 are censored.
- **Model.** The production ridge multinomial logit per stage (`model/pjmq`), chained by the production simulator into multi-quarter outcomes.
- **Information rule.** Only quarter-start information enters. Final status, later IA or withdrawal dates and future arrivals are leakage.
- **Missing IA dates.** Production uses observed and FERC-recovered dates. Research uses five constructions (observed, lag, midpoint; early and late as bounds) to report a data-sensitivity range. Imputations use future exit information, so they are retrospective only.
- **Why quarterly.** Transitions are rare (about one event per 12 project-quarters), many dates are only month-precise, imputed IA dates are uncertain by several quarters, and deadlines map cleanly to quarters. Monthly stays in the research layer.

## Layer 3: Financial sensitivity (scenario)

Value retained = (1 + r)^(−delay years). This is a financial mechanic, not a valuation: the same cash-flow stream moved later, delay passing through to COD, nothing else changing. The discount rate is an illustrative input. A model-estimated delay and project NPV are research items (G9).

## Uncertainty

Two kinds, never combined:
1. **IA-date data sensitivity**: central estimate (redated legacy + lag imputation) with the range across the plausible constructions (observed, lag, midpoint × base/re-dated legacy). Shown in brackets.
2. **Statistical model uncertainty**: parametric draws of the ridge coefficients, or a bootstrap for peer statistics. Usually narrower than the data range.

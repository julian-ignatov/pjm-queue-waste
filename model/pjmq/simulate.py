"""Deterministic forward simulation of projects through the final stage model.

State: stage (studies or ia) and quarters in stage, plus absorbing WITHDRAWN and COD.
Each quarter scores the final model's probabilities for every live state, moves the
probability mass and increments quarters in stage (reset to 1 on entering the IA stage).
Everything except quarters in stage is frozen at its starting value, and there are no new
arrivals. No Monte Carlo and no re-fitting: coefficients come from the fitted final model.

A profile's quarters_in_stage is its age_state in the first simulated quarter, the same
clock the panel uses. t = 1 is the first simulated quarter.
"""

import numpy as np
import pandas as pd

from pjmq.features import AGE_BINS
from pjmq.final_model import ANCHOR_YEARS, anchor_shift, reanchored
from pjmq.fitting import linear_predictor, softmax_stay
from pjmq.model import STAGES

ANCHOR_YEAR = 2025
PROFILE_COLS = ["type_clean", "service", "q_year", "mw", "mw_ahead", "n_ahead",
                "stage", "quarters_in_stage"]

# Quarters in stage only matter through their bin, so states above the last bin's start
# can share one state.
TOP_AGE = AGE_BINS[-1][1]
BIN_OF_AGE = np.array([next(i for i, (_, lo, hi) in enumerate(AGE_BINS) if lo <= a <= hi)
                       for a in range(1, TOP_AGE + 1)])


def anchored_shifts(fits, panel, year=ANCHOR_YEAR):
    """{stage: shifts} anchored on `year` the way the final model anchors its test years."""
    out = {}
    for stage, fit in fits.items():
        d, clipped = anchor_shift(fit, panel, stage, year, year)
        if clipped:
            raise RuntimeError(f"{stage} anchor on {year} hit the shift clip")
        out[stage] = d
    return out


def zero_shifts():
    """No anchoring: the model's trained intercepts."""
    return {stage: np.zeros(len(spec["names"]) - 1) for stage, spec in STAGES.items()}


def _eta_table(fit, profiles):
    """(n profiles, n age bins, J outcomes): the linear predictor for every bin."""
    rows = profiles[["type_clean", "service", "q_year", "mw", "mw_ahead", "n_ahead"]]
    return np.stack([linear_predictor(fit, rows.assign(age_state=lo)) for _, lo, _ in AGE_BINS],
                    axis=1)


def _probs(eta, shift, odds_mult):
    """State probabilities for this quarter: (n, TOP_AGE, K), stay first."""
    n, b, j = eta.shape
    e = (eta + shift).copy()
    e[:, :, 0] += np.log(odds_mult)         # withdraw is the first non-stay outcome
    return softmax_stay(e.reshape(n * b, j)).reshape(n, b, j + 1)[:, BIN_OF_AGE, :]


def _age_forward(stay):
    """Move staying mass one quarter older; the top state keeps its own mass."""
    out = np.zeros_like(stay)
    out[:, 1:] = stay[:, :-1]
    out[:, -1] += stay[:, -1]
    return out


def _per_quarter(shift, horizon):
    shift = np.asarray(shift, float)
    return np.tile(shift, (horizon, 1)) if shift.ndim == 1 else shift


def simulate(profiles, horizon=40, *, fits, shifts, withdraw_odds_mult=None):
    """Long table of per-profile, per-quarter probabilities.

    profiles: PROFILE_COLS, plus optional prior_studies_quarters for ia profiles.
    shifts: {stage: length-J array, or (horizon, J) array for shifts that change by quarter}.
    withdraw_odds_mult: optional length-horizon multipliers on withdraw-vs-stay odds.

    Columns: p_ia, p_withdraw, p_cod are events during quarter t. p_waiting, p_in_studies and
    p_ia_signed are the state after t. p_withdraw_studies + p_withdraw_ia = p_withdraw, and
    share_withdraw_ia is the expected stage at withdrawal. study_q_withdraw is
    E[studies quarters x withdraw at t], so its sum over t is the unconditional expected
    quarters in studies on paths ending in withdrawal.
    """
    profiles = profiles.reset_index(drop=True)
    n = len(profiles)
    names_s, names_i = STAGES["studies"]["names"], STAGES["ia"]["names"]
    k_s = {o: names_s.index(o) for o in names_s}
    k_i = {o: names_i.index(o) for o in names_i}
    eta_s, eta_i = _eta_table(fits["studies"], profiles), _eta_table(fits["ia"], profiles)
    shift_s = _per_quarter(shifts["studies"], horizon)
    shift_i = _per_quarter(shifts["ia"], horizon)
    mult = np.ones(horizon) if withdraw_odds_mult is None else np.asarray(withdraw_odds_mult, float)

    start = profiles["quarters_in_stage"].to_numpy(int)
    state = np.clip(start, 1, TOP_AGE) - 1
    in_s = (profiles["stage"] == "studies").to_numpy()
    if not ((profiles["stage"] == "studies") | (profiles["stage"] == "ia")).all():
        raise ValueError("stage must be 'studies' or 'ia'")
    prior = (profiles["prior_studies_quarters"].to_numpy(float)
             if "prior_studies_quarters" in profiles else np.zeros(n))

    S, I = np.zeros((n, TOP_AGE)), np.zeros((n, TOP_AGE))
    S[np.arange(n)[in_s], state[in_s]] = 1.0
    I[np.arange(n)[~in_s], state[~in_s]] = 1.0
    # First moment of studies quarters for mass in the IA stage.
    M = I * prior[:, None]

    columns = {c: np.empty((n, horizon)) for c in
               ["p_ia", "p_withdraw", "p_cod", "p_waiting", "p_in_studies", "p_ia_signed",
                "p_withdraw_studies", "p_withdraw_ia", "study_q_withdraw"]}
    for q in range(horizon):
        Ps = _probs(eta_s, shift_s[q], mult[q])
        Pi = _probs(eta_i, shift_i[q], mult[q])

        wd_s = (S * Ps[:, :, k_s["withdraw"]]).sum(axis=1)
        ia = (S * Ps[:, :, k_s["ia"]]).sum(axis=1)
        cod_s = (S * Ps[:, :, k_s["cod"]]).sum(axis=1)
        wd_i = (I * Pi[:, :, k_i["withdraw"]]).sum(axis=1)
        cod_i = (I * Pi[:, :, k_i["cod"]]).sum(axis=1)

        # An in-studies path has spent start + q quarters in studies during this quarter.
        studies_now = start + q
        study_q = wd_s * studies_now + (M * Pi[:, :, k_i["withdraw"]]).sum(axis=1)

        M = _age_forward(M * Pi[:, :, k_i["stay"]])
        M[:, 0] += ia * studies_now
        I = _age_forward(I * Pi[:, :, k_i["stay"]])
        I[:, 0] += ia
        S = _age_forward(S * Ps[:, :, k_s["stay"]])

        columns["p_ia"][:, q] = ia
        columns["p_withdraw"][:, q] = wd_s + wd_i
        columns["p_cod"][:, q] = cod_s + cod_i
        columns["p_in_studies"][:, q] = S.sum(axis=1)
        columns["p_ia_signed"][:, q] = I.sum(axis=1)
        columns["p_waiting"][:, q] = S.sum(axis=1) + I.sum(axis=1)
        columns["p_withdraw_studies"][:, q] = wd_s
        columns["p_withdraw_ia"][:, q] = wd_i
        columns["study_q_withdraw"][:, q] = study_q

    out = pd.DataFrame({c: v.ravel() for c, v in columns.items()})
    out.insert(0, "t", np.tile(np.arange(1, horizon + 1), n))
    out.insert(0, "profile", np.repeat(np.arange(n), horizon))
    with np.errstate(divide="ignore", invalid="ignore"):
        out["share_withdraw_ia"] = out["p_withdraw_ia"] / out["p_withdraw"]
    return out


# --- start states from the panel --------------------------------------------------------------

def profiles_from_rows(rows):
    """Profiles from panel rows, taking stage and age_state as the starting state."""
    return pd.DataFrame({
        "type_clean": rows["type_clean"].to_numpy(), "service": rows["service"].to_numpy(),
        "q_year": rows["q_year"].to_numpy(), "mw": rows["mw"].to_numpy(),
        "mw_ahead": rows["mw_ahead"].to_numpy(), "n_ahead": rows["n_ahead"].to_numpy(),
        "stage": rows["stage"].to_numpy(), "quarters_in_stage": rows["age_state"].to_numpy(),
    })


def active_after(panel, quarter):
    """Projects still in the queue after `quarter`, stepped to their next-quarter state.

    A project that signed during the quarter starts in the IA stage at 1; everyone else
    stays in stage with one more quarter on the clock.
    """
    last = panel[(panel["cal_q"] == quarter) & panel["outcome"].isin([0, 2])].copy()
    signed = last["outcome"] == 2
    last.loc[signed, "stage"] = "ia"
    last["age_state"] = np.where(signed, 1, last["age_state"] + 1)
    return last


# --- backtest ---------------------------------------------------------------------------------

BACKTEST_ORIGIN = "2021Q1"
BACKTEST_YEARS = list(range(2021, 2026))
BACKTEST_QUARTERS = 20
OUTCOME_CODE = {"ia": 2, "withdraw": 1, "cod": 3}


def yearly_shifts(fits, panel, years=BACKTEST_YEARS, per_year=4):
    """{stage: (quarters, J)} with each year anchored on the previous year's actual counts."""
    out = {}
    for stage, fit in fits.items():
        rows = []
        for y in years:
            d, _ = anchor_shift(fit, panel, stage, y - ANCHOR_YEARS, y - 1)
            rows += [d] * per_year
        out[stage] = np.array(rows)
    return out


def backtest(fits, panel):
    """Yearly predicted vs actual from the queue at the start of 2021Q1.

    actual_all counts every project, as the one-step scorecard does. actual_origin counts
    only the projects the simulation starts from, because it has no new arrivals.
    """
    start = panel[(panel["cal_q"] == BACKTEST_ORIGIN) & (panel["age_total"] > 1)]
    sim = simulate(profiles_from_rows(start), BACKTEST_QUARTERS, fits=fits,
                   shifts=yearly_shifts(fits, panel))
    sim["year"] = BACKTEST_YEARS[0] + (sim["t"] - 1) // 4
    origin_keys = set(start["project_key"])
    rows = []
    for outcome, code in OUTCOME_CODE.items():
        pred = sim.groupby("year")[f"p_{outcome}"].sum()
        hits = panel[panel["outcome"] == code]
        all_n = hits.groupby("cal_year").size()
        origin_n = hits[hits["project_key"].isin(origin_keys)].groupby("cal_year").size()
        for y in BACKTEST_YEARS:
            rows.append({"outcome": outcome, "year": y, "pred": float(pred[y]),
                         "actual_all": int(all_n.get(y, 0)),
                         "actual_origin": int(origin_n.get(y, 0))})
    return pd.DataFrame(rows), len(start)


def one_step_on(fits, rows_panel, panel, stage="studies", outcome="ia", years=(2022, 2023, 2024)):
    """One-step re-anchored predicted count on the given panel rows only."""
    rows = rows_panel[(rows_panel["stage"] == stage) & rows_panel["cal_year"].isin(years)]
    P = reanchored(fits[stage], panel, stage, rows)
    return float(P[:, STAGES[stage]["names"].index(outcome)].sum())


def like_for_like(fits, panel):
    """(simulated, one-step) IAs for 2022-24 on the same starting queue."""
    start = panel[(panel["cal_q"] == BACKTEST_ORIGIN) & (panel["age_total"] > 1)]
    table, _ = backtest(fits, panel)
    m = (table["outcome"] == "ia") & table["year"].isin([2022, 2023, 2024])
    origin = panel[panel["project_key"].isin(set(start["project_key"]))]
    return float(table.loc[m, "pred"].sum()), one_step_on(fits, origin, panel)


def arrivals_diagnostic(fits, panel):
    """Diagnostic only: simulated IAs for 2022-24 with actual arrivals fed in.

    The forecast never uses arrivals; this shows why the all-projects 1.53x isn't comparable.
    """
    shifts = yearly_shifts(fits, panel)
    start = panel[(panel["cal_q"] == BACKTEST_ORIGIN) & (panel["age_total"] > 1)]
    total = np.zeros(BACKTEST_QUARTERS)
    total += simulate(profiles_from_rows(start), BACKTEST_QUARTERS, fits=fits, shifts=shifts) \
        .groupby("t")["p_ia"].sum().to_numpy()
    quarters = [str(q) for q in pd.period_range(BACKTEST_ORIGIN, periods=BACKTEST_QUARTERS, freq="Q")]
    for i, q in enumerate(quarters):
        entrants = panel[(panel["cal_q"] == q) & (panel["age_total"] == 1)]
        if len(entrants):
            s = simulate(profiles_from_rows(entrants), BACKTEST_QUARTERS - i, fits=fits,
                         shifts={k: v[i:] for k, v in shifts.items()})
            total[i:] += s.groupby("t")["p_ia"].sum().to_numpy()
    return float(total[4:16].sum())


def sanity_from_signing(fits, panel):
    """Cumulative COD and withdrawal from the quarter each project signed, by pace."""
    signers = panel[(panel["stage"] == "ia") & (panel["age_state"] == 1)]
    profiles = profiles_from_rows(signers)
    paces = {"Today's pace (2025 anchor)": anchored_shifts(fits, panel),
             "Historical pace (no anchor)": zero_shifts()}
    rows = []
    for name, shifts in paces.items():
        g = simulate(profiles, 20, fits=fits, shifts=shifts).groupby("t")[["p_cod", "p_withdraw"]] \
            .sum().cumsum() / len(profiles)
        for t, label in [(19, "4.75 years"), (20, "5 years")]:
            rows.append({"pace": name, "window": label, "cod": float(g.loc[t, "p_cod"]),
                         "withdraw": float(g.loc[t, "p_withdraw"])})
    return pd.DataFrame(rows), len(profiles)

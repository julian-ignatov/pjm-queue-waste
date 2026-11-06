"""The final model: quarterly_reanchor_lam3.

Ridge MNL (lambda 3) fit per stage on the FERC-repaired panel, 2005Q1-2020Q4. Each test
year's intercepts are re-anchored on the previous year's actual counts; coefficients stay
fixed. This is the single entry point to the final model.
"""

import numpy as np
from statsmodels.api import add_constant
from statsmodels.discrete.discrete_model import MNLogit

from pjmq.fitting import (_scale, fit_stage_ridge, intercept_shift, linear_predictor,
                          onehot_design, predict_ridge)
from pjmq.model import STAGES, TEST, TRAIN, outcome_index, stage_rows

NAME = "quarterly_reanchor_lam3"
LAM = 3.0
ANCHOR_YEARS = 1
IA_MODE = "repaired"
RATIO_YEARS = [2022, 2023, 2024]


def fit_final(panel):
    """{stage: fit} on the training window."""
    fits = {s: fit_stage_ridge(panel, s, TRAIN, lam=LAM) for s in STAGES}
    bad = [s for s, f in fits.items() if not f["converged"]]
    if bad:
        raise RuntimeError(f"final model did not converge for stage(s): {bad}")
    return fits


def anchor_shift(fit, panel, stage, first_year, last_year):
    """(shifts, clipped): intercept shifts matching actual counts over these calendar years."""
    a = stage_rows(panel, stage, (f"{first_year}Q1", f"{last_year}Q4"))
    return intercept_shift(linear_predictor(fit, a), outcome_index(a, stage).to_numpy())


def reanchored(fit, panel, stage, rows, window=ANCHOR_YEARS):
    """Score each test year t with intercepts shifted so that predicted counts over the
    `window` calendar years before t (pooled) equal actual counts there (coefficients
    fixed). Those years are observed before t, so nothing from t is used. The shifts are
    stored in fit['shifts']."""
    P = np.empty((len(rows), len(STAGES[stage]["names"])))
    years = rows["cal_year"].to_numpy()
    fit["shifts"] = []
    for t in np.unique(years):
        d, clipped = anchor_shift(fit, panel, stage, t - window, t - 1)
        for out, v in zip(STAGES[stage]["names"][1:], d):
            fit["shifts"].append({"year": int(t), "anchor": f"{t - window}-{t - 1}", "outcome": out,
                                  "shift": v, "clipped": clipped})
        P[years == t] = predict_ridge(fit, rows[years == t], d)
    return P


def ia_ratio(fits, panel, years=RATIO_YEARS):
    """(predicted, actual) studies-stage IAs summed over `years`, re-anchored."""
    rows = stage_rows(panel, "studies", TEST)
    P = reanchored(fits["studies"], panel, "studies", rows)
    k = STAGES["studies"]["names"].index("ia")
    m = rows["cal_year"].isin(years).to_numpy()
    y = outcome_index(rows, "studies").to_numpy()
    return float(P[m, k].sum()), float((y[m] == k).sum())


def coef_covariance(fit, panel):
    """Approximate covariance of the penalized coefficients at the optimum.

    This is the inverse of the penalized Hessian (the Bayesian covariance for ridge). It
    has no closed-form frequentist equivalent, and the estimates it describes are shrunk
    toward zero. Returns (cov, column names); cov is ordered equation by equation.
    """
    rows = stage_rows(panel, fit["stage"], fit["period"])
    y = outcome_index(rows, fit["stage"]).to_numpy()
    X = add_constant(_scale(onehot_design(rows, fit["collapse"], fit["extra"])[fit["columns"]],
                            fit["scaler"]), has_constant="add")
    B = fit["params"].loc[X.columns].to_numpy()
    p, J = B.shape
    mask = np.ones((p, J))
    mask[0, :] = 0
    H = MNLogit(y, X.to_numpy()).hessian(B.flatten(order="F")) - fit["lam"] * np.diag(mask.flatten(order="F"))
    return np.linalg.inv(-H), list(X.columns)

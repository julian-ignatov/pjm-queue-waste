"""Ridge-penalized stage MNL used by the final model.

Stay is the reference outcome. Categoricals are one-hot coded: every remaining level
(after collapses) gets its own column, so the penalty shrinks each level toward the
overall rate and the fit does not depend on which level is the reference. Maximizes
loglik - (lam / 2) * sum(beta^2) by Newton steps on statsmodels' MNLogit loglike /
score / hessian, with step halving. The intercept of each outcome equation is not
penalized. log_mw_100, log1p_gw_ahead and count_ahead_100 are standardized on the
training rows; level columns stay 0/1. A dummy with no variation in the fitting rows
is merged into its neighbour level, and a |coef| > 10 backstop merges a level and refits.
"""

import warnings

import numpy as np
import pandas as pd
from statsmodels.api import add_constant
from statsmodels.discrete.discrete_model import MNLogit

from pjmq.features import GROUP_LEVELS, age_bin, cohort, tech_group
from pjmq.model import (MAX_ABS_COEF, STAGES, _add_collapse, design,
                        outcome_index, stage_rows)


NUMERIC = ["log_mw_100", "log1p_gw_ahead", "count_ahead_100"]

def group_values(rows):
    return {"age": age_bin(rows["age_state"]),
            "tech": tech_group(rows["type_clean"]),
            "svc": rows["service"].where(rows["service"].isin(["NRIS", "ERIS"]), "unknown"),
            "cohort": cohort(rows["q_year"])}


def _merge(collapse, group, level, into):
    m = collapse.setdefault(group, {})
    for k, v in m.items():          # keep chains flat
        if v == level:
            m[k] = into
    m[level] = into


def _scale(X, scaler):
    X = X.copy()
    for c, (mu, sd) in scaler.items():
        X[c] = (X[c] - mu) / sd
    return X


def onehot_design(rows, collapse, extra=()):
    """model.design plus a column for each group's first remaining (reference) level,
    plus the `extra` numeric columns taken from rows as is (standardized by the fit)."""
    X = design(rows, collapse)
    for g, levels in GROUP_LEVELS.items():
        lv = [x for x in levels if x not in collapse.get(g, {})]
        X[f"{g}_{lv[0]}"] = 1.0 - X[[f"{g}_{x}" for x in lv[1:]]].sum(axis=1)
    for c in extra:
        X[c] = rows[c].astype(float)
    return X


def _backstop_merge(collapse, column):
    """|coef| > 10 merge: model's rule for non-reference levels; a reference level
    absorbs the next remaining level."""
    group, level = column.split("_", 1)
    levels = [x for x in GROUP_LEVELS[group] if x not in collapse.get(group, {})]
    if level != levels[0]:
        return _add_collapse(collapse, column)
    _merge(collapse, group, levels[1], level)
    return f"{group} '{levels[1]}' -> '{level}'"


def ridge_mnl(y, X, lam, maxiter=100, tol=1e-8):
    """Penalized Newton. X includes the constant in column 0. Returns (B, converged, iters)."""
    mod = MNLogit(y, X)
    p, J = X.shape[1], len(np.unique(y)) - 1
    mask = np.ones((p, J))
    mask[0, :] = 0
    mask = mask.flatten(order="F")
    b = np.zeros(p * J)

    def obj(b):
        return mod.loglike(b) - 0.5 * lam * np.sum(mask * b ** 2)

    f = obj(b)
    for it in range(1, maxiter + 1):
        g = mod.score(b) - lam * mask * b
        H = mod.hessian(b) - lam * np.diag(mask)
        step = np.linalg.solve(H, g)
        t = 1.0
        while t > 1e-6:
            nb = b - t * step
            nf = obj(nb)
            if np.isfinite(nf) and nf >= f - 1e-12:
                break
            t /= 2
        b, df, f = nb, nf - f, nf
        if np.max(np.abs(t * step)) < tol or abs(df) < tol:
            return b.reshape(p, J, order="F"), bool(np.isfinite(b).all()), it
    return b.reshape(p, J, order="F"), False, maxiter


def fit_stage_ridge(panel, stage, period, lam, collapse=None, extra=()):
    """Ridge counterpart of model.fit_stage: same collapse rules, penalized fit.

    extra: numeric panel columns added to the design, standardized on the training rows
    and penalized like the other numerics.
    """
    names = STAGES[stage]["names"]
    rows = stage_rows(panel, stage, period)
    y = outcome_index(rows, stage).to_numpy()
    collapse = {g: dict(m) for g, m in (collapse or {}).items()}
    log = []
    for _ in range(10):
        X0 = design(rows, collapse)
        flat = [c for c in X0 if X0[c].nunique() < 2 and c.split("_", 1)[0] in GROUP_LEVELS]
        if flat:
            log += [f"{_add_collapse(collapse, c)} (no variation in these rows)" for c in flat]
            continue
        X = onehot_design(rows, collapse, extra)
        scaler = {c: (X[c].mean(), X[c].std()) for c in NUMERIC + list(extra)}
        Xc = add_constant(_scale(X, scaler), has_constant="add")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            B, conv, iters = ridge_mnl(y, Xc.to_numpy(), lam)
        params = pd.DataFrame(B, index=Xc.columns, columns=names[1:])
        st = params.drop(index="const").stack()
        big = st[st.abs() > MAX_ABS_COEF]
        bad = sorted({v for v, _ in big.index if v.split("_", 1)[0] in GROUP_LEVELS})
        if not conv or not bad:
            break
        for v in bad:
            log.append(f"{_backstop_merge(collapse, v)} (ridge; {v} coef "
                       f"{big[v].round(2).to_dict()})")
    return {"stage": stage, "period": period, "lam": lam, "collapse": collapse, "log": log,
            "extra": list(extra),
            "columns": list(X.columns), "scaler": scaler, "params": params,
            "converged": conv, "iterations": iters, "n": len(rows),
            "max_abs_coef": float(st.abs().max()),
            "max_abs_coef_name": "/".join(st.abs().idxmax())}


def linear_predictor(fit, rows):
    """eta (n x J) for the non-stay outcomes; stay is 0."""
    X = _scale(onehot_design(rows, fit["collapse"], fit["extra"])[fit["columns"]],
               fit["scaler"])
    return add_constant(X, has_constant="add").to_numpy() @ fit["params"].to_numpy()


def softmax_stay(eta):
    eta = np.column_stack([np.zeros(len(eta)), eta])
    eta -= eta.max(axis=1, keepdims=True)
    P = np.exp(eta)
    return P / P.sum(axis=1, keepdims=True)


def predict_ridge(fit, rows, shift=None):
    """Probabilities; `shift` (length J) is added to the non-stay intercepts."""
    eta = linear_predictor(fit, rows)
    return softmax_stay(eta if shift is None else eta + shift)


MAX_SHIFT = 5.0

def intercept_shift(eta, y, maxiter=50, tol=1e-10):
    """Shifts d (length J) so that sum_i P_ik(eta_i + d) = #{y == k} for every non-stay k.

    This is the score equation of the multinomial likelihood in d with eta as a fixed
    offset, so Newton converges from 0. An outcome with no events in these rows would
    send its shift to -inf; shifts are clipped to +/- MAX_SHIFT and the clip is reported.
    """
    J = eta.shape[1]
    target = np.array([(y == k).sum() for k in range(1, J + 1)], float)
    d = np.zeros(J)
    for _ in range(maxiter):
        P = softmax_stay(eta + d)[:, 1:]
        g = target - P.sum(axis=0)
        H = -(np.diag(P.sum(axis=0)) - P.T @ P)
        step = np.linalg.solve(H, g)
        d = np.clip(d - step, -MAX_SHIFT, MAX_SHIFT)
        if np.max(np.abs(step)) < tol:
            break
    return d, bool((np.abs(d) >= MAX_SHIFT).any())

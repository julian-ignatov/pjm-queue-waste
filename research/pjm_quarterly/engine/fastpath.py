"""Fast deterministic path for pjm_beta_v1: same coefficients, same features, same arithmetic, far less pandas.

Research only. Nothing here changes the model. It removes repeated work from the deterministic chain:

* The production simulator rebuilds the pandas design matrix for every (variant x environment x stage x age bin):
  6 x 3 x 2 x 7 = 252 builds of about 55 ms each, although the linear predictor does not depend on the environment.
* Here the design rows are built with NumPy from per-fit templates (column order, levels, collapse maps, scaler and
  coefficient arrays prepared once per fit), once per (variant, stage, age bin), and reused for the three environments.
  The one-quarter probability tables are also built once per (variant, environment) instead of once per quarter.

Bit-identity rules (verified by engine.fast_tests against the reference path):

* Every feature value is computed with the same IEEE operations as pjmq.features.make_X / fitting.onehot_design /
  fitting._scale (log, log1p, subtraction, division on float64; 0/1 indicators).
* The linear predictor is the same BLAS call as fitting.linear_predictor: one (n x p) Fortran-ordered design times the
  same coefficient array, per age bin, with n = the projects of the batch in batch order. BLAS results depend on the
  matrix shape and layout, so the shapes are kept exactly as in the production simulator.
* The probability-mass recursion is pjmq.simulate.simulate restricted to the columns the engine reads (p_ia, p_cod),
  using the production _probs and _age_forward helpers; the dropped columns never feed p_ia or p_cod.
"""

import numpy as np

import engine.common  # noqa: F401  (puts model/ on sys.path for the production pjmq imports)

from pjmq.features import AGE_BINS, COHORTS, COUNT_CENTRE, GROUP_LEVELS, GW_CENTRE, TECH_MAP
from pjmq.fitting import softmax_stay
from pjmq.model import STAGES
from pjmq.simulate import TOP_AGE, _age_forward, _per_quarter, _probs

NUMERIC = ("log_mw_100", "log1p_gw_ahead", "count_ahead_100")
_TEMPLATES = {}                       # id(fit) -> template; fits live for the life of the loaded artifact


def _template(fit):
    """Input-independent structure of one fitted stage model (built once per fit object)."""
    t = _TEMPLATES.get(id(fit))
    if t is not None and t["fit"] is fit:
        return t
    if list(fit["params"].index) != ["const"] + list(fit["columns"]) or fit["extra"]:
        raise ValueError("fit layout not supported by the fast path")
    collapse = fit["collapse"]
    remaining = {g: [lv for lv in GROUP_LEVELS[g] if lv not in collapse.get(g, {})] for g in GROUP_LEVELS}
    cols = []
    for c in fit["columns"]:
        if c in NUMERIC:
            cols.append(("num", c, None))
        else:
            g, level = c.split("_", 1)
            if g not in GROUP_LEVELS or level not in remaining[g]:
                raise ValueError(f"unexpected column {c}")
            cols.append(("dummy", g, level))
    t = {"fit": fit, "collapse": collapse, "remaining": remaining, "cols": cols,
         "scaler": {c: (mu, sd) for c, (mu, sd) in fit["scaler"].items()},
         "params": fit["params"].to_numpy()}
    _TEMPLATES[id(fit)] = t
    return t


def _group_values(rows):
    """Raw group levels per row, exactly as features.make_X derives them (before collapse)."""
    q_year = np.asarray(rows["q_year"], float)
    cohort = np.select([q_year <= 2010, q_year <= 2015, q_year <= 2020, q_year > 2020], COHORTS, default="nan")
    svc = np.array([s if s in ("NRIS", "ERIS") else "unknown" for s in rows["service"]], dtype=object)
    tech = np.array([TECH_MAP.get(x, "Other") for x in rows["type_clean"]], dtype=object)
    return {"tech": tech, "svc": svc, "cohort": cohort}


def _numeric(rows):
    mw = np.asarray(rows["mw"], float)
    mw_ahead = np.asarray(rows["mw_ahead"], float)
    n_ahead = np.asarray(rows["n_ahead"], float)
    return {"log_mw_100": np.log(np.maximum(mw, 0.1) / 100),
            "log1p_gw_ahead": np.log1p(mw_ahead / 1000) - np.log1p(GW_CENTRE),
            "count_ahead_100": (n_ahead - COUNT_CENTRE) / 100}


def _age_label(age):
    return next(lab for lab, lo, hi in AGE_BINS if lo <= age <= hi)


def design(fit, rows, ages):
    """(n x 1+p) design for rows (dict of columns) at per-row ages (or one age), Fortran-ordered like
    DataFrame.to_numpy() in fitting.linear_predictor."""
    t = _template(fit)
    n = len(rows["mw"])
    groups = _group_values(rows)
    ages = np.broadcast_to(np.asarray(ages, int), (n,))
    groups["age"] = np.array([_age_label(int(a)) for a in ages], dtype=object)
    for g, v in groups.items():
        m = t["collapse"].get(g, {})
        if m:
            v = np.array([m.get(x, x) for x in v], dtype=object)
        if not np.isin(v, t["remaining"][g]).all():
            raise ValueError(f"{g}: values outside fixed levels")
        groups[g] = v
    num = _numeric(rows)
    X = np.empty((n, 1 + len(t["cols"])), order="F")
    X[:, 0] = 1.0
    for j, (kind, a, b) in enumerate(t["cols"], start=1):
        x = num[a] if kind == "num" else (groups[a] == b).astype(float)
        if kind == "num" and a in t["scaler"]:
            mu, sd = t["scaler"][a]
            x = (x - mu) / sd
        elif kind == "dummy" and a in t["scaler"]:
            raise ValueError("scaled dummy columns are not supported")
        X[:, j] = x
    return X


def linear_predictor(fit, rows, ages):
    """Same values as pjmq.fitting.linear_predictor for these rows (same BLAS call: shape, order and layout)."""
    return design(fit, rows, ages) @ _template(fit)["params"]


def eta_table(fit, rows):
    """(n, n age bins, J): mirrors pjmq.simulate._eta_table (one matmul per bin over the whole batch)."""
    return np.stack([linear_predictor(fit, rows, lo) for _, lo, _ in AGE_BINS], axis=1)


def predict(fit, rows, ages, shift):
    """Mirrors pjmq.fitting.predict_ridge(fit, rows, shift) for rows with their own age_state (one call, rows in order)."""
    eta = linear_predictor(fit, rows, ages)
    return softmax_stay(eta if shift is None else eta + shift)


def ia_cod_paths(fits, shifts_by_env, rows, stage, quarters_in_stage, horizon):
    """{env: (p_ia (n, H), p_cod (n, H))}: pjmq.simulate.simulate restricted to p_ia and p_cod.

    The eta tables are computed once and shared by every environment (they do not depend on the shift).
    """
    names_s, names_i = STAGES["studies"]["names"], STAGES["ia"]["names"]
    k_s = {o: names_s.index(o) for o in names_s}
    k_i = {o: names_i.index(o) for o in names_i}
    eta_s, eta_i = eta_table(fits["studies"], rows), eta_table(fits["ia"], rows)
    n = eta_s.shape[0]
    start = np.asarray(quarters_in_stage, int)
    state = np.clip(start, 1, TOP_AGE) - 1
    in_s = np.asarray(stage) == "studies"
    if not (in_s | (np.asarray(stage) == "ia")).all():
        raise ValueError("stage must be 'studies' or 'ia'")
    mult = np.ones(horizon)
    out = {}
    for env, shifts in shifts_by_env.items():
        shift_s, shift_i = _per_quarter(shifts["studies"], horizon), _per_quarter(shifts["ia"], horizon)
        S, I = np.zeros((n, TOP_AGE)), np.zeros((n, TOP_AGE))
        S[np.arange(n)[in_s], state[in_s]] = 1.0
        I[np.arange(n)[~in_s], state[~in_s]] = 1.0
        p_ia, p_cod = np.empty((n, horizon)), np.empty((n, horizon))
        cache = {}
        for q in range(horizon):
            key = (shift_s[q].tobytes(), shift_i[q].tobytes(), mult[q])
            if key not in cache:            # constant shifts: identical inputs give identical tables
                cache[key] = (_probs(eta_s, shift_s[q], mult[q]), _probs(eta_i, shift_i[q], mult[q]))
            Ps, Pi = cache[key]
            ia = (S * Ps[:, :, k_s["ia"]]).sum(axis=1)
            cod_s = (S * Ps[:, :, k_s["cod"]]).sum(axis=1)
            cod_i = (I * Pi[:, :, k_i["cod"]]).sum(axis=1)
            I = _age_forward(I * Pi[:, :, k_i["stay"]])
            I[:, 0] += ia
            S = _age_forward(S * Ps[:, :, k_s["stay"]])
            p_ia[:, q] = ia
            p_cod[:, q] = cod_s + cod_i
        out[env] = (p_ia, p_cod)
    return out


def simulate_many(A, plans, scenarios, horizon):
    """Drop-in for engine.forecast._simulate_many_reference: same batch, same order, same values."""
    idx = [i for i, pl in enumerate(plans) if pl["model_ok"]]
    runs = [dict() for _ in plans]
    if not idx:
        return runs
    for v in A["manifest"]["variants"]:
        covs = [plans[i]["covs"][v] for i in idx]
        rows = {k: [c[k] for c in covs] for k in ("type_clean", "service", "q_year", "mw", "mw_ahead", "n_ahead")}
        shifts = {env: {k: np.asarray(s, float) for k, s in A["shifts"][v][env].items()} for env in scenarios}
        res = ia_cod_paths(A["fits"][v], shifts, rows, [c["stage"] for c in covs], [c["quarters_in_stage"] for c in covs], horizon)
        for env in scenarios:
            ia, cod = res[env][0].cumsum(1), res[env][1].cumsum(1)
            for j, i in enumerate(idx):
                runs[i][(v, env)] = {"ia": ia[j], "cod": cod[j]}
    return runs


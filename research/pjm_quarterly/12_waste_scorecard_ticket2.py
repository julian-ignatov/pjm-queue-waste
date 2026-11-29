"""Ticket 2: deadline waves and slow IA -> COD, tested on the Ticket 1 scorecard.

Step 0  IA -> COD share within 4/8/12 quarters of signing, by signing year 2014-2024.
Change 1  PJM calendar inputs on the in-studies model: TC group (TC1 / TC2 / neither),
          deadline quarter for the project's own group, post-reform flag. Ridge penalty,
          no interactions. Definitions from 08_g7_withdrawal.py (groups, deadline quarters)
          and 02_driver_regime_model.py (reform step from 2023Q3).
Change 2  Recency weighting of the post-IA (holds IA) model: training rows weighted by
          0.5 ** (quarters before origin / (4 * half-life)), half-lives 3 and 5 years,
          weights normalized to mean 1 so the ridge penalty keeps its scale. No new variables.

Runs (long-run intercepts, training from 2011Q1, Ticket 1 scorecard unchanged):
  V0 baseline, V1 Change 1, V2a Change 2 (3y), V2b Change 2 (5y), V3 Change 1 + best of V2.
Plus a leave-one-deadline-out test of Change 1: fit through 2024Q2 (TC1 deadline in, TC2 out),
predict 2024Q3-2025Q4 for projects active at 2024Q2.

The production code is not modified. Calendar inputs change by quarter, which the production
simulator cannot represent (it freezes everything but age), so sim_cal() below is a copy of
pjmq.simulate.simulate with a per-profile, per-quarter offset on the linear predictor. With no
calendar terms it reproduces the production simulator (checked at start-up).

Outputs: outputs/scorecard_ticket2.txt, outputs/scorecard_ticket2.csv, outputs/scorecard_ticket2.png
"""
import importlib
import time

import numpy as np
import pandas as pd
from statsmodels.api import add_constant

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
from pjmq import final_model, simulate  # noqa: E402
from pjmq.features import AGE_BINS  # noqa: E402
from pjmq.fitting import (_scale, fit_stage_ridge, linear_predictor, onehot_design,  # noqa: E402
                          softmax_stay)
from pjmq.model import STAGES, outcome_index, stage_rows  # noqa: E402
from pjmq.simulate import BIN_OF_AGE, TOP_AGE, _age_forward  # noqa: E402

T0 = time.time()
TRAIN_START = "2011Q1"
LAM = final_model.LAM
END = SC.END
LODO_ORIGIN = pd.Period("2024Q2", freq="Q")
SC.YEARS[6] = "1.5y"

# --- calendar inputs ---------------------------------------------------------------------------
TC1 = ["AE1", "AE2", "AF1", "AF2", "AG1"]
TC2 = ["AG2", "AH1"]
DEADLINES = {"TC1": ["2023Q3"], "TC2": ["2024Q4", "2025Q1"]}
REFORM = pd.Period("2023Q3", freq="Q")
CAL_COLS = ["tc1", "tc2", "deadline", "post_reform"]
DL_ORD = {g: [pd.Period(q, freq="Q").ordinal for q in qs] for g, qs in DEADLINES.items()}


def tc_group(q_id):
    pre = pd.Series(q_id).astype(str).str.extract(r"^([A-Z]+\d?)-")[0]
    return np.select([pre.isin(TC1), pre.isin(TC2)], ["TC1", "TC2"], "other")


def calendar_values(grp, q_ord):
    """Calendar columns for groups grp (n,) at quarter ordinals q_ord (n,) or (n, h)."""
    g = np.asarray(grp)
    if np.ndim(q_ord) == 2:
        g = g[:, None]
    dl = (((g == "TC1") & np.isin(q_ord, DL_ORD["TC1"]))
          | ((g == "TC2") & np.isin(q_ord, DL_ORD["TC2"])))
    shape = np.shape(q_ord)
    return {"tc1": np.broadcast_to(g == "TC1", shape).astype(float),
            "tc2": np.broadcast_to(g == "TC2", shape).astype(float),
            "deadline": dl.astype(float),
            "post_reform": (np.asarray(q_ord) >= REFORM.ordinal).astype(float)}


def add_calendar(P):
    P = P.copy()
    P["grp"] = tc_group(P.q_id)
    q = np.array([pd.Period(x, freq="Q").ordinal for x in P.cal_q])
    for c, v in calendar_values(P.grp.to_numpy(), q).items():
        P[c] = v
    return P


# --- weighted ridge MNL (Change 2) -----------------------------------------------------------
def weighted_ridge(y, X, w, lam, B0, maxiter=100, tol=1e-8):
    """Maximize sum_i w_i log P(y_i) - lam/2 * |B without intercepts|^2 by Newton steps."""
    n, p = X.shape
    J = B0.shape[1]
    Y = np.column_stack([(y == k).astype(float) for k in range(1, J + 1)])
    mask = np.ones((p, J))
    mask[0] = 0

    def obj(B):
        eta = X @ B
        m = np.maximum(eta.max(axis=1), 0)
        lse = m + np.log(np.exp(-m) + np.exp(eta - m[:, None]).sum(axis=1))
        return np.sum(w * ((Y * eta).sum(axis=1) - lse)) - 0.5 * lam * np.sum(mask * B ** 2)

    B, f = B0.copy(), obj(B0)
    for it in range(maxiter):
        Pr = softmax_stay(X @ B)[:, 1:]
        g = (X.T @ (w[:, None] * (Y - Pr)) - lam * mask * B).flatten(order="F")
        H = np.zeros((p * J, p * J))
        for j in range(J):
            for k in range(J):
                c = w * Pr[:, j] * ((j == k) - Pr[:, k])
                H[j * p:(j + 1) * p, k * p:(k + 1) * p] = -(X.T * c) @ X
            H[j * p:(j + 1) * p, j * p:(j + 1) * p] -= lam * np.diag(mask[:, j])
        step = np.linalg.solve(H, g).reshape(p, J, order="F")
        t = 1.0
        while t > 1e-6:
            nb = B - t * step
            nf = obj(nb)
            if np.isfinite(nf) and nf >= f - 1e-12:
                break
            t /= 2
        B, df, f = nb, nf - f, nf
        if np.max(np.abs(t * step)) < tol or abs(df) < tol:
            return B, True
    return B, False


def reweight(fit, P, O, half_life_years):
    """Refit the stage's coefficients with recency weights, keeping the production design
    (collapses, columns, scaler) chosen by the unweighted fit."""
    rows = stage_rows(P, fit["stage"], fit["period"])
    y = outcome_index(rows, fit["stage"]).to_numpy()
    X = add_constant(_scale(onehot_design(rows, fit["collapse"], fit["extra"])[fit["columns"]],
                            fit["scaler"]), has_constant="add")
    age_q = O.ordinal - np.array([pd.Period(q, freq="Q").ordinal for q in rows.cal_q])
    w = 0.5 ** (age_q / (4 * half_life_years))
    w = w / w.mean()
    B, conv = weighted_ridge(y, X.to_numpy(), w, fit["lam"], fit["params"].to_numpy())
    if not conv:
        raise RuntimeError(f"weighted fit did not converge at {O}")
    out = dict(fit)
    out["params"] = pd.DataFrame(B, index=fit["params"].index, columns=fit["params"].columns)
    out["half_life"] = half_life_years
    out["ess_share"] = float(w.sum() ** 2 / (w ** 2).sum() / len(w))
    return out


def make_fit(cal=False, half_life=None, log=None):
    def fit(P, O, train_start):
        per = (train_start, str(O))
        extra = []
        if cal:
            r = stage_rows(P, "studies", per)
            extra = [c for c in CAL_COLS if r[c].nunique() > 1]
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=extra),
                "ia": fit_stage_ridge(P, "ia", per, lam=LAM)}
        if half_life:
            fits["ia"] = reweight(fits["ia"], P, O, half_life)
        for st, f in fits.items():
            if not f["converged"]:
                raise RuntimeError(f"{st} fit did not converge at {O}")
        if log is not None:
            log.append((str(O), fits))
        return fits
    return fit


# --- simulator with calendar offsets -----------------------------------------------------------
def _eta_table(fit, profiles):
    rows = profiles[["type_clean", "service", "q_year", "mw", "mw_ahead", "n_ahead"]].copy()
    for c in fit["extra"]:
        rows[c] = 0.0
    return np.stack([linear_predictor(fit, rows.assign(age_state=lo)) for _, lo, _ in AGE_BINS], axis=1)


def ticket2_values(rows, profiles, start_ord, horizon):
    """Ticket 2 calendar columns for each profile and simulated quarter, (n, horizon) each."""
    q = np.asarray(start_ord)[:, None] + np.arange(horizon)[None, :]
    return calendar_values(tc_group(rows.q_id.to_numpy()), q)


def _offsets(fit, vals, n, horizon):
    """(n, horizon, J): extra-column contribution beta_c * x_c / sd_c (the x = 0 part is in eta).
    vals: {column: (n, horizon) values}, as returned by a values function."""
    J = len(fit["params"].columns)
    off = np.zeros((n, horizon, J))
    if not fit["extra"]:
        return off
    for c in fit["extra"]:
        off += vals[c][:, :, None] * (fit["params"].loc[c].to_numpy() / fit["scaler"][c][1])[None, None, :]
    return off


def _probs(eta, shift, off_q):
    n, b, j = eta.shape
    e = eta + shift + off_q[:, None, :]
    return softmax_stay(e.reshape(n * b, j)).reshape(n, b, j + 1)[:, BIN_OF_AGE, :]


def sim_cal(profiles, rows, horizon, fits, shifts, start_ord, values_fn=ticket2_values, eta_adj=None):
    """pjmq.simulate.simulate (no withdraw multiplier) plus offsets for extra columns; same output
    layout for the columns the scorecard uses. values_fn(rows, profiles, start_ord, horizon) gives
    each extra column's value per profile and simulated quarter. eta_adj(fit, profiles, rows,
    start_ord), if given, returns an additive (n, age bins, J) term for terms that depend on the
    stage-age bin rather than the calendar quarter."""
    profiles = profiles.reset_index(drop=True)
    n = len(profiles)
    ks = {o: i for i, o in enumerate(STAGES["studies"]["names"])}
    ki = {o: i for i, o in enumerate(STAGES["ia"]["names"])}
    eta_s, eta_i = _eta_table(fits["studies"], profiles), _eta_table(fits["ia"], profiles)
    if eta_adj is not None:
        eta_s = eta_s + eta_adj(fits["studies"], profiles, rows, np.asarray(start_ord))
        eta_i = eta_i + eta_adj(fits["ia"], profiles, rows, np.asarray(start_ord))
    vals = values_fn(rows, profiles, np.asarray(start_ord), horizon)
    off_s = _offsets(fits["studies"], vals, n, horizon)
    off_i = _offsets(fits["ia"], vals, n, horizon)
    start = profiles["quarters_in_stage"].to_numpy(int)
    state = np.clip(start, 1, TOP_AGE) - 1
    in_s = (profiles["stage"] == "studies").to_numpy()
    S, I = np.zeros((n, TOP_AGE)), np.zeros((n, TOP_AGE))
    S[np.arange(n)[in_s], state[in_s]] = 1.0
    I[np.arange(n)[~in_s], state[~in_s]] = 1.0
    cols = {c: np.empty((n, horizon)) for c in ["p_ia", "p_withdraw", "p_cod", "p_withdraw_studies", "p_withdraw_ia"]}
    for q in range(horizon):
        Ps = _probs(eta_s, shifts["studies"], off_s[:, q])
        Pi = _probs(eta_i, shifts["ia"], off_i[:, q])
        wd_s = (S * Ps[:, :, ks["withdraw"]]).sum(axis=1)
        ia = (S * Ps[:, :, ks["ia"]]).sum(axis=1)
        cod_s = (S * Ps[:, :, ks["cod"]]).sum(axis=1)
        wd_i = (I * Pi[:, :, ki["withdraw"]]).sum(axis=1)
        cod_i = (I * Pi[:, :, ki["cod"]]).sum(axis=1)
        I = _age_forward(I * Pi[:, :, ki["stay"]])
        I[:, 0] += ia
        S = _age_forward(S * Ps[:, :, ks["stay"]])
        cols["p_ia"][:, q] = ia
        cols["p_withdraw"][:, q] = wd_s + wd_i
        cols["p_cod"][:, q] = cod_s + cod_i
        cols["p_withdraw_studies"][:, q] = wd_s
        cols["p_withdraw_ia"][:, q] = wd_i
    return pd.DataFrame({c: v.ravel() for c, v in cols.items()})


def check_simulator(P):
    O = pd.Period("2018Q4", freq="Q")
    fits = make_fit()(P, O, TRAIN_START)
    act = simulate.active_after(P, str(O)).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    sh = {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits}
    a = simulate.simulate(prof, 20, fits=fits, shifts=sh)
    b = sim_cal(prof, act, 20, fits, sh, np.full(len(prof), O.ordinal + 1))
    for c in b.columns:
        assert np.allclose(a[c].to_numpy(), b[c].to_numpy(), atol=1e-12), c
    # weighted fit with unit weights reproduces the production ridge fit
    f = fits["ia"]
    rows = stage_rows(P, "ia", f["period"])
    X = add_constant(_scale(onehot_design(rows, f["collapse"], f["extra"])[f["columns"]], f["scaler"]),
                     has_constant="add").to_numpy()
    B, _ = weighted_ridge(outcome_index(rows, "ia").to_numpy(), X, np.ones(len(rows)), f["lam"],
                          np.zeros_like(f["params"].to_numpy()))
    assert np.allclose(B, f["params"].to_numpy(), atol=1e-5), np.abs(B - f["params"].to_numpy()).max()


# --- step 0 ------------------------------------------------------------------------------------
def step0(pr):
    s = pr[pr.drop_reason.isna() & pr.ia_q_panel.notna()].copy()
    s["sign_year"] = s.ia_q_panel.dt.year
    s = s[s.sign_year.between(2014, 2024)]
    s["t_exit"] = [(e.ordinal - i.ordinal) if f != "censored" else np.nan
                   for e, i, f in zip(s.end_q, s.ia_q_panel, s.final_event)]
    s["fu"] = [END.ordinal - i.ordinal for i in s.ia_q_panel]
    out = []
    for y, g in s.groupby("sign_year"):
        r = {"sign_year": y, "signers": len(g)}
        for h in (4, 8, 12):
            full = g[g.fu >= h]
            r[f"COD {h}q"] = (f"{100 * ((full.final_event == 'cod') & (full.t_exit <= h)).mean():.1f}% (n={len(full)})"
                              if len(full) else "censored")
        for h in (4, 8, 12):
            full = g[g.fu >= h]
            r[f"WD {h}q"] = f"{100 * ((full.final_event == 'withdrawn') & (full.t_exit <= h)).mean():.1f}%" if len(full) else "-"
        r["FERC-dated"] = f"{100 * (g.ia_source == 'ferc_elibrary').mean():.0f}%"
        out.append(r)
    return pd.DataFrame(out)


# --- run -----------------------------------------------------------------------------------------
def main():
    P0, pr = SC.load_panel()
    P = add_calendar(P0)
    check_simulator(P)
    print(f"simulator and weighted-fit checks passed ({time.time() - T0:.0f}s)", flush=True)

    RUN_SPECS = {"V0": dict(), "V1": dict(cal=True), "V2a": dict(half_life=3), "V2b": dict(half_life=5)}
    results, logs = {}, {}
    for name, spec in RUN_SPECS.items():
        logs[name] = []
        print(f"== {name} {spec}", flush=True)
        per_env = SC.collect(P, pr, SC.ORIGINS, env_names=("long-run",), train_start=TRAIN_START,
                             fit_fn=make_fit(log=logs[name], **spec), sim_fn=sim_cal)
        results[name] = SC.score(per_env)


    def pooled_table(R):
        g = R[(R.breakdown == "pooled") & (R.origin == "pooled")]
        return g.set_index(["output", "horizon"])[["ratio", "events"]]


    def n_pass(R):
        return int(pooled_table(R).ratio.between(SC.PASS_LO, SC.PASS_HI).sum())


    def target_dev(R):
        t = pooled_table(R).reset_index()
        t = t[t.output.str.startswith(("C_", "D_COD_signers"))]
        return float(np.abs(np.log(t.ratio)).mean())


    best_v2 = max(["V2a", "V2b"], key=lambda k: (n_pass(results[k][0]), -target_dev(results[k][0])))
    RUN_SPECS["V3"] = dict(cal=True, half_life=RUN_SPECS[best_v2]["half_life"])
    logs["V3"] = []
    print(f"== V3 {RUN_SPECS['V3']} (best V2: {best_v2})", flush=True)
    per_env = SC.collect(P, pr, SC.ORIGINS, env_names=("long-run",), train_start=TRAIN_START,
                         fit_fn=make_fit(log=logs["V3"], **RUN_SPECS["V3"]), sim_fn=sim_cal)
    results["V3"] = SC.score(per_env)

    # leave-one-deadline-out
    LODO_OUT = {"A_IA": ("studies", [4, 6], "IA"), "B_wd_preIA": ("studies", [4, 6], "Withdraw before IA")}
    lodo, lodo_store = {}, {}
    for name in ["V0", "V1"]:
        lg = []
        per_env = SC.collect(P, pr, [LODO_ORIGIN], env_names=("long-run",), train_start=TRAIN_START,
                             fit_fn=make_fit(log=lg, **RUN_SPECS[name]), sim_fn=sim_cal)
        lodo[name] = SC.score(per_env, auc_hs=(4, 6), outputs=LODO_OUT)
        lodo_store[name] = (per_env["long-run"], lg)

    # --- outputs -------------------------------------------------------------------------------------
    RUNS = ["V0", "V1", "V2a", "V2b", "V3"]
    csv = pd.concat([results[r][5].assign(run=r) for r in RUNS]
                    + [lodo[r][5].assign(run=f"{r} leave-one-deadline-out") for r in ["V0", "V1"]],
                    ignore_index=True)
    csv = csv[["run"] + [c for c in csv.columns if c != "run"]]
    csv.to_csv(OUT / "scorecard_ticket2.csv", index=False, float_format="%.5g")

    lines = []
    w = lines.append
    w("TICKET 2 SCORECARD: deadline waves and slow IA -> COD (PJM stage model, research variants)")
    w(f"Training from {TRAIN_START} to each origin; long-run intercepts; ridge lambda {LAM}; "
      f"{len(SC.ORIGINS)} origins {SC.ORIGINS[0]}-{SC.ORIGINS[-1]}; censored at {END}. Exact simulation, 0 draws.")
    w("")
    w("=" * 110)
    w("STEP 0: PJM IA signers reaching COD (and withdrawing) within 4/8/12 quarters of signing, by signing year")
    w("Shares use signers with full follow-up to that horizon (data end 2025Q4); n = signers counted.")
    w("=" * 110)
    w(step0(pr).to_string(index=False))
    w("Reading: the slowdown is already visible for 2021 (5.2% within 4q, 12.3% within 8q) and 2022 signers")
    w("(2.8%, 7.5%), who have 3-4 years of follow-up, and it builds from about 2017. It is not only 2024-25")
    w("reporting lag, so the ticket continues.")
    w("")
    w("=" * 110)
    w("MODEL LEVEL: pooled predicted / observed, 14-origin scorecard (band 0.80-1.25; * = outside)")
    w(f"V3 = Change 1 + {best_v2} (chosen: more pooled passes, then smaller mean |log ratio| on C and D signers)")
    w("=" * 110)
    tab = pd.concat({r: pooled_table(results[r][0]).ratio for r in RUNS}, axis=1)
    ev = pooled_table(results["V0"][0]).events
    order = [(o, SC.YEARS[h]) for o, (_, hs, _) in SC.OUTPUTS.items() for h in hs]
    tab, ev = tab.loc[order], ev.loc[order]
    fmt = tab.apply(lambda c: c.map(lambda x: f"{x:.2f}" + ("" if SC.PASS_LO <= x <= SC.PASS_HI else "*")))
    fmt.insert(0, "events", ev.astype(int))
    w(fmt.to_string())
    w("passing (of 24): " + ", ".join(f"{r} {n_pass(results[r][0])}" for r in RUNS))
    w("")
    w("Ranking, AUC pooled (cumulative/dynamic):")
    w(pd.concat({r: results[r][2].set_index(["output", "horizon"]).auc_pooled for r in RUNS}, axis=1).round(3).to_string())
    w("")
    w("D_COD_signers within 1y and 2y of IA, predicted / observed by origin (pooled across signers of that origin):")
    bo = pd.concat({(r, h): results[r][0][(results[r][0].output == "D_COD_signers") & (results[r][0].breakdown == "pooled")
                                          & (results[r][0].horizon == h) & (results[r][0].origin != "pooled")]
                   .set_index("origin").ratio for r in ["V0", "V2a", "V2b"] for h in ["1y", "2y"]}, axis=1)
    bo[("events", "1y")] = results["V0"][0][(results["V0"][0].output == "D_COD_signers") & (results["V0"][0].breakdown == "pooled")
                                           & (results["V0"][0].horizon == "1y") & (results["V0"][0].origin != "pooled")].set_index("origin").events
    w(bo.round(2).to_string())
    w("")
    w("=" * 110)
    w("B (withdraw before IA): calendar-year predicted / observed events, pooled origins")
    w("=" * 110)
    cal = pd.concat({r: results[r][1][results[r][1].output == "B_wd_preIA"].set_index("cell").ratio for r in RUNS}, axis=1)
    calev = results["V0"][1][results["V0"][1].output == "B_wd_preIA"].set_index("cell").events
    cal = cal.loc[[str(y) for y in range(2021, 2026)]].round(2)
    cal.insert(0, "observed events", calev.loc[cal.index].astype(int))
    w(cal.to_string())
    w("")
    w("=" * 110)
    w(f"LEAVE-ONE-DEADLINE-OUT (Change 1): fit through {LODO_ORIGIN} (TC1 deadline 2023Q3 in training, TC2 out);")
    w(f"predict 2024Q3-2025Q4 for projects active at {LODO_ORIGIN}. Only 6 quarters of follow-up, so horizons are")
    w("1y and 1.5y; a 2-year AUC is not available.")
    w("=" * 110)
    for r in ["V0", "V1"]:
        R_, CAL_, AUC_ = lodo[r][0], lodo[r][1], lodo[r][2]
        g = R_[(R_.origin == "pooled")]
        pooled = g[g.breakdown == "pooled"][["output", "horizon", "n", "events", "pred", "obs", "ratio"]]
        w(f"-- {r}")
        w(pooled.round(3).to_string(index=False))
        w("   AUC: " + "; ".join(f"{a.output} {a.horizon} {a.auc_pooled:.3f}" for a in AUC_.itertuples()))
        c = CAL_[CAL_.cell.isin(["2024", "2025"])][["output", "cell", "pred_events", "events", "ratio"]]
        w("   calendar year: " + "; ".join(f"{x.output} {x.cell} {x.pred_events:.0f}/{x.events} = {x.ratio:.2f}"
                                           for x in c.itertuples()))
    # quarterly B by TC group, from the stored LODO records
    w("")
    w("B by quarter and TC group, predicted / observed withdrawals before IA (LODO):")
    qrows = []
    for r in ["V0", "V1"]:
        store, _ = lodo_store[r]
        d = store["d"][0]
        inc = store["inc"]["B_wd_preIA"][0]
        m = (d.stage == "studies").to_numpy()
        d, inc = d[m], inc[m]
        grp = P.drop_duplicates("project_key").set_index("project_key").grp.loc[d.project_key].to_numpy()
        T, E, k = SC.event_coding(d, "B_wd_preIA")
        for t in range(1, 7):
            q = str(LODO_ORIGIN + t)
            for gname in ["TC1", "TC2", "other"]:
                gm = grp == gname
                qrows.append(dict(run=r, quarter=q, group=gname, pred=inc[gm, t - 1].sum(),
                                  obs=int(((T == t) & (E == k) & gm).sum())))
    Q = pd.DataFrame(qrows)
    Qp = Q.pivot_table(index=["quarter", "group"], columns="run", values="pred").round(0)
    Qp["observed"] = Q[Q.run == "V0"].set_index(["quarter", "group"]).obs
    w(Qp.to_string())
    _, lg1 = lodo_store["V1"]
    fs = lg1[0][1]["studies"]
    w("V1 calendar coefficients at the LODO fit (odds ratio per unit, i.e. flag on vs off):")
    w(pd.DataFrame({c: np.exp(fs["params"].loc[c] / fs["scaler"][c][1]) for c in fs["extra"]}).T.round(2).to_string())
    w("")
    w("=" * 110)
    best = max(RUNS, key=lambda r: (n_pass(results[r][0]), -float(np.abs(np.log(pooled_table(results[r][0]).ratio)).mean())))
    w(f"SUBGROUP FIX LIST, best run = {best}: pooled cells with >= {SC.MIN_EVENTS} events outside "
      f"{SC.PASS_LO:.2f}-{SC.PASS_HI:.2f} (not part of the model-level pass)")
    w("=" * 110)
    Rb = results[best][0]
    fx = Rb[(Rb.origin == "pooled") & (Rb.breakdown != "pooled") & (Rb.events >= SC.MIN_EVENTS)
            & ~Rb.ratio.between(SC.PASS_LO, SC.PASS_HI)]
    fx = fx.assign(dev=np.abs(np.log(fx.ratio))).sort_values(["output", "horizon_q", "dev"], ascending=[True, True, False])
    w(f"{len(fx)} cells")
    w(fx[["output", "horizon", "breakdown", "cell", "events", "pred", "obs", "ratio"]].round(3).to_string(index=False))
    w("")
    ess = {r: np.mean([f["ia"]["ess_share"] for _, f in logs[r]]) for r in ["V2a", "V2b"]}
    w("Notes:")
    w(f"- Recency weights: effective sample share of the post-IA training rows, mean over origins: "
      + ", ".join(f"{r} {v:.2f}" for r, v in ess.items()) + ".")
    w("- Weighted fits keep the collapses and scaling chosen by the unweighted production fit.")
    w("- Calendar terms with no variation in an origin's training rows are left out of that fit; before 2023Q3")
    w("  that leaves only the TC1/TC2 membership dummies.")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(lines)
    (OUT / "scorecard_ticket2.txt").write_text(txt + "\n")
    print(txt)

    # --- figure: B by calendar year, V0 vs V1 --------------------------------------------------
    import matplotlib  # noqa: E402
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: E402

    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = axes[0]
    yrs = [str(y) for y in range(2012, 2026)]
    c0 = results["V0"][1][results["V0"][1].output == "B_wd_preIA"].set_index("cell").loc[yrs]
    c1 = results["V1"][1][results["V1"][1].output == "B_wd_preIA"].set_index("cell").loc[yrs]
    x = np.arange(len(yrs))
    ax.bar(x, c0.events, color="#cfd8dc", label="observed")
    ax.plot(x, c0.pred_events, "o-", color="#2a6f97", label="predicted V0 baseline")
    ax.plot(x, c1.pred_events, "s--", color="#c8553d", label="predicted V1 + calendar inputs")
    ax.set_xticks(x, yrs, rotation=45)
    ax.set_ylabel("withdrawals before IA (events)")
    ax.set_title("B by calendar year, 14 origins pooled", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="y", alpha=.3)
    ax = axes[1]
    qs = [str(LODO_ORIGIN + t) for t in range(1, 7)]
    tot = Q.groupby(["run", "quarter"]).agg(pred=("pred", "sum"), obs=("obs", "sum")).reset_index()
    x = np.arange(len(qs))
    ax.bar(x, tot[tot.run == "V0"].set_index("quarter").loc[qs].obs, color="#cfd8dc", label="observed")
    ax.plot(x, tot[tot.run == "V0"].set_index("quarter").loc[qs].pred, "o-", color="#2a6f97", label="V0")
    ax.plot(x, tot[tot.run == "V1"].set_index("quarter").loc[qs].pred, "s--", color="#c8553d", label="V1")
    ax.set_xticks(x, qs)
    ax.set_title(f"Leave-one-deadline-out: active at {LODO_ORIGIN}, by quarter", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="y", alpha=.3)
    fig.tight_layout()
    fig.savefig(OUT / "scorecard_ticket2.png", dpi=150)
    print("figure written")


if __name__ == "__main__":
    main()

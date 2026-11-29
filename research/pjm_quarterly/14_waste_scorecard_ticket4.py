"""Ticket 4: fix COD-after-signing, check post-IA withdrawal, better scoring.

Baseline V0 = Ticket 3 V2: in-studies model with TC group indicators and wave dummies (0 in forecasts),
post-IA model as production; training from 2005Q1; long-run intercepts.

Change 1 (V1a/V1b/V1c)  Post-IA model gets (IA signed 2017+) x (quarters since IA <= K), K = 4, 8, 12,
    on the COD equation only (its withdrawal coefficient is held at 0; ridge penalty as usual).
    K matches the stage-age bin edges (1, 2, 3-4, 5-8, 9-12), so the term is constant within a bin.
Change 2 (V2)  Full post-IA model kept; the COD intercept of each stage-age bin with quarters since
    IA <= 8 is re-estimated on 2017+ signers in the training window (all other coefficients fixed).
    A bin with fewer than 5 COD events uses the pooled shift of all early bins; no shift at all if
    the early 2017+ rows hold fewer than 5 COD events. Applied to 2017+ signers only.
V3 = best of V1a/V1b/V1c/V2 on the signer-cohort holdout. V3b = V3 with the same early-quarters era
    term on the withdrawal side, run only if the C check finds a post-IA withdrawal era shift.

Views
  signer-holdout  train through 2020Q4; every 2021-22 IA signer simulated from its signing quarter;
                  C and D within 1/2/3 years of signing, pooled and by technology and size tercile.
  recent          origins 2022Q4, 2023Q2, 2023Q4, 2024Q2 (Ticket 3)
  14-origin       Ticket 1 origins

Scoring: main measure = mean |ln(pred/obs)| over output x horizon checks with >= 30 events. Pass counts
use only those checks; checks with fewer events are listed as too few to judge. Improvement = lower
main measure in the view that tests the change (signer-holdout for every run here) and no more than
+0.02 in the 14-origin view.

Outputs: outputs/scorecard_ticket4.txt, .csv, .png
"""
import importlib
import time

import numpy as np
import pandas as pd
from statsmodels.api import add_constant

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T2 = importlib.import_module("12_waste_scorecard_ticket2")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
from pjmq import final_model, simulate  # noqa: E402
from pjmq.features import AGE_BINS, tech_group  # noqa: E402
from pjmq.fitting import _scale, fit_stage_ridge, linear_predictor, onehot_design, softmax_stay  # noqa: E402
from pjmq.model import STAGES, outcome_index, stage_rows  # noqa: E402

T0 = time.time()
TRAIN_START = "2005Q1"
LAM = final_model.LAM
END = SC.END
HOLDOUT_TRAIN_END = pd.Period("2020Q4", freq="Q")
HOLDOUT_YEARS = (2021, 2022)
KS = [4, 8, 12]
RECAL_K = 8
MIN_RECAL_EVENTS = 5
BIN_HI = np.array([hi for _, _, hi in AGE_BINS])
IA_NAMES = STAGES["ia"]["names"][1:]          # ["withdraw", "cod"]
J_WD, J_COD = IA_NAMES.index("withdraw"), IA_NAMES.index("cod")


# --- panel -----------------------------------------------------------------------------------------
def prepare(P0):
    P = T3.prepare(P0)
    for K in KS:
        P[f"era_e{K}"] = ((P.era2017 == 1) & (P.age_state <= K)).astype(float)
    return P


# --- constrained ridge (COD-only era coefficient) --------------------------------------------------
def ridge_fixed(y, X, lam, B0, free, maxiter=100, tol=1e-8):
    """Ridge MNL (intercepts unpenalized) optimizing only the parameters where free is True;
    the others stay at their B0 values."""
    n, p = X.shape
    J = B0.shape[1]
    Y = np.column_stack([(y == k).astype(float) for k in range(1, J + 1)])
    mask = np.ones((p, J))
    mask[0] = 0
    fidx = np.flatnonzero(free.flatten(order="F"))

    def obj(B):
        eta = X @ B
        m = np.maximum(eta.max(axis=1), 0)
        lse = m + np.log(np.exp(-m) + np.exp(eta - m[:, None]).sum(axis=1))
        return np.sum((Y * eta).sum(axis=1) - lse) - 0.5 * lam * np.sum(mask * B ** 2)

    B, f = B0.copy(), obj(B0)
    for _ in range(maxiter):
        Pr = softmax_stay(X @ B)[:, 1:]
        g = (X.T @ (Y - Pr) - lam * mask * B).flatten(order="F")
        H = np.zeros((p * J, p * J))
        for j in range(J):
            for k in range(J):
                c = Pr[:, j] * ((j == k) - Pr[:, k])
                H[j * p:(j + 1) * p, k * p:(k + 1) * p] = -(X.T * c) @ X
            H[j * p:(j + 1) * p, j * p:(j + 1) * p] -= lam * np.diag(mask[:, j])
        step = np.zeros(p * J)
        step[fidx] = np.linalg.solve(H[np.ix_(fidx, fidx)], g[fidx])
        step = step.reshape(p, J, order="F")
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


def design_matrix(fit, rows):
    return add_constant(_scale(onehot_design(rows, fit["collapse"], fit["extra"])[fit["columns"]],
                               fit["scaler"]), has_constant="add")


def fit_era(P, per, K, wd_side):
    col = f"era_e{K}"
    r = stage_rows(P, "ia", per)
    if r[col].nunique() < 2:
        return fit_stage_ridge(P, "ia", per, lam=LAM)
    fit = fit_stage_ridge(P, "ia", per, lam=LAM, extra=[col])
    if wd_side:
        return fit
    X = design_matrix(fit, r)
    B0 = fit["params"].to_numpy().copy()
    i = list(X.columns).index(col)
    B0[i, J_WD] = 0.0
    free = np.ones_like(B0, bool)
    free[i, J_WD] = False
    B, conv = ridge_fixed(outcome_index(r, "ia").to_numpy(), X.to_numpy(), LAM, B0, free)
    if not conv:
        raise RuntimeError(f"constrained era fit did not converge ({per})")
    out = dict(fit)
    out["params"] = pd.DataFrame(B, index=fit["params"].index, columns=fit["params"].columns)
    return out


# --- recalibration (Change 2) ------------------------------------------------------------------------
def _shift_1d(eta, j, target):
    """delta on outcome j's logit so that sum_i P_ij(eta_i + delta e_j) = target."""
    d = 0.0
    for _ in range(50):
        e = eta.copy()
        e[:, j] += d
        p = softmax_stay(e)[:, 1 + j]
        g = target - p.sum()
        h = -(p * (1 - p)).sum()
        step = g / h
        d = float(np.clip(d - step, -5, 5))
        if abs(step) < 1e-10:
            break
    return d


def recal_shifts(fit, P, per, sides):
    """{j: per-bin shift (len AGE_BINS)} for bins with quarters since IA <= RECAL_K, 2017+ signers."""
    r = stage_rows(P, "ia", per)
    r = r[(r.era2017 == 1) & (r.age_state <= RECAL_K)]
    y = outcome_index(r, "ia").to_numpy() if len(r) else np.array([])
    out, info = {}, {}
    for j in sides:
        k = j + 1
        delta = np.zeros(len(AGE_BINS))
        tot = int((y == k).sum())
        info[IA_NAMES[j]] = {"rows": len(r), "events": tot}
        if tot < MIN_RECAL_EVENTS:
            out[j] = delta
            continue
        eta = linear_predictor(fit, r)
        pooled = _shift_1d(eta, j, tot)
        bins = np.digitize(r.age_state.to_numpy(), [lo for _, lo, _ in AGE_BINS]) - 1
        for b in range(len(AGE_BINS)):
            if BIN_HI[b] > RECAL_K:
                continue
            m = bins == b
            ev = int((y[m] == k).sum())
            delta[b] = _shift_1d(eta[m], j, ev) if ev >= MIN_RECAL_EVENTS else pooled
        out[j] = delta
        info[IA_NAMES[j]]["shifts"] = delta[BIN_HI <= RECAL_K].round(3).tolist()
    return out, info


def make_fit(kind=None, K=None, wd_side=False, log=None):
    def fit(P, O, train_start):
        per = (train_start, str(O))
        rs = stage_rows(P, "studies", per)
        ex_s = [c for c in ["tc1", "tc2"] + T3.WAVE_COLS if rs[c].nunique() > 1]
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=ex_s)}
        if kind == "era":
            fi = fit_era(P, per, K, wd_side)
            fi["era_K"] = K
        else:
            fi = fit_stage_ridge(P, "ia", per, lam=LAM)
            if kind == "recal":
                fi = dict(fi)
                fi["recal"], fi["recal_info"] = recal_shifts(fi, P, per, [J_COD, J_WD] if wd_side else [J_COD])
        fits["ia"] = fi
        for st, f in fits.items():
            if not f.get("converged", True):
                raise RuntimeError(f"{st} fit did not converge at {O}")
        if log is not None:
            log.append((str(O), fits))
        return fits
    return fit


# --- simulation --------------------------------------------------------------------------------------
def era_of(profiles, start_ord):
    holder = (profiles.stage == "ia").to_numpy()
    sy = pd.PeriodIndex.from_ordinals(np.asarray(start_ord) - profiles.quarters_in_stage.to_numpy(int),
                                      freq="Q").year.to_numpy()
    return np.where(holder, (sy >= 2017).astype(float), 1.0)


def eta_adj(fit, profiles, rows, start_ord):
    """Stage-age-bin terms for the post-IA model. Mass that signs during a forecast signs after the
    origin; the era terms only exist in fits whose training already has 2017+ signers, so it gets 1."""
    n, J = len(profiles), len(fit["params"].columns)
    adj = np.zeros((n, len(AGE_BINS), J))
    if fit["stage"] != "ia":
        return adj
    era = era_of(profiles, start_ord)
    if fit.get("extra"):
        col = fit["extra"][0]
        K = int(col.split("_e")[1])
        beta = fit["params"].loc[col].to_numpy() / fit["scaler"][col][1]
        adj[:, BIN_HI <= K, :] += era[:, None, None] * beta[None, None, :]
    for j, delta in fit.get("recal", {}).items():
        adj[:, :, j] += era[:, None] * delta[None, :]
    return adj


def values4(rows, profiles, start_ord, horizon):
    """Ticket 3 calendar values; the stage-age era columns get 0 here (eta_adj carries them)."""
    v = T3.values3(rows, profiles, start_ord, horizon)
    for K in KS:
        v[f"era_e{K}"] = np.zeros((len(profiles), horizon))
    return v


def sim4(prof, rows, horizon, fits, shifts, start_ord):
    return T2.sim_cal(prof, rows, horizon, fits, shifts, start_ord, values_fn=values4, eta_adj=eta_adj)


# --- signer-cohort holdout ------------------------------------------------------------------------
def holdout_frame(P, pr):
    s = pr[pr.drop_reason.isna() & pr.ia_q_panel.notna()].copy().reset_index()
    s = s[s.ia_q_panel.dt.year.isin(HOLDOUT_YEARS)]
    sr = P[(P.outcome == 2) & P.project_key.isin(s.project_key)].drop_duplicates("project_key")
    sr = sr.set_index("project_key").loc[s.project_key].reset_index()
    sign = np.array([q.ordinal for q in s.ia_q_panel])
    exit_ = np.array([q.ordinal if f != "censored" else np.nan for q, f in zip(s.end_q, s.final_event)], float)
    d = pd.DataFrame({"project_key": s.project_key.to_numpy(), "final": s.final_event.to_numpy(),
                      "fu": END.ordinal - sign, "exit_from_ia": exit_ - sign,
                      "tech": tech_group(sr.type_clean).to_numpy(), "mw": sr.mw.to_numpy(), "sign_ord": sign})
    cuts = np.quantile(d.mw, [1 / 3, 2 / 3])
    d["size"] = pd.cut(d.mw, [-np.inf, cuts[0], cuts[1], np.inf],
                       labels=[f"small (<={cuts[0]:.0f} MW)", f"mid ({cuts[0]:.0f}-{cuts[1]:.0f} MW)",
                               f"large (>{cuts[1]:.0f} MW)"]).astype(str)
    d["pooled"] = "all"
    sr["stage"] = "ia"
    sr["age_state"] = 1
    return d, sr, cuts


def holdout_run(P, pr, fit_fn, H=12):
    d, sr, _ = holdout_frame(P, pr)
    fits = fit_fn(P, HOLDOUT_TRAIN_END, TRAIN_START)
    prof = simulate.profiles_from_rows(sr)
    sh = {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits}
    sim = sim4(prof, sr, H, fits, sh, d.sign_ord.to_numpy() + 1)
    n = len(prof)
    cum = {"C_wd_postIA_signers": np.cumsum(sim.p_withdraw.to_numpy().reshape(n, H), axis=1),
           "D_COD_signers": np.cumsum(sim.p_cod.to_numpy().reshape(n, H), axis=1)}
    rows, curves = [], []
    for name, c in cum.items():
        for h in (4, 8, 12):
            for bd in ["pooled", "tech", "size"]:
                for cell, idx in d.groupby(bd).groups.items():
                    idx = np.asarray(idx)
                    r = SC.score_cell(d.loc[idx], c[idx], name, h, False)
                    rows.append(dict(view="signer-holdout", output=name, horizon=SC.YEARS[h], horizon_q=h,
                                     breakdown=bd, cell=str(cell), origin="2021-22 signers", **r))
        for t in range(1, H + 1):
            r = SC.score_cell(d, c, name, t, False)
            curves.append(dict(output=name, t=t, pred=r["pred"], obs=r["obs"]))
    R = pd.DataFrame(rows)
    R["ratio"] = R.pred / R.obs.replace(0, np.nan)
    R["flag"] = np.where(R.events < SC.MIN_EVENTS, "too few to judge", "")
    return R, pd.DataFrame(curves), fits


# --- C check -----------------------------------------------------------------------------------------
def c_check(P, pr):
    s, sr, _ = T3.signers_table(P, pr)
    t_exit = np.array([(e.ordinal - i.ordinal) if f != "censored" else np.inf
                       for e, i, f in zip(s.end_q, s.ia_q_panel, s.final_event)])
    for h in (4, 8, 12):
        s[f"wd{h}"] = ((s.final_event == "withdrawn") & (t_exit <= h)).astype(float)
    by_year = s.groupby("sign_year").agg(n=("wd4", "size"), wd1y=("wd4", "mean"), wd2y=("wd8", "mean"),
                                         wd3y=("wd12", "mean"))
    by_tech = {h: s.pivot_table(index="tech", columns="era", values=f"wd{h}", aggfunc="mean") for h in (4, 8, 12)}
    n_tech = s.pivot_table(index="tech", columns="era", values="wd4", aggfunc="size")
    # mix-adjusted test: post-IA hazard on signers through 2016 (rows to 2016Q4), age + tech + size
    tr = P[(P.stage == "ia") & (P.cal_q <= "2016Q4")]
    sy = pd.PeriodIndex.from_ordinals(pd.PeriodIndex(tr.cal_q, freq="Q").asi8 - tr.age_state.to_numpy(), freq="Q").year
    tr = tr[sy <= 2016]
    y = tr.outcome.map({0: 0, 1: 1, 3: 2}).to_numpy()
    levels = {"tech": ["Solar", "Wind", "Storage", "Hybrid", "Gas/fossil", "Other"]}
    feats = ["tech", "size"]
    X = T3.hazard_design(tr, feats, levels)
    keep = X.columns[X.std() > 0]
    mu, sd = X[keep].mean(), X[keep].std()
    from pjmq.fitting import ridge_mnl
    B, _, _ = ridge_mnl(y, np.column_stack([np.ones(len(X)), ((X[keep] - mu) / sd).to_numpy()]), LAM)
    new = s[s.sign_year.between(2017, 2022)]
    rows = sr.loc[new.project_key]
    test = {}
    for h in (4, 8, 12):
        cum, S = np.zeros(len(rows)), np.ones(len(rows))
        for t in range(1, h + 1):
            Xt = T3.hazard_design(rows.assign(age_state=t), feats, levels).reindex(columns=keep, fill_value=0)
            Pt = softmax_stay(np.column_stack([np.ones(len(rows)), ((Xt - mu) / sd).to_numpy()]) @ B)
            cum += S * Pt[:, 1]
            S *= Pt[:, 0]
        test[h] = dict(pred=cum.mean(), obs=new[f"wd{h}"].mean())
    ratios = [test[h]["obs"] / test[h]["pred"] for h in (4, 8)]
    shift = all(r < 0.8 for r in ratios) or all(r > 1.25 for r in ratios)
    return by_year, by_tech, n_tech, test, shift


# --- scoring helpers ------------------------------------------------------------------------------------
def checks(R):
    g = R[(R.breakdown == "pooled") & (R.origin.isin(["pooled", "2021-22 signers"]))]
    return g[["output", "horizon", "events", "ratio"]].reset_index(drop=True)


def letter(o):
    return o.split("_")[0]


def mal(R):
    c = checks(R)
    c = c[c.events >= SC.MIN_EVENTS]
    return float(np.abs(np.log(c.ratio)).mean())


def mal_by_letter(R):
    c = checks(R)
    c = c[c.events >= SC.MIN_EVENTS]
    return c.assign(L=c.output.map(letter), d=np.abs(np.log(c.ratio))).groupby("L").d.mean()


def passes(R):
    c = checks(R)
    c = c[c.events >= SC.MIN_EVENTS]
    return int(c.ratio.between(SC.PASS_LO, SC.PASS_HI).sum()), len(c)


def too_few(R):
    c = checks(R)
    return c[c.events < SC.MIN_EVENTS]


# --- main ---------------------------------------------------------------------------------------------
def main():
    P0, pr = SC.load_panel()
    P = prepare(P0)
    T2.check_simulator(P)
    # constrained ridge with everything free reproduces the production ridge fit
    f = fit_stage_ridge(P, "ia", (TRAIN_START, "2018Q4"), lam=LAM)
    r = stage_rows(P, "ia", f["period"])
    B, _ = ridge_fixed(outcome_index(r, "ia").to_numpy(), design_matrix(f, r).to_numpy(), LAM,
                       np.zeros_like(f["params"].to_numpy()), np.ones_like(f["params"].to_numpy(), bool))
    assert np.allclose(B, f["params"].to_numpy(), atol=1e-5)
    print(f"checks passed ({time.time() - T0:.0f}s)", flush=True)

    by_year, by_tech, n_tech, ctest, c_shift = c_check(P, pr)

    specs = {"V0": {}, "V1a": dict(kind="era", K=4), "V1b": dict(kind="era", K=8),
             "V1c": dict(kind="era", K=12), "V2": dict(kind="recal")}
    views = {"recent": (T3.RECENT, T3.RECENT_OUT, (4, 8)), "14-origin": (SC.ORIGINS, SC.OUTPUTS, (8, 12))}
    res, hold, curves, logs = {}, {}, {}, {}

    def run(name, spec):
        print(f"== {name} {spec}", flush=True)
        hold[name], curves[name], hfits = holdout_run(P, pr, make_fit(**spec))
        logs[(name, "holdout")] = hfits
        for view, (origins, outs, auc_hs) in views.items():
            lg = []
            per_env = SC.collect(P, pr, origins, env_names=("long-run",), train_start=TRAIN_START,
                                 fit_fn=make_fit(log=lg, **spec), sim_fn=sim4)
            res[(name, view)] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
            logs[(name, view)] = lg
        logs[(name, "2025Q4")] = make_fit(**spec)(P, END, TRAIN_START)

    for name, spec in specs.items():
        run(name, spec)
    cands = ["V1a", "V1b", "V1c", "V2"]
    v3_from = min(cands, key=lambda r: mal(hold[r]))
    RUNS = list(specs) + ["V3"]
    res.update({("V3", v): res[(v3_from, v)] for v in views})
    hold["V3"], curves["V3"] = hold[v3_from], curves[v3_from]
    for k in ["holdout", "recent", "14-origin", "2025Q4"]:
        logs[("V3", k)] = logs[(v3_from, k)]
    if c_shift:
        specs["V3b"] = dict(specs[v3_from], wd_side=True)
        run("V3b", specs["V3b"])
        RUNS.append("V3b")

    def get(name, view):
        return hold[name] if view == "signer-holdout" else res[(name, view)][0]

    VIEWS = ["signer-holdout", "recent", "14-origin"]

    # csv
    parts = [hold[r].assign(run=r, env="long-run") for r in RUNS]
    parts += [res[(r, v)][5].assign(run=r, view=v) for r in RUNS for v in views]
    csv = pd.concat(parts, ignore_index=True)
    csv = csv[["run", "view"] + [c for c in csv.columns if c not in ("run", "view")]]
    csv.to_csv(OUT / "scorecard_ticket4.csv", index=False, float_format="%.5g")

    L = []
    w = L.append
    w("TICKET 4 SCORECARD: COD after signing, post-IA withdrawal, better scoring (PJM stage model, research variants)")
    w(f"Baseline V0 = Ticket 3 V2 (TC groups + wave dummies, 0 in forecasts). Training {TRAIN_START} to each origin;")
    w(f"long-run intercepts; ridge lambda {LAM}; exact simulation, 0 draws; censored at {END}.")
    w("Main measure: mean |ln(pred/obs)| over pooled output x horizon checks with >= 30 events (lower is better).")
    w(f"V3 = {v3_from} (lowest main measure on the signer-cohort holdout).")
    w("")
    w("=" * 110)
    w(f"1. SIGNER-COHORT HOLDOUT: trained through {HOLDOUT_TRAIN_END}; 2021-22 IA signers from their signing quarter")
    w("=" * 110)
    d, _, cuts = holdout_frame(P, pr)
    w(f"{len(d)} signers ({(d.sign_ord < pd.Period('2022Q1', freq='Q').ordinal).sum()} in 2021); "
      f"all have >= 12 quarters of follow-up. Size terciles <= {cuts[0]:.0f} MW, {cuts[0]:.0f}-{cuts[1]:.0f} MW, > {cuts[1]:.0f} MW.")
    tab = pd.concat({r: checks(hold[r]).set_index(["output", "horizon"]).ratio for r in RUNS}, axis=1)
    ev = checks(hold["V0"]).set_index(["output", "horizon"]).events
    fmt = tab.apply(lambda c: c.map(lambda x: f"{x:.2f}" + ("" if SC.PASS_LO <= x <= SC.PASS_HI else "*")))
    fmt.insert(0, "events", ev.astype(int))
    fmt.insert(1, "judged", np.where(ev >= SC.MIN_EVENTS, "yes", "too few"))
    w(fmt.to_string())
    w("main measure (judged checks): " + ", ".join(f"{r} {mal(hold[r]):.3f}" for r in RUNS))
    w("mean |log ratio| over all six checks, judged or not (informational): " + ", ".join(
        f"{r} {float(np.abs(np.log(checks(hold[r]).ratio)).mean()):.3f}" for r in RUNS))
    w("")
    w("By technology and size tercile, 3y (ratio, events):")
    for nm in ["D_COD_signers", "C_wd_postIA_signers"]:
        x = pd.concat({r: hold[r][(hold[r].output == nm) & (hold[r].horizon == "3y") & (hold[r].breakdown != "pooled")]
                       .set_index(["breakdown", "cell"]).ratio for r in RUNS}, axis=1).round(2)
        x.insert(0, "events", hold["V0"][(hold["V0"].output == nm) & (hold["V0"].horizon == "3y")
                                         & (hold["V0"].breakdown != "pooled")].set_index(["breakdown", "cell"]).events)
        w(f"-- {nm}")
        w(x.to_string())
    w("")
    for i, view in [(2, "recent"), (3, "14-origin")]:
        w("=" * 110)
        w(f"{i}. {view.upper()} VIEW")
        w("=" * 110)
        t = pd.concat({r: mal_by_letter(get(r, view)) for r in RUNS}, axis=1)
        t.loc["all (main measure)"] = [mal(get(r, view)) for r in RUNS]
        w("mean |log ratio| by output (judged checks):")
        w(t.round(3).to_string())
        w("passes / judged checks: " + ", ".join(f"{r} {passes(get(r, view))[0]}/{passes(get(r, view))[1]}" for r in RUNS))
        tf = too_few(get("V0", view))
        w("too few to judge: " + ("; ".join(f"{a.output} {a.horizon} ({int(a.events)} events)" for a in tf.itertuples()) or "none"))
        tab = pd.concat({r: checks(get(r, view)).set_index(["output", "horizon"]).ratio for r in RUNS}, axis=1)
        w("pooled ratios:")
        w(tab.round(2).to_string())
        w("")
    w("=" * 110)
    w("4. IMPROVEMENTS: lower main measure on the signer-cohort holdout AND 14-origin main measure up by <= 0.02")
    w("=" * 110)
    h0, f0 = mal(hold["V0"]), mal(get("V0", "14-origin"))
    good = []
    for r in RUNS[1:]:
        hr, fr = mal(hold[r]), mal(get(r, "14-origin"))
        ok = hr < h0 and fr - f0 <= 0.02
        if ok and r not in good:
            good.append(r)
        w(f"{r:4s}: holdout {hr:.3f} vs {h0:.3f} ({hr - h0:+.3f}); 14-origin {fr:.3f} vs {f0:.3f} ({fr - f0:+.3f}); "
          f"recent {mal(get(r, 'recent')):.3f} vs {mal(get('V0', 'recent')):.3f}  => {'IMPROVEMENT' if ok else 'no'}")
    best = min(good, key=lambda r: mal(hold[r])) if good else "V0"
    w(f"Best run: {best}" + (f" (= {v3_from})" if best == "V3" else ""))
    w("")
    w("=" * 110)
    w("5. C CHECK: post-IA withdrawal after signing (signers 2014-2022, observed + FERC IA dates, full follow-up)")
    w("=" * 110)
    by = by_year.copy()
    for c in ["wd1y", "wd2y", "wd3y"]:
        by[c] = (100 * by[c]).round(1)
    w("by signing year (%):")
    w(by.to_string())
    w("by technology and era, 1y / 2y / 3y (%; n in brackets):")
    tt = ((100 * by_tech[4]).round(0).astype("Int64").astype(str) + " / " + (100 * by_tech[8]).round(0).astype("Int64").astype(str)
          + " / " + (100 * by_tech[12]).round(0).astype("Int64").astype(str) + " (" + n_tech.fillna(0).astype(int).astype(str) + ")")
    w(tt.to_string())
    w("mix-adjusted test (post-IA model on signers through 2016, age + tech + size, applied to 2017-22 signers):")
    for h, x in ctest.items():
        w(f"  within {SC.YEARS[h]}: predicted {100 * x['pred']:.1f}%, observed {100 * x['obs']:.1f}%, observed/predicted {x['obs'] / x['pred']:.2f}")
    w(f"Era shift in post-IA withdrawal (observed/predicted outside 0.80-1.25 at 1y and 2y, same direction): "
      f"{'YES -> V3b run' if c_shift else 'no -> V3b not run'}")
    w("C under each change (pooled ratios, judged checks): see sections 1-3; C rows change only through competing risk")
    w("unless V3b runs. C holdout: " + ", ".join(
        f"{r} " + "/".join(f"{x:.2f}" for x in checks(hold[r]).query("output == 'C_wd_postIA_signers'").ratio) for r in RUNS))
    w("")
    w("=" * 110)
    w("6. FITTED ERA TERMS (post-IA model), odds ratio for 2017+ signers in the early quarters")
    w("=" * 110)
    for r in RUNS[1:]:
        if r == "V3":
            w(f"{r}: same fits as {v3_from}")
            continue
        out = []
        for k in ["holdout", "2025Q4"]:
            fi = logs[(r, k)]["ia"]
            if fi.get("extra"):
                col = fi["extra"][0]
                orr = np.exp(fi["params"].loc[col] / fi["scaler"][col][1])
                out.append(f"{k}: {col} OR withdraw {orr['withdraw']:.2f}, cod {orr['cod']:.2f}")
            elif "recal" in fi:
                out.append(f"{k}: " + "; ".join(f"{side} rows {v['rows']}, events {v['events']}, shifts by bin "
                                               f"(1, 2, 3-4, 5-8) {v.get('shifts', 'none')}" for side, v in fi['recal_info'].items()))
            else:
                out.append(f"{k}: no era term (no 2017+ early rows)")
        rec = []
        for O, fits in logs[(r, "recent")]:
            fi = fits["ia"]
            if fi.get("extra"):
                col = fi["extra"][0]
                rec.append(f"{O} cod OR {np.exp(fi['params'].loc[col, 'cod'] / fi['scaler'][col][1]):.2f}")
            elif "recal" in fi:
                rec.append(f"{O} cod shifts {fi['recal_info']['cod'].get('shifts', 'none')}")
        w(f"{r}: " + " | ".join(out))
        w(f"      recent origins: " + "; ".join(rec))
    w("")
    w("=" * 110)
    w(f"7. SUBGROUP FIX LIST, best run = {best}: cells with >= {SC.MIN_EVENTS} events outside 0.80-1.25")
    w("=" * 110)
    for view in VIEWS:
        Rb = get(best, view)
        org = "2021-22 signers" if view == "signer-holdout" else "pooled"
        fx = Rb[(Rb.origin == org) & (Rb.breakdown != "pooled") & (Rb.events >= SC.MIN_EVENTS)
                & ~Rb.ratio.between(SC.PASS_LO, SC.PASS_HI)]
        fx = fx.assign(dev=np.abs(np.log(fx.ratio))).sort_values(["output", "horizon_q", "dev"], ascending=[True, True, False])
        w(f"-- {view}: {len(fx)} cells")
        if len(fx):
            w(fx[["output", "horizon", "breakdown", "cell", "events", "pred", "obs", "ratio"]].round(3).to_string(index=False))
    w("")
    w("Notes:")
    w("- Era terms and recalibration apply to 2017+ signers only: holders by their own signing year; mass signing")
    w("  during a forecast gets the term whenever the fit has it (only fits with 2017+ early rows in training do).")
    w(f"- Recalibration: per-bin COD shift when the bin has >= {MIN_RECAL_EVENTS} COD events among 2017+ signers in")
    w("  training, else the pooled early-bin shift; none when the early 2017+ rows hold fewer than that.")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    (OUT / "scorecard_ticket4.txt").write_text(txt + "\n")
    print(txt)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for ax, nm, title in [(axes[0], "D_COD_signers", "COD after signing"),
                          (axes[1], "C_wd_postIA_signers", "Withdrawal after signing")]:
        c0 = curves["V0"][curves["V0"].output == nm]
        ax.plot(c0.t / 4, c0.obs, color="#222222", lw=2.2, label="observed (2021-22 signers)")
        ax.plot(c0.t / 4, c0.pred, color="#2a6f97", lw=1.6, ls=":", label="V0 baseline")
        if best != "V0":
            cb = curves[best][curves[best].output == nm]
            ax.plot(cb.t / 4, cb.pred, color="#c8553d", lw=1.6, ls="--", label=f"{best}" + (f" (= {v3_from})" if best == "V3" else ""))
        ax.set_title(f"Signer-cohort holdout: {title}", loc="left", fontsize=11)
        ax.set_xlabel("years after IA")
        ax.set_ylabel("cumulative probability")
        ax.set_ylim(bottom=0)
        ax.grid(alpha=.3)
        ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle(f"Trained through {HOLDOUT_TRAIN_END}; 2021-22 IA signers simulated from signing", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "scorecard_ticket4.png", dpi=150)
    print("figure written")


if __name__ == "__main__":
    main()

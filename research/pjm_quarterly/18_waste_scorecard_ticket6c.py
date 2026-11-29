"""Ticket 6c: hybrid and storage calibration (last change before locking).

Baseline V0 = Ticket 6 final model with post-IA on P1 (current panel), base_observed IA dates, historical
COD pace: in-studies TC1/TC2 group terms + wave-quarter dummies (fit only, 0 in forecasts), post-IA
production spec, 2005 start, long-run intercepts, ridge lambda 3 (16_waste_scorecard_ticket6.make_fit("V0")).

Technology groups are the model's (pjmq.features.TECH_MAP):
  Hybrid  = LBNL Solar+Battery, Wind+Battery, Solar+Wind+Battery
  Storage = LBNL Battery

Changes (each on its own; all extra columns standardized and ridge-penalized like the other extras)
  V1  tech x era: hybrid x (entry 2016+) and storage x (entry 2016+), every outcome, in-studies and post-IA.
  V2  tech x stage age, in-studies only: hybrid / storage x stage-age band 2-4 years (quarters 9-16) and
      4+ years (17+); 0-2 years (1-8) is the reference, already carried by the tech dummy.
  V3  rolling recalibration, hybrid and storage only: per stage and outcome, intercept shift d that matches
      predicted to observed counts on that technology's rows in the 12 quarters up to the origin (fit through
      the origin; data before the origin only), shrunk by events / (events + 20); added in the forecast.
  V4  best of V1/V2 + V3, only if both help (hybrid + storage measure, recent view).

Views: recent-origin (2022Q4-2024Q2, 1y/2y), 14-origin (2011Q4-2024Q4), leave-last-year-out (origin
2024Q4: fit through 2024Q4, predict 2025, 1y). Main measure: mean |ln(pred/obs)| over hybrid + storage
cells (A, B, D outputs, pooled origins) with >= 30 events. Guard rails: pooled main measure (all outputs)
+0.02 at most in every view; solar / wind / gas cells (A, B, D) not worse on average.

Outputs: outputs/scorecard_ticket6c.txt, .csv, .png
"""
import importlib
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T2 = importlib.import_module("12_waste_scorecard_ticket2")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
T5 = importlib.import_module("15_waste_scorecard_ticket5")
T6 = importlib.import_module("16_waste_scorecard_ticket6")
from pjmq.features import TECH_MAP, tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor, softmax_stay  # noqa: E402
from pjmq.model import STAGES, outcome_index, stage_rows  # noqa: E402
from pjmq.simulate import BIN_OF_AGE, TOP_AGE, _age_forward  # noqa: E402

T0 = time.time()
TRAIN_START, LAM = T6.TRAIN_START, T6.LAM
O24 = pd.Period("2024Q4", freq="Q")
TECHS = {"Hybrid": "hyb", "Storage": "sto"}
OTHER = ["Solar", "Wind", "Gas/fossil"]
ERA_COLS = ["hyb_2016", "sto_2016"]
AGE_COLS = ["hyb_age2_4", "hyb_age4p", "sto_age2_4", "sto_age4p"]
NEW_COLS = ERA_COLS + AGE_COLS
ABD = ("A_", "B_", "D_")
RECAL_Q, SHRINK = 12, 20
KS = {o: i for i, o in enumerate(STAGES["studies"]["names"])}
KI = {o: i for i, o in enumerate(STAGES["ia"]["names"])}
AGES = np.arange(1, TOP_AGE + 1)


def prepare(P0):
    P = T5.prepare(P0)
    tg = tech_group(P.type_clean)
    for t, s in TECHS.items():
        is_t = (tg == t).to_numpy()
        P[f"{s}_2016"] = (is_t & (P.q_year >= 2016)).astype(float)
        P[f"{s}_age2_4"] = (is_t & P.age_state.between(9, 16)).astype(float)
        P[f"{s}_age4p"] = (is_t & (P.age_state >= 17)).astype(float)
    return P


# --- fits -------------------------------------------------------------------------------------------------
def make_fit(kind="V0", log=None):
    """kind: V0, V1 (era), V2 (stage age), V3 (recal), or 'V1+V3' / 'V2+V3'."""
    parts = set(kind.split("+"))

    def fit(P, O, train_start):
        per = (train_start, str(O))
        rs, ri = stage_rows(P, "studies", per), stage_rows(P, "ia", per)
        ex_s = ["tc1", "tc2"] + T3.WAVE_COLS
        ex_i = []
        if "V1" in parts:
            ex_s, ex_i = ex_s + ERA_COLS, ex_i + ERA_COLS
        if "V2" in parts:
            ex_s = ex_s + AGE_COLS
        ex_s = [c for c in ex_s if rs[c].nunique() > 1]
        ex_i = [c for c in ex_i if ri[c].nunique() > 1]
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=ex_s),
                "ia": fit_stage_ridge(P, "ia", per, lam=LAM, extra=ex_i)}
        for st, f in fits.items():
            if not f.get("converged", True):
                raise RuntimeError(f"{kind} {st} fit did not converge at {O}")
        if "V3" in parts:
            lo = str(O - RECAL_Q + 1)
            for st, r in [("studies", rs), ("ia", ri)]:
                r = r[r.cal_q >= lo]
                tg = tech_group(r.type_clean)
                fits[st] = dict(fits[st])
                fits[st]["recal"], fits[st]["recal_info"] = {}, {}
                for t in TECHS:
                    rt = r[(tg == t).to_numpy()]
                    J = len(STAGES[st]["names"]) - 1
                    if len(rt) == 0:
                        fits[st]["recal"][t] = np.zeros(J)
                        continue
                    y = outcome_index(rt, st).to_numpy()
                    d, _ = intercept_shift(linear_predictor(fits[st], rt), y)
                    ev = np.array([(y == j + 1).sum() for j in range(J)])
                    wgt = ev / (ev + SHRINK)
                    fits[st]["recal"][t] = wgt * d
                    fits[st]["recal_info"][t] = dict(rows=len(rt), events=ev.tolist(), raw=d.tolist(), shift=(wgt * d).tolist())
        if log is not None:
            log.append((str(O), fits))
        return fits
    return fit


# --- simulator: sim_cal with per-age, per-profile eta terms ------------------------------------------------
def _age_terms(fit, profiles):
    """(n, TOP_AGE, J) contribution of the new columns + recalibration shift for each profile and stage age."""
    n, J = len(profiles), len(fit["params"].columns)
    adj = np.zeros((n, TOP_AGE, J))
    tg = tech_group(profiles.type_clean).to_numpy()
    qy = profiles.q_year.to_numpy()
    for t, s in TECHS.items():
        is_t = tg == t
        x = {f"{s}_2016": np.repeat((is_t & (qy >= 2016)).astype(float)[:, None], TOP_AGE, 1),
             f"{s}_age2_4": is_t[:, None] & ((AGES >= 9) & (AGES <= 16))[None, :],
             f"{s}_age4p": is_t[:, None] & (AGES >= 17)[None, :]}
        for c, v in x.items():
            if c in fit["extra"]:
                adj += v.astype(float)[:, :, None] * (fit["params"].loc[c].to_numpy() / fit["scaler"][c][1])[None, None, :]
        if "recal" in fit:
            adj[is_t] += fit["recal"][t][None, :]
    return adj


def values6c(rows, profiles, start_ord, horizon):
    v = T3.values3(rows, profiles, start_ord, horizon)
    for c in NEW_COLS:                         # carried per age by _age_terms, not per quarter
        v[c] = np.zeros((len(profiles), horizon))
    return v


def sim6c(profiles, rows, horizon, fits, shifts, start_ord):
    profiles = profiles.reset_index(drop=True)
    n = len(profiles)
    eta_s, eta_i = T2._eta_table(fits["studies"], profiles), T2._eta_table(fits["ia"], profiles)
    eta_s = eta_s[:, BIN_OF_AGE, :] + _age_terms(fits["studies"], profiles)
    eta_i = eta_i[:, BIN_OF_AGE, :] + _age_terms(fits["ia"], profiles)
    vals = values6c(rows, profiles, np.asarray(start_ord), horizon)
    off_s, off_i = T2._offsets(fits["studies"], vals, n, horizon), T2._offsets(fits["ia"], vals, n, horizon)
    start = profiles["quarters_in_stage"].to_numpy(int)
    state = np.clip(start, 1, TOP_AGE) - 1
    in_s = (profiles["stage"] == "studies").to_numpy()
    S, I = np.zeros((n, TOP_AGE)), np.zeros((n, TOP_AGE))
    S[np.arange(n)[in_s], state[in_s]] = 1.0
    I[np.arange(n)[~in_s], state[~in_s]] = 1.0
    cols = {c: np.empty((n, horizon)) for c in ["p_ia", "p_withdraw", "p_cod", "p_withdraw_studies", "p_withdraw_ia"]}

    def probs(eta, shift, off):
        e = eta + shift + off[:, None, :]
        nn, a, j = e.shape
        return softmax_stay(e.reshape(nn * a, j)).reshape(nn, a, j + 1)

    for q in range(horizon):
        Ps, Pi = probs(eta_s, shifts["studies"], off_s[:, q]), probs(eta_i, shifts["ia"], off_i[:, q])
        wd_s = (S * Ps[:, :, KS["withdraw"]]).sum(1)
        ia = (S * Ps[:, :, KS["ia"]]).sum(1)
        cod_s = (S * Ps[:, :, KS["cod"]]).sum(1)
        wd_i = (I * Pi[:, :, KI["withdraw"]]).sum(1)
        cod_i = (I * Pi[:, :, KI["cod"]]).sum(1)
        I = _age_forward(I * Pi[:, :, KI["stay"]])
        I[:, 0] += ia
        S = _age_forward(S * Ps[:, :, KS["stay"]])
        cols["p_ia"][:, q], cols["p_withdraw"][:, q], cols["p_cod"][:, q] = ia, wd_s + wd_i, cod_s + cod_i
        cols["p_withdraw_studies"][:, q], cols["p_withdraw_ia"][:, q] = wd_s, wd_i
    return pd.DataFrame({c: v.ravel() for c, v in cols.items()})


def check_sim(P):
    """V0 through sim6c == T2.sim_cal."""
    from pjmq import simulate
    fits = make_fit("V0")(P, O24, TRAIN_START)
    act = simulate.active_after(P, str(O24)).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    st = np.full(len(prof), O24.ordinal + 1)
    a = T2.sim_cal(prof, act, 8, fits, T6.ZERO, st, values_fn=T3.values3)
    b = sim6c(prof, act, 8, fits, T6.ZERO, st)
    assert np.allclose(a.to_numpy(), b.to_numpy(), atol=1e-12)


# --- scoring --------------------------------------------------------------------------------------------
def tech_cells(R, techs):
    g = R[(R.breakdown == "tech") & (R.origin == "pooled") & R.cell.isin(techs) & R.output.str.startswith(ABD)]
    return g.assign(ratio=g.pred / g.obs)


def measure(R, techs):
    g = tech_cells(R, techs)
    g = g[(g.events >= SC.MIN_EVENTS) & (g.obs > 0)]
    return float(np.abs(np.log(g.ratio)).mean()) if len(g) else np.nan


def stores_frame(store):
    D = pd.concat(store["d"], ignore_index=True)
    DS = pd.concat(store["ds"], ignore_index=True)
    CUM = {k: np.cumsum(np.vstack(v), axis=1) for k, v in store["inc"].items() if v}
    for d in (D, DS):
        d["cohort3"] = pd.cut(d.q_year, [-np.inf, 2015, 2020, np.inf], labels=["pre-2016", "2016-20", "2021+"]).astype(str)
        d["stage_at_origin"] = d.stage.map({"studies": "in studies", "ia": "holds IA"})
        d["size"] = pd.cut(d.mw, [-np.inf, 20, 100, np.inf], labels=["<=20 MW", "20-100 MW", ">100 MW"]).astype(str)
    return D, DS, CUM


def sub_table(store, outputs, hs, by):
    D, DS, CUM = stores_frame(store)
    rows = []
    for name in outputs:
        pop = SC.OUTPUTS[name][0]
        signer = pop == "signers"
        base = DS if signer else D
        m = SC.population(base, pop).to_numpy() & base.tech.isin(TECHS).to_numpy()
        dd, cc = base[m].reset_index(drop=True), CUM[name][m]
        for h in hs:
            for key, idx in dd.groupby(["tech", by]).groups.items():
                idx = np.asarray(idx)
                r = SC.score_cell(dd.loc[idx], cc[idx], name, h, not signer)
                if r is None:
                    continue
                rows.append(dict(tech=key[0], **{by: key[1]}, output=name, horizon=SC.YEARS[h], projects=r["n"],
                                 events=r["events"], pred=r["pred"], obs=r["obs"],
                                 ratio=r["pred"] / r["obs"] if r["obs"] > 0 else np.nan))
    return pd.DataFrame(rows)


def curves_by_tech(store, outputs, H):
    D, DS, CUM = stores_frame(store)
    rows = []
    for name in outputs:
        pop = SC.OUTPUTS[name][0]
        m0 = SC.population(D, pop).to_numpy()
        for t in TECHS:
            m = m0 & (D.tech == t).to_numpy()
            dd, cc = D[m].reset_index(drop=True), CUM[name][m]
            for h in range(1, H + 1):
                r = SC.score_cell(dd, cc, name, h, True)
                if r:
                    rows.append(dict(output=name, tech=t, t=h, pred=r["pred"], obs=r["obs"]))
    return pd.DataFrame(rows)


VIEWS = {"recent": (T3.RECENT, T3.RECENT_OUT, (4, 8)), "14-origin": (SC.ORIGINS, SC.OUTPUTS, (8, 12)),
         "leave-last-year-out": ([O24], {k: (p, [4], l) for k, (p, _, l) in SC.OUTPUTS.items()}, (4,))}


def run(P, pr, kind):
    res, stores, logs = {}, {}, {}
    for view, (origins, outs, auc_hs) in VIEWS.items():
        print(f"== {kind} {view} ({time.time() - T0:.0f}s)", flush=True)
        lg = []
        per_env = SC.collect(P, pr, origins, env_names=("long-run",), train_start=TRAIN_START,
                             fit_fn=make_fit(kind, log=lg), sim_fn=sim6c)
        res[view] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
        stores[view], logs[view] = per_env["long-run"], lg
    return res, stores, logs


def summary(res):
    out = {}
    for view, R in res.items():
        R = R[0]
        out[(view, "hybrid+storage")] = measure(R, list(TECHS))
        out[(view, "hybrid")] = measure(R, ["Hybrid"])
        out[(view, "storage")] = measure(R, ["Storage"])
        out[(view, "pooled (all outputs)")] = T5.mal(R)
        out[(view, "solar+wind+gas")] = measure(R, OTHER)
        for t in OTHER:
            out[(view, t)] = measure(R, [t])
    return pd.Series(out)


def main():
    P0, pr = SC.load_panel()
    P = prepare(P0)
    check_sim(P)
    print(f"checks passed ({time.time() - T0:.0f}s)", flush=True)
    L = []
    w = L.append
    csv = []
    w("TICKET 6c SCORECARD: hybrid and storage calibration")
    w("Baseline V0 = Ticket 6 final model, post-IA on P1, base_observed IA dates, historical COD pace.")
    hyb = sorted(k for k, v in TECH_MAP.items() if v == "Hybrid")
    sto = sorted(k for k, v in TECH_MAP.items() if v == "Storage")
    w(f"Technology groups (pjmq.features.TECH_MAP): Hybrid = {', '.join(hyb)}; Storage = {', '.join(sto)}.")
    kept = pr[pr.drop_reason.isna()]
    tg = tech_group(kept.type_clean)
    act = kept[kept.final_event == "censored"]
    tga = tech_group(act.type_clean)
    w(f"Share of projects active at 2025Q4: hybrid {(tga == 'Hybrid').mean():.0%} ({int((tga == 'Hybrid').sum())}), "
      f"storage {(tga == 'Storage').mean():.0%} ({int((tga == 'Storage').sum())}) of {len(act)}; "
      f"all-time hybrid {int((tg == 'Hybrid').sum())}, storage {int((tg == 'Storage').sum())} of {len(kept)}.")
    w("Measure: mean |ln(pred/obs)| over hybrid + storage cells (A, B, D outputs; pooled origins) with >= 30 events.")
    w("")

    RES, STO, LOG = {}, {}, {}
    RES["V0"], STO["V0"], LOG["V0"] = run(P, pr, "V0")

    # --- Step 0 ---
    w("=" * 110)
    w("STEP 0. WHERE IS IT OFF (baseline V0)")
    w("=" * 110)
    cells = []
    for view in VIEWS:
        g = tech_cells(RES["V0"][view][0], list(TECHS))
        cells.append(g.assign(view=view))
    C0 = pd.concat(cells)
    C0["c"] = C0.apply(lambda x: f"{x.ratio:.2f} ({int(x.events)})" + ("" if x.events >= SC.MIN_EVENTS else " *"), axis=1)
    w("Hybrid and storage cells: ratio pred/obs (events); * = fewer than 30 events")
    w(C0.pivot_table(index=["cell", "output", "horizon_q", "horizon"], columns="view", values="c", aggfunc="first")
      .droplevel("horizon_q").to_string())
    w("")
    sub_outs = ["A_IA", "B_wd_preIA", "D_COD_all"]
    TB = {}
    for by, label in [("cohort3", "entry cohort"), ("stage_at_origin", "stage at origin"), ("size", "size")]:
        T = sub_table(STO["V0"]["14-origin"], sub_outs if by != "stage_at_origin" else ["D_COD_all", "C_wd_postIA_holders"],
                      [8], by)
        if by == "stage_at_origin":
            T = T[T.output == "D_COD_all"]
        TB[by] = T
        T["cell"] = T.apply(lambda x: f"{x.pred:.3f}/{x.obs:.3f} = {x.ratio:.2f} ({x.events}/{x.projects})", axis=1)
        w(f"By {label}, 14-origin view, 2-year horizon: pred/obs = ratio (events/projects)")
        w(T.pivot_table(index=["tech", by], columns="output", values="cell", aggfunc="first").to_string())
        csv.append(T.assign(run="V0", view="14-origin step0 " + by))
        w("")
    T = sub_table(STO["V0"]["recent"], sub_outs, [4], "cohort3")
    T["cell"] = T.apply(lambda x: f"{x.ratio:.2f} ({x.events}/{x.projects})", axis=1)
    w("By entry cohort, recent view, 1-year horizon: ratio (events/projects)")
    w(T.pivot_table(index=["tech", "cohort3"], columns="output", values="cell", aggfunc="first").to_string())
    csv.append(T.assign(run="V0", view="recent step0 cohort3"))
    w("")
    def c0(tech, out, hz, view):
        x = C0[(C0.cell == tech) & (C0.output == out) & (C0.horizon == hz) & (C0.view == view)]
        return f"{x.ratio.iloc[0]:.2f}" if len(x) else "n/a"

    def tb(by, tech, lvl, out):
        x = TB[by][(TB[by].tech == tech) & (TB[by][by] == lvl) & (TB[by].output == out)]
        return f"{x.ratio.iloc[0]:.2f} ({x.events.iloc[0]} ev)" if len(x) and x.events.iloc[0] > 0 else "no events"

    R0 = {v: RES["V0"][v][0] for v in VIEWS}

    def pooled(out, hz, view):
        x = T5.checks(R0[view]).query("output == @out and horizon == @hz")
        return f"{x.ratio.iloc[0]:.2f}" if len(x) else "n/a"
    w("PATTERN (plain words)")
    w(f"- Hybrid IA (A): over-predicted historically (14-origin {c0('Hybrid', 'A_IA', '1y', '14-origin')}-"
      f"{c0('Hybrid', 'A_IA', '3y', '14-origin')} at 1-3y) but about right in the recent view "
      f"({c0('Hybrid', 'A_IA', '1y', 'recent')}, {c0('Hybrid', 'A_IA', '2y', 'recent')}). All hybrid IA events come from the")
    w(f"  2016-20 cohort ({tb('cohort3', 'Hybrid', '2016-20', 'A_IA')} at 2y); the miss is across sizes "
      f"(<=20 MW {tb('size', 'Hybrid', '<=20 MW', 'A_IA')}, >100 MW {tb('size', 'Hybrid', '>100 MW', 'A_IA')}).")
    w("  -> a historical-level problem for 2016-20 hybrids that the recent origins no longer show; no single era,")
    w("     stage or size split explains it.")
    w(f"- Storage IA (A): fine historically ({c0('Storage', 'A_IA', '2y', '14-origin')} at 2y) but under-predicted in the "
      f"recent view ({c0('Storage', 'A_IA', '1y', 'recent')}, {c0('Storage', 'A_IA', '2y', 'recent')}). The pooled 14-origin")
    w(f"  figure averages two eras: pre-2016 storage {tb('cohort3', 'Storage', 'pre-2016', 'A_IA')} vs 2016-20 "
      f"{tb('cohort3', 'Storage', '2016-20', 'A_IA')}; by size <=20 MW {tb('size', 'Storage', '<=20 MW', 'A_IA')} vs >100 MW "
      f"{tb('size', 'Storage', '>100 MW', 'A_IA')}.")
    w("  -> an era effect, and era and size coincide: early storage was small (frequency-regulation batteries) and")
    w("     moved fast; recent storage is large and is signing faster than the pooled history implies.")
    w(f"- Storage COD (D): over-predicted ({c0('Storage', 'D_COD_all', '1y', '14-origin')}-"
      f"{c0('Storage', 'D_COD_all', '5y', '14-origin')} 14-origin), in both stages (in studies "
      f"{tb('stage_at_origin', 'Storage', 'in studies', 'D_COD_all')}, holds IA {tb('stage_at_origin', 'Storage', 'holds IA', 'D_COD_all')})")
    w(f"  and both judged cohorts (pre-2016 {tb('cohort3', 'Storage', 'pre-2016', 'D_COD_all')}, 2016-20 "
      f"{tb('cohort3', 'Storage', '2016-20', 'D_COD_all')}). -> a level effect, not era or stage. Hybrid COD has too few")
    w("  events to judge anywhere.")
    w(f"- Withdrawal before IA (B): hybrid and storage are under-predicted in every view, but so is everyone in the recent")
    w(f"  view (pooled {pooled('B_wd_preIA', '1y', 'recent')} at 1y: the deadline waves). The technology-specific part is the")
    w(f"  14-origin gap: hybrid {c0('Hybrid', 'B_wd_preIA', '2y', '14-origin')} and storage {c0('Storage', 'B_wd_preIA', '2y', '14-origin')} "
      f"vs pooled {pooled('B_wd_preIA', '2y', '14-origin')} at 2y.")
    w("")

    # --- runs ---
    for kind in ["V1", "V2", "V3"]:
        RES[kind], STO[kind], LOG[kind] = run(P, pr, kind)
    S = pd.DataFrame({k: summary(r) for k, r in RES.items()})
    base = S["V0"]

    def helps(k):
        return S.loc[("recent", "hybrid+storage"), k] < base[("recent", "hybrid+storage")]
    best12 = min(["V1", "V2"], key=lambda k: S.loc[("recent", "hybrid+storage"), k])
    v4 = None
    if helps(best12) and helps("V3"):
        v4 = f"{best12}+V3"
        RES["V4"], STO["V4"], LOG["V4"] = run(P, pr, v4)
        S["V4"] = summary(RES["V4"])

    def guard(k):
        ok_pool = all(S.loc[(v, "pooled (all outputs)"), k] - base[(v, "pooled (all outputs)")] <= 0.02 + 1e-12 for v in VIEWS)
        ok_oth = all(S.loc[(v, "solar+wind+gas"), k] <= base[(v, "solar+wind+gas")] + 1e-9 for v in VIEWS)
        return ok_pool, ok_oth

    w("=" * 110)
    w("RUNS: mean |log ratio| per view (hybrid+storage = main measure; pooled and solar/wind/gas = guard rails)")
    w("=" * 110)
    w(S.round(3).to_string())
    w("")
    rows = []
    for k in S.columns:
        gp, go = guard(k)
        rows.append(dict(run=k, recent=S.loc[("recent", "hybrid+storage"), k],
                         llyo=S.loc[("leave-last-year-out", "hybrid+storage"), k],
                         llyo_ok=S.loc[("leave-last-year-out", "hybrid+storage"), k] <= base[("leave-last-year-out", "hybrid+storage")] + 1e-9,
                         pooled_guard=gp, other_tech_guard=go))
    G = pd.DataFrame(rows).set_index("run")
    G["qualifies"] = (G.index != "V0") & G.llyo_ok & G.pooled_guard & G.other_tech_guard & (G.recent < G.loc["V0", "recent"])
    w(G.round(3).to_string())
    if v4:
        w(f"V4 = {v4} (V3 and {best12} both lowered the recent-view measure).")
    else:
        w(f"V4 not run: {'V3' if not helps('V3') else best12} did not lower the recent-view hybrid+storage measure.")
    for k in ["V3"] + (["V4"] if v4 else []):
        info = LOG[k]["leave-last-year-out"][-1][1]
        w(f"{k} recalibration at 2024Q4 (shrunk log-odds shift per outcome, events in 12 quarters):")
        for st in ("studies", "ia"):
            for t, x in info[st].get("recal_info", {}).items():
                names = STAGES[st]["names"][1:]
                w(f"   {st:8s} {t:8s}: " + ", ".join(f"{n} {s:+.2f} ({e})" for n, s, e in zip(names, x["shift"], x["events"])))
    w("")

    q = G[G.qualifies]
    chosen = q.recent.idxmin() if len(q) else "V0"
    w("=" * 110)
    w("DECISION")
    w("=" * 110)
    if chosen != "V0":
        w(f"Chosen: {chosen} ({'V4 = ' + v4 if chosen == 'V4' else chosen}): lowest recent-view hybrid+storage measure "
          f"({G.loc[chosen, 'recent']:.3f} vs V0 {G.loc['V0', 'recent']:.3f}), leave-last-year-out "
          f"{G.loc[chosen, 'llyo']:.3f} vs {G.loc['V0', 'llyo']:.3f}, guard rails pass.")
    else:
        w("No run qualifies (lower recent-view measure + no worse leave-last-year-out + both guard rails). Keep V0.")
    for k in [c for c in G.index if c != "V0"]:
        why = []
        if not G.loc[k, "recent"] < G.loc["V0", "recent"]:
            why.append("recent measure not lower")
        if not G.loc[k, "llyo_ok"]:
            why.append(f"leave-last-year-out worse ({G.loc[k, 'llyo']:.3f} vs {G.loc['V0', 'llyo']:.3f})")
        if not G.loc[k, "pooled_guard"]:
            why.append("pooled measure up > 0.02")
        if not G.loc[k, "other_tech_guard"]:
            why.append("solar/wind/gas worse in " + ", ".join(
                f"{v} ({S.loc[(v, 'solar+wind+gas'), k]:.3f} vs {base[(v, 'solar+wind+gas')]:.3f})"
                for v in VIEWS if S.loc[(v, 'solar+wind+gas'), k] > base[(v, 'solar+wind+gas')] + 1e-9))
        nm = f"V4 ({v4})" if k == "V4" else k
        w(f"  {nm}: recent {G.loc[k, 'recent']:.3f}" + ("; fails: " + "; ".join(why) if why else "; qualifies"))
    if chosen == "V0":
        w("  Where the gains are: " + "; ".join(
            f"{k} hybrid {S.loc[('recent', 'hybrid'), k]:.3f} / storage {S.loc[('recent', 'storage'), k]:.3f}"
            for k in S.columns) + " (recent view).")
        w("  -> Keep V0. The tool shows a warning for hybrid and storage projects covering the cells listed under the")
        w("     verdict table (judged and failing for hybrid or storage in any view).")
    w("")

    # --- final verdict table ---
    final = []
    for view in ("recent", "14-origin", "leave-last-year-out"):
        R = RES[chosen][view][0]
        g = R[(R.origin == "pooled") & ((R.breakdown == "pooled") | ((R.breakdown == "tech") & R.cell.isin(TECHS)))]
        for x in g.itertuples():
            final.append(dict(view=view, group="all techs" if x.breakdown == "pooled" else x.cell, output=x.output,
                              hq=x.horizon_q, horizon=x.horizon, ratio=x.pred / x.obs if x.obs > 0 else np.nan,
                              events=int(x.events), status=T5.status(x.events, x.pred / x.obs if x.obs > 0 else np.nan)))
    F = pd.DataFrame(final)
    F = F[~F.output.str.startswith("C_")]
    F["cell"] = F.apply(lambda x: f"{x.ratio:.2f} ({x.events}) {x.status}", axis=1)
    w("=" * 110)
    w(f"FINAL VERDICT TABLE ({chosen}): A, B, D x horizon; all techs pooled, hybrid, storage (C uses observed rates)")
    w("=" * 110)
    w(F.pivot_table(index=["output", "hq", "horizon"], columns=["view", "group"], values="cell", aggfunc="first")
      .sort_index().droplevel("hq").to_string())
    w("")
    if chosen == "V0":
        warn = F[F.group.isin(TECHS) & (F.status == "fail")]
        w("Cells the hybrid/storage warning should cover (judged and failing, any view):")
        w(warn[["group", "output", "horizon", "view", "ratio", "events"]].sort_values(["group", "output", "horizon"])
          .round(2).to_string(index=False))
        w("")
    w("FINAL MODEL SPEC (for Ticket 7)")
    extra = {"V0": "", "V1": " + hybrid/storage x entry-2016+ terms (both stages)",
             "V2": " + hybrid/storage x stage-age band terms (in studies)",
             "V3": " + rolling hybrid/storage intercept recalibration (12 quarters, shrink events/(events+20))",
             "V4": f" + {v4}" if v4 else ""}[chosen]
    w(f"  in-studies : production ridge MNL (lambda {LAM}) + TC1/TC2 group terms + per-group wave-quarter dummies (fit")
    w(f"               only, 0 in forecasts){extra if chosen in ('V1', 'V2', 'V3', 'V4') else ''}; trained {TRAIN_START}-2025Q4.")
    w(f"  post-IA    : production ridge MNL (lambda {LAM}), no wave dummies, no recalibration"
      f"{' + hybrid/storage x entry-2016+ terms' if chosen == 'V1' or (v4 and 'V1' in v4 and chosen == 'V4') else ''}"
      f"{' + rolling hybrid/storage recalibration' if chosen in ('V3',) or (chosen == 'V4') else ''}; trained {TRAIN_START}-2025Q4.")
    w("  panel      : current panel P1 (LBNL through 2025Q4 + FERC IA repair) for both stages.")
    w("  IA dates   : base_observed.")
    w("  scenario   : long-run intercepts; historical post-IA COD pace (default, no alternative from Ticket 6).")
    w("  output C   : observed post-IA withdrawal rates for 2021+ signers by technology (Ticket 6 C-fallback table).")
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")

    # csv
    for k in RES:
        for view in VIEWS:
            csv.append(RES[k][view][5].assign(run=k, view=view, panel="P1", scenario="historical", ia_variant="base_observed"))
    csv.append(S.stack().rename("mean_abs_log_ratio").reset_index().rename(columns={"level_0": "view", "level_1": "measure",
                                                                                     "level_2": "run"}).assign(breakdown="runs table"))
    Cc = pd.concat(csv, ignore_index=True)
    lead = ["run", "view", "panel", "scenario", "ia_variant"]
    Cc = Cc[[c for c in lead if c in Cc.columns] + [c for c in Cc.columns if c not in lead]]
    Cc.to_csv(OUT / "scorecard_ticket6c.csv", index=False, float_format="%.5g")
    best_alt = G.drop("V0").recent.idxmin()
    txt = "\n".join(L)
    (OUT / "scorecard_ticket6c.txt").write_text(txt + "\n")
    print(txt)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    outs = ["A_IA", "B_wd_preIA", "D_COD_all"]
    cmp_run = chosen if chosen != "V0" else best_alt
    cv = {k: curves_by_tech(STO[k]["recent"], outs, 8) for k in ("V0", cmp_run)}
    fig, axes = plt.subplots(2, 3, figsize=(11, 6.2), sharex=True)
    for i, t in enumerate(TECHS):
        for j, o in enumerate(outs):
            ax = axes[i, j]
            b = cv["V0"][(cv["V0"].tech == t) & (cv["V0"].output == o)]
            c = cv[cmp_run][(cv[cmp_run].tech == t) & (cv[cmp_run].output == o)]
            ax.plot(b.t / 4, b.obs, color="#222222", lw=2.2, label="observed (AJ)")
            ax.plot(b.t / 4, b.pred, color="#2a6f97", lw=1.8, ls=":", label="V0 baseline")
            ax.plot(c.t / 4, c.pred, color="#c8553d", lw=1.8, ls="--",
                    label=f"{cmp_run} {'(chosen)' if cmp_run == chosen else '(best alternative, not adopted)'}")
            ax.set_title(f"{t}: {o}", loc="left", fontsize=9)
            ax.grid(alpha=.3)
            ax.set_ylim(bottom=0)
            if i == 1:
                ax.set_xlabel("years after origin")
    axes[0, 0].set_ylabel("cumulative probability")
    axes[1, 0].set_ylabel("cumulative probability")
    axes[0, 0].legend(frameon=False, fontsize=7, loc="upper left")
    fig.suptitle("Recent-origin view (2022Q4-2024Q2), hybrid and storage: predicted vs observed", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "scorecard_ticket6c.png", dpi=150)
    print("figure written")


if __name__ == "__main__":
    main()

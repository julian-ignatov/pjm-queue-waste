"""Ticket 5: post-IA COD recalibrated to 2021+ signers, wave dummies on post-IA withdrawal, final scorecard.

Baseline V0 = Ticket 3 V2 (in-studies TC groups + wave dummies, 0 in forecasts; 2005 start; long-run
intercepts). The Ticket 4 era terms are dropped.

Change 1 (V1a <= 8 quarters since IA, V1b <= 12)  Ticket 4 V2 method on 2021+ signers: each early
    stage-age bin's COD intercept is re-estimated on 2021+ signers' rows in the training window, all
    other coefficients fixed. >= 5 COD events per bin, else the pooled shift of the early bins; no shift
    when the early 2021+ rows hold fewer than 5 COD events. Applied to 2021+ signers (holders by their
    signing year; mass that signs during a forecast). Scenario flag on the simulator:
        scenario="recent"      recent pace: the shifts are applied
        scenario="historical"  historical pace: same fit, shifts ignored (pre-2021 behaviour)
Change 2 (V2)  Post-IA model: the Ticket 3 per-group wave-quarter dummies on the withdrawal equation
    only (COD coefficients held at 0). Fit only; 0 in forecasts.
V3 = V2 + best of V1a/V1b (leave-last-year-out, tie-break on the recent view).

Validation
  a) leave-last-year-out: fit through 2024Q4, recalibrate on 2021-2023 signers; predict 2025 for IA
     holders at 2024Q4 and for the 2021-2023 signers among them; COD and withdrawal counts vs actual.
  b) recent-origin view, c) 14-origin view (07 scorecard), both scenarios.
  d) in-sample fit check for 2021+ signers (fit through 2025Q4): not validation.

Outputs: outputs/scorecard_ticket5.txt, .csv, .png
"""
import importlib
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T2 = importlib.import_module("12_waste_scorecard_ticket2")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
T4 = importlib.import_module("14_waste_scorecard_ticket4")
from pjmq import final_model, simulate  # noqa: E402
from pjmq.features import AGE_BINS, tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge, linear_predictor  # noqa: E402
from pjmq.model import STAGES, outcome_index, stage_rows  # noqa: E402

T0 = time.time()
TRAIN_START = "2005Q1"
LAM = final_model.LAM
END = SC.END
RECENT_FROM = 2021
MIN_EV = 5
BIN_HI = T4.BIN_HI
J_WD, J_COD = T4.J_WD, T4.J_COD
LLYO = pd.Period("2024Q4", freq="Q")
BIN_LABELS = [b[0] for b in AGE_BINS]


def prepare(P0):
    P = T3.prepare(P0)
    q = pd.PeriodIndex(P.cal_q, freq="Q").asi8
    P["sign_year"] = np.where(P.stage == "ia",
                              pd.PeriodIndex.from_ordinals(q - P.age_state.to_numpy(), freq="Q").year, 0)
    return P


# --- Change 1: recalibration on recent signers -----------------------------------------------------
def recal_cod(fit, P, per, K, years):
    r = stage_rows(P, "ia", per)
    m = (r.sign_year >= years[0]) & (r.age_state <= K)
    if years[1] is not None:
        m &= r.sign_year <= years[1]
    r = r[m]
    y = outcome_index(r, "ia").to_numpy() if len(r) else np.array([])
    k = J_COD + 1
    delta = np.zeros(len(AGE_BINS))
    tot = int((y == k).sum())
    info = {"rows": len(r), "events": tot, "bins": {}}
    if tot < MIN_EV:
        return delta, info
    eta = linear_predictor(fit, r)
    pooled = T4._shift_1d(eta, J_COD, tot)
    bins = np.digitize(r.age_state.to_numpy(), [lo for _, lo, _ in AGE_BINS]) - 1
    for b in range(len(AGE_BINS)):
        if BIN_HI[b] > K:
            continue
        mb = bins == b
        ev = int((y[mb] == k).sum())
        delta[b] = T4._shift_1d(eta[mb], J_COD, ev) if ev >= MIN_EV else pooled
        info["bins"][BIN_LABELS[b]] = dict(rows=int(mb.sum()), events=ev, shift=delta[b],
                                           source="own bin" if ev >= MIN_EV else "pooled")
    return delta, info


# --- Change 2: wave dummies on post-IA withdrawal -------------------------------------------------
def fit_ia(P, per, ia_waves):
    if not ia_waves:
        return fit_stage_ridge(P, "ia", per, lam=LAM)
    r = stage_rows(P, "ia", per)
    ex = [c for c in T3.WAVE_COLS if r[c].nunique() > 1]
    if not ex:
        return fit_stage_ridge(P, "ia", per, lam=LAM)
    fit = fit_stage_ridge(P, "ia", per, lam=LAM, extra=ex)
    X = T4.design_matrix(fit, r)
    B0 = fit["params"].to_numpy().copy()
    free = np.ones_like(B0, bool)
    for c in ex:
        i = list(X.columns).index(c)
        B0[i, J_COD] = 0.0
        free[i, J_COD] = False
    B, conv = T4.ridge_fixed(outcome_index(r, "ia").to_numpy(), X.to_numpy(), LAM, B0, free)
    if not conv:
        raise RuntimeError(f"post-IA wave fit did not converge ({per})")
    out = dict(fit)
    out["params"] = pd.DataFrame(B, index=fit["params"].index, columns=fit["params"].columns)
    return out


def make_fit(K=None, ia_waves=False, years=(RECENT_FROM, None), log=None):
    def fit(P, O, train_start):
        per = (train_start, str(O))
        rs = stage_rows(P, "studies", per)
        ex_s = [c for c in ["tc1", "tc2"] + T3.WAVE_COLS if rs[c].nunique() > 1]
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=ex_s),
                "ia": fit_ia(P, per, ia_waves)}
        if K:
            fits["ia"] = dict(fits["ia"])
            fits["ia"]["recal_cod"], fits["ia"]["recal_info"] = recal_cod(fits["ia"], P, per, K, years)
        for st, f in fits.items():
            if not f.get("converged", True):
                raise RuntimeError(f"{st} fit did not converge at {O}")
        if log is not None:
            log.append((str(O), fits))
        return fits
    return fit


# --- simulator with the scenario flag -------------------------------------------------------------
def recent_signer(profiles, start_ord):
    holder = (profiles.stage == "ia").to_numpy()
    sy = pd.PeriodIndex.from_ordinals(np.asarray(start_ord) - profiles.quarters_in_stage.to_numpy(int),
                                      freq="Q").year.to_numpy()
    return np.where(holder, (sy >= RECENT_FROM).astype(float), 1.0)


def make_sim(scenario="recent"):
    """Simulator for a scenario: 'recent' applies the 2021+ COD recalibration, 'historical' ignores it."""
    if scenario not in ("recent", "historical"):
        raise ValueError(scenario)

    def eta_adj(fit, profiles, rows, start_ord):
        adj = np.zeros((len(profiles), len(AGE_BINS), len(fit["params"].columns)))
        if scenario == "recent" and fit["stage"] == "ia" and "recal_cod" in fit:
            adj[:, :, J_COD] += recent_signer(profiles, start_ord)[:, None] * fit["recal_cod"][None, :]
        return adj

    def sim(prof, rows, horizon, fits, shifts, start_ord):
        return T2.sim_cal(prof, rows, horizon, fits, shifts, start_ord, values_fn=T3.values3, eta_adj=eta_adj)
    return sim


ZERO = {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in STAGES}


# --- (a) leave-last-year-out ------------------------------------------------------------------------
def llyo(P, pr, K, ia_waves):
    fits = make_fit(K=K, ia_waves=ia_waves, years=(RECENT_FROM, 2023))(P, LLYO, TRAIN_START)
    act = simulate.active_after(P, str(LLYO)).reset_index(drop=True)
    act = act[act.stage == "ia"].reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    start = np.full(len(prof), LLYO.ordinal + 1)
    sy = pd.PeriodIndex.from_ordinals(start - prof.quarters_in_stage.to_numpy(int), freq="Q").year.to_numpy()
    p = pr.loc[act.project_key]
    in25 = np.array([(q.year == 2025) if f != "censored" else False for q, f in zip(p.end_q, p.final_event)])
    obs = {"cod": in25 & (p.final_event == "cod").to_numpy(), "withdraw": in25 & (p.final_event == "withdrawn").to_numpy()}
    rows = []
    for scen in (["recent", "historical"] if K else ["historical"]):
        sim = make_sim(scen)(prof, act, 4, fits, ZERO, start)
        n = len(prof)
        pred = {"cod": sim.p_cod.to_numpy().reshape(n, 4).sum(1), "withdraw": sim.p_withdraw.to_numpy().reshape(n, 4).sum(1)}
        for grp_name, m in [("all IA holders at 2024Q4", np.ones(n, bool)), ("2021-2023 signers", (sy >= 2021) & (sy <= 2023))]:
            for out in ("cod", "withdraw"):
                ev = int(obs[out][m].sum())
                pr_ = float(pred[out][m].sum())
                rows.append(dict(scenario=scen, group=grp_name, outcome=out, n=int(m.sum()), pred=pr_, events=ev,
                                 ratio=pr_ / ev if ev else np.nan, flag="" if ev >= SC.MIN_EVENTS else "too few to judge"))
    return pd.DataFrame(rows), fits


# --- (d) in-sample fit check -----------------------------------------------------------------------
def insample(P, pr, K, ia_waves, H=12):
    fits = make_fit(K=K, ia_waves=ia_waves)(P, END, TRAIN_START)
    s = pr[pr.drop_reason.isna() & pr.ia_q_panel.notna()].copy().reset_index()
    s = s[s.ia_q_panel.dt.year.between(RECENT_FROM, 2024)]
    sr = P[(P.outcome == 2) & P.project_key.isin(s.project_key)].drop_duplicates("project_key")
    sr = sr.set_index("project_key").loc[s.project_key].reset_index()
    sign = np.array([q.ordinal for q in s.ia_q_panel])
    ex = np.array([q.ordinal if f != "censored" else np.nan for q, f in zip(s.end_q, s.final_event)], float)
    d = pd.DataFrame({"final": s.final_event.to_numpy(), "fu": END.ordinal - sign, "exit_from_ia": ex - sign,
                      "sign_year": s.ia_q_panel.dt.year.to_numpy()})
    sr["stage"], sr["age_state"] = "ia", 1
    prof = simulate.profiles_from_rows(sr)
    out, curves = [], []
    for scen in (["recent", "historical"] if K else ["historical"]):
        sim = make_sim(scen)(prof, sr, H, fits, ZERO, sign + 1)
        n = len(prof)
        cum = {"D_COD_signers": np.cumsum(sim.p_cod.to_numpy().reshape(n, H), 1),
               "C_wd_postIA_signers": np.cumsum(sim.p_withdraw.to_numpy().reshape(n, H), 1)}
        for nm, c in cum.items():
            for h in (4, 8, 12):
                keep = (d.fu >= h).to_numpy()          # full follow-up only
                r = SC.score_cell(d[keep], c[keep], nm, h, False)
                out.append(dict(scenario=scen, output=nm, horizon=SC.YEARS[h], **r,
                                ratio=r["pred"] / r["obs"] if r["obs"] else np.nan))
        m23 = d.sign_year.between(2021, 2023).to_numpy()
        for t in range(1, H + 1):
            r = SC.score_cell(d[m23], cum["D_COD_signers"][m23], "D_COD_signers", t, False)
            curves.append(dict(scenario=scen, t=t, pred=r["pred"], obs=r["obs"]))
    R = pd.DataFrame(out)
    R["flag"] = np.where(R.events < SC.MIN_EVENTS, "too few to judge", "")
    return R, pd.DataFrame(curves), fits


# --- scoring helpers ----------------------------------------------------------------------------------
def checks(R):
    g = R[(R.breakdown == "pooled") & (R.origin == "pooled")]
    return g[["output", "horizon", "horizon_q", "events", "pred", "obs", "ratio"]].reset_index(drop=True)


def mal(R, letter=None):
    c = checks(R)
    c = c[c.events >= SC.MIN_EVENTS]
    if letter:
        c = c[c.output.str.startswith(letter)]
    return float(np.abs(np.log(c.ratio)).mean()) if len(c) else np.nan


def status(ev, ratio):
    if ev < SC.MIN_EVENTS:
        return "too few"
    return "pass" if SC.PASS_LO <= ratio <= SC.PASS_HI else "fail"


def main():
    P0, pr = SC.load_panel()
    P = prepare(P0)
    grp_of = P.drop_duplicates("project_key").set_index("project_key").grp
    T2.check_simulator(P)
    print(f"checks passed ({time.time() - T0:.0f}s)", flush=True)

    specs = {"V0": dict(), "V1a": dict(K=8), "V1b": dict(K=12), "V2": dict(ia_waves=True)}
    views = {"recent": (T3.RECENT, T3.RECENT_OUT, (4, 8)), "14-origin": (SC.ORIGINS, SC.OUTPUTS, (8, 12))}
    res, stores, logs, ll, ins, curves = {}, {}, {}, {}, {}, {}

    def run(name, spec):
        scens = ["recent", "historical"] if spec.get("K") else ["historical"]
        ll[name], _ = llyo(P, pr, spec.get("K"), spec.get("ia_waves", False))
        ins[name], curves[name], logs[(name, "2025Q4")] = insample(P, pr, spec.get("K"), spec.get("ia_waves", False))
        for view, (origins, outs, auc_hs) in views.items():
            for scen in scens:
                # historical pace of a recalibrated run is its no-recalibration twin: reuse it
                if scen == "historical" and spec.get("K"):
                    twin = "V0" if not spec.get("ia_waves") else "V2"
                    res[(name, view, scen)] = res[(twin, view, "historical")]
                    stores[(name, view, scen)] = stores[(twin, view, "historical")]
                    continue
                print(f"== {name} {spec} {view} {scen}", flush=True)
                lg = []
                per_env = SC.collect(P, pr, origins, env_names=("long-run",), train_start=TRAIN_START,
                                     fit_fn=make_fit(log=lg, **spec), sim_fn=make_sim(scen))
                res[(name, view, scen)] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
                stores[(name, view, scen)] = per_env["long-run"]
                logs[(name, view)] = lg

    for name, spec in specs.items():
        run(name, spec)

    def ll_score(name):
        t = ll[name]
        t = t[(t.scenario == "recent") & (t.events >= SC.MIN_EVENTS)]
        return float(np.abs(np.log(t.ratio)).mean())

    best_v1 = min(["V1a", "V1b"], key=lambda r: (round(ll_score(r), 3), mal(res[(r, "recent", "recent")][0])))
    specs["V3"] = dict(ia_waves=True, K=specs[best_v1]["K"])
    run("V3", specs["V3"])
    RUNS = ["V0", "V1a", "V1b", "V2", "V3"]
    SCEN = {r: (["recent", "historical"] if specs[r].get("K") else ["historical"]) for r in RUNS}

    # --- csv ---
    parts = []
    for r in RUNS:
        for v in views:
            for s in SCEN[r]:
                parts.append(res[(r, v, s)][5].assign(run=r, view=v, scenario=s))
        parts.append(ll[r].assign(run=r, view="leave-last-year-out", breakdown=ll[r].group, horizon="2025",
                                  output=ll[r].outcome).drop(columns=["group", "outcome"]))
        parts.append(ins[r].assign(run=r, view="in-sample fit check (2021+ signers)", breakdown="pooled"))
    csv = pd.concat(parts, ignore_index=True)
    csv = csv[["run", "view", "scenario"] + [c for c in csv.columns if c not in ("run", "view", "scenario")]]
    csv.to_csv(OUT / "scorecard_ticket5.csv", index=False, float_format="%.5g")

    L = []
    w = L.append
    w("TICKET 5 SCORECARD: post-IA COD recalibrated to 2021+ signers, post-IA wave dummies, final scorecard")
    w(f"Baseline V0 = Ticket 3 V2. Training {TRAIN_START} to each origin; long-run intercepts; ridge lambda {LAM};")
    w(f"exact simulation, 0 draws; censored at {END}. Scenarios: recent pace (2021+ COD recalibration applied) /")
    w("historical pace (same fit, recalibration ignored); runs without recalibration have only the historical pace.")
    w(f"V3 = V2 + {best_v1} (lower leave-last-year-out mean |log ratio| on judged rows, recent pace; tie-break recent view).")
    w("Main measure: mean |ln(pred/obs)| over pooled checks with >= 30 events.")
    w("")
    w("=" * 110)
    w("A. LEAVE-LAST-YEAR-OUT: fit through 2024Q4, recalibration on 2021-2023 signers; 2025 COD and withdrawals")
    w("   of projects holding an IA at 2024Q4 (predicted events / actual events)")
    w("=" * 110)
    lt = pd.concat([ll[r].assign(run=r) for r in RUNS], ignore_index=True)
    lt["cell"] = lt.apply(lambda x: f"{x.pred:.1f}/{x.events} = {x.ratio:.2f}" + (" (too few)" if x.flag else ""), axis=1)
    w(lt.pivot_table(index=["group", "outcome"], columns=["run", "scenario"], values="cell", aggfunc="first").to_string())
    w("mean |log ratio| over judged rows (recent pace where it exists): " + ", ".join(
        f"{r} {float(np.abs(np.log(ll[r][(ll[r].scenario == SCEN[r][0]) & (ll[r].events >= SC.MIN_EVENTS)].ratio)).mean()):.3f}"
        for r in RUNS))
    w("")
    for i, view in [("B", "recent"), ("C", "14-origin")]:
        w("=" * 110)
        w(f"{i}. {view.upper()} VIEW: mean |log ratio| by output, judged checks (r = recent pace, h = historical pace)")
        w("=" * 110)
        cols = {}
        for r in RUNS:
            for s in SCEN[r]:
                R = res[(r, view, s)][0]
                cols[f"{r} {s[0]}"] = [mal(R, x) for x in "ABCD"] + [mal(R)]
        w(pd.DataFrame(cols, index=["A", "B", "C", "D", "all (main measure)"]).round(3).to_string())
        dall = {f"{r} {s[0]}": checks(res[(r, view, s)][0]).query("output == 'D_COD_all'").ratio.round(2).tolist()
                for r in RUNS for s in SCEN[r]}
        w("D_COD_all ratios by horizon: " + "; ".join(f"{k} {v}" for k, v in dall.items()))
        if view == "recent":
            low = [k for k, v in dall.items() if min(v) < 0.80]
            w(f"D_COD_all below 0.80: {', '.join(low) if low else 'none'}")
        else:
            base = mal(res[("V0", view, "historical")][0])
            w("change vs V0 (limit +0.02): " + ", ".join(f"{k} {v[-1] - base:+.3f}" for k, v in cols.items()))
        w("")
    w("=" * 110)
    w("D. IN-SAMPLE FIT CHECK (NOT VALIDATION): fit through 2025Q4, 2021-2024 signers, full follow-up per horizon")
    w("=" * 110)
    it = pd.concat([ins[r].assign(run=r) for r in RUNS if specs[r].get("K")], ignore_index=True)
    it["cell"] = it.apply(lambda x: f"{x.ratio:.2f} ({int(x.events)})" + (" *few" if x.flag else ""), axis=1)
    w(it.pivot_table(index=["output", "horizon"], columns=["run", "scenario"], values="cell", aggfunc="first").to_string())
    w("")
    w("=" * 110)
    w("E. COEFFICIENTS")
    w("=" * 110)
    for r in ["V1a", "V1b"]:
        info = logs[(r, "2025Q4")]["ia"]["recal_info"]
        w(f"{r} 2021+ COD recalibration, fit through 2025Q4 ({info['rows']} early rows, {info['events']} COD events):")
        for b, x in info["bins"].items():
            w(f"   bin {b:5s}: rows {x['rows']:5d}, COD events {x['events']:3d}, shift {x['shift']:+.3f} log-odds "
              f"(odds ratio {np.exp(x['shift']):.2f}), {x['source']}")
        rec = "; ".join(f"{O}: " + ", ".join(f"{b} {x['shift']:+.2f}" for b, x in f["ia"]["recal_info"]["bins"].items())
                        for O, f in logs[(r, "recent")])
        w(f"   recent origins: {rec}")
    per = (TRAIN_START, "2025Q4")
    f0 = fit_stage_ridge(P, "ia", per, lam=LAM)
    fw = fit_ia(P, per, True)
    sel = [c for c in fw["params"].index if c.startswith(("age_", "tech_", "cohort_", "svc_")) or c in ("log_mw_100", "const")]
    w("Post-IA withdrawal equation, fit 2005Q1-2025Q4, without / with wave dummies (standardized scale):")
    w(pd.concat({"without": f0["params"].withdraw, "with waves": fw["params"].withdraw}, axis=1).loc[sel].round(2).to_string())
    ex = fw["extra"]
    w("wave dummies (withdrawal equation), odds ratio flag on vs off:")
    w(pd.Series({c: np.exp(fw["params"].loc[c, "withdraw"] / fw["scaler"][c][1]) for c in ex}).round(2).to_string())
    w("")
    w("=" * 110)
    w("F. FINAL SCORECARD, V3 (both scenarios)")
    w("=" * 110)
    final = []
    for view in views:
        for s in SCEN["V3"]:
            for c in checks(res[("V3", view, s)][0]).itertuples():
                final.append(dict(view=view, scenario=s, output=c.output, horizon=c.horizon, hq=c.horizon_q, ratio=c.ratio,
                                  events=int(c.events), status=status(c.events, c.ratio)))
    F = pd.DataFrame(final)
    F["cell"] = F.apply(lambda x: f"{x.ratio:.2f} ({x.events}) {x.status}", axis=1)
    ft = F.pivot_table(index=["output", "hq", "horizon"], columns=["view", "scenario"], values="cell", aggfunc="first")
    ft = ft.sort_index().droplevel("hq")
    w(ft.to_string())
    w("")
    w("B plain vs wave quarters censored (V3):")
    bl = []
    for view in views:
        hs = [4, 8] if view == "recent" else [4, 8, 12, 20]
        for s in SCEN["V3"]:
            for h, x in T3.b_nowave(stores[("V3", view, s)], grp_of, hs).items():
                bl.append(dict(view=view, scenario=s, horizon=SC.YEARS[h], plain=round(x["ratio"], 2),
                               wave_censored=round(x["ratio_nowave"], 2), wave_withdrawals_censored=x["wave_events_removed"]))
    BL = pd.DataFrame(bl)
    w(BL.to_string(index=False))
    w("")
    w("Verdict per output (V3). Rule: validated = every judged recent-view check passes and >= 75% of judged")
    w("14-origin checks pass, per scenario; too-few-to-judge checks excluded:")
    for letter, label in [("A", "A  IA timing"), ("B", "B  withdrawal before IA"), ("C", "C  withdrawal after IA"),
                          ("D", "D  COD")]:
        f = F[F.output.str.startswith(letter) & (F.status != "too few")]

        def frac(view, scen):
            x = f[(f.view == view) & (f.scenario == scen)]
            return int((x.status == "pass").sum()), len(x)

        counts = {sc: (frac("recent", sc), frac("14-origin", sc)) for sc in SCEN["V3"]}
        ok = {sc: (r[0] == r[1] and o[0] >= 0.75 * o[1]) for sc, (r, o) in counts.items()}
        desc = "; ".join(f"{sc} pace: recent {r[0]}/{r[1]}, 14-origin {o[0]}/{o[1]} pass" for sc, (r, o) in counts.items())
        if letter == "B":
            bw = BL[(BL.view == "recent") & (BL.scenario == "recent")].wave_censored
            v = ("scenario-based (no-wave baseline): plain fails in deadline-wave years; wave-censored ratio "
                 f"{', '.join(f'{x:.2f}' for x in bw)} in the recent view. " + desc)
        elif all(ok.values()):
            v = "validated. " + desc
        elif any(ok.values()):
            v = f"scenario-based (meets the rule under {', '.join(k for k, x in ok.items() if x)} pace only). " + desc
        elif any(o[0] >= 0.75 * o[1] for _, o in counts.values()):
            v = "scenario-based (holds historically, fails the recent view). " + desc
        else:
            v = "not usable. " + desc
        w(f"  {label}: {v}")
    w("")
    w("=" * 110)
    w(f"G. SUBGROUP FIX LIST, V3: pooled cells with >= {SC.MIN_EVENTS} events outside 0.80-1.25")
    w("=" * 110)
    for view in views:
        for s in SCEN["V3"]:
            Rb = res[("V3", view, s)][0]
            fx = Rb[(Rb.origin == "pooled") & (Rb.breakdown != "pooled") & (Rb.events >= SC.MIN_EVENTS)
                    & ~Rb.ratio.between(SC.PASS_LO, SC.PASS_HI)]
            fx = fx.assign(dev=np.abs(np.log(fx.ratio))).sort_values(["output", "horizon_q", "dev"], ascending=[True, True, False])
            w(f"-- {view}, {s} pace: {len(fx)} cells")
            if len(fx):
                w(fx[["output", "horizon", "breakdown", "cell", "events", "pred", "obs", "ratio"]].round(3).to_string(index=False))
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    (OUT / "scorecard_ticket5.txt").write_text(txt + "\n")
    print(txt)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    c = curves["V3"]
    obs = c[c.scenario == "recent"]
    ax.plot(obs.t / 4, obs.obs, color="#222222", lw=2.2, label="observed (2021-23 signers, AJ)")
    for s, col, ls in [("recent", "#c8553d", "--"), ("historical", "#2a6f97", ":")]:
        x = c[c.scenario == s]
        ax.plot(x.t / 4, x.pred, color=col, lw=1.8, ls=ls, label=f"V3, {s} pace")
    ax.set_title("Cumulative COD after signing, 2021-23 signers (in-sample fit check)", loc="left", fontsize=11)
    ax.set_xlabel("years after IA")
    ax.set_ylabel("cumulative probability")
    ax.set_ylim(bottom=0)
    ax.grid(alpha=.3)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "scorecard_ticket5.png", dpi=150)
    print("figure written")


if __name__ == "__main__":
    main()

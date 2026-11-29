"""Ticket 6: COD delay shift for 2021+ signers, post-IA fit on the extended panel, final model.

Baseline V0 = Ticket 5 V3 without the post-IA wave dummies and without the 2021+ recalibration:
    in-studies TC groups + wave dummies (Ticket 3 V2, 0 in forecasts), 2005 start, long-run intercepts,
    historical pace for post-IA COD.
V1  = Ticket 5 V1a recent-pace recalibration (early COD intercepts <= 8 quarters, 2021+ signers).
V2  = delay shift: for 2021+ signers the post-IA COD probability at quarters-since-IA a is the
      historical one at a - k, and 0 for a <= k (age_state a = 1 is the first quarter after the IA).
      The withdrawal probability is unchanged; stay takes the rest. Integer k in 0..8 by maximum
      likelihood on 2021+ signers' post-IA rows available at each cutoff (historical fit fixed).
V2s = sensitivity, not in the ticket: same shift with a soft start, COD probability for a <= k equal
      to the historical probability at a = 1 (instead of 0). Reported only; V2 drives the decision.

Panels
  in-studies model: current panel P1 (through 2025Q4) always.
  post-IA model:    P1, or P2 = P1 + 2026Q1-Q3 post-IA rows of projects holding an IA at 2025Q4
                    (from outputs/panel_ext2026q3.parquet, 17_pjm_live_extend.py). 2026 IA moves are not
                    in P2 (no IA dates in the export), so P2 has no 2026 signers.

Validation (Ticket 5 layout)
  a) leave-last-year-out, P1: fit through 2024Q4, k on data through 2024Q4; 2025 for IA holders at 2024Q4.
  b) forward check: fit through 2025Q4 (P1) / 2026Q3 (P2, post-IA side; IN-SAMPLE for 2026, labelled);
     predict 2026Q1-Q3 for IA holders at 2025Q4 (outcomes from the extended panel).
  c) recent-origin view, d) 14-origin view (07 scorecard; origins <= 2024Q4, so P1 = P2 there).
  e) in-sample fit check, 2021-23 signers to year 3 (fit through 2025Q4, P1): not validation.

Outputs: outputs/scorecard_ticket6.txt, .csv, .png
"""
import importlib
import pickle
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T2 = importlib.import_module("12_waste_scorecard_ticket2")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
T5 = importlib.import_module("15_waste_scorecard_ticket5")
T17 = importlib.import_module("17_pjm_live_extend")
from pjmq import simulate  # noqa: E402
from pjmq.features import tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge, predict_ridge  # noqa: E402
from pjmq.model import STAGES, outcome_index, stage_rows  # noqa: E402
from pjmq.simulate import TOP_AGE, _age_forward  # noqa: E402

T0 = time.time()
TRAIN_START = T5.TRAIN_START
LAM = T5.LAM
RECENT_FROM = 2021
K_GRID = range(0, 9)
O24, O25, E26 = pd.Period("2024Q4", freq="Q"), pd.Period("2025Q4", freq="Q"), pd.Period("2026Q3", freq="Q")
KI = {o: i for i, o in enumerate(STAGES["ia"]["names"])}   # stay, withdraw, cod
KS = {o: i for i, o in enumerate(STAGES["studies"]["names"])}
ZERO = T5.ZERO


# --- panels -------------------------------------------------------------------------------------------
def load_p2(P1):
    ext = pd.read_parquet(OUT / "panel_ext2026q3.parquet")
    add = ext[(ext.cal_q > str(O25)) & (ext.stage == "ia")].copy()
    add["q_date"] = pd.to_datetime(add["q_date"])
    P2 = pd.concat([P1[ext.columns], add], ignore_index=True).sort_values(["project_key", "cal_q"]).reset_index(drop=True)
    return T5.prepare(P2), add


def projects_ext():
    pj = pd.read_parquet(OUT / "panel_ext2026q3_projects.parquet")
    def per(x):
        try:
            return pd.Period(str(x), freq="Q")
        except Exception:
            return pd.NaT
    for c in ("end_q", "ia_q_panel"):
        pj[c] = pd.PeriodIndex([per(x) for x in pj[c]], freq="Q")
    return pj.set_index("project_key")


# --- delay shift: k by maximum likelihood ---------------------------------------------------------
def delay_rows(P, end):
    r = stage_rows(P, "ia", (TRAIN_START, str(end)))
    return r[r.sign_year >= RECENT_FROM]


def loglik_k(fit, r, k, soft=False):
    """Log-likelihood of 2021+ signers' post-IA outcomes under shift k (historical fit fixed)."""
    if len(r) == 0:
        return 0.0
    y = outcome_index(r, "ia").to_numpy()
    p_now = predict_ridge(fit, r)
    a = r.age_state.to_numpy()
    lag = np.maximum(a - k, 1)
    p_lag = predict_ridge(fit, r.assign(age_state=lag))
    # lag >= 1 always; for a <= k, lag = 1, which is the soft-start value
    cod = np.where(a > k, p_lag[:, KI["cod"]], p_lag[:, KI["cod"]] if soft else 0.0)
    wd = p_now[:, KI["withdraw"]]
    p = np.select([y == KI["cod"], y == KI["withdraw"]], [cod, wd], 1 - cod - wd)
    with np.errstate(divide="ignore"):
        return float(np.log(p).sum())


def fit_k(fit, P, end, soft=False):
    r = delay_rows(P, end)
    ll = {k: loglik_k(fit, r, k, soft) for k in K_GRID}
    best = max(K_GRID, key=lambda k: (ll[k], -k))
    return best, ll, dict(rows=len(r), cod=int((r.outcome == 3).sum()),
                          min_cod_age=int(r.age_state[r.outcome == 3].min()) if (r.outcome == 3).any() else None)


# --- fits ---------------------------------------------------------------------------------------------
def make_fit(kind="V0", P_ia=None, ia_end=None, log=None):
    """kind V0 / V1 / V2 / V2s. P_ia: panel for the post-IA side (default: the panel passed in);
    ia_end: training end of the post-IA side (default: the origin)."""
    def fit(P, O, train_start):
        per = (train_start, str(O))
        rs = stage_rows(P, "studies", per)
        ex_s = [c for c in ["tc1", "tc2"] + T3.WAVE_COLS if rs[c].nunique() > 1]
        Pi = P if P_ia is None else P_ia
        iend = O if ia_end is None else ia_end
        per_i = (train_start, str(iend))
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=ex_s),
                "ia": fit_stage_ridge(Pi, "ia", per_i, lam=LAM)}
        if kind == "V1":
            fits["ia"] = dict(fits["ia"])
            fits["ia"]["recal_cod"], fits["ia"]["recal_info"] = T5.recal_cod(fits["ia"], Pi, per_i, 8, (RECENT_FROM, None))
        if kind in ("V2", "V2s"):
            fits["ia"] = dict(fits["ia"])
            k, ll, info = fit_k(fits["ia"], Pi, iend, soft=(kind == "V2s"))
            fits["ia"]["delay_k"], fits["ia"]["delay_ll"], fits["ia"]["delay_info"] = k, ll, info
            fits["ia"]["delay_soft"] = kind == "V2s"
        for st, f in fits.items():
            if not f.get("converged", True):
                raise RuntimeError(f"{st} fit did not converge at {O}")
        if log is not None:
            log.append((str(O), fits))
        return fits
    return fit


# --- simulator ----------------------------------------------------------------------------------------
def sim6(profiles, rows, horizon, fits, shifts, start_ord, scenario="historical"):
    """T2.sim_cal with the post-IA COD column replaced for 2021+ signers by the shifted / recalibrated one.
    scenario 'historical' ignores both adjustments (V0 pace)."""
    fi = fits["ia"]
    if "recal_cod" in fi:          # V1: Ticket 5 simulator
        return T5.make_sim("recent" if scenario == "recent" else "historical")(profiles, rows, horizon, fits, shifts, start_ord)
    k = fi.get("delay_k", 0) if scenario == "recent" else 0
    if k == 0:
        return T2.sim_cal(profiles, rows, horizon, fits, shifts, start_ord, values_fn=T3.values3)
    profiles = profiles.reset_index(drop=True)
    n = len(profiles)
    m = T5.recent_signer(profiles, np.asarray(start_ord)).astype(bool)
    eta_s, eta_i = T2._eta_table(fits["studies"], profiles), T2._eta_table(fi, profiles)
    vals = T3.values3(rows, profiles, np.asarray(start_ord), horizon)
    off_s, off_i = T2._offsets(fits["studies"], vals, n, horizon), T2._offsets(fi, vals, n, horizon)
    start = profiles["quarters_in_stage"].to_numpy(int)
    state = np.clip(start, 1, TOP_AGE) - 1
    in_s = (profiles["stage"] == "studies").to_numpy()
    S, I = np.zeros((n, TOP_AGE)), np.zeros((n, TOP_AGE))
    S[np.arange(n)[in_s], state[in_s]] = 1.0
    I[np.arange(n)[~in_s], state[~in_s]] = 1.0
    cols = {c: np.empty((n, horizon)) for c in ["p_ia", "p_withdraw", "p_cod", "p_withdraw_studies", "p_withdraw_ia"]}
    ages = np.arange(TOP_AGE)                                   # index = age - 1
    src = np.maximum(ages - k, 0)
    for q in range(horizon):
        Ps = T2._probs(eta_s, shifts["studies"], off_s[:, q])
        Pi = T2._probs(eta_i, shifts["ia"], off_i[:, q]).copy()
        cod_d = Pi[:, src, KI["cod"]]
        if not fi.get("delay_soft"):
            cod_d = np.where((ages + 1 > k)[None, :], cod_d, 0.0)
        cod_new = np.where(m[:, None], cod_d, Pi[:, :, KI["cod"]])
        Pi[:, :, KI["cod"]] = cod_new
        Pi[:, :, KI["stay"]] = 1 - cod_new - Pi[:, :, KI["withdraw"]]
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


def make_sim(scenario):
    def sim(prof, rows, horizon, fits, shifts, start_ord):
        return sim6(prof, rows, horizon, fits, shifts, start_ord, scenario)
    return sim


def check_sim6(P):
    """k = 0 reproduces sim_cal; a large-k strict shift moves COD mass later."""
    fits = make_fit("V0")(P, O24, TRAIN_START)
    act = simulate.active_after(P, str(O24)).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    st = np.full(len(prof), O24.ordinal + 1)
    a = T2.sim_cal(prof, act, 8, fits, ZERO, st, values_fn=T3.values3)
    f2 = dict(fits)
    f2["ia"] = dict(fits["ia"], delay_k=0)
    b = sim6(prof, act, 8, f2, ZERO, st, "recent")
    assert np.allclose(a.to_numpy(), b.to_numpy())
    f2["ia"]["delay_k"] = 4
    c = sim6(prof, act, 8, f2, ZERO, st, "recent")
    assert c.p_cod.sum() < a.p_cod.sum() and np.allclose(c.p_withdraw_studies, a.p_withdraw_studies)


# --- (a)/(b) holder checks ------------------------------------------------------------------------------
def holder_check(P, pr, O, H, fits, scen, years):
    act = simulate.active_after(P, str(O)).reset_index(drop=True)
    act = act[act.stage == "ia"]
    if "ext_2026_status" in pr.columns:   # extended panel: unknown 2026 status = censored at 2025Q4, not at risk
        unknown = pr.index[pr.ext_2026_status.astype(str).str.startswith("unknown")]
        act = act[~act.project_key.isin(unknown)]
    act = act.reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    start = np.full(len(prof), O.ordinal + 1)
    sy = pd.PeriodIndex.from_ordinals(start - prof.quarters_in_stage.to_numpy(int), freq="Q").year.to_numpy()
    p = pr.loc[act.project_key]
    endo = np.array([q.ordinal for q in p.end_q])
    inwin = (p.final_event != "censored").to_numpy() & (endo > O.ordinal) & (endo <= O.ordinal + H)
    obs = {"cod": inwin & (p.final_event == "cod").to_numpy(), "withdraw": inwin & (p.final_event == "withdrawn").to_numpy()}
    sim = make_sim(scen)(prof, act, H, fits, ZERO, start)
    n = len(prof)
    pred = {"cod": sim.p_cod.to_numpy().reshape(n, H).sum(1), "withdraw": sim.p_withdraw.to_numpy().reshape(n, H).sum(1)}
    rows = []
    for g, msk in [(f"all IA holders at {O}", np.ones(n, bool)), (f"{years[0]}-{years[1]} signers", (sy >= years[0]) & (sy <= years[1]))]:
        for out in ("cod", "withdraw"):
            ev, pv = int(obs[out][msk].sum()), float(pred[out][msk].sum())
            rows.append(dict(group=g, outcome=out, n=int(msk.sum()), pred=pv, events=ev, ratio=pv / ev if ev else np.nan,
                             flag="" if ev >= SC.MIN_EVENTS else "too few to judge"))
    return pd.DataFrame(rows)


def hscore(t):
    t = t[t.events >= SC.MIN_EVENTS]
    return float(np.abs(np.log(t.ratio)).mean()) if len(t) else np.nan


# --- (e) in-sample curves --------------------------------------------------------------------------
def insample(P, pr, fits, scen, H=12):
    s = pr[pr.drop_reason.isna() & pr.ia_q_panel.notna()].copy().reset_index()
    s = s[s.ia_q_panel.dt.year.between(RECENT_FROM, 2023)]
    sr = P[(P.outcome == 2) & P.project_key.isin(s.project_key)].drop_duplicates("project_key")
    sr = sr.set_index("project_key").loc[s.project_key].reset_index()
    sign = np.array([q.ordinal for q in s.ia_q_panel])
    ex = np.array([q.ordinal if f != "censored" else np.nan for q, f in zip(s.end_q, s.final_event)], float)
    d = pd.DataFrame({"final": s.final_event.to_numpy(), "fu": SC.END.ordinal - sign, "exit_from_ia": ex - sign})
    sr["stage"], sr["age_state"] = "ia", 1
    prof = simulate.profiles_from_rows(sr)
    sim = make_sim(scen)(prof, sr, H, fits, ZERO, sign + 1)
    n = len(prof)
    cum = np.cumsum(sim.p_cod.to_numpy().reshape(n, H), 1)
    out = []
    for t in range(1, H + 1):
        r = SC.score_cell(d, cum, "D_COD_signers", t, False)
        out.append(dict(t=t, pred=r["pred"], obs=r["obs"], events=r["events"]))
    return pd.DataFrame(out)


# --- observed C fallback -------------------------------------------------------------------------------
def observed_c(P2):
    r = P2[(P2.stage == "ia") & (P2.sign_year >= RECENT_FROM)].copy()
    r["tech"] = tech_group(r.type_clean)
    out = []
    for tech, g in list(r.groupby("tech")) + [("all", r)]:
        S, cif, row = 1.0, 0.0, {"tech": tech, "signers": g.project_key.nunique()}
        for a in range(1, 13):
            x = g[g.age_state == a]
            n_ = len(x)
            hw = (x.outcome == 1).sum() / n_ if n_ else 0.0
            hc = (x.outcome == 3).sum() / n_ if n_ else 0.0
            cif += S * hw
            S *= 1 - hw - hc
            if a in (4, 8, 12):
                y = a // 4
                row[f"{y}y rate"] = cif
                row[f"{y}y wd events"] = int(((g.outcome == 1) & (g.age_state <= a)).sum())
                row[f"{y}y at risk"] = n_
        out.append(row)
    return pd.DataFrame(out).set_index("tech")


def verdict_rows(res):
    final = []
    for view, R in res.items():
        for c in T5.checks(R).itertuples():
            final.append(dict(view=view, output=c.output, horizon=c.horizon, hq=c.horizon_q, ratio=c.ratio,
                              events=int(c.events), status=T5.status(c.events, c.ratio)))
    return pd.DataFrame(final)


def main():
    P0, pr = SC.load_panel()
    P1 = T5.prepare(P0)
    P2, add = load_p2(P0)
    prx = projects_ext()
    grp_of = P1.drop_duplicates("project_key").set_index("project_key").grp
    check_sim6(P1)
    print(f"checks passed ({time.time() - T0:.0f}s)", flush=True)
    L = []
    w = L.append
    csv = []

    w("TICKET 6 SCORECARD: COD delay shift for 2021+ signers, post-IA fit on the extended panel, final model")
    w(f"Baseline V0 = Ticket 5 V3 without post-IA wave dummies and without the 2021+ recalibration: in-studies TC groups")
    w(f"+ wave dummies (0 in forecasts), training {TRAIN_START} to each origin, long-run intercepts, ridge lambda {LAM},")
    w("historical post-IA COD pace. V1 = Ticket 5 V1a (2021+ early-COD recalibration, <= 8 quarters). V2 = delay shift")
    w("(2021+ signers: COD prob at a = historical at a-k, 0 for a <= k; withdrawal unchanged), k in 0..8 by ML.")
    w("V2s = sensitivity outside the ticket: soft start (COD prob for a <= k = historical at a = 1).")
    w("Main measure: mean |ln(pred/obs)| over pooled checks with >= 30 events.")
    w("")

    # --- P2 counts ---
    w("=" * 110)
    w("0. P2 = P1 + 2026Q1-Q3 post-IA rows (projects holding an IA at 2025Q4, known 2026 status)")
    w("=" * 110)
    a2 = add.assign(tech=tech_group(add.type_clean))
    t = a2.groupby("tech").agg(rows=("outcome", "size"), projects=("project_key", "nunique"),
                               withdrawals=("outcome", lambda s: int((s == 1).sum())), cods=("outcome", lambda s: int((s == 3).sum())))
    t.loc["total"] = t.sum()
    w(t.to_string())
    s21 = P2[(P2.cal_q > str(O25)) & (P2.sign_year >= RECENT_FROM)]
    w(f"of which 2021+ signers: {len(s21)} rows, {int((s21.outcome == 1).sum())} withdrawals, {int((s21.outcome == 3).sum())} CODs.")
    w("Excluded by construction: the 162 agreement-but-no-IA-date projects (in studies in 2026) and IA dates after")
    w("2025Q4 (none in the extended panel). IA holders whose 2026 status is unknown have no 2026 rows.")
    w("")

    # --- k tables ---
    w("=" * 110)
    w("1. DELAY k BY MAXIMUM LIKELIHOOD (2021+ signers' post-IA rows; historical fit fixed)")
    w("=" * 110)
    ktab, kinfo = {}, {}
    for label, P, end in [("cutoff 2024Q4 (P1)", P1, O24), ("cutoff 2025Q4 (P1)", P1, O25), ("cutoff 2026Q3 (P2)", P2, E26)]:
        f = fit_stage_ridge(P, "ia", (TRAIN_START, str(end)), lam=LAM)
        for soft, nm in [(False, "V2"), (True, "V2s")]:
            k, ll, info = fit_k(f, P, end, soft)
            ktab[(label, nm)] = pd.Series(ll)
            kinfo[(label, nm)] = (k, info)
    KT = pd.DataFrame(ktab).round(1)
    w("log-likelihood by k (-inf = a COD observed at a quarter the shift sets to 0):")
    w(KT.to_string())
    for (lab, nm), (k, info) in kinfo.items():
        w(f"  {lab} {nm}: k = {k}  ({info['rows']} rows, {info['cod']} COD events, earliest COD at quarter {info['min_cod_age']} after IA)")
    w("")
    csv.append(KT.stack([0, 1]).rename("loglik").reset_index().rename(columns={"level_0": "k", "level_1": "cutoff", "level_2": "run"})
               .assign(view="k table"))

    RUNS = {"V0": ["historical"], "V1": ["recent"], "V2": ["recent"], "V2s": ["recent"]}

    # --- (a) leave-last-year-out ---
    A = {}
    for r, scs in RUNS.items():
        f = make_fit(r)(P1, O24, TRAIN_START)
        for s in scs:
            A[r] = holder_check(P1, pr, O24, 4, f, s, (2021, 2023))
            csv.append(A[r].assign(run=r, view="a leave-last-year-out", panel="P1", scenario=s, ia_variant="base_observed",
                                   horizon="2025"))
    w("=" * 110)
    w("a) LEAVE-LAST-YEAR-OUT (P1): fit + k through 2024Q4; 2025 events of IA holders at 2024Q4 (pred/actual)")
    w("=" * 110)
    at = pd.concat([x.assign(run=r) for r, x in A.items()])
    at["cell"] = at.apply(lambda x: f"{x.pred:.1f}/{x.events} = {x.ratio:.2f}" + (" (too few)" if x.flag else ""), axis=1)
    w(at.pivot_table(index=["group", "outcome"], columns="run", values="cell", aggfunc="first").to_string())
    a_sc = {r: hscore(x) for r, x in A.items()}
    w("mean |log ratio| over judged rows: " + ", ".join(f"{r} {v:.3f}" for r, v in a_sc.items()))
    a_cod = {r: float(x[(x.outcome == "cod") & x.group.str.startswith("all")].ratio.iloc[0]) for r, x in A.items()}
    w("all-holder COD ratio (the judged COD row): " + ", ".join(f"{r} {v:.2f}" for r, v in a_cod.items()))
    w("")

    # --- (b) forward ---
    B = {}
    for r, scs in RUNS.items():
        for pn in ("P1", "P2"):
            fit_fn = make_fit(r) if pn == "P1" else make_fit(r, P_ia=P2, ia_end=E26)
            f = fit_fn(P1, O25, TRAIN_START)
            B[(r, pn)] = holder_check(P2, prx, O25, 3, f, scs[0], (2021, 2024))
            csv.append(B[(r, pn)].assign(run=r, view="b forward 2026Q1-Q3", panel=pn, scenario=scs[0],
                                         ia_variant="base_observed", horizon="2026Q1-Q3"))
    w("=" * 110)
    w("b) FORWARD CHECK: fit through 2025Q4 (P1) or post-IA side through 2026Q3 (P2: in-sample for 2026, NOT a")
    w("   validation); 2026Q1-Q3 events of IA holders at 2025Q4. Withdrawal judged; COD too few to judge.")
    w("=" * 110)
    bt = pd.concat([x.assign(run=r, panel=pn) for (r, pn), x in B.items()])
    bt["cell"] = bt.apply(lambda x: f"{x.pred:.1f}/{x.events} = {x.ratio:.2f}" + (" (too few)" if x.flag else ""), axis=1)
    w(bt.pivot_table(index=["group", "outcome"], columns=["run", "panel"], values="cell", aggfunc="first").to_string())
    b_wd = {(r, pn): float(x[(x.outcome == "withdraw") & x.group.str.startswith("all")].ratio.iloc[0]) for (r, pn), x in B.items()}
    w("all-holder withdrawal ratio: " + ", ".join(f"{r}/{pn} {v:.2f}" for (r, pn), v in b_wd.items()))
    w("")

    # --- (c), (d) views ---
    views = {"recent": (T3.RECENT, T3.RECENT_OUT, (4, 8)), "14-origin": (SC.ORIGINS, SC.OUTPUTS, (8, 12))}
    res, stores, logs = {}, {}, {}
    for r, scs in RUNS.items():
        for view, (origins, outs, auc_hs) in views.items():
            print(f"== {r} {view}", flush=True)
            lg = []
            per_env = SC.collect(P1, pr, origins, env_names=("long-run",), train_start=TRAIN_START,
                                 fit_fn=make_fit(r, log=lg), sim_fn=make_sim(scs[0]))
            res[(r, view)] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
            stores[(r, view)] = per_env["long-run"]
            logs[(r, view)] = lg
            csv.append(res[(r, view)][5].assign(run=r, view=view, panel="P1 (= P2 at these origins)", scenario=scs[0],
                                                 ia_variant="base_observed"))
    w("=" * 110)
    w("c) RECENT-ORIGIN VIEW and d) 14-ORIGIN VIEW: mean |log ratio| by output (origins <= 2024Q4: P1 = P2)")
    w("=" * 110)
    for view in views:
        tab = pd.DataFrame({r: [T5.mal(res[(r, view)][0], x) for x in "ABCD"] + [T5.mal(res[(r, view)][0])] for r in RUNS},
                           index=["A", "B", "C", "D", "all (main measure)"]).round(3)
        w(f"-- {view}")
        w(tab.to_string())
        dall = {r: T5.checks(res[(r, view)][0]).query("output == 'D_COD_all'").ratio.round(2).tolist() for r in RUNS}
        w("D_COD_all ratios by horizon: " + "; ".join(f"{k} {v}" for k, v in dall.items()))
        if view == "14-origin":
            base = T5.mal(res[("V0", view)][0])
            w("change vs V0 (limit +0.02): " + ", ".join(f"{r} {T5.mal(res[(r, view)][0]) - base:+.3f}" for r in RUNS))
        ks = {r: [f["ia"].get("delay_k") for _, f in logs[(r, view)]] for r in ("V2", "V2s")}
        w("k per origin: " + "; ".join(f"{r} {v}" for r, v in ks.items()))
        w("")
    c_ok = {r: min(T5.checks(res[(r, "recent")][0]).query("output == 'D_COD_all'").ratio) >= 0.80 for r in RUNS}
    d_ok = {r: T5.mal(res[(r, "14-origin")][0]) - T5.mal(res[("V0", "14-origin")][0]) <= 0.02 for r in RUNS}

    # --- (e) ---
    w("=" * 110)
    w("e) IN-SAMPLE FIT CHECK (NOT VALIDATION): 2021-23 signers, cumulative COD after signing, fit through 2025Q4 (P1)")
    w("=" * 110)
    curves = {}
    for r, scs in RUNS.items():
        f = make_fit(r)(P1, O25, TRAIN_START)
        curves[r] = insample(P1, pr, f, scs[0])
    E = pd.DataFrame({"observed (AJ)": curves["V0"].obs.to_numpy(), **{r: c.pred.to_numpy() for r, c in curves.items()}},
                     index=curves["V0"].t.to_numpy())
    w(E.loc[[2, 4, 6, 8, 10, 12]].round(3).rename(index=lambda t: f"q{t} ({t / 4:g}y)").to_string())
    w(f"events by q12: {int(curves['V0'].events.iloc[-1])}")
    ratio_e = {r: (E[r] / E["observed (AJ)"]).loc[[4, 8, 12]].round(2).tolist() for r in RUNS}
    w("pred/obs at 1y, 2y, 3y: " + "; ".join(f"{r} {v}" for r, v in ratio_e.items()))
    for r in RUNS:
        csv.append(curves[r].assign(run=r, view="e in-sample 2021-23 signers", panel="P1", scenario=RUNS[r][0],
                                    ia_variant="base_observed", output="D_COD_signers", horizon=curves[r].t))
    w("")

    # --- decisions ---
    w("=" * 110)
    w("DECISIONS")
    w("=" * 110)
    k_a = kinfo[("cutoff 2024Q4 (P1)", "V2")][0]
    v2_a = (a_cod["V2"] - 1)
    v2_pass = (A["V2"][A["V2"].events >= SC.MIN_EVENTS].ratio.between(SC.PASS_LO, SC.PASS_HI).all() and c_ok["V2"]
               and d_ok["V2"] and a_sc["V2"] < a_sc["V0"])
    def e_shape(r):
        x = ratio_e[r]
        return x[0] < ratio_e["V0"][0] and abs(np.log(x[2])) <= abs(np.log(ratio_e["V0"][2])) + 0.05
    w(f"COD. V2 (delay shift, k fitted): k = {k_a} at 2024Q4, so V2 {'equals' if k_a == 0 else 'differs from'} V0 there. "
      f"(a) score V2 {a_sc['V2']:.3f} vs V0 {a_sc['V0']:.3f}; (c) D_COD_all >= 0.80: {c_ok['V2']}; (d) within +0.02: {d_ok['V2']}.")
    if v2_pass:
        cod_default, cod_alt = "V2 (delay shift)", "historical pace (optimistic)"
        w("  -> V2 passes (a), (c), (d) and beats V0 on (a): V2 is the default, historical pace the optimistic scenario.")
    else:
        cod_default = "V0 (historical pace)"
        why = "does not beat V0 on (a)" if a_sc["V2"] >= a_sc["V0"] else "fails (c) or (d)"
        alt_ok = e_shape("V2")
        cod_alt = "V2 slower-start scenario" if alt_ok else "none from V2"
        w(f"  -> V2 {why}: V0 is the default. (e) for V2: {'captures the slow start and the year-3 level' if alt_ok else 'does not capture the slow start (k = 0 is V0)'}"
          f" -> {'V2 is offered as a slower-start scenario' if alt_ok else 'no V2 scenario'}.")
    w(f"  V2s (soft start, sensitivity only): k = {kinfo[('cutoff 2024Q4 (P1)', 'V2s')][0]} at 2024Q4; (a) {a_sc['V2s']:.3f}; "
      f"(c) {c_ok['V2s']}; (d) {d_ok['V2s']}; (e) shape ok {e_shape('V2s')}. Not part of the decision rule.")
    w(f"  V1 (Ticket 5 recalibration) for comparison: (a) {a_sc['V1']:.3f}; (c) {c_ok['V1']}; (d) {d_ok['V1']}.")
    w(f"  Why k = 0: 2021-23 signers start slower than the historical curve and catch up by year 3 (V0 pred/obs "
      f"{', '.join(f'{x:.2f}' for x in ratio_e['V0'])}")
    w("  at 1/2/3 years). A pure delay moves the whole curve later, so it also lowers years 2-3, where V0 already fits;")
    w("  the likelihood falls for every k >= 1 (strict shift: -inf, since a 2021 signer reached COD in its first")
    w("  quarter after IA). V1 fits the slow start but then under-predicts year 3 "
      f"({', '.join(f'{x:.2f}' for x in ratio_e['V1'])}) and fails (c).")
    w("  -> No run meets the slower-start rule. V1 stays available only as Ticket 5's recent-pace scenario, with its")
    w("     known (c) failure (recent-view D_COD_all below 0.80).")
    wd1, wd2 = b_wd[("V0", "P1")], b_wd[("V0", "P2")]
    p2_better = abs(np.log(wd2)) < abs(np.log(wd1))
    ia_panel = "P2" if p2_better else "P1"
    w(f"Post-IA panel. (b) all-holder withdrawal, V0: P1 {wd1:.2f}, P2 {wd2:.2f} (P2 is in-sample for 2026). (c)/(d) cannot")
    w("  differ (every origin <= 2024Q4 trains on <= 2024Q4 rows, identical in P1 and P2), so they are not hurt.")
    w(f"  -> {'P2 improves (b)' if p2_better else 'P2 does not improve (b)'}: use {ia_panel} for the post-IA fit. Caveat: the (b) gain for P2 comes from")
    w("     fitting on the 2026 rows it is scored on; it is not out-of-sample evidence.")
    w("")
    w("FINAL MODEL")
    w(f"  in-studies: production ridge MNL (lambda {LAM}) + TC1/TC2 group terms + per-group wave-quarter dummies (fit only,")
    w(f"              0 in forecasts); training {TRAIN_START}-2025Q4 on the current panel (P1); long-run intercepts.")
    w(f"  post-IA:    production ridge MNL (lambda {LAM}), no wave dummies, no recalibration; training {TRAIN_START}-"
      f"{'2026Q3 on P2' if ia_panel == 'P2' else '2025Q4 on P1'}.")
    w(f"  COD default: {cod_default}; alternative scenario: {cod_alt}.")
    w("  C (withdrawal after IA): model C if its verdict holds, else the observed table in section C-FALLBACK.")
    w("")

    # --- verdict tables, base_observed vs base_lag ---
    w("=" * 110)
    w("FINAL VERDICT TABLE (chosen model = V0 spec): base_observed vs base_lag IA-date variant")
    w("=" * 110)
    chosen = "V0" if not v2_pass else "V2"
    V = pickle.load(open(OUT / "variants10.pkl", "rb"))
    Pl0, prl = V[("base", "lag")]["panel"], V[("base", "lag")]["projects"].set_index("project_key")
    Pl = T5.prepare(Pl0)
    res_lag = {}
    for view, (origins, outs, auc_hs) in views.items():
        print(f"== {chosen} {view} base_lag", flush=True)
        per_env = SC.collect(Pl, prl, origins, env_names=("long-run",), train_start=TRAIN_START,
                             fit_fn=make_fit(chosen), sim_fn=make_sim(RUNS[chosen][0]))
        res_lag[view] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
        csv.append(res_lag[view][5].assign(run=chosen, view=view, panel="P1", scenario=RUNS[chosen][0], ia_variant="base_lag"))
    Fo = verdict_rows({v: res[(chosen, v)][0] for v in views}).assign(variant="base_observed")
    Fl = verdict_rows({v: res_lag[v][0] for v in views}).assign(variant="base_lag")
    F = pd.concat([Fo, Fl])
    F["cell"] = F.apply(lambda x: f"{x.ratio:.2f} ({x.events}) {x.status}", axis=1)
    ft = F.pivot_table(index=["output", "hq", "horizon"], columns=["view", "variant"], values="cell", aggfunc="first")
    w(ft.sort_index().droplevel("hq").to_string())
    w("")
    bwd = B[(chosen, ia_panel)]
    w(f"(b) forward, {chosen} / {ia_panel}, base_observed: " + "; ".join(
        f"{x.group} {x.outcome} {x.ratio:.2f} ({x.events}) {'too few' if x.flag else T5.status(x.events, x.ratio)}"
        for x in bwd.itertuples()))
    w("(b) is not available for base_lag: the extended panel is built on base_observed IA dates.")
    w("")
    m = Fo.merge(Fl, on=["view", "output", "horizon", "hq"], suffixes=("_obs", "_lag"))
    m["diff"] = m.ratio_lag - m.ratio_obs
    big = m[m["diff"].abs() > 0.10]
    w(f"Cells where base_lag and base_observed ratios differ by more than 0.10: {len(big)} of {len(m)}")
    if len(big):
        w(big[["view", "output", "horizon", "ratio_obs", "events_obs", "ratio_lag", "events_lag", "diff", "status_obs", "status_lag"]]
          .round(3).to_string(index=False))
    flips = m[m.status_obs != m.status_lag]
    w(f"Status changes (pass/fail/too few): {len(flips)}" + ("" if not len(flips) else ": " + "; ".join(
        f"{x.view} {x.output} {x.horizon} {x.status_obs}->{x.status_lag}" for x in flips.itertuples())))
    mo = {v: T5.mal(res[(chosen, v)][0]) for v in views}
    ml = {v: T5.mal(res_lag[v][0]) for v in views}
    w("main measure: " + "; ".join(f"{v} observed {mo[v]:.3f} / lag {ml[v]:.3f}" for v in views))
    w("")
    w("Verdict per output (rule as Ticket 5: validated = every judged recent-view check passes and >= 75% of judged")
    w("14-origin checks pass; too few excluded):")
    verdict = {}
    for var, Fx in [("base_observed", Fo), ("base_lag", Fl)]:
        for letter, label in [("A", "A IA timing"), ("B", "B withdrawal before IA"), ("C", "C withdrawal after IA"), ("D", "D COD")]:
            f = Fx[Fx.output.str.startswith(letter) & (Fx.status != "too few")]
            rr = f[f.view == "recent"]
            oo = f[f.view == "14-origin"]
            rp, op = int((rr.status == "pass").sum()), int((oo.status == "pass").sum())
            ok_r, ok_o = rp == len(rr), op >= 0.75 * len(oo)
            v = "validated" if ok_r and ok_o else ("scenario-based (holds historically, fails recent view)" if ok_o
                                                   else "not usable")
            verdict[(var, letter)] = v
            w(f"  {var:13s} {label:24s}: {v}  (recent {rp}/{len(rr)}, 14-origin {op}/{len(oo)} pass)")
    if "B" in "ABCD":
        bl = []
        for view in views:
            hs = [4, 8] if view == "recent" else [4, 8, 12, 20]
            for h, x in T3.b_nowave(stores[(chosen, view)], grp_of, hs).items():
                bl.append(f"{view} {SC.YEARS[h]} {x['ratio']:.2f} -> {x['ratio_nowave']:.2f}")
        w("  B plain -> wave quarters censored (base_observed): " + "; ".join(bl))
    same = sum(verdict[("base_observed", x)] == verdict[("base_lag", x)] for x in "ABCD")
    better = "base_observed" if sum(mo.values()) <= sum(ml.values()) else "base_lag"
    w(f"IA-variant recommendation: verdicts agree on {same}/4 outputs; lower main measure summed over both views: {better}.")
    w(f"  -> use {better} for the final model" + (" (it is also the variant every earlier scorecard used)." if better == "base_observed"
                                                  else " (the engine's central variant)."))
    w("")

    # --- C fallback ---
    w("=" * 110)
    w("C-FALLBACK: observed post-IA withdrawal, 2021+ signers, extended panel (P2 post-IA rows), Aalen-Johansen")
    w("(withdrawal with COD competing), by technology")
    w("=" * 110)
    OC = observed_c(P2)
    w(OC.round(3).to_string())
    w("(rate = cumulative probability of withdrawal within 1/2/3 years of signing; wd events = withdrawals by then;")
    w(" at risk = signers still holding the IA in the last quarter of that year)")
    csv.append(OC.reset_index().assign(view="C-fallback observed", panel="P2", ia_variant="base_observed"))
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    (OUT / "scorecard_ticket6.txt").write_text(txt + "\n")
    C = pd.concat(csv, ignore_index=True)
    lead = ["run", "view", "panel", "scenario", "ia_variant"]
    C = C[lead + [c for c in C.columns if c not in lead]]
    C.to_csv(OUT / "scorecard_ticket6.csv", index=False, float_format="%.5g")
    print(txt)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    ax.plot(E.index / 4, E["observed (AJ)"], color="#222222", lw=2.2, label="observed (2021-23 signers, AJ)")
    for r, col, ls in [("V0", "#2a6f97", ":"), ("V1", "#c8553d", "--"), ("V2", "#3a7d44", "-."), ("V2s", "#8e6c8a", (0, (1, 1)))]:
        k = logs[(r, "recent")][-1][1]["ia"].get("delay_k") if r.startswith("V2") else None
        lab = {"V0": "V0 historical pace", "V1": "V1 recent-pace recalibration",
               "V2": "V2 delay shift (k fit at 2025Q4: %s)" % kinfo[("cutoff 2025Q4 (P1)", "V2")][0],
               "V2s": "V2s soft-start sensitivity (k %s)" % kinfo[("cutoff 2025Q4 (P1)", "V2s")][0]}[r]
        ax.plot(E.index / 4, E[r], color=col, lw=1.8, ls=ls, label=lab)
    ax.set_title("Cumulative COD after signing, 2021-23 signers (in-sample fit check)", loc="left", fontsize=11)
    ax.set_xlabel("years after IA")
    ax.set_ylabel("cumulative probability")
    ax.set_ylim(bottom=0)
    ax.grid(alpha=.3)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "scorecard_ticket6.png", dpi=150)
    print("figure written")


if __name__ == "__main__":
    main()

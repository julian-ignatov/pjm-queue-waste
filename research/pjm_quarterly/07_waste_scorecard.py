"""Ticket 1: waste-estimator scorecard for the PJM stage model. No model changes.

Scores the current stage model the way the waste tool uses it. At each validation origin O
(the 14 origins of 04_validation_snapshots.py, 2011Q4-2024Q4), the production ridge spec is
re-fit on rows with cal_q <= O only. Every project still waiting after O is simulated forward
from its actual stage and age, and predicted cumulative probabilities are compared with
realized outcomes.

Outputs (cumulative probability within h quarters):
  A  IA                     studies at origin, from origin, 1/2/3/5 y
  B  pre-IA withdrawal      studies at origin, from origin, 1/2/3/5 y
  C  post-IA withdrawal     C_holders: IA held at origin, from origin, 1/2/3 y
                            C_signers: signed IA after origin, from the IA quarter, 1/2/3 y
  D  COD                    D_all: every active project, from origin, 1/2/3/5 y
                            D_holders: IA held at origin, from origin, 1/2/3 y
                            D_signers: signed IA after origin, from the IA quarter, 1/2/3 y

Prediction: the production simulator (pjmq.simulate) moves probability mass exactly through the
model's quarterly probabilities. There is no sampling, so there are no simulation draws to set
(draws = 0; results are exact for the model).

C_signers / D_signers: each project that actually signed IA within the origin's follow-up window
is simulated from its signing state (IA stage, age 1, covariates at the signing quarter) with
the model trained to O. This scores "given a project has signed, what does the model say about
its post-IA path", which is how the tool uses the post-IA outputs. It does not test IA timing,
which A covers.

Observed: Aalen-Johansen cumulative incidence (discrete quarters, competing risks), censored at
2025Q4. For origin-based outputs the pooled horizon-h rows use only origins with at least h
quarters of follow-up (the harness rule), so there is no censoring inside those rows and AJ
equals the observed share. For signer-based outputs follow-up varies by signing quarter and AJ
handles the censoring.

Environments (intercepts; coefficients are the same):
  long-run   trained intercepts, no anchoring. The tool's default and the best-calibrated
             environment in the earlier validation.
  anchor     production anchor: intercepts matched to the origin year's actual counts.

Pass rule (proposed in the ticket, to confirm): predicted/observed within 0.80-1.25 pooled at
every horizon and in every pooled breakdown cell with >= 30 events. Calendar-year calibration
is reported separately and does not enter pass/fail.

Views (--view, Ticket 12): "all" (default) scores the 14 origins pooled, as above. "present" keeps the origins
from 2021Q1 on (2021Q4-2024Q4) and scores only projects active at those origins; a horizon is scored on the
present origins with full follow-up (12q: 2021Q4-2022Q4). Later tickets select origins with view_origins(view).

Inputs:  outputs/variants10.pkl (01_data_variants.py), central variant base/observed.
Outputs: outputs/scorecard_baseline.csv, outputs/scorecard_baseline.txt,
         outputs/scorecard_baseline.png  (--view present: scorecard_baseline_present.*)
"""
import argparse
import pickle
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from _paths import OUT  # noqa: E402  (adds model/ to sys.path)
from pjmq import final_model, simulate  # noqa: E402
from pjmq.features import tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor  # noqa: E402
from pjmq.model import STAGES, outcome_index  # noqa: E402

T0 = time.time()
pd.set_option("display.width", 250)

# --- harness settings (04_validation_snapshots.py) ---------------------------------------------
END = pd.Period("2025Q4", freq="Q")
ORIGINS = [pd.Period(f"{y}Q4", freq="Q") for y in range(2011, 2025)]
PRESENT_START = pd.Period("2021Q1", freq="Q")
VIEWS = {"all": ORIGINS, "present": [o for o in ORIGINS if o >= PRESENT_START]}


def view_origins(view="all"):
    """Harness origins for a view: 'all' = the 14 origins, 'present' = origins from 2021Q1 on."""
    return list(VIEWS[view])

TRAIN_START = "2005Q1"
VARIANT = ("base", "observed")
SIM_H = 20                     # simulate the full 5 years from every origin
SIGNER_H = 12                  # post-IA outputs go to 3 years

MIN_EVENTS = 30
PASS_LO, PASS_HI = 0.80, 1.25
YEARS = {4: "1y", 8: "2y", 12: "3y", 20: "5y"}

OUTPUTS = {  # name: (population, horizons, label)
    "A_IA": ("studies", [4, 8, 12, 20], "IA (in studies at origin)"),
    "B_wd_preIA": ("studies", [4, 8, 12, 20], "Withdraw before IA (in studies at origin)"),
    "C_wd_postIA_holders": ("ia", [4, 8, 12], "Withdraw after IA (holds IA at origin)"),
    "C_wd_postIA_signers": ("signers", [4, 8, 12], "Withdraw after IA (signed after origin, from IA)"),
    "D_COD_all": ("all", [4, 8, 12, 20], "COD (all active at origin)"),
    "D_COD_holders": ("ia", [4, 8, 12], "COD (holds IA at origin)"),
    "D_COD_signers": ("signers", [4, 8, 12], "COD (signed after origin, from IA)"),
}
BREAKDOWNS = ["pooled", "age", "stage_at_origin", "tech", "size", "cohort"]


# --- environments ------------------------------------------------------------------------------
def shift_on(fits, rows_by_stage):
    out = {}
    for st, f in fits.items():
        r = rows_by_stage[st]
        out[st] = intercept_shift(linear_predictor(f, r), outcome_index(r, st).to_numpy())[0]
    return out


def env_shifts(fits, P, O):
    return {
        "long-run": {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits},
        "anchor": shift_on(fits, {st: P[(P.stage == st) & (P.cal_year == O.year)] for st in fits}),
    }


# --- observed: Aalen-Johansen ------------------------------------------------------------------
def aj_cif(T, E, k, hmax):
    """Discrete-time Aalen-Johansen CIF for event code k at t = 1..hmax.

    T: quarter of the event or of censoring (>= 1); E: event code, 0 = censored after T.
    """
    T = np.asarray(T, int)
    E = np.asarray(E, int)
    S, cif, out = 1.0, 0.0, np.full(hmax, np.nan)
    for t in range(1, hmax + 1):
        n = np.sum(T >= t)
        if n == 0:
            break
        d_all = np.sum((T == t) & (E > 0))
        d_k = np.sum((T == t) & (E == k))
        cif += S * d_k / n
        S *= 1 - d_all / n
        out[t - 1] = cif
    return out


# --- per-origin records --------------------------------------------------------------------------
def default_fit(P, O, train_start):
    return {st: fit_stage_ridge(P, st, (train_start, str(O)), lam=final_model.LAM) for st in STAGES}


def default_sim(prof, rows, horizon, fits, shifts, start_ord):
    """Production simulator. rows / start_ord (first simulated quarter per profile) are unused
    here; variant simulators use them for calendar inputs."""
    return simulate.simulate(prof, horizon, fits=fits, shifts=shifts)


def origin_records(P, pr, O, train_start=TRAIN_START, fit_fn=default_fit, sim_fn=default_sim,
                   env_names=("long-run", "anchor")):
    H = min(SIM_H, END.ordinal - O.ordinal)
    fits = fit_fn(P, O, train_start)
    if "anchor" in env_names:
        envs = env_shifts(fits, P, O)
    else:
        envs = {"long-run": {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits}}
    envs = {e: envs[e] for e in env_names}

    act = simulate.active_after(P, str(O)).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    p = pr.loc[act.project_key]
    o = O.ordinal
    exit_rel = np.array([q.ordinal - o if fin != "censored" else np.nan
                         for q, fin in zip(p.end_q, p.final_event)], float)
    ia_rel = np.array([q.ordinal - o if pd.notna(q) else np.nan for q in p.ia_q_panel], float)
    base = pd.DataFrame({
        "origin": str(O), "H": H, "project_key": act.project_key.to_numpy(),
        "stage": act.stage.to_numpy(), "age_total": act.age_total.to_numpy() + 1,
        "tech": tech_group(act.type_clean).to_numpy(), "mw": act.mw.to_numpy(),
        "q_year": act.q_year.to_numpy(), "final": p.final_event.to_numpy(),
        "exit_rel": exit_rel, "ia_rel": ia_rel,
    })

    # Signers: studies at origin, signed IA inside the follow-up window.
    sig_mask = (base.stage == "studies") & (base.ia_rel >= 1) & (base.ia_rel <= H)
    sig = base[sig_mask].copy()
    sign_rows = P[(P.outcome == 2) & P.project_key.isin(sig.project_key)
                  & (P.cal_q > str(O))].drop_duplicates("project_key").set_index("project_key")
    sign_rows = sign_rows.loc[sig.project_key].reset_index()
    sign_rows["stage"] = "ia"
    sign_rows["age_state"] = 1
    sig_prof = simulate.profiles_from_rows(sign_rows)
    # times measured from the signing quarter
    sig["fu"] = END.ordinal - (o + sig.ia_rel)                    # quarters observed after IA
    sig["exit_from_ia"] = sig.exit_rel - sig.ia_rel

    recs = {}
    for ename, sh in envs.items():
        sim = sim_fn(prof, act, SIM_H, fits, sh, np.full(len(prof), O.ordinal + 1))
        n = len(prof)
        W = {c: sim[c].to_numpy().reshape(n, SIM_H)
             for c in ["p_ia", "p_withdraw", "p_cod", "p_withdraw_studies", "p_withdraw_ia"]}
        d = base.copy()
        d["env"] = ename
        inc = {"A_IA": W["p_ia"], "B_wd_preIA": W["p_withdraw_studies"],
               "C_wd_postIA_holders": W["p_withdraw"], "D_COD_all": W["p_cod"],
               "D_COD_holders": W["p_cod"]}
        s2 = (sim_fn(sig_prof, sign_rows, SIGNER_H, fits, sh, (o + sig.ia_rel.to_numpy()).astype(int) + 1)
              if len(sig_prof) else None)
        ds = sig.copy()
        ds["env"] = ename
        inc_s = {}
        if s2 is not None:
            m = len(sig_prof)
            inc_s = {"C_wd_postIA_signers": s2["p_withdraw"].to_numpy().reshape(m, SIGNER_H),
                     "D_COD_signers": s2["p_cod"].to_numpy().reshape(m, SIGNER_H)}
        recs[ename] = (d, inc, ds, inc_s)
    return recs, len(act), int(sig_mask.sum())


# --- observed event coding per output ----------------------------------------------------------
def event_coding(d, name):
    """(T, E, k) with T the event/censor quarter from the clock start and k the target code."""
    if name in ("C_wd_postIA_signers", "D_COD_signers"):
        ex = d.exit_from_ia.to_numpy()
        fu = d.fu.to_numpy()
        fin = d.final.to_numpy()
        has = ~np.isnan(ex) & (ex <= fu)
        T = np.where(has, ex, fu)
        E = np.where(has & (fin == "withdrawn"), 1, np.where(has & (fin == "cod"), 2, 0))
        T = np.maximum(T, 0)      # fu can be 0 for a 2025Q4 signer: no follow-up
        return T.astype(int), E, (1 if name.startswith("C") else 2)
    H = d.H.to_numpy()
    ex = d.exit_rel.to_numpy()
    ia = d.ia_rel.to_numpy()
    fin = d.final.to_numpy()
    if name in ("A_IA", "B_wd_preIA"):
        # first event from studies: IA, withdrawal before IA, COD without IA
        t_ia = np.where(ia >= 1, ia, np.inf)
        t_ex = np.where(np.isnan(ex), np.inf, ex)
        first = np.minimum(t_ia, t_ex)
        code = np.where(t_ia <= t_ex, 1, np.where(fin == "withdrawn", 2, 3))
    else:
        first = np.where(np.isnan(ex), np.inf, ex)
        code = np.where(fin == "withdrawn", 1, 2)
    obs = first <= H
    T = np.where(obs, first, H).astype(int)
    E = np.where(obs, code, 0)
    k = {"A_IA": 1, "B_wd_preIA": 2, "C_wd_postIA_holders": 1, "D_COD_all": 2, "D_COD_holders": 2}[name]
    return T, E, k


def population(d, pop):
    if pop == "studies":
        return d.stage == "studies"
    if pop == "ia":
        return d.stage == "ia"
    return pd.Series(True, index=d.index)


# --- breakdown cells ---------------------------------------------------------------------------
def add_cells(d, mw_cuts):
    d = d.copy()
    d["pooled"] = "all"
    d["age"] = pd.cut(d.age_total, [0, 7, 15, np.inf], labels=["<2y", "2-4y", "4+y"]).astype(str)
    d["stage_at_origin"] = d.stage.map({"studies": "in studies", "ia": "holds IA"})
    d["size"] = pd.cut(d.mw, [-np.inf, mw_cuts[0], mw_cuts[1], np.inf],
                       labels=[f"small (<={mw_cuts[0]:.0f} MW)",
                               f"mid ({mw_cuts[0]:.0f}-{mw_cuts[1]:.0f} MW)",
                               f"large (>{mw_cuts[1]:.0f} MW)"]).astype(str)
    d["cohort"] = np.where(d.q_year < 2016, "pre-2016", "2016+")
    return d


def score_cell(d, cum, name, h, origin_based):
    """(n, n_complete, events, pred, obs) for one cell at horizon h."""
    if origin_based:
        keep = (d.H >= h).to_numpy()
        d, cum = d[keep], cum[keep]
    if len(d) == 0:
        return None
    T, E, k = event_coding(d, name)
    obs = aj_cif(T, E, k, h)[h - 1]
    events = int(np.sum((E == k) & (T <= h)))
    complete = int(np.sum((T >= h) | (E > 0)))
    return dict(n=len(d), n_complete=complete, events=events,
                pred=float(cum[:, h - 1].mean()), obs=float(obs))


def auc(p, y):
    n1 = y.sum()
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(p).rank().to_numpy()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)




# --- run -------------------------------------------------------------------------------------
def load_panel():
    V = pickle.load(open(OUT / "variants10.pkl", "rb"))
    return V[VARIANT]["panel"], V[VARIANT]["projects"].set_index("project_key")


def collect(P, pr, origins, env_names=("long-run", "anchor"), **kw):
    """Per-origin records for every origin, grouped by environment."""
    per_env = {e: {"d": [], "inc": {k: [] for k in OUTPUTS}, "ds": []} for e in env_names}
    for O in origins:
        recs, n_act, n_sig = origin_records(P, pr, O, env_names=env_names, **kw)
        for e, (d, inc, ds, inc_s) in recs.items():
            per_env[e]["d"].append(d)
            per_env[e]["ds"].append(ds)
            for k, v in {**inc, **inc_s}.items():
                per_env[e]["inc"][k].append(v)
        print(f"{O}: active {n_act}, signers {n_sig}  ({time.time() - T0:.0f}s)", flush=True)
    return per_env

def score(per_env, auc_hs=(8, 12), outputs=OUTPUTS):
    """Scorecard tables from collected records: (R, CAL, AUC, CURVES, mw_cuts, out_csv)."""
    mw_cuts = None
    rows, cal_rows, auc_rows, curves = [], [], [], []
    for env, store in per_env.items():
        D = pd.concat(store["d"], ignore_index=True)
        DS = pd.concat(store["ds"], ignore_index=True)
        if mw_cuts is None:
            mw_cuts = np.quantile(D.mw, [1 / 3, 2 / 3])
        D, DS = add_cells(D, mw_cuts), add_cells(DS, mw_cuts)
        CUM = {k: np.cumsum(np.vstack(v), axis=1) for k, v in store["inc"].items() if v}
        INC = {k: np.vstack(v) for k, v in store["inc"].items() if v}

        for name, (pop, hs, _) in outputs.items():
            signer = pop == "signers"
            base = DS if signer else D
            cum = CUM[name]
            m = population(base, pop).to_numpy()
            dd, cc = base[m].reset_index(drop=True), cum[m]
            for h in hs:
                for bd in BREAKDOWNS:
                    for cell, idx in dd.groupby(bd).groups.items():
                        idx = np.asarray(idx)
                        sub, sc = dd.loc[idx], cc[idx]
                        # pooled across origins, then each origin
                        for org, sel in [("pooled", np.ones(len(sub), bool))] + \
                                [(o, (sub.origin == o).to_numpy()) for o in sorted(sub.origin.unique())]:
                            r = score_cell(sub[sel], sc[sel], name, h, not signer)
                            if r is None or (org != "pooled" and not signer and sub[sel].H.iloc[0] < h):
                                continue
                            rows.append(dict(env=env, output=name, horizon_q=h, horizon=YEARS[h],
                                             breakdown=bd, cell=str(cell), origin=org, **r))
            # predicted vs observed curves, pooled across origins
            hmax = max(hs)
            for t in range(1, hmax + 1):
                r = score_cell(dd, cc, name, t, not signer)
                if r:
                    curves.append(dict(env=env, output=name, t=t, pred=r["pred"], obs=r["obs"], n=r["n"]))

            # calendar year of the outcome (predicted increments vs observed events, t <= follow-up)
            inc = INC[name][m]
            if signer:
                start = np.array([pd.Period(o, freq="Q").ordinal for o in dd.origin]) + dd.ia_rel.to_numpy().astype(int)
                fu = dd.fu.to_numpy()
                T, E, k = event_coding(dd, name)
            else:
                start = np.array([pd.Period(o, freq="Q").ordinal for o in dd.origin])
                fu = dd.H.to_numpy()
                T, E, k = event_coding(dd, name)
            hlim = inc.shape[1]
            pred_by, obs_by = {}, {}
            for t in range(1, hlim + 1):
                live = fu >= t
                yrs = pd.PeriodIndex.from_ordinals(start[live] + t, freq="Q").year
                for y, v in pd.Series(inc[live, t - 1]).groupby(np.asarray(yrs)).sum().items():
                    pred_by[y] = pred_by.get(y, 0) + v
                hit = live & (T == t) & (E == k)
                for y, c in pd.Series(np.ones(hit.sum())).groupby(
                        np.asarray(pd.PeriodIndex.from_ordinals(start[hit] + t, freq="Q").year)).sum().items():
                    obs_by[y] = obs_by.get(y, 0) + c
            for y in sorted(set(pred_by) | set(obs_by)):
                cal_rows.append(dict(env=env, output=name, breakdown="calendar_year", cell=str(y),
                                     origin="pooled", pred_events=pred_by.get(y, 0.0),
                                     events=int(obs_by.get(y, 0))))

            # ranking: time-dependent (cumulative/dynamic) AUC for A and B at 2 and 3 years
            if name in ("A_IA", "B_wd_preIA"):
                for h in auc_hs:
                    keep = (dd.H >= h).to_numpy()
                    d2, c2 = dd[keep], cc[keep]
                    T, E, k = event_coding(d2, name)
                    y = ((E == k) & (T <= h)).astype(int)
                    per = [auc(c2[(d2.origin == o).to_numpy(), h - 1], y[(d2.origin == o).to_numpy()])
                           for o in d2.origin.unique()] or [np.nan]
                    auc_rows.append(dict(env=env, output=name, horizon=YEARS[h],
                                         auc_pooled=auc(c2[:, h - 1], y),
                                         auc_origin_median=float(np.nanmedian(per)),
                                         auc_origin_min=float(np.nanmin(per)),
                                         auc_origin_max=float(np.nanmax(per)),
                                         n=len(y), events=int(y.sum()), origins=len(per)))

    R = pd.DataFrame(rows)
    R["ratio"] = R.pred / R.obs.replace(0, np.nan)
    R["flag"] = np.where(R.events < MIN_EVENTS, "too few to judge", "")
    CAL = pd.DataFrame(cal_rows)
    CAL["ratio"] = CAL.pred_events / CAL.events.replace(0, np.nan)
    CAL["flag"] = np.where(CAL.events < MIN_EVENTS, "too few to judge", "")
    AUC = pd.DataFrame(auc_rows)
    for a in AUC.itertuples():
        m = (R.env == a.env) & (R.output == a.output) & (R.horizon == a.horizon) & (R.breakdown == "pooled") & (R.origin == "pooled")
        R.loc[m, "auc"] = a.auc_pooled
    CURVES = pd.DataFrame(curves)

    out_csv = pd.concat([R, CAL.rename(columns={"pred_events": "pred"}).assign(obs=lambda x: x.events)],
                        ignore_index=True)
    out_csv["pass_band"] = out_csv.ratio.between(PASS_LO, PASS_HI)
    cols = ["env", "output", "horizon", "horizon_q", "breakdown", "cell", "origin", "n", "n_complete",
            "events", "pred", "obs", "ratio", "pass_band", "flag", "auc"]
    return R, CAL, AUC, CURVES, mw_cuts, out_csv[cols]

# --- summary --------------------------------------------------------------------------------------
def inband(x):
    return PASS_LO <= x <= PASS_HI


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--view", choices=sorted(VIEWS), default="all",
                    help="all = 14 origins 2011Q4-2024Q4 (default); present = origins from 2021Q1 on")
    view = ap.parse_args(argv).view
    origins = view_origins(view)
    stem = "scorecard_baseline" + ("" if view == "all" else f"_{view}")
    P, pr = load_panel()
    if view != "all":   # active at a present origin; signers and observed outcomes as in the full view
        print(f"view {view}: origins {', '.join(map(str, origins))}", flush=True)
    per_env = collect(P, pr, origins)
    R, CAL, AUC, CURVES, mw_cuts, out_csv = score(per_env)
    out_csv.to_csv(OUT / f"{stem}.csv", index=False, float_format="%.5g")
    lines = []

    w = lines.append
    w("WASTE-ESTIMATOR SCORECARD, PJM stage model (baseline, no model changes)"
      + ("" if view == "all" else f"  [view: {view}]"))
    w(f"Data: variant {'/'.join(VARIANT)}, training {TRAIN_START} to each origin, ridge lambda {final_model.LAM}.")
    w(f"Origins: {len(origins)} ({origins[0]}-{origins[-1]}); outcomes censored at {END}.")
    w("Simulation: exact probability propagation (pjmq.simulate), 0 random draws.")
    w(f"Pass rule: pred/obs in [{PASS_LO:.2f}, {PASS_HI:.2f}] pooled, and in every pooled breakdown cell "
      f"with >= {MIN_EVENTS} events. Cells below that are 'too few to judge'.")
    w(f"Size terciles: <= {mw_cuts[0]:.0f} MW, {mw_cuts[0]:.0f}-{mw_cuts[1]:.0f} MW, > {mw_cuts[1]:.0f} MW.")
    w("Horizons pooled over origins with full follow-up ("
      + ("5y: origins 2011Q4-2020Q4" if view == "all" else "no 5y; 3y: 2021Q4-2022Q4, 2y: 2021Q4-2023Q4")
      + "). Signer outputs use AJ with censoring.")
    w("")
    summ = []
    for env in per_env:
        w("=" * 110)
        w(f"ENVIRONMENT: {env}")
        w("=" * 110)
        hdr = f"{'output':22s} {'hzn':>3s} {'n':>6s} {'events':>6s} {'pred':>6s} {'obs':>6s} {'ratio':>6s}  {'worst judged cell (ratio, events)':48s} {'cells fail':>10s}  result"
        w(hdr)
        for name, (pop, hs, label) in OUTPUTS.items():
            for h in hs:
                g = R[(R.env == env) & (R.output == name) & (R.horizon_q == h) & (R.origin == "pooled")]
                if not (g.breakdown == "pooled").any():   # no origin in this view has h quarters of follow-up
                    w(f"{name:22s} {YEARS[h]:>3s}  no origin with {h} quarters of follow-up in this view")
                    continue
                p0 = g[g.breakdown == "pooled"].iloc[0]
                cells = g[(g.breakdown != "pooled") & (g.events >= MIN_EVENTS)].copy()
                cells["dev"] = np.abs(np.log(cells.ratio))
                nfail = int((~cells.ratio.apply(inband)).sum())
                if len(cells):
                    wc = cells.loc[cells.dev.idxmax()]
                    worst = f"{wc.breakdown}={wc.cell} ({wc.ratio:.2f}, {int(wc.events)})"
                else:
                    worst = "none with >= 30 events"
                judged = p0.events >= MIN_EVENTS
                ok = judged and inband(p0.ratio) and nfail == 0
                res = "PASS" if ok else ("too few" if not judged else "FAIL")
                w(f"{name:22s} {YEARS[h]:>3s} {int(p0.n):6d} {int(p0.events):6d} {p0.pred:6.3f} {p0.obs:6.3f} "
                  f"{p0.ratio:6.2f}  {worst:48s} {nfail:4d}/{len(cells):<5d}  {res}")
                summ.append(dict(env=env, output=name, horizon=YEARS[h], pooled_ratio=p0.ratio,
                                 worst=worst, result=res))
        w("")
        w("Ranking (cumulative/dynamic AUC; cases = event by h, controls = everyone else):")
        w(AUC[AUC.env == env].drop(columns="env").round(3).to_string(index=False))
        w("")
        w("Calendar year of the outcome: predicted events / observed events (pooled origins, t <= follow-up):")
        c = CAL[(CAL.env == env) & CAL.output.isin(["A_IA", "B_wd_preIA", "C_wd_postIA_holders", "D_COD_all"])]
        c = c[c.cell.astype(int).between(2012, 2025)]
        piv = c.pivot_table(index="cell", columns="output", values="ratio")
        ev = c.pivot_table(index="cell", columns="output", values="events")
        tab = piv.round(2).astype(str) + " (" + ev.fillna(0).astype(int).astype(str) + ")"
        tab = tab.where(ev >= MIN_EVENTS, tab + "*")
        w(tab.to_string())
        w("  * fewer than 30 observed events: too few to judge")
        w("")
    S = pd.DataFrame(summ)
    w("=" * 110)
    w("BOTTOM LINE")
    for env in per_env:
        s = S[S.env == env]
        w(f"  {env:9s}: {int((s.result == 'PASS').sum())} of {len(s)} output x horizon checks pass "
          f"(pooled ratio in band: {int(s.pooled_ratio.apply(inband).sum())} of {len(s)}).")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(lines)
    (OUT / f"{stem}.txt").write_text(txt + "\n")
    print(txt)

    # --- figure -----------------------------------------------------------------------------------
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        panels = [("A  IA (in studies at origin)", ["A_IA"]),
                  ("B  Withdraw before IA (in studies at origin)", ["B_wd_preIA"]),
                  ("C  Withdraw after IA", ["C_wd_postIA_holders", "C_wd_postIA_signers"]),
                  ("D  COD", ["D_COD_all", "D_COD_holders", "D_COD_signers"])]
        sub = {"A_IA": "", "B_wd_preIA": "", "C_wd_postIA_holders": "holds IA at origin",
               "C_wd_postIA_signers": "signed after origin (from IA)", "D_COD_all": "all active",
               "D_COD_holders": "holds IA at origin", "D_COD_signers": "signed after origin (from IA)"}
        colors = ["#2a6f97", "#c8553d", "#6a994e"]
        fig, axes = plt.subplots(2, 2, figsize=(12, 8.5))
        for ax, (title, names) in zip(axes.flat, panels):
            for nm, col in zip(names, colors):
                obs = CURVES[(CURVES.env == "long-run") & (CURVES.output == nm)]
                lab = sub[nm]
                ax.plot(obs.t / 4, obs.obs, color=col, lw=2.2, label=f"observed {lab}".strip())
                for env, ls in [("long-run", "--"), ("anchor", ":")]:
                    c = CURVES[(CURVES.env == env) & (CURVES.output == nm)]
                    ax.plot(c.t / 4, c.pred, color=col, lw=1.6, ls=ls, label=f"predicted, {env} {lab}".strip())
            ax.set_title(title, fontsize=11, loc="left")
            ax.set_xlabel("years after origin (or after IA for signers)")
            ax.set_ylabel("cumulative probability")
            ax.set_ylim(bottom=0)
            ax.grid(alpha=.3)
            ax.legend(fontsize=7, frameon=False, loc="upper left")
        fig.suptitle("PJM stage model: predicted vs observed cumulative incidence, pooled over origins "
                     + ("(5y uses origins 2011Q4-2020Q4)" if view == "all" else f"({view} view: {origins[0]}-{origins[-1]})"),
                     fontsize=11)
        fig.tight_layout()
        fig.savefig(OUT / f"{stem}.png", dpi=150)
        print("figure written")
    except ImportError:
        print("matplotlib not installed: figure skipped")


if __name__ == "__main__":
    main()

"""Ticket 12: "present" view of the scorecard, plus log loss and waste-dollar error. No model changes.

Views (07_waste_scorecard.view_origins):
  present  harness origins from 2021Q1 on (2021Q4, 2022Q4, 2023Q4, 2024Q4), scored only on projects active at
           that origin. A horizon uses the origins with full follow-up to 2025Q4 (4q: all four, 8q: 2021Q4-2023Q4,
           12q: 2021Q4-2022Q4), so nothing inside a scored row is censored.
  all      the existing pooled view: the 14 origins 2011Q4-2024Q4 (training from 2005Q1).

Models, each re-fit on rows with cal_q <= origin (out of sample), long-run intercepts, exact probability chains:
  pjm_beta_v1        engine v1 conventions: production ridge spec (lambda 3) fit on the central base/lag variant with
                     the 2021+ cohort merged into 2016-20 (engine.artifact.COHORT_COLLAPSE); pjmq.simulate.
  pjm_beta_v2        engine v2 conventions: pjmq.model_v2.fit on the central base/observed variant; transition tables
                     with the observed 2021+ post-IA withdrawal hazards (apply_c=True, as shipped).
  pjm_beta_v2_modelC sensitivity: the same v2 fit with the model's own post-IA withdrawal (apply_c=False). The shipped
                     hazards are fixed rates from 2021+ signers followed to 2026Q3, so in the present view they are partly
                     in sample for withdrawal after IA; this row shows the out-of-sample alternative.
  trailing_8q        baseline: each origin's observed one-quarter rates over the 8 quarters ending at the origin, by stage
                     x technology (shrunk toward the stage's all-technology rate with 20 pseudo-rows), held constant
                     and chained forward.
Scoring truth is the base/observed panel for every model (stage at origin, IA quarter, exit), as in the harness.
Queue position: each project's own mw_ahead / n_ahead, as in every earlier scorecard (the engine uses ref_pos_v1).

State at horizon h (a partition; probabilities sum to 1):
  in_studies  still in studies           holds_ia  signed IA, still waiting
  wd_pre      withdrew before IA          wd_post   withdrew after IA          cod  reached COD (with or without IA)
Outcomes scored (cumulative incidence by h; validated horizons from the v2 manifest, Ticket 7b):
  ia                IA signed by h            projects in studies at origin   validated 12q
  withdraw_pre_ia   wd_pre by h               projects in studies at origin   validated 4q
  withdraw_post_ia  wd_post by h              all active at origin            validated 12q
  cod               COD by h                  all active at origin            validated 12q
  still_waiting     in_studies or holds_ia    all active at origin            validated 4q
  8q is shown for every outcome; it is beyond the validated horizon for withdraw_pre_ia and still_waiting.

Metrics:
  calibration  pred / obs (mean predicted probability / observed share), pooled, by technology and by stage at
               origin; cells with < 30 events are 'too few to judge'. withdraw_pre_ia is also shown with wave-quarter
               withdrawals censored (Ticket 7b's measure, Aalen-Johansen), for context.
  log loss     5-state multinomial log loss of the state at h, and one-vs-rest binary log loss per outcome; model vs
               trailing_8q; skill = 1 - LL_model / LL_baseline (> 0 beats the baseline). 95% interval on the
               difference from a project-clustered paired bootstrap (500 draws). Probabilities floored at 1e-6.
  waste $      expected waste = sum over states of P(state at h) x cost(state, MW); realized = cost(realized state).
               Summed error (expected - realized, pooled and by tech) and mean absolute error per project.

Cost table: the engine has no path-cost table and the site estimates no dollar waste yet (README). The only dollar
schedule the tool shows is PJM Manual 14H "money at risk on withdrawal" (data/estimator_track.json, manual_14h). The
default table applies it to every project: withdraw before IA = 10% of the study-deposit tier + 50% of RD1
($4,000/MW, Phase I through Decision Point I); withdraw after IA = 10% of the tier + 100% of RD1; every other state
$0. That schedule is for the new cycle process, which the 2021-2024 projects were not under, so the dollars are a
proxy of the right shape, not an estimate. Pass --cost-table <json> to swap in a real table (format: see
out/scorecard/waste_cost_table.json, written on every run).

Usage (from research/pjm_quarterly, pinned env model/.venv):
  python 24_ticket12_present_view.py                  # both views, present printed first
  python 24_ticket12_present_view.py --view present   # one view
Outputs (repo root out/scorecard/): present_view.csv, all_view.csv (aggregates only), present_view.md, present_view.txt,
         waste_cost_table.json, ticket12_records.pkl (per-project; git-ignored by *.pkl)
"""
import argparse
import copy
import importlib
import json
import pickle
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from _paths import OUT, ROOT  # noqa: E402  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
from engine.artifact import CENTRAL, CENTRAL_V2, COHORT_COLLAPSE  # noqa: E402
from pjmq import final_model, simulate  # noqa: E402
from pjmq import model_v2 as M2  # noqa: E402
from pjmq.features import tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge  # noqa: E402
from pjmq.model import STAGES  # noqa: E402

T0 = time.time()
DIR = ROOT / "out" / "scorecard"         # repo-root out/<topic>/, as Ticket 11 (out/inventory)
DIR.mkdir(parents=True, exist_ok=True)
HMAX = 12
HS = [4, 8, 12]
STATES = ["in_studies", "holds_ia", "wd_pre", "wd_post", "cod"]
OUTCOMES = {  # name: (population, label, validated horizon in quarters)
    "ia": ("studies", "IA signed (in studies at origin)", 12),
    "withdraw_pre_ia": ("studies", "Withdraw before IA (in studies at origin)", 4),
    "withdraw_post_ia": ("all", "Withdraw after IA (all active)", 12),
    "cod": ("all", "COD (all active)", 12),
    "still_waiting": ("all", "Still waiting (all active)", 4),
}
MODELS = ["pjm_beta_v1", "pjm_beta_v2", "pjm_beta_v2_modelC", "trailing_8q"]
BASE = "trailing_8q"
EPS = 1e-6
SHRINK = 20
TRAIL = 8
N_BOOT = 500
MIN_EVENTS = SC.MIN_EVENTS
LO, HI = SC.PASS_LO, SC.PASS_HI


# --- cost table ----------------------------------------------------------------------------------------------

def default_cost_table():
    m = json.loads((ROOT / "data" / "estimator_track.json").read_text())["manual_14h"]
    share = {p["key"]: p["rd1_at_risk"] for p in m["phases"]}
    nr = m["study_deposit_nonrefundable"]
    zero = {"study_deposit_share": 0.0, "per_mw_usd": 0.0, "fixed_usd": 0.0}
    return {
        "source": f"{m['source']} via data/estimator_track.json manual_14h (the site's money-at-risk table)",
        "status": "PROXY: new-cycle minimum at risk applied to every project; not an engine cost table",
        "study_deposit": m["study_deposit"],
        "states": {
            "wd_pre": {"study_deposit_share": nr, "per_mw_usd": m["rd1_per_mw"] * share["p1_dp1"], "fixed_usd": 0.0,
                       "note": "10% of the study deposit + RD1 x 50% (Phase I through close of Decision Point I)"},
            "wd_post": {"study_deposit_share": nr, "per_mw_usd": m["rd1_per_mw"] * share["after_dp1"], "fixed_usd": 0.0,
                        "note": "10% of the study deposit + RD1 x 100% (after Decision Point I)"},
            "in_studies": dict(zero), "holds_ia": dict(zero), "cod": dict(zero),
        },
    }


def state_costs(table, mw):
    """(n, 5) dollars per project for each state in STATES order."""
    mw = np.asarray(mw, float)
    tiers = table["study_deposit"]
    dep = np.empty(len(mw))
    for i, x in enumerate(mw):
        dep[i] = next((t["usd"] for t in tiers if t["max_mw"] is None or x <= t["max_mw"]), tiers[-1]["usd"])
    out = np.zeros((len(mw), len(STATES)))
    for j, s in enumerate(STATES):
        c = table["states"][s]
        out[:, j] = c.get("fixed_usd", 0.0) + c.get("per_mw_usd", 0.0) * mw + c.get("study_deposit_share", 0.0) * dep
    return out


# --- model state probabilities: (n, HMAX, 5) states + (n, HMAX) cumulative IA ------------------------------------

def v1_states(P_lag, O, prof):
    fits = {st: fit_stage_ridge(P_lag, st, (SC.TRAIN_START, str(O)), lam=final_model.LAM,
                                collapse=copy.deepcopy(COHORT_COLLAPSE)) for st in STAGES}
    zero = {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in STAGES}
    s = simulate.simulate(prof, HMAX, fits=fits, shifts=zero)
    n = len(prof)
    g = {c: s[c].to_numpy().reshape(n, HMAX) for c in
         ["p_in_studies", "p_ia_signed", "p_withdraw_studies", "p_withdraw_ia", "p_cod", "p_ia"]}
    st = np.stack([g["p_in_studies"], g["p_ia_signed"], np.cumsum(g["p_withdraw_studies"], 1),
                   np.cumsum(g["p_withdraw_ia"], 1), np.cumsum(g["p_cod"], 1)], axis=2)
    return st, np.cumsum(g["p_ia"], 1)


def chain_states(T, stage0, age0):
    n = len(stage0)
    st, cia = np.empty((n, HMAX, 5)), np.empty((n, HMAX))
    for j in range(n):
        c = M2.exact_chain(T[j], stage0[j], age0[j], HMAX)
        st[j] = np.c_[c["in_studies"], c["holding_ia"], np.cumsum(c["wd_pre"]), np.cumsum(c["wd_post"]),
                      np.cumsum(c["cod_studies"] + c["cod_ia"])]
        cia[j] = np.cumsum(c["ia"])
    return st, cia


def v2_states(P2, O, prof, q_id):
    fits = M2.fit(P2, (SC.TRAIN_START, str(O)))
    p = prof.assign(q_id=q_id)
    stage0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    out = {}
    for name, apply_c in (("pjm_beta_v2", True), ("pjm_beta_v2_modelC", False)):
        out[name] = chain_states(M2.transition_tables(fits, p, apply_c=apply_c), stage0, age0)
    return out


def trailing_states(P, O, prof):
    """Constant one-quarter rates from cal_q in [O-7, O], by stage x tech, shrunk to the stage rate."""
    lo = str(O - (TRAIL - 1))
    W = P[(P.cal_q >= lo) & (P.cal_q <= str(O))]
    tg = tech_group(W.type_clean).to_numpy()
    rates = {}
    for st, codes in (("studies", [1, 2, 3]), ("ia", [1, 3])):
        m = (W.stage == st).to_numpy()
        y = W.outcome.to_numpy()[m]
        pooled = np.array([(y == c).mean() for c in codes])
        for t in np.unique(tech_group(prof.type_clean)):
            yt = y[tg[m] == t]
            rates[(st, t)] = (np.array([(yt == c).sum() for c in codes]) + SHRINK * pooled) / (len(yt) + SHRINK)
    pt = tech_group(prof.type_clean).to_numpy()
    rs = np.array([rates[("studies", t)] for t in pt])       # wd, ia, cod
    ri = np.array([rates[("ia", t)] for t in pt])            # wd, cod
    n = len(prof)
    S = (prof.stage == "studies").to_numpy().astype(float)
    I = 1.0 - S
    wp, wq, cd, cia = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    st, ci = np.empty((n, HMAX, 5)), np.empty((n, HMAX))
    for t in range(HMAX):
        ia = S * rs[:, 1]
        wp += S * rs[:, 0]
        wq += I * ri[:, 0]
        cd += S * rs[:, 2] + I * ri[:, 1]
        cia += ia
        S, I = S * (1 - rs.sum(1)), I * (1 - ri.sum(1)) + ia
        st[:, t] = np.c_[S, I, wp, wq, cd]
        ci[:, t] = cia
    return st, ci, rates


# --- realized states ---------------------------------------------------------------------------------------------

def realized(act, pr, O):
    """(n, HMAX) realized state index, (n, HMAX) IA-by-h indicator, follow-up H, wave flag for withdrawals."""
    p = pr.loc[act.project_key]
    o = O.ordinal
    ex = np.array([q.ordinal - o if f != "censored" else np.inf for q, f in zip(p.end_q, p.final_event)], float)
    ia = np.array([q.ordinal - o if pd.notna(q) else np.inf for q in p.ia_q_panel], float)
    fin = p.final_event.to_numpy()
    stage0_ia = (act.stage == "ia").to_numpy()
    signed_before_exit = stage0_ia | ((ia >= 1) & (ia <= ex))      # IA in the exit quarter counts first (harness rule)
    t = np.arange(1, HMAX + 1)[None, :]
    exited = ex[:, None] <= t
    st = np.where(~exited, np.where(stage0_ia[:, None] | (ia[:, None] <= t), 1, 0),
                  np.where((fin == "cod")[:, None], 4, np.where(signed_before_exit[:, None], 3, 2)))
    ia_by = (~stage0_ia[:, None]) & (ia[:, None] >= 1) & (ia[:, None] <= t) & (ia[:, None] <= ex[:, None])
    grp = M2.tc_group(act.q_id.to_numpy())
    wave = np.array([np.isfinite(e) and (g, o + int(e)) in T3.WAVE_SET for g, e in zip(grp, ex)])
    # first event out of studies (harness event_coding for A/B): IA 1, withdrawal before IA 2, COD without IA 3
    t_ia = np.where(ia >= 1, ia, np.inf)
    first = np.minimum(t_ia, ex)
    code = np.where(t_ia <= ex, 1, np.where(fin == "withdrawn", 2, 3))
    return st, ia_by, ex, wave, first, code


# --- collect -----------------------------------------------------------------------------------------------------

def collect(origins, panels):
    P, P_lag, P2, pr = panels
    recs = []
    for O in origins:
        act = simulate.active_after(P2, str(O)).reset_index(drop=True)
        prof = simulate.profiles_from_rows(act)
        H = min(HMAX, SC.END.ordinal - O.ordinal)
        st_real, ia_by, ex, wave, first, code = realized(act, pr, O)
        pred = {"pjm_beta_v1": v1_states(P_lag, O, prof)}
        pred.update(v2_states(P2, O, prof, act.q_id.to_numpy()))
        s, c, _ = trailing_states(P, O, prof)
        pred[BASE] = (s, c)
        for k, (s, _) in pred.items():
            err = np.abs(s.sum(2) - 1).max()
            assert err < 1e-8, f"{k} states do not sum to 1 at {O} ({err:.2e})"
        recs.append(dict(origin=str(O), H=H, project_key=act.project_key.to_numpy(), stage=act.stage.to_numpy(),
                         tech=tech_group(act.type_clean).to_numpy(), mw=act.mw.to_numpy(float),
                         q_year=act.q_year.to_numpy(), state=st_real, ia_by=ia_by, exit_rel=ex, wave=wave,
                         first=first, code=code, pred=pred))
        print(f"  {O}: active {len(act)} (studies {int((act.stage == 'studies').sum())}, IA {int((act.stage == 'ia').sum())}), "
              f"follow-up {H}q  ({time.time() - T0:.0f}s)", flush=True)
    return recs


def stack(recs, h):
    """Rows for horizon h from origins with >= h quarters of follow-up."""
    keep = [r for r in recs if r["H"] >= h]
    if not keep:
        return None
    cat = lambda k: np.concatenate([r[k] for r in keep])  # noqa: E731
    D = pd.DataFrame({k: cat(k) for k in ("project_key", "stage", "tech", "mw", "exit_rel", "wave", "first", "code")})
    D["origin"] = np.concatenate([[r["origin"]] * len(r["project_key"]) for r in keep])
    D["state"] = np.concatenate([r["state"][:, h - 1] for r in keep])
    D["ia_by"] = np.concatenate([r["ia_by"][:, h - 1] for r in keep])
    D["stage_cell"] = D.stage.map({"studies": "in studies", "ia": "holds IA"})
    probs = {m: np.concatenate([r["pred"][m][0][:, h - 1] for r in keep]) for m in MODELS}
    cia = {m: np.concatenate([r["pred"][m][1][:, h - 1] for r in keep]) for m in MODELS}
    return D, probs, cia


def outcome_arrays(D, probs, cia, name, m):
    """(mask, y, p) for one outcome and model."""
    pop = OUTCOMES[name][0]
    mask = (D.stage == "studies").to_numpy() if pop == "studies" else np.ones(len(D), bool)
    s = D.state.to_numpy()
    P = probs[m]
    if name == "ia":
        y, p = D.ia_by.to_numpy(), cia[m]
    elif name == "withdraw_pre_ia":
        y, p = s == 2, P[:, 2]
    elif name == "withdraw_post_ia":
        y, p = s == 3, P[:, 3]
    elif name == "cod":
        y, p = s == 4, P[:, 4]
    else:
        y, p = s <= 1, P[:, 0] + P[:, 1]
    return mask, y.astype(float), p


def binll(y, p):
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def mll(state, P):
    return -np.log(np.clip(P[np.arange(len(state)), state], EPS, None))


def boot_diff(lm, lb, keys, rng):
    """95% interval of mean(lm) - mean(lb), resampling projects (all their origins together)."""
    codes, inv = np.unique(keys, return_inverse=True)
    dm = np.bincount(inv, weights=lm - lb, minlength=len(codes))
    cnt = np.bincount(inv, minlength=len(codes))
    k = len(codes)
    draws = np.empty(N_BOOT)
    for b in range(N_BOOT):
        w = np.bincount(rng.integers(0, k, k), minlength=k)
        draws[b] = (w * dm).sum() / (w * cnt).sum()
    return np.quantile(draws, [0.025, 0.975])


def score(recs, view, costs_table):
    rng = np.random.default_rng(20261130)
    cal, ll, waste = [], [], []
    for h in HS:
        x = stack(recs, h)
        if x is None:
            continue
        D, probs, cia = x
        n_or = D.origin.nunique()
        org = f"{D.origin.min()}-{D.origin.max()}" if n_or > 1 else D.origin.iloc[0]
        cells = [("pooled", np.full(len(D), "all"))] + [("tech", D.tech.to_numpy()), ("stage", D.stage_cell.to_numpy())]
        C = state_costs(costs_table, D.mw)
        realized_usd = C[np.arange(len(D)), D.state.to_numpy()]
        for m in MODELS:
            # calibration
            for name, (pop, _, vh) in OUTCOMES.items():
                mask, y, p = outcome_arrays(D, probs, cia, name, m)
                for bd, lab in cells:
                    for c in pd.unique(lab[mask]):
                        sel = mask & (lab == c)
                        ev = int(y[sel].sum())
                        cal.append(dict(view=view, model=m, outcome=name, horizon_q=h, validated=h <= vh, breakdown=bd,
                                        cell=c, origins=org, n=int(sel.sum()), events=ev, pred=p[sel].mean(),
                                        obs=y[sel].mean()))
            # withdraw before IA with wave-quarter withdrawals censored (Ticket 7b's measure; context)
            st_mask = (D.stage == "studies").to_numpy()
            for bd, lab in cells[:2]:
                for c in pd.unique(lab[st_mask]):
                    sel = st_mask & (lab == c)
                    d = D[sel]
                    f, cd = d["first"].to_numpy(), d.code.to_numpy()
                    T = np.where(f <= h, f, h).astype(int)
                    E = np.where(f <= h, cd, 0)
                    E = np.where((E == 2) & d.wave.to_numpy(), 0, E)    # wave-quarter withdrawal -> censored
                    obs = SC.aj_cif(T, E, 2, h)[h - 1]
                    cal.append(dict(view=view, model=m, outcome="withdraw_pre_ia_waves_censored", horizon_q=h,
                                    validated=h <= 4, breakdown=bd, cell=c, origins=org, n=int(sel.sum()),
                                    events=int((E == 2).sum()), pred=probs[m][sel, 2].mean(), obs=float(obs)))
            if m == BASE:
                continue
            # log loss: multinomial state and one-vs-rest per outcome, vs the baseline
            keys = D.project_key.to_numpy()
            for bd, lab in cells[:2]:
                for c in pd.unique(lab):
                    sel = lab == c
                    lm, lb = mll(D.state.to_numpy()[sel], probs[m][sel]), mll(D.state.to_numpy()[sel], probs[BASE][sel])
                    ci = boot_diff(lm, lb, keys[sel], rng) if bd == "pooled" else (np.nan, np.nan)
                    ll.append(dict(view=view, model=m, outcome="state (5-way)", horizon_q=h,
                                   validated=h <= 4, breakdown=bd, cell=c, origins=org, n=int(sel.sum()),
                                   events=int(sel.sum()), ll_model=lm.mean(), ll_base=lb.mean(),
                                   diff_lo=ci[0], diff_hi=ci[1]))
            for name, (pop, _, vh) in OUTCOMES.items():
                mask, y, p = outcome_arrays(D, probs, cia, name, m)
                _, _, pb = outcome_arrays(D, probs, cia, name, BASE)
                for bd, lab in cells[:2]:
                    for c in pd.unique(lab[mask]):
                        sel = mask & (lab == c)
                        lm, lb = binll(y[sel], p[sel]), binll(y[sel], pb[sel])
                        ci = boot_diff(lm, lb, keys[sel], rng) if bd == "pooled" else (np.nan, np.nan)
                        ll.append(dict(view=view, model=m, outcome=name, horizon_q=h, validated=h <= vh, breakdown=bd,
                                       cell=c, origins=org, n=int(sel.sum()), events=int(y[sel].sum()),
                                       ll_model=lm.mean(), ll_base=lb.mean(), diff_lo=ci[0], diff_hi=ci[1]))
        # waste dollars (every model incl. the baseline)
        for m in MODELS:
            exp_usd = (probs[m] * C).sum(1)
            for bd, lab in cells[:2]:
                for c in pd.unique(lab):
                    sel = lab == c
                    waste.append(dict(view=view, model=m, horizon_q=h, breakdown=bd, cell=c, origins=org,
                                      n=int(sel.sum()), withdrawals=int(np.isin(D.state.to_numpy()[sel], [2, 3]).sum()),
                                      expected_usd=exp_usd[sel].sum(), realized_usd=realized_usd[sel].sum(),
                                      summed_error_usd=(exp_usd[sel] - realized_usd[sel]).sum(),
                                      mae_per_project_usd=np.abs(exp_usd[sel] - realized_usd[sel]).mean()))
    CAL, LL, WST = pd.DataFrame(cal), pd.DataFrame(ll), pd.DataFrame(waste)
    CAL["ratio"] = CAL.pred / CAL.obs.where(CAL.obs > 0)
    CAL["judged"] = CAL.events >= MIN_EVENTS
    CAL["in_band"] = CAL.ratio.between(LO, HI)
    LL["skill"] = 1 - LL.ll_model / LL.ll_base
    LL["beats_baseline"] = LL.ll_model < LL.ll_base
    LL["significant"] = (LL.diff_hi < 0) | (LL.diff_lo > 0)
    WST["summed_error_pct"] = 100 * WST.summed_error_usd / WST.realized_usd.where(WST.realized_usd > 0)
    return CAL, LL, WST


# --- report ------------------------------------------------------------------------------------------------------

def fmt_ratio(r):
    if pd.isna(r.ratio):
        return "   -  "
    s = f"{r.ratio:5.2f}"
    return s + ("*" if not r.judged else " ")


def usd(x):
    return f"{x / 1e6:,.1f}M"


def report_view(view, recs, CAL, LL, WST, w):
    bar = "=" * 118
    w(bar)
    w(f"VIEW: {view.upper()}  " + ("(harness origins from 2021Q1, projects active at each origin)" if view == "present"
                                   else "(existing pooled view: 14 origins 2011Q4-2024Q4, training from 2005Q1)"))
    w(bar)
    w("Origins and projects active at each origin:")
    w(f"  {'origin':<8}{'active':>7}{'studies':>9}{'holds IA':>9}{'follow-up':>10}  scored horizons")
    for r in recs:
        hs = [f"{h}q" for h in HS if r["H"] >= h]
        w(f"  {r['origin']:<8}{len(r['stage']):>7}{int((r['stage'] == 'studies').sum()):>9}{int((r['stage'] == 'ia').sum()):>9}"
          f"{r['H']:>9}q  {', '.join(hs)}")
    w("")
    w("A. CALIBRATION, pred/obs pooled (n, events). * = fewer than 30 events. Validated horizon marked [v]; 8q for")
    w("   withdraw_pre_ia and still_waiting is beyond the validated horizon.")
    g = CAL[CAL.breakdown == "pooled"]
    w(f"  {'outcome':<32}{'hzn':>5} {'n':>6} {'events':>6}   {'obs':>6}  " + "  ".join(f"{m:>18}" for m in MODELS))
    for name in list(OUTCOMES) + ["withdraw_pre_ia_waves_censored"]:
        for h in HS:
            x = g[(g.outcome == name) & (g.horizon_q == h)].set_index("model")
            if x.empty:
                continue
            r0 = x.loc["pjm_beta_v2"]
            tag = "[v]" if r0.validated else "   "
            w(f"  {name:<32}{h:>3}q {int(r0.n):>6} {int(r0.events):>6}   {r0.obs:6.3f}  "
              + "  ".join(f"{x.loc[m].pred:7.3f} ({fmt_ratio(x.loc[m])})" for m in MODELS) + f"  {tag}")
    w("  (each model cell: mean predicted probability (pred/obs))")
    w("")
    w("A2. CALIBRATION BY TECHNOLOGY, pred/obs (events), validated horizons + 8q")
    for name in OUTCOMES:
        t = CAL[(CAL.breakdown == "tech") & (CAL.outcome == name) & CAL.model.isin(["pjm_beta_v1", "pjm_beta_v2"])]
        if t.empty:
            continue
        hs = [h for h in HS if h <= OUTCOMES[name][2] or h == 8]
        w(f"  {name}")
        techs = sorted(t.cell.unique())
        w(f"    {'model':<20}{'hzn':>5}  " + "".join(f"{c:>17}" for c in techs))
        for m in ["pjm_beta_v1", "pjm_beta_v2"]:
            for h in hs:
                x = t[(t.model == m) & (t.horizon_q == h)].set_index("cell")
                if x.empty:
                    continue
                cells = []
                for c in techs:
                    if c not in x.index:
                        cells.append(f"{'-':>17}")
                        continue
                    r = x.loc[c]
                    rr = "  -  " if pd.isna(r.ratio) else f"{r.ratio:5.2f}"
                    cells.append(f"{rr}{'*' if not r.judged else ' '}({int(r.events):>4})".rjust(17))
                w(f"    {m:<20}{h:>3}q{'v' if h <= OUTCOMES[name][2] else ' '} " + "".join(cells))
    w("  (v after the horizon = validated; * = fewer than 30 events)")
    w("")
    w("A3. THREE WORST SUBGROUPS by |log(pred/obs)| (technology x outcome, validated horizons, >= 30 events)")
    worst = {}
    for m in ["pjm_beta_v1", "pjm_beta_v2"]:
        t = CAL[(CAL.model == m) & (CAL.breakdown == "tech") & CAL.validated & CAL.judged & CAL.outcome.isin(list(OUTCOMES))
                & CAL.ratio.notna()].copy()
        t["dev"] = np.abs(np.log(t.ratio))
        t = t.sort_values("dev", ascending=False).head(3)
        worst[m] = t
        w(f"  {m}:")
        for r in t.itertuples():
            w(f"    {r.cell:<11} {r.outcome:<18} {r.horizon_q:>2}q  pred {r.pred:.3f} obs {r.obs:.3f}  ratio {r.ratio:5.2f}  "
              f"({r.events} events, n {r.n})")
    w("")
    w("B. LOG LOSS vs trailing-8-quarter baseline (pooled). skill = 1 - LL_model/LL_base; > 0 beats the baseline.")
    w("   diff 95% = project-clustered bootstrap interval of LL_model - LL_base; 'sig' when it excludes 0.")
    g = LL[LL.breakdown == "pooled"]
    w(f"  {'outcome':<18}{'hzn':>5}{'base LL':>9}  " + "  ".join(f"{m:>34}" for m in MODELS if m != BASE))
    for name in ["state (5-way)"] + list(OUTCOMES):
        for h in HS:
            x = g[(g.outcome == name) & (g.horizon_q == h)].set_index("model")
            if x.empty:
                continue
            vh = 4 if name == "state (5-way)" else OUTCOMES[name][2]
            row = []
            for m in MODELS:
                if m == BASE:
                    continue
                r = x.loc[m]
                row.append(f"{r.ll_model:.4f} {r.skill:+6.1%} [{r.diff_lo:+.4f},{r.diff_hi:+.4f}]{'s' if r.significant else ' '}")
            w(f"  {name:<18}{h:>3}q{'v' if h <= vh else ' '}{x.iloc[0].ll_base:9.4f}  " + "  ".join(f"{c:>34}" for c in row))
    w("  (per model: LL, skill, [diff 95%], s = significant; v = validated horizon; the 5-way state is validated only to")
    w("   4q because withdraw_pre_ia and still_waiting are)")
    w("")
    w("B2. LOG LOSS SKILL BY TECHNOLOGY, pjm_beta_v2 vs baseline (validated horizons; 5-way at 4q)")
    t = LL[(LL.breakdown == "tech") & (LL.model == "pjm_beta_v2")]
    techs = sorted(t.cell.unique())
    w(f"  {'outcome':<18}{'hzn':>4}  " + "".join(f"{c:>12}" for c in techs))
    for name in ["state (5-way)"] + list(OUTCOMES):
        hs = [4] if name == "state (5-way)" else [h for h in HS if h <= OUTCOMES[name][2]]
        for h in hs:
            x = t[(t.outcome == name) & (t.horizon_q == h)].set_index("cell")
            if x.empty:
                continue
            w(f"  {name:<18}{h:>3}q  " + "".join(f"{x.loc[c].skill:>+12.1%}" if c in x.index else f"{'-':>12}" for c in techs))
    w("")
    w("C. WASTE-DOLLAR ERROR (PROXY cost table: Manual 14H minimum at risk; see header). expected - realized.")
    g = WST[WST.breakdown == "pooled"]
    w(f"  {'hzn':>4} {'n':>6} {'wd':>5} {'realized':>9}  " + "  ".join(f"{m:>30}" for m in MODELS))
    for h in HS:
        x = g[g.horizon_q == h].set_index("model")
        if x.empty:
            continue
        r0 = x.iloc[0]
        w(f"  {h:>3}q {int(r0.n):>6} {int(r0.withdrawals):>5} {usd(r0.realized_usd):>9}  "
          + "  ".join(f"{usd(x.loc[m].summed_error_usd):>9} ({x.loc[m].summed_error_pct:+5.0f}%) MAE {x.loc[m].mae_per_project_usd / 1e3:6.0f}k"
                      for m in MODELS))
    w("  (per model: summed error, as % of realized, and mean absolute error per project in $k)")
    w("  By technology, summed error as % of realized (MAE per project $k):")
    t = WST[(WST.breakdown == "tech")]
    techs = sorted(t.cell.unique())
    w(f"    {'model':<20}{'hzn':>4} " + "".join(f"{c:>16}" for c in techs))
    for m in MODELS:
        for h in HS:
            x = t[(t.model == m) & (t.horizon_q == h)].set_index("cell")
            if x.empty:
                continue
            w(f"    {m:<20}{h:>3}q " + "".join(
                (f"{x.loc[c].summed_error_pct:+5.0f}% ({x.loc[c].mae_per_project_usd / 1e3:4.0f}k)" if c in x.index and pd.notna(x.loc[c].summed_error_pct)
                 else f"{'-':>5}") .rjust(16) for c in techs))
    w("")
    return worst


def verdict(LL, view, w):
    """Does v2 beat the baseline on log loss, per outcome at validated horizons (and the 5-way state at 4q)?"""
    g = LL[(LL.view == view) & (LL.breakdown == "pooled") & (LL.model == "pjm_beta_v2")]
    rows = []
    for name in ["state (5-way)"] + list(OUTCOMES):
        vh = 4 if name == "state (5-way)" else OUTCOMES[name][2]
        for h in HS:
            x = g[(g.outcome == name) & (g.horizon_q == h)]
            if x.empty:
                continue
            r = x.iloc[0]
            rows.append((name, h, h <= vh, r.skill, r.beats_baseline, r.significant))
    loses = [r for r in rows if r[2] and not r[4]]
    w(f"v2 vs trailing-8q baseline on log loss, {view} view (validated horizons):")
    for name, h, v, sk, b, s in rows:
        if v:
            w(f"  {name:<18}{h:>3}q  skill {sk:+6.1%}  {'beats' if b else 'LOSES TO'} baseline{' (significant)' if s else ' (not significant)'}")
    if loses:
        w("  RED FLAG: v2 does not beat the baseline for " + ", ".join(f"{n} at {h}q" for n, h, *_ in loses) + ".")
    else:
        w("  v2 beats the baseline on every outcome at its validated horizon.")
    return loses


# --- main --------------------------------------------------------------------------------------------------------

def load_panels():
    V = pickle.load(open(OUT / "variants10.pkl", "rb"))
    P = V[CENTRAL_V2]["panel"]
    pr = V[CENTRAL_V2]["projects"].set_index("project_key")
    return P, V[CENTRAL]["panel"], M2.prepare_panel(P), pr


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ticket 12 present view")
    ap.add_argument("--view", choices=["present", "all", "both"], default="both",
                    help="present = origins from 2021Q1; all = the existing 14-origin pooled view; both (default) prints present first")
    ap.add_argument("--cost-table", help="JSON cost table (format: out/scorecard/waste_cost_table.json)")
    a = ap.parse_args(argv)
    views = ["present", "all"] if a.view == "both" else [a.view]
    table = json.loads(open(a.cost_table).read()) if a.cost_table else default_cost_table()
    (DIR / "waste_cost_table.json").write_text(json.dumps(table, indent=1) + "\n")
    assert SC.VARIANT == CENTRAL_V2, "scoring truth must be the harness variant"
    panels = load_panels()
    L = []
    w = L.append
    w("TICKET 12: PRESENT VIEW OF THE SCORECARD + LOG LOSS + WASTE-DOLLAR ERROR (no model changes)")
    w(f"Built by 24_ticket12_present_view.py; models re-fit at each origin on rows <= origin; truth = base/observed panel,")
    w(f"outcomes to {SC.END}. Models: " + ", ".join(MODELS) + " (definitions in the script header).")
    w("Cost table: " + table["status"] + ".")
    w("")
    res, recs_all = {}, {}
    for view in views:
        print(f"== view {view} ({time.time() - T0:.0f}s)", flush=True)
        recs = collect(SC.view_origins(view), panels)
        recs_all[view] = recs
        res[view] = score(recs, view, table)
    pickle.dump(recs_all, open(DIR / "ticket12_records.pkl", "wb"))
    worst = {}
    for view in views:
        CAL, LL, WST = res[view]
        worst[view] = report_view(view, recs_all[view], CAL, LL, WST, w)
    w("=" * 118)
    w("BOTTOM LINE")
    loses = {}
    for view in views:
        loses[view] = verdict(res[view][1], view, w)
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    print(txt)
    (DIR / "present_view.txt").write_text(txt + "\n")
    for view in views:
        CAL, LL, WST = res[view]
        out = pd.concat([CAL.assign(metric="calibration"), LL.assign(metric="log_loss"), WST.assign(metric="waste_usd")],
                        ignore_index=True)
        out.to_csv(DIR / f"{view}_view.csv", index=False, float_format="%.6g")
    (DIR / "present_view.md").write_text(markdown(views, res, recs_all, worst, loses, table))


def markdown(views, res, recs_all, worst, loses, table):
    L = []
    w = L.append
    w("# Ticket 12: present view of the scorecard")
    w("")
    w("No model changes. Generated by `research/pjm_quarterly/24_ticket12_present_view.py`; full tables in "
      "`present_view.txt`, cells in `present_view.csv` / `all_view.csv`.")
    w("")
    w("Models are re-fit at each origin on data up to that origin: **pjm_beta_v1** (engine v1 conventions), "
      "**pjm_beta_v2** (as shipped, observed 2021+ post-IA hazards), **pjm_beta_v2_modelC** (v2 with its own post-IA "
      "withdrawal, out-of-sample sensitivity), and the **trailing_8q** baseline (each origin's last 8 quarters of observed "
      "one-quarter rates by stage x technology).")
    w("")
    for view in views:
        CAL, LL, WST = res[view]
        recs = recs_all[view]
        w(f"## View: {view}" + (" (origins from 2021Q1, projects active at each origin)" if view == "present" else
                                " (existing pooled view, 14 origins 2011Q4-2024Q4)"))
        w("")
        if view == "present":
            w("| origin | active | in studies | holds IA | follow-up | scored horizons |")
            w("|---|---:|---:|---:|---:|---|")
            for r in recs:
                w(f"| {r['origin']} | {len(r['stage'])} | {int((r['stage'] == 'studies').sum())} | "
                  f"{int((r['stage'] == 'ia').sum())} | {r['H']}q | {', '.join(f'{h}q' for h in HS if r['H'] >= h)} |")
            w("")
        w("### Calibration, pred/obs (pooled)")
        w("")
        w("| outcome | horizon | n | events | observed | v1 | v2 | v2 (model C) | trailing 8q |")
        w("|---|---|---:|---:|---:|---:|---:|---:|---:|")
        g = CAL[CAL.breakdown == "pooled"]
        for name in list(OUTCOMES) + ["withdraw_pre_ia_waves_censored"]:
            for h in HS:
                x = g[(g.outcome == name) & (g.horizon_q == h)].set_index("model")
                if x.empty:
                    continue
                r0 = x.loc["pjm_beta_v2"]
                hz = f"{h}q" + (" (validated)" if r0.validated else " (unvalidated)")
                cell = lambda m: "-" if pd.isna(x.loc[m].ratio) else f"{x.loc[m].ratio:.2f}" + ("" if x.loc[m].judged else "*")  # noqa: E731
                w(f"| {name} | {hz} | {int(r0.n)} | {int(r0.events)} | {r0.obs:.3f} | " + " | ".join(cell(m) for m in MODELS) + " |")
        w("")
        w("\\* fewer than 30 events. Pass band 0.80-1.25.")
        w("")
        w("### Three worst subgroups by calibration ratio (technology x outcome, validated horizons, >= 30 events)")
        w("")
        w("| model | technology | outcome | horizon | ratio | events |")
        w("|---|---|---|---|---:|---:|")
        for m, t in worst[view].items():
            for r in t.itertuples():
                w(f"| {m} | {r.cell} | {r.outcome} | {r.horizon_q}q | {r.ratio:.2f} | {r.events} |")
        w("")
        w("### Log loss vs trailing-8q baseline (pooled)")
        w("")
        w("Skill = 1 - LL_model / LL_baseline; positive beats the baseline. `sig` = project-clustered bootstrap 95% "
          "interval of the difference excludes 0.")
        w("")
        w("| outcome | horizon | baseline LL | v1 LL (skill) | v2 LL (skill) | v2 model C LL (skill) |")
        w("|---|---|---:|---:|---:|---:|")
        g = LL[LL.breakdown == "pooled"]
        for name in ["state (5-way)"] + list(OUTCOMES):
            for h in HS:
                x = g[(g.outcome == name) & (g.horizon_q == h)].set_index("model")
                if x.empty:
                    continue
                vh = 4 if name == "state (5-way)" else OUTCOMES[name][2]
                c = lambda m: f"{x.loc[m].ll_model:.4f} ({x.loc[m].skill:+.1%}{', sig' if x.loc[m].significant else ''})"  # noqa: E731
                w(f"| {name} | {h}q{' (validated)' if h <= vh else ''} | {x.iloc[0].ll_base:.4f} | "
                  + " | ".join(c(m) for m in MODELS if m != BASE) + " |")
        w("")
        if loses[view]:
            w("**Red flag:** pjm_beta_v2 does not beat the trailing-rate baseline for "
              + ", ".join(f"{n} at {h}q" for n, h, *_ in loses[view]) + " (validated horizons).")
        else:
            w("pjm_beta_v2 beats the trailing-rate baseline on every outcome at its validated horizon.")
        w("")
        w("### Waste-dollar error (proxy cost table)")
        w("")
        w("| horizon | model | expected | realized | summed error | % of realized | MAE / project |")
        w("|---|---|---:|---:|---:|---:|---:|")
        g = WST[WST.breakdown == "pooled"]
        for h in HS:
            for r in g[g.horizon_q == h].itertuples():
                w(f"| {h}q | {r.model} | ${usd(r.expected_usd)} | ${usd(r.realized_usd)} | ${usd(r.summed_error_usd)} | "
                  f"{r.summed_error_pct:+.0f}% | ${r.mae_per_project_usd / 1e3:,.0f}k |")
        w("")
    w("## Cost table")
    w("")
    w(f"**{table['status']}.** Source: {table['source']}. The engine has no path-cost table, so the waste-dollar error "
      "uses the site's Manual 14H money-at-risk schedule as a stand-in: "
      + "; ".join(f"`{k}`: {v['note']}" for k, v in table["states"].items() if v.get("note")) + "; every other state $0. "
      "Swap in a real table with `--cost-table`.")
    w("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()

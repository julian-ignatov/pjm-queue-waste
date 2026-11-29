"""Ticket 3: forecasting from 2025Q4. Explain the COD slowdown, current-era COD rate, wave dummies.

Step 0  What explains the IA -> COD slowdown: signer mix by signing year 2014-2022, COD rates within
        technology and size groups, and how much of the 2017-22 gap a post-IA model fit on
        signers through 2016 closes from mix alone (tech, size, service).
Change 1  Post-IA model: indicator "IA signed in <cutoff> or later" (2017 and 2019 tried), learned at
          each origin only from signers before it, ridge penalty as usual.
Change 2  In-studies model: TC group indicators (TC1 / TC2 / neither) plus one dummy per observed
          wave quarter per group. Wave dummies are used in fitting only and are 0 in every forecast
          (no-wave baseline). The Ticket 2 post-reform and shared deadline flags are gone.

Views (both use the 07_waste_scorecard.py scoring unchanged):
  recent     origins 2022Q4, 2023Q2, 2023Q4, 2024Q2; 1y (all) and 2y (full follow-up only)
  14-origin  the Ticket 1 origins and horizons
Training: 2005Q1 to each origin (rows with cal_q <= origin, the harness rule); long-run intercepts.

Runs: V0 baseline, V1 Change 1 cutoff 2017, V1b cutoff 2019, V2 Change 2, V3 Change 2 + best of V1/V1b.

Improvement rule: a run counts only if it improves the recent view (more pooled checks in band than
V0, or as many with a smaller mean |log ratio|) and does not make the 14-origin view worse (no fewer
pooled checks in band than V0).

Run with --step0 to print the Step 0 tables only.
Outputs: outputs/scorecard_ticket3.txt, outputs/scorecard_ticket3.csv, outputs/scorecard_ticket3.png
"""
import importlib
import sys
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T2 = importlib.import_module("12_waste_scorecard_ticket2")
from pjmq import final_model  # noqa: E402
from pjmq.features import AGE_BINS, age_bin, tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge, ridge_mnl, softmax_stay  # noqa: E402
from pjmq.model import STAGES, stage_rows  # noqa: E402

T0 = time.time()
TRAIN_START = "2005Q1"
LAM = final_model.LAM
END = SC.END
RECENT = [pd.Period(q, freq="Q") for q in ["2022Q4", "2023Q2", "2023Q4", "2024Q2"]]
RECENT_OUT = {k: (pop, [4, 8], lab) for k, (pop, _, lab) in SC.OUTPUTS.items()}
WAVES = {"TC1": ["2023Q3", "2024Q2", "2025Q1", "2025Q4"], "TC2": ["2024Q4", "2025Q1", "2025Q4"]}
WAVE_COLS = [f"wave_{g}_{q}" for g, qs in WAVES.items() for q in qs]
WAVE_SET = {(g, pd.Period(q, freq="Q").ordinal) for g, qs in WAVES.items() for q in qs}
CUTOFFS = [2017, 2019]


# --- panel columns -------------------------------------------------------------------------------
def prepare(P):
    P = P.copy()
    P["grp"] = T2.tc_group(P.q_id)
    q = pd.PeriodIndex(P.cal_q, freq="Q").asi8
    P["tc1"] = (P.grp == "TC1").astype(float)
    P["tc2"] = (P.grp == "TC2").astype(float)
    for g, qs in WAVES.items():
        for qq in qs:
            P[f"wave_{g}_{qq}"] = ((P.grp == g) & (q == pd.Period(qq, freq="Q").ordinal)).astype(float)
    sign_year = np.where(P.stage == "ia",
                         pd.PeriodIndex.from_ordinals(q - P.age_state.to_numpy(), freq="Q").year, 0)
    for c in CUTOFFS:
        P[f"era{c}"] = ((P.stage == "ia") & (sign_year >= c)).astype(float)
    return P


def values3(rows, profiles, start_ord, horizon):
    """Extra-column values per profile and simulated quarter. Waves are 0 (no-wave forecast).
    Era: holders use their own signing year; mass that signs during the simulation signs after
    the origin, so its indicator is 1 whenever the term is in the fit (the term is only fitted
    once signers at or after the cutoff exist before the origin)."""
    n = len(profiles)
    grp = T2.tc_group(rows.q_id.to_numpy())
    out = {"tc1": np.repeat((grp == "TC1").astype(float)[:, None], horizon, 1),
           "tc2": np.repeat((grp == "TC2").astype(float)[:, None], horizon, 1)}
    for c in WAVE_COLS:
        out[c] = np.zeros((n, horizon))
    holder = (profiles.stage == "ia").to_numpy()
    sign_year = pd.PeriodIndex.from_ordinals(
        np.asarray(start_ord) - profiles.quarters_in_stage.to_numpy(int), freq="Q").year.to_numpy()
    for c in CUTOFFS:
        v = np.where(holder, (sign_year >= c).astype(float), 1.0)
        out[f"era{c}"] = np.repeat(v[:, None], horizon, 1)
    return out


def sim3(prof, rows, horizon, fits, shifts, start_ord):
    return T2.sim_cal(prof, rows, horizon, fits, shifts, start_ord, values_fn=values3)


def make_fit(era=None, waves=False, log=None):
    def fit(P, O, train_start):
        per = (train_start, str(O))
        ex_s, ex_i = [], []
        if waves:
            r = stage_rows(P, "studies", per)
            ex_s = [c for c in ["tc1", "tc2"] + WAVE_COLS if r[c].nunique() > 1]
        if era:
            r = stage_rows(P, "ia", per)
            ex_i = [c for c in [f"era{era}"] if r[c].nunique() > 1]
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=ex_s),
                "ia": fit_stage_ridge(P, "ia", per, lam=LAM, extra=ex_i)}
        for st, f in fits.items():
            if not f["converged"]:
                raise RuntimeError(f"{st} fit did not converge at {O}")
        if log is not None:
            log.append((str(O), fits))
        return fits
    return fit


# --- step 0 ----------------------------------------------------------------------------------------
def signers_table(P, pr):
    s = pr[pr.drop_reason.isna() & pr.ia_q_panel.notna()].copy().reset_index()
    s["sign_year"] = s.ia_q_panel.dt.year
    s = s[s.sign_year.between(2014, 2022)].copy()
    sr = P[P.outcome == 2].drop_duplicates("project_key").set_index("project_key")
    s = s[s.project_key.isin(sr.index)]
    row = sr.loc[s.project_key]
    s["tech"] = tech_group(row.type_clean).to_numpy()
    s["mw"] = row.mw.to_numpy()
    s["svc"] = row.service.where(row.service.isin(["NRIS", "ERIS"]), "unknown").to_numpy()
    s["grp"] = T2.tc_group(s.q_id.to_numpy())
    t_exit = np.array([(e.ordinal - i.ordinal) if f != "censored" else np.inf
                       for e, i, f in zip(s.end_q, s.ia_q_panel, s.final_event)])
    for h in (4, 8):
        s[f"cod{h}"] = ((s.final_event == "cod") & (t_exit <= h)).astype(float)
    s["fu"] = [END.ordinal - i.ordinal for i in s.ia_q_panel]
    cuts = np.quantile(s.mw, [1 / 3, 2 / 3])
    s["size"] = pd.cut(s.mw, [-np.inf, cuts[0], cuts[1], np.inf],
                       labels=[f"small <={cuts[0]:.0f}", f"mid {cuts[0]:.0f}-{cuts[1]:.0f}",
                               f"large >{cuts[1]:.0f}"]).astype(str)
    s["era"] = pd.cut(s.sign_year, [2013, 2016, 2019, 2022], labels=["2014-16", "2017-19", "2020-22"]).astype(str)
    return s, sr, cuts


def hazard_design(rows, feats, levels):
    X = pd.get_dummies(pd.Categorical(age_bin(rows.age_state), categories=[b[0] for b in AGE_BINS]),
                       prefix="age", dtype=float).iloc[:, 1:]
    X.index = rows.index
    if "tech" in feats:
        t = pd.get_dummies(pd.Categorical(tech_group(rows.type_clean), categories=levels["tech"]),
                           prefix="tech", dtype=float).iloc[:, 1:]
        t.index = rows.index
        X = X.join(t)
    if "svc" in feats:
        sv = rows.service.where(rows.service.isin(["NRIS", "ERIS"]), "unknown")
        t = pd.get_dummies(pd.Categorical(sv, categories=["NRIS", "ERIS", "unknown"]), prefix="svc", dtype=float).iloc[:, 1:]
        t.index = rows.index
        X = X.join(t)
    if "size" in feats:
        X["log_mw"] = np.log(rows.mw.clip(lower=0.1) / 100)
    return X


def mix_shift(P, s, sr):
    """Post-IA hazard model on rows of signers through 2016 (as of 2016Q4); predicted 1y/2y COD for
    2017-2022 signers from their signing covariates."""
    tr = P[(P.stage == "ia") & (P.cal_q <= "2016Q4")]
    sign_year = pd.PeriodIndex.from_ordinals(pd.PeriodIndex(tr.cal_q, freq="Q").asi8 - tr.age_state.to_numpy(), freq="Q").year
    tr = tr[sign_year <= 2016]
    y = tr.outcome.map({0: 0, 1: 1, 3: 2}).to_numpy()
    levels = {"tech": ["Solar", "Wind", "Storage", "Hybrid", "Gas/fossil", "Other"]}
    new = s[s.sign_year.between(2017, 2022)]
    old = s[s.sign_year.between(2014, 2016)]
    obs_new = {h: new[f"cod{h}"].mean() for h in (4, 8)}
    obs_old = {h: old[f"cod{h}"].mean() for h in (4, 8)}
    out = []
    for name, feats in [("age only (no mix)", []), ("+ tech", ["tech"]), ("+ size", ["size"]),
                        ("+ service", ["svc"]), ("+ tech + size", ["tech", "size"]),
                        ("+ tech + size + service", ["tech", "size", "svc"])]:
        X = hazard_design(tr, feats, levels)
        keep = X.columns[X.std() > 0]
        mu, sd = X[keep].mean(), X[keep].std()
        Xc = np.column_stack([np.ones(len(X)), ((X[keep] - mu) / sd).to_numpy()])
        B, conv, _ = ridge_mnl(y, Xc, LAM)
        preds = {}
        for h in (4, 8):
            rows = sr.loc[new.project_key]
            cum = np.zeros(len(rows))
            S = np.ones(len(rows))
            for t in range(1, h + 1):
                Xt = hazard_design(rows.assign(age_state=t), feats, levels).reindex(columns=keep, fill_value=0)
                Pt = softmax_stay(np.column_stack([np.ones(len(rows)), ((Xt - mu) / sd).to_numpy()]) @ B)
                cum += S * Pt[:, 2]
                S *= Pt[:, 0]
            preds[h] = cum.mean()
        out.append(dict(model=name, **{f"pred_new_{h}q": preds[h] for h in (4, 8)}))
    M = pd.DataFrame(out)
    base = M.iloc[0]
    for h in (4, 8):
        gap = base[f"pred_new_{h}q"] - obs_new[h]
        M[f"gap_closed_{h}q"] = (base[f"pred_new_{h}q"] - M[f"pred_new_{h}q"]) / gap
    return M, obs_new, obs_old, len(new), len(old)


def step0_lines(P, pr):
    s, sr, cuts = signers_table(P, pr)
    L = []
    w = L.append
    w(f"Signers with an IA dated 2014-2022 (observed + FERC dates): {len(s)}. Size terciles over these signers: "
      f"<= {cuts[0]:.0f} MW, {cuts[0]:.0f}-{cuts[1]:.0f} MW, > {cuts[1]:.0f} MW. All have >= 12 quarters of follow-up.")
    w("")
    w("Mix by signing year (shares of signers, %):")
    g = s.groupby("sign_year")
    mix = pd.concat([g.size().rename("n"), g.mw.median().round(0).rename("median MW"),
                     (100 * pd.crosstab(s.sign_year, s.tech, normalize="index")).round(0),
                     (100 * pd.crosstab(s.sign_year, s["size"], normalize="index")).round(0),
                     (100 * pd.crosstab(s.sign_year, s.svc, normalize="index")).round(0).add_prefix("svc "),
                     (100 * pd.crosstab(s.sign_year, s.grp, normalize="index")).round(0).add_prefix("grp ")], axis=1)
    w(mix.fillna(0).astype(int).to_string())
    w("")
    w("COD within 1y / 2y of signing, overall and within groups, by signing era (n in brackets):")
    for col in ["tech", "size"]:
        t1 = s.pivot_table(index=col, columns="era", values="cod4", aggfunc="mean")
        t2 = s.pivot_table(index=col, columns="era", values="cod8", aggfunc="mean")
        n = s.pivot_table(index=col, columns="era", values="cod4", aggfunc="size")
        tab = (100 * t1).round(0).astype("Int64").astype(str) + "% / " + (100 * t2).round(0).astype("Int64").astype(str) \
            + "% (" + n.fillna(0).astype(int).astype(str) + ")"
        w(f"-- by {col}")
        w(tab.to_string())
    allr = s.groupby("era").agg(cod1y=("cod4", "mean"), cod2y=("cod8", "mean"), n=("cod4", "size"))
    w("-- all signers")
    w((allr.assign(cod1y=lambda x: (100 * x.cod1y).round(1), cod2y=lambda x: (100 * x.cod2y).round(1))).to_string())
    w("")
    w("COD within 1y by signing year within the largest groups (n in brackets):")
    for col, lv in [("tech", ["Solar", "Gas/fossil", "Storage"]), ("size", sorted(s["size"].unique()))]:
        sub = s[s[col].isin(lv)]
        t = sub.pivot_table(index=col, columns="sign_year", values="cod4", aggfunc="mean")
        n = sub.pivot_table(index=col, columns="sign_year", values="cod4", aggfunc="size")
        w(((100 * t).round(0).astype("Int64").astype(str) + " (" + n.fillna(0).astype(int).astype(str) + ")").to_string())
    w("")
    M, obs_new, obs_old, n_new, n_old = mix_shift(P, s, sr)
    w("Mix-shift test: post-IA hazard model fit on signers through 2016 (rows to 2016Q4), applied to the")
    w(f"{n_new} signers of 2017-2022 from their signing covariates. Observed COD: 2014-16 signers "
      f"{100 * obs_old[4]:.1f}% (1y) / {100 * obs_old[8]:.1f}% (2y); 2017-22 signers {100 * obs_new[4]:.1f}% / {100 * obs_new[8]:.1f}%.")
    w("gap closed = (age-only prediction - model prediction) / (age-only prediction - observed 2017-22)")
    Mf = M.copy()
    for c in ["pred_new_4q", "pred_new_8q"]:
        Mf[c] = (100 * Mf[c]).round(1).astype(str) + "%"
    for c in ["gap_closed_4q", "gap_closed_8q"]:
        Mf[c] = (100 * Mf[c]).round(0).astype(int).astype(str) + "%"
    w(Mf.to_string(index=False))
    return L, M


def wave_check(P):
    """Quarters where a group's in-studies withdrawal rate is > 3x its prior-4-quarter mean."""
    s = P[P.stage == "studies"]
    r = s.groupby(["grp", "cal_q"]).agg(n=("outcome", "size"), wd=("outcome", lambda x: (x == 1).sum()))
    r["rate"] = r.wd / r.n
    out = []
    for g, x in r.groupby(level="grp"):
        x = x.droplevel("grp").sort_index()
        prior = x.rate.shift(1).rolling(4, min_periods=4).mean()
        flag = (x.rate > 3 * prior) & (x.wd >= 5) & (prior > 0)
        for q in x.index[flag]:
            if q < "2015Q1":
                continue
            listed = q in WAVES.get(g, [])
            out.append(dict(group=g, quarter=q, n=int(x.n[q]), withdrawals=int(x.wd[q]), rate=x.rate[q],
                            prior4_mean=prior[q], ratio=x.rate[q] / prior[q], in_ticket_list=listed))
    W = pd.DataFrame(out)
    listed = []
    for g, qs in WAVES.items():
        x = r.loc[g]
        for q in qs:
            prior = x.rate.sort_index().shift(1).rolling(4, min_periods=4).mean()
            listed.append(dict(group=g, quarter=q, n=int(x.n[q]), withdrawals=int(x.wd[q]), rate=x.rate[q],
                               prior4_mean=prior[q], ratio=x.rate[q] / prior[q]))
    return W, pd.DataFrame(listed)


# --- B without wave quarters ---------------------------------------------------------------------
def b_nowave(store, grp_of, hs):
    d = pd.concat(store["d"], ignore_index=True)
    inc = np.vstack(store["inc"]["B_wd_preIA"])
    m = (d.stage == "studies").to_numpy()
    d, cum = d[m].reset_index(drop=True), np.cumsum(inc[m], axis=1)
    T, E, k = SC.event_coding(d, "B_wd_preIA")
    o = np.array([pd.Period(x, freq="Q").ordinal for x in d.origin])
    g = grp_of.loc[d.project_key].to_numpy()
    in_wave = np.array([(gg, oo + tt) in WAVE_SET for gg, oo, tt in zip(g, o, T)])
    E2 = np.where((E == k) & in_wave, 0, E)
    out = {}
    for h in hs:
        keep = (d.H >= h).to_numpy()
        plain = SC.aj_cif(T[keep], E[keep], k, h)[h - 1]
        nowave = SC.aj_cif(T[keep], E2[keep], k, h)[h - 1]
        pred = cum[keep, h - 1].mean()
        out[h] = dict(pred=pred, obs=plain, obs_nowave=nowave, ratio=pred / plain, ratio_nowave=pred / nowave,
                      wave_events_removed=int(((E == k) & in_wave & (T <= h) & keep).sum()))
    return out


# --- run ---------------------------------------------------------------------------------------------
def pooled(R):
    g = R[(R.breakdown == "pooled") & (R.origin == "pooled")]
    return g.set_index(["output", "horizon"])[["ratio", "events"]]


def n_pass(R):
    return int(pooled(R).ratio.between(SC.PASS_LO, SC.PASS_HI).sum())


def mean_dev(R, prefix=None):
    t = pooled(R).reset_index()
    if prefix:
        t = t[t.output.isin(prefix)]
    return float(np.abs(np.log(t.ratio)).mean())


def main():
    P0, pr = SC.load_panel()
    P = prepare(P0)
    grp_of = P.drop_duplicates("project_key").set_index("project_key").grp
    s0, M = step0_lines(P, pr)
    W, WL = wave_check(P)
    if "--step0" in sys.argv:
        print("\n".join(s0))
        print("\nListed wave quarters:")
        print(WL.round(3).to_string(index=False))
        print("\nAll quarters since 2015 with rate > 3x prior-4-quarter mean and >= 5 withdrawals:")
        print(W.round(3).to_string(index=False))
        return
    T2.check_simulator(P)
    print(f"simulator check passed ({time.time() - T0:.0f}s)", flush=True)

    step0_feats = [r.model for r in M.itertuples() if r.model != "age only (no mix)"
                   and min(r.gap_closed_4q, r.gap_closed_8q) > 0.25]
    specs = {"V0": {}, "V1": dict(era=2017), "V1b": dict(era=2019), "V2": dict(waves=True)}
    views = {"recent": (RECENT, RECENT_OUT, (4, 8)), "14-origin": (SC.ORIGINS, SC.OUTPUTS, (8, 12))}
    res, stores, logs = {}, {}, {}

    def run(name, spec):
        for view, (origins, outs, auc_hs) in views.items():
            lg = []
            print(f"== {name} {spec} {view}", flush=True)
            per_env = SC.collect(P, pr, origins, env_names=("long-run",), train_start=TRAIN_START,
                                 fit_fn=make_fit(log=lg, **spec), sim_fn=sim3)
            res[(name, view)] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
            stores[(name, view)] = per_env["long-run"]
            logs[(name, view)] = lg

    for name, spec in specs.items():
        run(name, spec)
    tgt = ["D_COD_signers", "D_COD_all"]
    best_v1 = max(["V1", "V1b"], key=lambda r: (n_pass(res[(r, "recent")][0]), -mean_dev(res[(r, "recent")][0], tgt)))
    specs["V3"] = dict(waves=True, era=specs[best_v1]["era"])
    run("V3", specs["V3"])
    RUNS = ["V0", "V1", "V1b", "V2", "V3"]

    # coefficient comparison, fit through 2025Q4
    per = (TRAIN_START, "2025Q4")
    fit_tc = fit_stage_ridge(P, "studies", per, lam=LAM, extra=["tc1", "tc2"])
    fit_w = fit_stage_ridge(P, "studies", per, lam=LAM, extra=["tc1", "tc2"] + WAVE_COLS)
    fit_0 = fit_stage_ridge(P, "studies", per, lam=LAM)
    sel = [c for c in fit_w["params"].index if c.startswith(("age_", "tech_", "cohort_")) or c == "log_mw_100"]

    # --- outputs ---
    csv = pd.concat([res[(r, v)][5].assign(run=r, view=v) for r in RUNS for v in views], ignore_index=True)
    bnw = []
    for r in RUNS:
        for v, (_, _, _) in views.items():
            hs = [4, 8] if v == "recent" else [4, 8, 12, 20]
            for h, x in b_nowave(stores[(r, v)], grp_of, hs).items():
                bnw.append(dict(run=r, view=v, env="long-run", output="B_wd_preIA", horizon=SC.YEARS[h], horizon_q=h,
                                breakdown="pooled, wave-quarter withdrawals censored", cell="all", origin="pooled",
                                pred=x["pred"], obs=x["obs_nowave"], ratio=x["ratio_nowave"],
                                events=np.nan, plain_ratio=x["ratio"], wave_events_removed=x["wave_events_removed"]))
    BNW = pd.DataFrame(bnw)
    csv = pd.concat([csv, BNW.drop(columns=["plain_ratio", "wave_events_removed"])], ignore_index=True)
    csv = csv[["run", "view"] + [c for c in csv.columns if c not in ("run", "view")]]
    csv.to_csv(OUT / "scorecard_ticket3.csv", index=False, float_format="%.5g")

    L = []
    w = L.append
    w("TICKET 3 SCORECARD: forecasting from 2025Q4 (PJM stage model, research variants)")
    w(f"Training {TRAIN_START} to each origin (rows with cal_q <= origin); long-run intercepts; ridge lambda {LAM}; "
      f"exact simulation, 0 draws; censored at {END}.")
    w("Recent view: origins " + ", ".join(map(str, RECENT)) + "; 1y uses all four, 2y the three with full follow-up.")
    w("")
    w("=" * 110)
    w("1. STEP 0: WHAT EXPLAINS THE IA -> COD SLOWDOWN")
    w("=" * 110)
    L += s0
    w(f"Feature sets closing more than 25% of both gaps: {', '.join(step0_feats) or 'none'}. Technology (the driver;")
    w("size and service close ~0%) is already in the post-IA model, so Change 1 adds no feature beyond the era")
    w("indicator. The rest of the gap is within groups (e.g. Solar 1y COD 22% -> 6% -> 5% by era): an era effect.")
    w("")
    w("Wave quarters, ticket list vs withdrawal counts (in-studies rows of the group):")
    w(WL.round(3).to_string(index=False))
    w("All quarters since 2015 where a group's withdrawal rate is > 3x its prior-4-quarter mean (>= 5 withdrawals):")
    w(W.round(3).to_string(index=False))
    w("")

    def table(view):
        tab = pd.concat({r: pooled(res[(r, view)][0]).ratio for r in RUNS}, axis=1)
        ev = pooled(res[("V0", view)][0]).events
        outs = views[view][1]
        order = [(o, SC.YEARS[h]) for o, (_, hs, _) in outs.items() for h in hs if (o, SC.YEARS[h]) in tab.index]
        tab, ev = tab.loc[order], ev.loc[order]
        fmt = tab.apply(lambda c: c.map(lambda x: f"{x:.2f}" + ("" if SC.PASS_LO <= x <= SC.PASS_HI else "*")))
        fmt.insert(0, "events", ev.astype(int))
        return fmt

    for i, view in [(2, "recent"), (3, "14-origin")]:
        w("=" * 110)
        w(f"{i}. {view.upper()} VIEW: pooled predicted / observed (band 0.80-1.25; * = outside)")
        if view == "recent":
            w(f"V3 = Change 2 + {best_v1} (chosen on the recent view: more passes, then smaller mean |log ratio| on D signers and D all)")
        w("=" * 110)
        w(table(view).to_string())
        n_checks = len(table(view))
        w(f"passing (of {n_checks}): " + ", ".join(f"{r} {n_pass(res[(r, view)][0])}" for r in RUNS))
        w("mean |log ratio|: " + ", ".join(f"{r} {mean_dev(res[(r, view)][0]):.3f}" for r in RUNS))
        w("AUC pooled: " + "; ".join(f"{r}: " + ", ".join(f"{a.output} {a.horizon} {a.auc_pooled:.3f}"
                                                              for a in res[(r, view)][2].itertuples()) for r in RUNS))
        w("")
    w("=" * 110)
    w("4. IMPROVEMENTS UNDER THE RULE (recent view better than V0 AND 14-origin passes not fewer than V0)")
    w("=" * 110)
    r0, f0 = res[("V0", "recent")][0], res[("V0", "14-origin")][0]
    verdict = {}
    for r in RUNS[1:]:
        rr, ff = res[(r, "recent")][0], res[(r, "14-origin")][0]
        better = (n_pass(rr) > n_pass(r0)) or (n_pass(rr) == n_pass(r0) and mean_dev(rr) < mean_dev(r0))
        not_worse = n_pass(ff) >= n_pass(f0)
        verdict[r] = better and not_worse
        w(f"{r:4s}: recent {n_pass(rr)} vs {n_pass(r0)} passes, mean |log ratio| {mean_dev(rr):.3f} vs {mean_dev(r0):.3f} "
          f"-> {'better' if better else 'not better'}; 14-origin {n_pass(ff)} vs {n_pass(f0)} passes "
          f"-> {'not worse' if not_worse else 'worse'}  => {'IMPROVEMENT' if verdict[r] else 'no'}")
    good = [r for r in RUNS[1:] if verdict[r]]
    best = max(good, key=lambda r: (n_pass(res[(r, "recent")][0]), -mean_dev(res[(r, "recent")][0]))) if good else "V0"
    w(f"Best run: {best}")
    w("")
    w("=" * 110)
    w("5. B (WITHDRAW BEFORE IA): plain ratio (counts) vs side note with wave-quarter withdrawals censored")
    w("   (a withdrawal in its own group's wave quarter is treated as censored there, since forecasts are no-wave)")
    w("=" * 110)
    bt = BNW.pivot_table(index=["view", "horizon"], columns="run", values=["plain_ratio", "ratio"], sort=False)
    bt = bt.rename(columns={"plain_ratio": "plain", "ratio": "no-wave"}, level=0)
    bt = bt.reindex(columns=pd.MultiIndex.from_product([["plain", "no-wave"], RUNS]))
    w(bt.round(2).to_string())
    rm = BNW[BNW.run == "V0"].set_index(["view", "horizon"]).wave_events_removed
    w("wave-quarter withdrawals censored (V0 rows): " + ", ".join(f"{v} {h}: {int(n)}" for (v, h), n in rm.items()))
    w("")
    w("=" * 110)
    w("6. IN-STUDIES COEFFICIENTS, fit 2005Q1-2025Q4: production / TC groups only / TC groups + wave dummies")
    w("   (standardized-scale coefficients, as the ridge fits them; log_mw_100 is per SD)")
    w("=" * 110)
    cmp_ = pd.concat({("withdraw", "prod"): fit_0["params"].withdraw, ("withdraw", "tc"): fit_tc["params"].withdraw,
                      ("withdraw", "tc+waves"): fit_w["params"].withdraw, ("ia", "prod"): fit_0["params"].ia,
                      ("ia", "tc"): fit_tc["params"].ia, ("ia", "tc+waves"): fit_w["params"].ia}, axis=1)
    w(cmp_.loc[sel].round(2).to_string())
    w("wave / TC coefficients (tc+waves fit), odds ratio flag on vs off:")
    ex = ["tc1", "tc2"] + WAVE_COLS
    w(pd.DataFrame({c: np.exp(fit_w["params"].loc[c] / fit_w["scaler"][c][1]) for c in ex}).T.round(2).to_string())
    w("")
    w("=" * 110)
    w(f"7. SUBGROUP FIX LIST, best run = {best}: pooled cells with >= {SC.MIN_EVENTS} events outside 0.80-1.25")
    w("=" * 110)
    for view in ["recent", "14-origin"]:
        Rb = res[(best, view)][0]
        fx = Rb[(Rb.origin == "pooled") & (Rb.breakdown != "pooled") & (Rb.events >= SC.MIN_EVENTS)
                & ~Rb.ratio.between(SC.PASS_LO, SC.PASS_HI)]
        fx = fx.assign(dev=np.abs(np.log(fx.ratio))).sort_values(["output", "horizon_q", "dev"], ascending=[True, True, False])
        w(f"-- {view} view: {len(fx)} cells")
        w(fx[["output", "horizon", "breakdown", "cell", "events", "pred", "obs", "ratio"]].round(3).to_string(index=False))
    w("")
    w("Notes:")
    w("- Era indicator: fitted only at origins where signers at or after the cutoff already exist in training;")
    w("  holders use their own signing year, mass signing during a forecast gets 1.")
    w("- Wave dummies and TC terms are left out of a fit when they have no variation in its training rows.")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    (OUT / "scorecard_ticket3.txt").write_text(txt + "\n")
    print(txt)

    # figure: recent-view curves, V0 vs best
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    panels = [("A  IA (in studies at origin)", ["A_IA"]), ("B  Withdraw before IA", ["B_wd_preIA"]),
              ("C  Withdraw after IA", ["C_wd_postIA_holders", "C_wd_postIA_signers"]),
              ("D  COD", ["D_COD_all", "D_COD_holders", "D_COD_signers"])]
    lab = {"A_IA": "", "B_wd_preIA": "", "C_wd_postIA_holders": "holds IA", "C_wd_postIA_signers": "signed after origin",
           "D_COD_all": "all active", "D_COD_holders": "holds IA", "D_COD_signers": "signed after origin"}
    colors = ["#2a6f97", "#c8553d", "#6a994e"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.5))
    c0, cb = res[("V0", "recent")][3], res[(best, "recent")][3]
    for ax, (title, names) in zip(axes.flat, panels):
        for nm, col in zip(names, colors):
            o = c0[c0.output == nm]
            ax.plot(o.t / 4, o.obs, color=col, lw=2.2, label=f"observed {lab[nm]}".strip())
            ax.plot(o.t / 4, o.pred, color=col, lw=1.5, ls=":", label=f"V0 {lab[nm]}".strip())
            if best != "V0":
                b = cb[cb.output == nm]
                ax.plot(b.t / 4, b.pred, color=col, lw=1.5, ls="--", label=f"{best} {lab[nm]}".strip())
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_xlabel("years after origin (after IA for 'signed after origin')")
        ax.set_ylabel("cumulative probability")
        ax.set_ylim(bottom=0)
        ax.grid(alpha=.3)
        ax.legend(fontsize=7, frameon=False, loc="upper left")
    fig.suptitle("Recent origins (2022Q4-2024Q2): predicted vs observed; 2y uses origins with full follow-up", fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "scorecard_ticket3.png", dpi=150)
    print("figure written")


if __name__ == "__main__":
    main()

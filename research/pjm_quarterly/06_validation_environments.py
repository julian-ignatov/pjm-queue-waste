"""(a) withdrawal benchmark vs model, (b) common-origin environment comparison, (c) IA event counts by month/quarter,
(d) prototype outputs for 4 projects with fits trained through 2025Q4 (scratch)."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor
from pjmq.model import STAGES, outcome_index
from pjmq.features import tech_group
from pjmq import final_model, simulate
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
exec(open(HERE / "05_validation_eval.py").read().split('KINDS = ')[0].split('D = pd.read_pickle')[0])   # imports only
D = pd.read_pickle(OUT / "q1_snapshots.pkl")
src = open(HERE / "05_validation_eval.py").read()
exec(src[src.index("BINS ="):src.index("KINDS =")])
V = pickle.load(open(OUT / "variants10.pkl", "rb"))
P = V[("base", "observed")]["panel"]

print("== (a) WITHDRAWAL: model vs naive benchmark (trailing-8q withdrawal rate by stage x tech, no age), same snapshots")
d = D[(D.env == "B recent, abnormal excluded") & (D.variant == "base/observed") & (D.train_start == "2005Q1") & (D.pos == "position as-is")].copy()
P["tg"] = tech_group(P.type_clean)
lam = {}
for O in d.origin.unique():
    o = pd.Period(O, freq="Q"); w = P[(P.cal_q > str(o - 8)) & (P.cal_q <= O)]
    r = w.groupby(["stage", "tg"]).outcome.apply(lambda s: (s == 1).mean())
    lam[O] = r
d["lam"] = [lam[o].get((s, t), np.nan) for o, s, t in zip(d.origin, d.stage, d.tech)]
# age-only benchmark: trailing withdrawal rate by stage x age bin
P["ab"] = pd.cut(P.age_state, [0, 2, 4, 8, 12, 20, 999]).astype(str)
d["ab"] = pd.cut(d.age, [0, 2, 4, 8, 12, 20, 999]).astype(str)
lam2 = {O: P[(P.cal_q > str(pd.Period(O, freq='Q') - 8)) & (P.cal_q <= O)].groupby(["stage", "ab"]).outcome.apply(lambda s: (s == 1).mean()) for O in d.origin.unique()}
d["lam_age"] = [lam2[o].get((s, a), np.nan) for o, s, a in zip(d.origin, d.stage, d.ab)]
for h in [4, 8, 12]:
    dd = d[d.H >= h]; y = ((dd.final == "withdrawn") & (dd.exit_rel <= h)).astype(float).to_numpy()
    for lab, p in [("production model", dd[f"pw{h}"].to_numpy()), ("benchmark: stage x tech rate", 1 - (1 - dd.lam.fillna(dd.lam.mean()).to_numpy()) ** h),
                   ("benchmark: stage x age rate", 1 - (1 - dd.lam_age.fillna(dd.lam_age.mean()).to_numpy()) ** h)]:
        s = scores(p, y); print(f"  {h // 4}y {lab:30s} AUC {s['AUC']:.3f} Brier {s['Brier']:.3f} BSS {s['BSS']:+.3f} mean pred {s['mean_pred']:.3f} obs {s['obs']:.3f}")

print("\n== (b) ENVIRONMENTS on common origins 2019Q4-2024Q4 only (Brier | mean pred - obs)")
rows = []
for env in ["A production anchor", "B recent, abnormal excluded", "C baseline 2015-19", "Cz trained intercepts"]:
    dd = D[(D.env == env) & (D.variant == "base/observed") & (D.train_start == "2005Q1") & (D.pos == "position as-is") & (D.origin >= "2019Q4")]
    for kind in ["IA", "operation", "withdraw"]:
        for hl, h in [("1y", 4), ("2y", 8), ("3y", 12), ("5y", 20)]:
            _, p, y = outcome(dd, kind, h)
            if len(y) < 200: continue
            s = scores(p, y); rows.append(dict(env=env, outcome=kind, horizon=hl, n=len(y), cell=f"{s['Brier']:.4f} | {s['mean_pred'] - s['obs']:+.3f}"))
print(pd.DataFrame(rows).pivot_table(index=["outcome", "horizon"], columns="env", values="cell", aggfunc="first").to_string())

print("\n== (c) event counts by period (2011-2025), using actual dates")
pr = V[("base", "observed")]["projects"]; k = pr[pr.drop_reason.isna()]
ia_d = pd.to_datetime(k.ia_date_used.where(k.ia_q_panel.notna()))
for n, s in [("IA (dated)", ia_d.dropna())]:
    s = s[(s >= "2011-01-01") & (s < "2026-01-01")]
    m = s.dt.to_period("M").value_counts().reindex(pd.period_range("2011-01", "2025-12", freq="M"), fill_value=0)
    q = s.dt.to_period("Q").value_counts().reindex(pd.period_range("2011Q1", "2025Q4", freq="Q"), fill_value=0)
    print(f"{n}: per month median {m.median():.0f} (zero months {(m == 0).mean():.2f}); per quarter median {q.median():.0f} (zero quarters {(q == 0).mean():.2f})")
print("IA dropped because same quarter as exit:", int(k.ia_same_q_as_exit.sum()), "| IA outside entry/exit window:", int(k.ia_outside_window.sum()))

print("\n== (d) PROTOTYPE: fits trained 2005Q1-2025Q4 (as in validation), projects active at 2025Q4")
last = P[(P.cal_q == "2025Q4") & (P.stage == "studies")]
SEL = {"Small solar (<=50 MW)": (last.type_clean == "Solar") & (last.mw <= 50), "Large solar (>150 MW)": (last.type_clean == "Solar") & (last.mw > 150),
       "Battery": last.type_clean == "Battery", "Gas": last.type_clean == "Gas"}
out = {}
for vk in [("base", "observed"), ("base", "lag"), ("base", "mid"), ("redated", "observed"), ("redated", "lag"), ("redated", "mid")]:
    Pv = V[vk]["panel"]
    fits = {st: fit_stage_ridge(Pv, st, ("2005Q1", "2025Q4"), lam=final_model.LAM) for st in STAGES}
    def sh(rowsel): return {st: intercept_shift(linear_predictor(f, r := rowsel(Pv[Pv.stage == st])), outcome_index(r, st).to_numpy())[0] for st, f in fits.items()}
    envs = {"Cz long-run": {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits},
            "B current processing": sh(lambda S: S[(S.cal_q >= "2023Q3") & ~S.cal_q.isin({"2024Q4", "2025Q1"})]),
            "C baseline 2015-19": sh(lambda S: S[S.cal_year.between(2015, 2019)])}
    for name, m in SEL.items():
        g = last[m]
        prof = dict(type_clean=g.type_clean.iloc[0], service="NRIS", q_year=2020, mw=float(g.mw.median()), mw_ahead=float(g.mw_ahead.median()),
                    n_ahead=int(g.n_ahead.median()), stage="studies", quarters_in_stage=int(g.age_state.median()))
        neutral = dict(prof, mw_ahead=float(last.mw_ahead.median()), n_ahead=int(last.n_ahead.median()))
        for en, s in envs.items():
            for pos, pf in [("as-is", prof), ("neutral", neutral)]:
                for mult in [None, "off"]:
                    sim = simulate.simulate(pd.DataFrame([pf]), 40, fits=fits, shifts=s, withdraw_odds_mult=None if mult is None else np.full(40, 1e-6))
                    ci, cc, cw = sim.p_ia.cumsum().to_numpy(), sim.p_cod.cumsum().to_numpy(), sim.p_withdraw.cumsum().to_numpy()
                    tot = ci[19]
                    o = {"stay": sim.p_waiting.iloc[0], "wd1q": sim.p_withdraw.iloc[0], "ia1q": sim.p_ia.iloc[0],
                         **{f"IA{y}": ci[4 * y - 1] for y in (1, 2, 3, 5)}, **{f"COD{y}": cc[4 * y - 1] for y in (1, 2, 3, 5)}, **{f"WD{y}": cw[4 * y - 1] for y in (1, 2, 3, 5)},
                         "ia_p10": int(np.argmax(ci[:20] >= .1 * tot) + 1) if tot > 1e-4 else np.nan, "ia_p50": int(np.argmax(ci[:20] >= .5 * tot) + 1) if tot > 1e-4 else np.nan,
                         "ia_p90": int(np.argmax(ci[:20] >= .9 * tot) + 1) if tot > 1e-4 else np.nan, "rmst_ia5": sim.p_in_studies.iloc[:20].sum(), "never_ia5": 1 - ci[19]}
                    out[(name, en, pos, "off" if mult else "on", "/".join(vk))] = o
        out[(name, "_profile", "", "", "/".join(vk))] = prof
pickle.dump(out, open(OUT / "q3_proto.pkl", "wb"))
R = pd.DataFrame({k: v for k, v in out.items() if k[1] != "_profile"}).T
R.index.names = ["project", "env", "pos", "wd", "variant"]
cv = "base/observed"
for name in SEL:
    print(f"\n-- {name}: {out[(name, '_profile', '', '', cv)]}")
    for en in ["Cz long-run", "B current processing", "C baseline 2015-19"]:
        s = R.xs((name, en, "as-is", "on"), level=["project", "env", "pos", "wd"]).astype(float)
        n_ = R.xs((name, en, "neutral", "on"), level=["project", "env", "pos", "wd"]).astype(float)
        f = lambda c: f"{s.loc[cv, c]:.2f} ({s[c].min():.2f}-{s[c].max():.2f})"
        print(f"   {en:22s} next-q stay {s.loc[cv, 'stay']:.2f} wd {s.loc[cv, 'wd1q']:.2f} IA {s.loc[cv, 'ia1q']:.2f} | IA 1y {f('IA1')} 2y {f('IA2')} 3y {f('IA3')} 5y {f('IA5')} | "
              f"COD 3y {f('COD3')} | WD 1y {f('WD1')} 3y {f('WD3')} | IA timing p10/50/90 {s.loc[cv, 'ia_p10']:.0f}/{s.loc[cv, 'ia_p50']:.0f}/{s.loc[cv, 'ia_p90']:.0f}q | "
              f"IA 3y with position neutral {n_.loc[cv, 'IA3']:.2f} ({n_['IA3'].min():.2f}-{n_['IA3'].max():.2f})")
    b = R.xs((name, "B current processing", "as-is", "on"), level=["project", "env", "pos", "wd"]).astype(float)
    c = R.xs((name, "C baseline 2015-19", "as-is", "on"), level=["project", "env", "pos", "wd"]).astype(float)
    bo = R.xs((name, "B current processing", "as-is", "off"), level=["project", "env", "pos", "wd"]).astype(float)
    co = R.xs((name, "C baseline 2015-19", "as-is", "off"), level=["project", "env", "pos", "wd"]).astype(float)
    ratio = b.IA3 / c.IA3; dq = bo.rmst_ia5 - co.rmst_ia5
    print(f"   DELAY: ratio P(IA 3y) B/C {ratio[cv]:.2f} ({ratio.min():.2f}-{ratio.max():.2f}) | extra processing quarters to IA (cap 5y, wd off) {dq[cv]:.1f} ({dq.min():.1f}-{dq.max():.1f})")

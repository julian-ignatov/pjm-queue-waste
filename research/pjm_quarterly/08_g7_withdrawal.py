"""G7: why do multi-quarter withdrawal forecasts fail, and is there a defensible quarterly withdrawal model? Scratch only."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge, linear_predictor, softmax_stay, intercept_shift
from pjmq.model import STAGES, outcome_index
from pjmq.features import make_X, tech_group
from pjmq import final_model
import statsmodels.api as sm
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
V = pickle.load(open(OUT / "variants10.pkl", "rb"))
P = V[("base", "observed")]["panel"].copy()
P["tg"] = tech_group(P.type_clean)
P["ab"] = pd.cut(P.age_state, [0, 2, 4, 8, 12, 20, 999], labels=["1-2", "3-4", "5-8", "9-12", "13-20", "21+"]).astype(str)
P["wd"] = (P.outcome == 1).astype(float)
pre = P.q_id.astype(str).str.extract(r"^([A-Z]+\d?)-")[0]
P["grp"] = np.select([pre.isin(["AE1", "AE2", "AF1", "AF2", "AG1"]), pre.isin(["AG2", "AH1"])], ["TC1", "TC2"], "other")
# documented decision points (announced in the Nov-2022 transition rules; dates per PJM materials)
P["deadline"] = (((P.grp == "TC1") & (P.cal_q == "2023Q3")) | ((P.grp == "TC2") & P.cal_q.isin(["2024Q4", "2025Q1"]))).astype(float)
ORIG = [pd.Period(f"{y}Q4", freq="Q") for y in range(2011, 2025)]


def auc(p, y):
    y = np.asarray(y); p = np.asarray(p)
    if y.sum() in (0, len(y)): return np.nan
    r = pd.Series(p).rank().to_numpy(); n1 = y.sum(); n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def sc(p, y):
    y = np.asarray(y, float); p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    b = np.mean((p - y) ** 2); ref = np.mean((y.mean() - y) ** 2)
    return dict(n=len(y), ev=int(y.sum()), AUC=auc(p, y), Brier=b, BSS=1 - b / ref, gap=p.mean() - y.mean())


def trait_X(R, with_dead=False, pos=False):
    X = make_X(R)
    drop = ["svc_unknown"] + ([] if pos else ["log1p_gw_ahead", "count_ahead_100"])
    X = X.drop(columns=[c for c in drop if c in X.columns])
    X["proj_age_c"] = (R.age_total - 12) / 12
    if with_dead: X["deadline"] = R.deadline
    return X


def fit_logit(R, X):
    X = sm.add_constant(X.astype(float), has_constant="add"); X = X.loc[:, (X.std() > 0) | (X.columns == "const")]
    m = sm.GLM(R.wd.to_numpy(), X, family=sm.families.Binomial()).fit_regularized(alpha=1e-4, L1_wt=0.0)
    return m, list(X.columns)


def predict(m, cols, X):
    X = sm.add_constant(X.astype(float), has_constant="add").reindex(columns=cols, fill_value=0.0)
    return 1 / (1 + np.exp(-(X.to_numpy() @ np.asarray(m.params))))


# ---------- 1. ONE-STEP (next-quarter) withdrawal hazard, test quarters O+1..O+4, models refit at each origin ----------
res = []
for O in ORIG:
    tr = P[P.cal_q <= str(O)]; te = P[(P.cal_q > str(O)) & (P.cal_q <= str(O + 4))]
    if len(te) == 0: continue
    rec = pd.DataFrame({"origin": str(O), "stage": te.stage, "y": te.wd, "tech": te.tg, "cal_q": te.cal_q, "grp": te.grp, "deadline": te.deadline})
    w8 = tr[tr.cal_q > str(O - 8)]
    rec["B0 stage rate"] = te.stage.map(w8.groupby("stage").wd.mean()).to_numpy()
    rec["B1 stage x tech"] = pd.Series(list(zip(te.stage, te.tg)), index=te.index).map(w8.groupby(["stage", "tg"]).wd.mean()).fillna(rec["B0 stage rate"]).to_numpy()
    rec["B2 stage x age"] = pd.Series(list(zip(te.stage, te.ab)), index=te.index).map(w8.groupby(["stage", "ab"]).wd.mean()).fillna(rec["B0 stage rate"]).to_numpy()
    # production ridge MNL, long-run intercepts (Cz), one-step
    for st in STAGES:
        f = fit_stage_ridge(P, st, ("2005Q1", str(O)), lam=final_model.LAM)
        m = (te.stage == st).to_numpy()
        pr_ = softmax_stay(linear_predictor(f, te[m]))
        rec.loc[m, "M0 production (long-run)"] = pr_[:, 1]
        # trait logit without calendar; with period FE (forecast with long-run mean FE); +deadline
        trs = tr[tr.stage == st]; tes = te[te.stage == st]
        Xa = trait_X(trs); ma, ca = fit_logit(trs, Xa)
        rec.loc[m, "M1 traits, no calendar"] = predict(ma, ca, trait_X(tes))
        FE = pd.get_dummies(trs.cal_q, prefix="q", dtype=float).iloc[:, 1:]
        mb, cb = fit_logit(trs, pd.concat([Xa, FE], axis=1))
        fe_cols = [c for c in cb if c.startswith("q_")]
        lr_mean = np.mean([mb.params[c] for c in fe_cols]) if fe_cols else 0.0
        Xt = trait_X(tes).copy()
        base = predict(mb, cb, Xt)  # FE columns absent -> reference quarter; add long-run mean FE on logit scale
        lg = np.log(base / (1 - base)) + lr_mean
        rec.loc[m, "M2 traits + calendar FE (long-run)"] = 1 / (1 + np.exp(-lg))
        if trs.deadline.sum() > 0:
            mc, cc = fit_logit(trs, pd.concat([trait_X(trs, True), FE], axis=1))
            fe_c = [c for c in cc if c.startswith("q_")]; lrc = np.mean([mc.params[c] for c in fe_c])
            b2 = predict(mc, cc, trait_X(tes, True)); rec.loc[m, "M3 + deadline indicator"] = 1 / (1 + np.exp(-(np.log(b2 / (1 - b2)) + lrc)))
    res.append(rec)
R = pd.concat(res, ignore_index=True)
MODELS = ["B0 stage rate", "B1 stage x tech", "B2 stage x age", "M0 production (long-run)", "M1 traits, no calendar", "M2 traits + calendar FE (long-run)", "M3 + deadline indicator"]
print("== 1. NEXT-QUARTER withdrawal (project-quarters in the 4 quarters after each origin; models refit each origin)")
rows = []
for reg, sub in [("all origins", R), ("pre-2020 origins", R[R.origin <= "2019Q4"]), ("2020+ origins", R[R.origin >= "2020Q4"]),
                 ("2020+ excl. deadline quarters", R[(R.origin >= "2020Q4") & ~R.cal_q.isin(["2023Q3", "2024Q4", "2025Q1"])])]:
    for mdl in MODELS:
        s = sub.dropna(subset=[mdl])
        if len(s) == 0: continue
        rows.append(dict(sample=reg, model=mdl, **sc(s[mdl], s.y)))
T1 = pd.DataFrame(rows); print(T1.round(4).to_string(index=False))

print("\n== 1b. next-quarter calibration, production model (long-run), all origins")
s = R.dropna(subset=["M0 production (long-run)"])
b = pd.cut(s["M0 production (long-run)"], [0, .02, .04, .06, .08, .12, 1], right=False)
print(s.groupby(b, observed=True).agg(n=("y", "size"), pred=("M0 production (long-run)", "mean"), obs=("y", "mean")).round(4).to_string())
for mdl in ["M2 traits + calendar FE (long-run)"]:
    b = pd.cut(s[mdl], [0, .02, .04, .06, .08, .12, 1], right=False)
    print(f"-- {mdl}"); print(s.groupby(b, observed=True).agg(n=("y", "size"), pred=(mdl, "mean"), obs=("y", "mean")).round(4).to_string())

# ---------- 2. DEADLINE EVENT as separate process ----------
print("\n== 2. DEADLINE EVENTS: withdrawal rate per quarter, deadline-group rows vs others in the same quarter")
for q in ["2023Q3", "2024Q4", "2025Q1"]:
    x = P[(P.cal_q == q)]
    print(q, x.groupby(x.deadline.map({1.0: "deadline group", 0.0: "others"})).wd.agg(["size", "mean"]).round(3).to_dict("index"))
print("within-wave ranking (2024Q4+2025Q1, TC2 rows): can traits tell who withdraws?")
w = R[(R.deadline == 1)]
for mdl in MODELS:
    if mdl in w and w[mdl].notna().any(): print(f"  {mdl:36s} AUC {auc(w[mdl], w.y):.3f}  mean pred {w[mdl].mean():.3f} obs {w.y.mean():.3f}")
print("out-of-sample uplift test: deadline effect learned from TC1 (2023Q3, origin 2023Q4) applied to TC2 quarters")
x = R[(R.origin == "2023Q4") & (R.deadline == 1)]
if len(x): print(f"  origin 2023Q4 -> TC2 2024Q4 rows: M3 mean pred {x['M3 + deadline indicator'].mean():.3f} vs M2 {x['M2 traits + calendar FE (long-run)'].mean():.3f} vs observed {x.y.mean():.3f} (n={len(x)})")

# ---------- 3. WHY multi-quarter fails: production predicted vs realized by age at origin ----------
print("\n== 3. DIAGNOSIS: 3-year withdrawal, production model (snapshots, long-run env) by stage-age at origin")
D = pd.read_pickle(OUT / "q1_snapshots.pkl")
d = D[(D.env == "Cz trained intercepts") & (D.variant == "base/observed") & (D.train_start == "2005Q1") & (D.pos == "position as-is") & (D.H >= 12)].copy()
d["y3"] = ((d.final == "withdrawn") & (d.exit_rel <= 12)).astype(float)
d["ab"] = pd.cut(d.age, [0, 2, 4, 8, 12, 20, 999], labels=["1-2", "3-4", "5-8", "9-12", "13-20", "21+"])
d["reg"] = np.where(d.origin <= "2019Q4", "pre-2020", "2020+")
print(d[d.stage == "studies"].groupby(["reg", "ab"], observed=True).agg(n=("y3", "size"), pred=("pw12", "mean"), obs=("y3", "mean")).round(3).to_string())
print("\nrealized 3-year withdrawal rate by origin (all active):", d.groupby("origin").y3.mean().round(2).to_dict())
print("mean predicted by origin:", d.groupby("origin").pw12.mean().round(2).to_dict())
print("cross-origin correlation of predicted vs realized mean:", round(np.corrcoef(d.groupby('origin').pw12.mean(), d.groupby('origin').y3.mean())[0, 1], 2))
# within-origin AUC: does ranking work inside a cohort-year?
print("within-origin AUC of production 3y withdrawal:", {o: round(auc(g.pw12, g.y3), 2) for o, g in d.groupby("origin")})

# ---------- 4. MULTI-QUARTER chained withdrawal (withdrawal-only chaining, age advancing, stage held) ----------
print("\n== 4. MULTI-QUARTER: chained one-step models vs production simulator (1y/2y/3y)")
rows = []
for O in ORIG:
    if O.ordinal + 4 > pd.Period("2025Q4", freq="Q").ordinal: continue
    tr = P[P.cal_q <= str(O)]; act = P[(P.cal_q == str(O)) & P.outcome.isin([0, 2])].copy()
    act["age_state"] = np.where(act.outcome == 2, 1, act.age_state + 1); act.loc[act.outcome == 2, "stage"] = "ia"; act["age_total"] += 1
    pk = V[("base", "observed")]["projects"].set_index("project_key").loc[act.project_key]
    ex = (pk.end_q.map(lambda q: q.ordinal) - O.ordinal).where(pk.final_event == "withdrawn").to_numpy(float)
    snap = D[(D.env == "Cz trained intercepts") & (D.variant == "base/observed") & (D.train_start == "2005Q1") & (D.pos == "position as-is") & (D.origin == str(O))].set_index("project_key")
    out = pd.DataFrame({"origin": str(O), "ex": ex, "H": snap.H.reindex(act.project_key).to_numpy()})
    for h in [4, 8, 12]: out[f"prod{h}"] = snap[f"pw{h}"].reindex(act.project_key).to_numpy() if f"pw{h}" in snap else np.nan
    w8 = tr[tr.cal_q > str(O - 8)]
    for st in STAGES:
        m = (act.stage == st).to_numpy(); trs = tr[tr.stage == st]
        Xa = trait_X(trs); FE = pd.get_dummies(trs.cal_q, prefix="q", dtype=float).iloc[:, 1:]
        mb, cb = fit_logit(trs, pd.concat([Xa, FE], axis=1)); fe_cols = [c for c in cb if c.startswith("q_")]
        lr_mean = np.mean([mb.params[c] for c in fe_cols])
        surv_m = np.ones(m.sum()); surv_b = np.ones(m.sum())
        rate_st = w8[w8.stage == st].wd.mean(); rate_tt = act[m].tg.map(w8[w8.stage == st].groupby("tg").wd.mean()).fillna(rate_st).to_numpy()
        a = act[m].copy()
        for t in range(1, 13):
            pb = predict(mb, cb, trait_X(a)); hz = 1 / (1 + np.exp(-(np.log(pb / (1 - pb)) + lr_mean)))
            surv_m *= 1 - hz; surv_b *= 1 - rate_tt
            if t in (4, 8, 12):
                out.loc[m, f"M2{t}"] = 1 - surv_m; out.loc[m, f"B1{t}"] = 1 - surv_b
            a["age_state"] += 1; a["age_total"] += 1
    rows.append(out)
M = pd.concat(rows, ignore_index=True)
for h in [4, 8, 12]:
    s = M[M.H >= h].dropna(subset=[f"prod{h}"]); y = (s.ex <= h).astype(float)
    for lab in ["prod", "M2", "B1"]:
        r = sc(s[f"{lab}{h}"], y)
        print(f"  {h // 4}y {dict(prod='production simulator', M2='traits + calendar FE (chained)', B1='stage x tech rate (chained)')[lab]:34s} AUC {r['AUC']:.3f} Brier {r['Brier']:.4f} BSS {r['BSS']:+.3f} gap {r['gap']:+.3f}")
R.to_pickle(OUT / "g7_onestep.pkl")

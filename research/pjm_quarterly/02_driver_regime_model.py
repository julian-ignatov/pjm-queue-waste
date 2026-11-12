"""Explanatory (unpenalized) competing-risks logit, separate from the forecasting model."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.features import make_X
from statsmodels.discrete.discrete_model import MNLogit
import statsmodels.api as sm
from scipy.stats import chi2
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
V = pickle.load(open(OUT / "variants10.pkl", "rb"))
QP = lambda s: pd.PeriodIndex(s, freq="Q")
# documented milestones (quarter of the dated event)
DOC = {"M_trans_2023Q3": "2023Q3", "M_tc2deadline_2024Q4": "2024Q4", "M_tc2wd_2025Q3": "2025Q3"}
REGV = ["P_backlog_20_21", "P_wait_22_23Q2", "P_transition_23Q3on", "M_trans_2023Q3",
        "M_tc2deadline_2024Q4", "M_post_deadline_2025Q1", "M_tc2wd_2025Q3"]
PROJ = ["age_3-4", "age_13-20", "age_21+", "tech_Storage", "tech_Gas/fossil", "tech_Wind", "tech_Hybrid",
        "log_mw_100", "svc_ERIS", "entry_yr_c", "pos_share"]


def design(P, stage="studies", shift=None, trans_start="2023Q3"):
    S = P[(P.stage == stage) & (P.cal_year >= 2011)].copy()
    X = make_X(S)
    X = X.drop(columns=[c for c in X.columns if c.startswith("cohort")] + ["svc_unknown", "log1p_gw_ahead", "count_ahead_100"])
    X["entry_yr_c"] = (S.q_year - 2015) / 5
    X["pos_share"] = S.mw_ahead.values / P.groupby("cal_q").mw.sum().reindex(S.cal_q).values
    q = QP(S.cal_q)
    R = pd.DataFrame(index=S.index)
    ts = pd.Period(trans_start)
    R["P_backlog_20_21"] = ((q >= pd.Period("2020Q1")) & (q <= pd.Period("2021Q4"))).astype(float)
    R["P_wait_22_23Q2"] = ((q >= pd.Period("2022Q1")) & (q < ts)).astype(float)
    R["P_transition_23Q3on"] = (q >= ts).astype(float)
    for k, v in DOC.items():
        vq = pd.Period(v) + (shift.get(k, 0) if shift else 0)
        R[k] = (q == vq).astype(float)
    R["M_post_deadline_2025Q1"] = (q == pd.Period("2025Q1")).astype(float)
    pre = pd.get_dummies(S.cal_year.where(S.cal_year < 2015).astype("Int64").astype(str), dtype=float)
    pre = pre.drop(columns=[c for c in pre.columns if c in ("<NA>", "nan")])
    return S, X, R, pre, q


def fit(S, Xm, cluster=True):
    Xm = Xm.astype(float); Xm = Xm.loc[:, Xm.std() > 0]
    Xm = sm.add_constant(Xm)
    kw = dict(cov_type="cluster", cov_kwds={"groups": pd.factorize(S.project_key)[0]}) if cluster else {}
    return MNLogit(S.outcome.values, Xm).fit(method="newton", maxiter=200, disp=0, **kw)


def OR(r, n, i):
    b = r.params.loc[n, i]; s = r.bse.loc[n, i]
    return f"{np.exp(b):.2f} [{np.exp(b - 1.96 * s):.2f},{np.exp(b + 1.96 * s):.2f}]"


def table(r, names, outs=("withdraw", "ia", "cod")):
    return pd.DataFrame({o: [OR(r, n, i) for n in names] for i, o in enumerate(outs)}, index=names).to_string()


P = V[("redated", "observed")]["panel"]
S, X, R, pre, q = design(P)
r_none = fit(S, pd.concat([X, pre], axis=1), False)
per = pd.Series(np.where(S.cal_year < 2020, S.cal_year.astype(str), S.cal_q), index=S.index)
per = per.replace({str(y): "ref" for y in range(2015, 2020)})
FE = pd.get_dummies(per, dtype=float).drop(columns="ref")
r_fe = fit(S, pd.concat([X, FE], axis=1), False)
r_reg = fit(S, pd.concat([X, R, pre], axis=1))
r_reg_nc = fit(S, pd.concat([X, R, pre], axis=1), False)
fe_new = [c for c in FE.columns if c >= "2020"]
print(f"LL no-period {r_none.llf:.0f} | quarter FE {r_fe.llf:.0f} AIC {r_fe.aic:.0f} | regime spec {r_reg_nc.llf:.0f} AIC {r_reg_nc.aic:.0f}")
print(f"post-2020 period params: quarter FE {len(fe_new)*3}, regime spec {R.shape[1]*3}")
print(f"share of period-FE likelihood gain captured by regime spec: {(r_reg_nc.llf - r_none.llf) / (r_fe.llf - r_none.llf):.0%}")
print("\n== REGIME SPEC (redated, observed IA). OR [95% CI], project-clustered; ref 2015-19")
print(table(r_reg, REGV + PROJ))

print("\n== placebo: AIC change when a documented milestone dummy is moved (positive = true date fits better)")
base_aic = r_reg_nc.aic
for k in DOC:
    row = []
    for s in [-2, -1, 1, 2]:
        S2, X2, R2, pre2, _ = design(P, shift={k: s})
        rr = fit(S2, pd.concat([X2, R2, pre2], axis=1), False)
        row.append(f"{s:+d}q: {rr.aic - base_aic:+.0f}")
    print(f"{k:24s}", " | ".join(row))

print("\n== alternate start of transition step (AIC vs 2023Q3; positive = 2023Q3 better)")
for alt in ["2022Q4", "2023Q1", "2023Q2", "2023Q4", "2024Q1", "2024Q2"]:
    S3, X3, R3, pre3, _ = design(P, trans_start=alt)
    rr = fit(S3, pd.concat([X3, R3, pre3], axis=1), False)
    print(alt, f"{rr.aic - base_aic:+.0f}")

t = (q.year - 2015 + (q.quarter - 1) / 4).values
for lab, T in [("+linear trend", pd.DataFrame({"t": t}, index=S.index)),
               ("+quadratic trend", pd.DataFrame({"t": t, "t2": t ** 2 / 10}, index=S.index))]:
    rr = fit(S, pd.concat([X, R, pre, T], axis=1), False)
    print(f"\n== {lab} (AIC {rr.aic - base_aic:+.0f}): " + "; ".join(
        f"{n}: wd {np.exp(rr.params.loc[n, 0]):.2f} ia {np.exp(rr.params.loc[n, 1]):.2f}" for n in REGV))

print("\n== leave-one-year-out (each of 2011-2021 dropped): range of ORs")
acc = {n: [] for n in REGV}
for y in range(2011, 2022):
    m = (S.cal_year != y).values
    Xl = pd.concat([X, R, pre], axis=1)[m]
    Xl = Xl.loc[:, Xl.std() > 0]
    rr = fit(S[m], Xl, False)
    for n in REGV:
        acc[n].append((np.exp(rr.params.loc[n, 0]), np.exp(rr.params.loc[n, 1])))
for n, v in acc.items():
    a = np.array(v)
    print(f"{n:26s} wd {a[:, 0].min():.2f}-{a[:, 0].max():.2f}   ia {a[:, 1].min():.2f}-{a[:, 1].max():.2f}")

print("\n== regime and project ORs across 10 data variants: 'withdraw | ia'")
rows = []
for key, v in V.items():
    S4, X4, R4, pre4, _ = design(v["panel"])
    rr = fit(S4, pd.concat([X4, R4, pre4], axis=1), False)
    rows.append({"variant": "/".join(key), **{n: f"{np.exp(rr.params.loc[n, 0]):.2f} | {np.exp(rr.params.loc[n, 1]):.2f}"
                                              for n in REGV + ["pos_share", "log_mw_100", "tech_Gas/fossil", "tech_Storage", "svc_ERIS"]}})
print(pd.DataFrame(rows).set_index("variant").T.to_string())

t3 = np.select([X["tech_Gas/fossil"] == 1, (X["tech_Wind"] == 1) | (X["tech_Other"] == 1)], ["gas", "wind_other"], "solar_storage")
big = (S.mw >= 100).astype(float)
I = pd.DataFrame(index=S.index)
for p_ in ["P_wait_22_23Q2", "P_transition_23Q3on"]:
    I[f"{p_} x gas"] = R[p_] * (t3 == "gas"); I[f"{p_} x wind_other"] = R[p_] * (t3 == "wind_other"); I[f"{p_} x >=100MW"] = R[p_] * big
I["M_tc2deadline x gas"] = R["M_tc2deadline_2024Q4"] * (t3 == "gas"); I["M_tc2deadline x >=100MW"] = R["M_tc2deadline_2024Q4"] * big
I = I.astype(float)
ri = fit(S, pd.concat([X, R, pre, I], axis=1)); ri_nc = fit(S, pd.concat([X, R, pre, I], axis=1), False)
lr = 2 * (ri_nc.llf - r_reg_nc.llf); df = I.shape[1] * 3
print(f"\n== coarse interactions: LR {lr:.1f} on {df} df, p={chi2.sf(lr, df):.4f}; AIC change {ri_nc.aic - base_aic:+.0f}")
print(table(ri, list(I.columns)))

for key in [("redated", "observed"), ("redated", "lag"), ("redated", "late")]:
    PI = V[key]["panel"]
    SI = PI[(PI.stage == "ia") & (PI.cal_year >= 2011)].copy()
    XI = make_X(SI)
    XI = XI.drop(columns=[c for c in XI.columns if c.startswith(("cohort", "age_"))] + ["svc_unknown", "log1p_gw_ahead", "count_ahead_100"])
    XI["age_5plus"] = (SI.age_state >= 5).astype(float); XI["age_13plus"] = (SI.age_state >= 13).astype(float)
    qi = QP(SI.cal_q)
    XI["P_backlog_20_21"] = ((qi >= pd.Period("2020Q1")) & (qi <= pd.Period("2021Q4"))).astype(float)
    XI["P_wait_22_23Q2"] = ((qi >= pd.Period("2022Q1")) & (qi <= pd.Period("2023Q2"))).astype(float)
    XI["P_transition_23Q3on"] = (qi >= pd.Period("2023Q3")).astype(float)
    XI = XI.loc[:, XI.std() > 0]
    yI = SI.outcome.map({0: 0, 1: 1, 3: 2}).values
    rI = MNLogit(yI, sm.add_constant(XI.astype(float))).fit(method="newton", maxiter=200, disp=0, cov_type="cluster",
                                                            cov_kwds={"groups": pd.factorize(SI.project_key)[0]})
    names = ["P_backlog_20_21", "P_wait_22_23Q2", "P_transition_23Q3on", "age_5plus", "age_13plus", "tech_Gas/fossil", "tech_Storage", "log_mw_100"]
    print(f"\n== IA stage, {'/'.join(key)} (withdraw | COD)")
    print(table(rI, [n for n in names if n in XI.columns], ("withdraw", "cod")))

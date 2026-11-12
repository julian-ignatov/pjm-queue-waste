"""G4: read-only stability check of the queue-position relationship. Production code unchanged; scratch re-fits only."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import linear_predictor, softmax_stay, intercept_shift
from pjmq.model import outcome_index
from pjmq.features import make_X
from pjmq import final_model, simulate
from statsmodels.discrete.discrete_model import MNLogit
import statsmodels.api as sm
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
V = pickle.load(open(OUT / "variants10.pkl", "rb"))
PLAUS = [k for k in V if k[1] in ("observed", "lag", "mid")]
F = 0.58   # observed median MW-ahead ratio after 12 quarters in studies

PROFILES = {
    "small solar, 17q in studies": dict(type_clean="Solar", service="NRIS", q_year=2020, mw=20.0, mw_ahead=106559.0, n_ahead=978, age_state=17),
    "new solar entrant": dict(type_clean="Solar", service="NRIS", q_year=2020, mw=30.0, mw_ahead=192552.0, n_ahead=1918, age_state=1),
    "battery, 16q": dict(type_clean="Battery", service="NRIS", q_year=2020, mw=100.0, mw_ahead=108253.0, n_ahead=1019, age_state=16),
    "gas, 22q": dict(type_clean="Gas", service="NRIS", q_year=2020, mw=69.0, mw_ahead=54730.0, n_ahead=518, age_state=22),
}


def odds_ratios(fit, prof):
    """Odds (vs stay) of each outcome when the queue ahead shrinks to F x, holding all else fixed."""
    r0 = pd.DataFrame([prof]); r1 = pd.DataFrame([dict(prof, mw_ahead=prof["mw_ahead"] * F, n_ahead=int(prof["n_ahead"] * F))])
    e0, e1 = linear_predictor(fit, r0)[0], linear_predictor(fit, r1)[0]
    return np.exp(e1 - e0)   # order: withdraw, ia, cod


print(f"== 1. PRODUCTION SPEC (ridge, no period effects): odds ratio when MW and count ahead shrink to {F}x  [>1 = moving up raises the odds]")
rows = []
for key, v in V.items():
    f = v["fits"]["studies"]
    for pn, prof in PROFILES.items():
        o = odds_ratios(f, prof); rows.append(dict(variant="/".join(key), profile=pn, withdraw=o[0], ia=o[1], cod=o[2]))
A = pd.DataFrame(rows)
print(A.pivot(index="variant", columns="profile", values="ia").round(2).to_string())
print("\nwithdraw:"); print(A.pivot(index="variant", columns="profile", values="withdraw").round(2).to_string())
# raw production position coefficients (scaled design) for reference
print("\nproduction studies-stage position coefficients (scaled units) withdraw / ia:")
for key, v in V.items():
    p = v["fits"]["studies"]["params"]
    print(f"  {'/'.join(key):18s}", " | ".join(f"{c}: {p.loc[c].iloc[0]:+.3f} / {p.loc[c].iloc[1]:+.3f}" for c in ["log1p_gw_ahead", "count_ahead_100"] if c in p.index))

print(f"\n== 2. SAME POSITION VARIABLES WITH PERIOD CONTROLS (unpenalized MNL, quarter FE 2020+, year FE before; 2011-25)")
QP = lambda s: pd.PeriodIndex(s, freq="Q")
rows2 = []
for key, v in V.items():
    P = v["panel"]; S = P[(P.stage == "studies") & (P.cal_year >= 2011)]
    X = make_X(S); X = X.drop(columns=[c for c in X.columns if c.startswith("cohort")] + ["svc_unknown"])
    X["entry_yr_c"] = (S.q_year - 2015) / 5
    per = pd.Series(np.where(S.cal_year < 2020, S.cal_year.astype(str), S.cal_q), index=S.index).replace({str(y): "ref" for y in range(2015, 2020)})
    D = pd.get_dummies(per, dtype=float).drop(columns="ref")
    for lab, Xm in [("no period effects", X), ("period effects", pd.concat([X, D], axis=1))]:
        Xm = Xm.astype(float); Xm = Xm.loc[:, Xm.std() > 0]
        r = MNLogit(S.outcome.values, sm.add_constant(Xm)).fit(method="newton", maxiter=200, disp=0)
        for pn, prof in PROFILES.items():
            dg = np.log1p(prof["mw_ahead"] * F / 1000) - np.log1p(prof["mw_ahead"] / 1000)
            dc = (int(prof["n_ahead"] * F) - prof["n_ahead"]) / 100
            lp = r.params.loc["log1p_gw_ahead"].to_numpy() * dg + r.params.loc["count_ahead_100"].to_numpy() * dc
            rows2.append(dict(variant="/".join(key), spec=lab, profile=pn, withdraw=np.exp(lp[0]), ia=np.exp(lp[1])))
B = pd.DataFrame(rows2)
for spec in ["no period effects", "period effects"]:
    print(f"\n-- {spec}: IA odds ratio when queue ahead shrinks to {F}x")
    print(B[B.spec == spec].pivot(index="variant", columns="profile", values="ia").round(2).to_string())
    print(f"-- {spec}: withdrawal odds ratio")
    print(B[B.spec == spec].pivot(index="variant", columns="profile", values="withdraw").round(2).to_string())

print("\n== 3. FORECAST IMPACT: production-style forecasts using each variant's coefficients, scored on the SAME observed-date panel")
P0 = V[("base", "observed")]["panel"]
active = simulate.active_after(P0, "2025Q4") if hasattr(simulate, "active_after") else None
rows3 = []
for key, v in V.items():
    fits = v["fits"]
    pred, act = final_model.ia_ratio(fits, P0)            # one-step, re-anchored, studies IAs 2022-24 vs observed actual
    sh = {st: intercept_shift(linear_predictor(f, r := P0[(P0.stage == st) & (P0.cal_year == 2025)]), outcome_index(r, st).to_numpy())[0] for st, f in fits.items()}
    prof = simulate.profiles_from_rows(active)
    sim = simulate.simulate(prof, 8, fits=fits, shifts=sh)
    g = sim.groupby("t")[["p_ia", "p_withdraw", "p_cod"]].sum()
    rows3.append(dict(variant="/".join(key), **{"IA 2022-24 one-step pred": pred, "actual (observed)": act,
                 "active queue: exp IAs next 8q": g.p_ia.sum(), "exp withdrawals next 8q": g.p_withdraw.sum(), "exp CODs next 8q": g.p_cod.sum()}))
C = pd.DataFrame(rows3).set_index("variant")
print(f"active projects at 2025Q4 start: {len(active)}")
print(C.round(1).to_string())

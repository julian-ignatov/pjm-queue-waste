"""Product outputs, delay definitions, peer comparison and uncertainty for representative active PJM projects.
Uses the production fitting/simulation code unchanged; all fits are scratch re-fits on the 10 data variants."""
import sys, pickle, copy, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
from pjmq.fitting import intercept_shift, linear_predictor
from pjmq.model import outcome_index
from pjmq.final_model import coef_covariance
pd.set_option("display.width", 260); pd.set_option("display.max_columns", 60); pd.set_option("display.max_rows", 400)
V = pickle.load(open("variants10.pkl", "rb"))
CENTRAL = ("redated", "lag")
H = 40; T = np.arange(1, H + 1); OFF = np.full(H, 1e-6)
DEADLINE_Q = {"2024Q4", "2025Q1"}


def env_rows(P, stage, env):
    S = P[P.stage == stage]
    if env == "baseline 2015-19": return S[S.cal_year.between(2015, 2019)]
    if env == "current anchor 2025": return S[S.cal_year == 2025]
    if env == "post-transition ex-deadline": return S[(S.cal_q >= "2023Q3") & ~S.cal_q.isin(DEADLINE_Q)]
    raise ValueError(env)


ENVS = ["baseline 2015-19", "post-transition ex-deadline", "current anchor 2025"]


def env_shifts(fits, P, env):
    return {st: intercept_shift(linear_predictor(f, r := env_rows(P, st, env)), outcome_index(r, st).to_numpy())[0] for st, f in fits.items()}


def cond_pct(p, qs=(0.1, 0.5, 0.9)):
    """Quarter percentiles of event timing conditional on the event happening within the horizon."""
    c = np.cumsum(p); tot = c[-1]
    if tot < 1e-4: return [np.nan] * len(qs)
    return [int(T[np.argmax(c >= q * tot)]) for q in qs]


def outputs(fits, prof, sh, mult=None):
    s = simulate.simulate(pd.DataFrame([prof]), H, fits=fits, shifts=sh, withdraw_odds_mult=mult)
    o = {}
    o["next-q withdraw"] = s.p_withdraw.iloc[0]; o["next-q IA"] = s.p_ia.iloc[0]; o["next-q COD"] = s.p_cod.iloc[0]
    for lab, c in [("wd", "p_withdraw"), ("IA", "p_ia"), ("COD", "p_cod")]:
        cum = s[c].cumsum().to_numpy()
        for yr in [1, 2, 3, 5]: o[f"P({lab}) {yr}y"] = cum[4 * yr - 1]
    o["P(unresolved) 5y"] = s.p_waiting.iloc[19]
    o["E remaining q (cap 10y)"] = s.p_waiting.sum()
    ia10, ia50, ia90 = cond_pct(s.p_ia.to_numpy()); c10, c50, c90 = cond_pct(s.p_cod.to_numpy())
    o["IA q p10/p50/p90 | IA<=10y"] = (ia10, ia50, ia90); o["COD q p10/p50/p90 | COD<=10y"] = (c10, c50, c90)
    o["proc RMST to IA 5y"] = s.p_in_studies.iloc[:20].sum()      # with mult=OFF this is processing time
    o["proc RMST to IA 10y"] = s.p_in_studies.sum()
    return o


# ---------- representative active projects (2025Q4, studies stage) ----------
P0 = V[("redated", "observed")]["panel"]
last = P0[(P0.cal_q == "2025Q4") & (P0.stage == "studies")]
SEL = {"Small solar (<=50 MW)": (last.type_clean == "Solar") & (last.mw <= 50),
       "Large solar (>150 MW)": (last.type_clean == "Solar") & (last.mw > 150),
       "Battery": last.type_clean == "Battery",
       "Gas": last.type_clean == "Gas",
       "Wind": last.type_clean == "Wind"}
REPS = {}
for name, m in SEL.items():
    g = last[m]
    REPS[name] = dict(type_clean=g.type_clean.iloc[0], service=g.service.mode()[0] if g.service.mode()[0] in ("NRIS", "ERIS") else "NRIS",
                      q_year=int(min(g.q_year.median(), 2020)), mw=float(g.mw.median()), mw_ahead=float(g.mw_ahead.median()),
                      n_ahead=int(g.n_ahead.median()), stage="studies", quarters_in_stage=int(g.age_state.median()))
    print(f"{name}: n active={len(g)}, entry year median {int(g.q_year.median())}, profile {REPS[name]}")

# typical 2015-19 peer at entry for the 'vs baseline peer' definition
F = P0[(P0.stage == "studies") & (P0.age_state == 1) & P0.q_year.between(2015, 2019)]

res = {}
for key, v in V.items():
    fits, P = v["fits"], v["panel"]
    SH = {e: env_shifts(fits, P, e) for e in ENVS}
    for name, prof in REPS.items():
        for e in ENVS:
            res[(name, e, "on", "/".join(key))] = outputs(fits, prof, SH[e])
            res[(name, e, "off", "/".join(key))] = outputs(fits, prof, SH[e], OFF)
        # baseline peer: same tech, typical 2015-19 queue position, same stage age
        pe = F[F.type_clean == prof["type_clean"]]
        peer = dict(prof, mw_ahead=float(pe.mw_ahead.median()), n_ahead=int(pe.n_ahead.median()))
        res[(name, "baseline peer", "off", "/".join(key))] = outputs(fits, peer, SH["baseline 2015-19"], OFF)
pickle.dump(res, open("c2_res.pkl", "wb"))
R = pd.DataFrame(res).T
R.index.names = ["project", "env", "wd", "variant"]
cv = "/".join(CENTRAL)


def band(series):
    s = pd.to_numeric(series, errors="coerce")
    return f"{s.loc[cv]:.2f} [{s.min():.2f}-{s.max():.2f}]"


print("\n== PRODUCT OUTPUTS (withdrawals on): central [imputation range over 10 variants]")
cols = ["next-q withdraw", "next-q IA", "P(wd) 1y", "P(wd) 2y", "P(wd) 3y", "P(wd) 5y", "P(IA) 1y", "P(IA) 2y", "P(IA) 3y", "P(IA) 5y",
        "P(COD) 2y", "P(COD) 3y", "P(COD) 5y", "P(unresolved) 5y", "E remaining q (cap 10y)"]
for name in REPS:
    print(f"\n-- {name}")
    tab = {}
    for e in ENVS:
        sub = R.xs((name, e, "on"), level=["project", "env", "wd"])
        tab[e] = {c: band(sub[c]) for c in cols}
        ia = sub["IA q p10/p50/p90 | IA<=10y"]; cod = sub["COD q p10/p50/p90 | COD<=10y"]
        tab[e]["IA timing q (p10/p50/p90), central"] = str(ia.loc[cv]); tab[e]["IA p50 range"] = f"{min(x[1] for x in ia)}-{max(x[1] for x in ia)}"
        tab[e]["COD timing q (p10/p50/p90), central"] = str(cod.loc[cv]); tab[e]["COD p50 range"] = f"{min(x[1] for x in cod)}-{max(x[1] for x in cod)}"
    print(pd.DataFrame(tab).to_string())

print("\n== DELAY DEFINITIONS: central [range over 10 variants]; sign + = slower than baseline")
rows = []
for name in REPS:
    g = lambda e, w, c: pd.to_numeric(R.xs((name, e, w), level=["project", "env", "wd"])[c])
    for cur in ["post-transition ex-deadline", "current anchor 2025"]:
        d = {}
        d["M1 dP(IA 3y), same project, with wd"] = g(cur, "on", "P(IA) 3y") - g("baseline 2015-19", "on", "P(IA) 3y")
        d["M2 dP(IA 3y), same project, processing"] = g(cur, "off", "P(IA) 3y") - g("baseline 2015-19", "off", "P(IA) 3y")
        d["M3 d proc time to IA, cap 5y (q)"] = g(cur, "off", "proc RMST to IA 5y") - g("baseline 2015-19", "off", "proc RMST to IA 5y")
        d["M4 d proc time to IA vs baseline peer, cap 5y (q)"] = g(cur, "off", "proc RMST to IA 5y") - g("baseline peer", "off", "proc RMST to IA 5y")
        d["M5 d proc time to IA, cap 10y (q)"] = g(cur, "off", "proc RMST to IA 10y") - g("baseline 2015-19", "off", "proc RMST to IA 10y")
        for k, s in d.items():
            rows.append(dict(project=name, current=cur, metric=k, central=s.loc[cv], lo=s.min(), hi=s.max(),
                             sign_stable=(np.sign(s.round(3)) == np.sign(round(s.loc[cv], 3))).mean()))
D = pd.DataFrame(rows)
D["width"] = D.hi - D.lo
print(D.round(2).to_string(index=False))
print("\n== stability summary by metric (median width, share of projects with stable sign)")
print(D.groupby(["current", "metric"]).agg(median_width=("width", "median"), sign_stable=("sign_stable", "mean")).round(2).to_string())

# ---------- empirical peer comparison at the project's current age ----------
TECH = {"Solar": "Solar", "Battery": "Storage", "Gas": "Gas", "Wind": "Wind"}
print("\n== PEER COMPARISON: 2015-19 peers (tech x size if n>=50 else tech), at the project's current quarters in studies")
for name, prof in REPS.items():
    out = []
    for key, v in V.items():
        P = v["panel"]; S = P[P.stage == "studies"]
        lastrow = S.groupby("project_key").tail(1).set_index("project_key"); first = S.groupby("project_key").head(1).set_index("project_key")
        pf = first[first.q_year.between(2015, 2019) & (first.type_clean == prof["type_clean"])]
        band_ = pd.cut(pf.mw, [-1, 50, 150, 1e9], labels=["<=50", "50-150", ">150"])
        myb = pd.cut([prof["mw"]], [-1, 50, 150, 1e9], labels=["<=50", "50-150", ">150"])[0]
        cell = pf[band_ == myb]; lvl = "tech x size"
        if len(cell) < 50: cell = pf; lvl = "tech"
        d = lastrow.loc[cell.index, "age_state"].to_numpy(); e = lastrow.loc[cell.index, "outcome"].to_numpy()
        a = prof["quarters_in_stage"]; surv = 1; ci = cw = 0
        for t in range(1, a + 1):
            at = (d >= t).sum()
            if at == 0: break
            ia = ((d == t) & (e == 2)).sum(); wd = ((d == t) & (e == 1)).sum(); cod = ((d == t) & (e == 3)).sum()
            ci += surv * ia / at; cw += surv * wd / at; surv *= 1 - (ia + wd + cod) / at
        signers = d[e == 2]
        out.append(dict(variant="/".join(key), level=lvl, n=len(cell), ia_by_age=ci, wd_by_age=cw, still=surv,
                        signers_faster=(signers <= a).mean() if len(signers) else np.nan))
    O = pd.DataFrame(out).set_index("variant")
    c = O.loc[cv]
    print(f"{name:22s} age {prof['quarters_in_stage']:2d}q | peers: {c.level}, n={int(c.n)} | by this age peers: IA {c.ia_by_age:.2f} [{O.ia_by_age.min():.2f}-{O.ia_by_age.max():.2f}], "
          f"withdrew {c.wd_by_age:.2f} [{O.wd_by_age.min():.2f}-{O.wd_by_age.max():.2f}], still in studies {c.still:.2f} | "
          f"share of eventual signers who signed by this age {c.signers_faster:.2f} [{O.signers_faster.min():.2f}-{O.signers_faster.max():.2f}]")

# ---------- statistical uncertainty (central variant only): parametric draws of ridge coefficients ----------
print("\n== STATISTICAL interval (central variant; 100 draws from the penalized-Hessian covariance; env shifts re-solved per draw)")
v = V[CENTRAL]; P = v["panel"]; rng = np.random.default_rng(1)
covs = {st: coef_covariance(f, P)[0] for st, f in v["fits"].items()}
draws = {name: {e: [] for e in ["baseline 2015-19", "post-transition ex-deadline"]} for name in REPS}
for i in range(100):
    fd = {}
    for st, f in v["fits"].items():
        f2 = copy.deepcopy(f); B = f["params"].to_numpy(); p, J = B.shape
        b = rng.multivariate_normal(B.flatten(order="F"), covs[st]); f2["params"] = pd.DataFrame(b.reshape((p, J), order="F"), index=f["params"].index, columns=f["params"].columns)
        fd[st] = f2
    for e in draws[next(iter(REPS))]:
        sh = env_shifts(fd, P, e)
        for name, prof in REPS.items():
            o = outputs(fd, prof, sh); draws[name][e].append((o["P(IA) 3y"], o["P(wd) 2y"], o["E remaining q (cap 10y)"]))
for name in REPS:
    for e, lst in draws[name].items():
        a = np.array(lst); cen_ = R.loc[(name, e, "on", cv)]
        print(f"{name:22s} {e:28s} P(IA 3y) {cen_['P(IA) 3y']:.2f} 90% [{np.percentile(a[:,0],5):.2f},{np.percentile(a[:,0],95):.2f}] | "
              f"P(wd 2y) {cen_['P(wd) 2y']:.2f} 90% [{np.percentile(a[:,1],5):.2f},{np.percentile(a[:,1],95):.2f}] | E rem q {cen_['E remaining q (cap 10y)']:.1f} 90% [{np.percentile(a[:,2],5):.1f},{np.percentile(a[:,2],95):.1f}]")

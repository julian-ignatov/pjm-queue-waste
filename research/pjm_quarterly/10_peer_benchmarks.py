"""Empirical peer groups and baselines (studies stage), across the 10 data variants."""
from _paths import OUT  # noqa: E402
import pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 300)
V = pickle.load(open(OUT / "variants10.pkl", "rb"))
CENTRAL = ("redated", "lag")
TECH = {"Solar": "Solar", "Battery": "Storage", "Gas": "Gas", "Wind": "Wind", "Solar+Battery": "Hybrid"}


def size_band(mw): return pd.cut(mw, [-1, 50, 150, 1e9], labels=["<=50", "50-150", ">150"]).astype(str)


def era(y): return pd.cut(y, [2010, 2014, 2019, 2021, 2030], labels=["2011-14", "2015-19", "2020-21", "2022+"]).astype(str)


def first_rows(P):
    """One row per project at entry, plus per-project studies outcome timing (first exit from studies)."""
    S = P[P.stage == "studies"]
    last = S.groupby("project_key").tail(1)
    first = S.groupby("project_key").head(1).set_index("project_key")
    out = first[["type_clean", "mw", "service", "q_year", "mw_ahead", "n_ahead", "cal_q"]].copy()
    l = last.set_index("project_key")
    out["dur"] = l.age_state                     # quarters in studies observed
    out["event"] = l.outcome                     # 0 censored, 1 wd, 2 ia, 3 cod-from-studies
    out["tech"] = out.type_clean.map(TECH).fillna("Other")
    out["size"] = size_band(out.mw); out["era"] = era(out.q_year)
    out["svc"] = out.service.where(out.service.isin(["NRIS", "ERIS"]), "unk")
    tot = P.groupby("cal_q").mw.sum()
    out["pos"] = pd.qcut(out.mw_ahead / tot.reindex(out.cal_q).values, 3, labels=["front", "mid", "back"]).astype(str)
    return out


def cif(g, ks=(4, 8, 12, 16, 20)):
    """Aalen-Johansen cumulative incidence of IA and withdrawal by quarters in studies."""
    d = g.dur.to_numpy(); e = g.event.to_numpy()
    surv = 1.0; ci = cw = 0.0; res = {}
    for t in range(1, max(ks) + 1):
        at = (d >= t).sum()
        if at == 0: break
        ia = ((d == t) & (e == 2)).sum(); wd = ((d == t) & (e == 1)).sum(); cod = ((d == t) & (e == 3)).sum()
        ci += surv * ia / at; cw += surv * wd / at; surv *= 1 - (ia + wd + cod) / at
        if t in ks: res[t] = (ci, cw, at)
    return res


rows = []
for key, v in V.items():
    F = first_rows(v["panel"])
    for lvl, cols in [("L0 tech", ["tech"]), ("L1 tech x size", ["tech", "size"]), ("L2 tech x size x svc", ["tech", "size", "svc"]),
                      ("L3 tech x size x pos", ["tech", "size", "pos"])]:
        for era_ in ["2015-19", "2020-21"]:
            G = F[F.era == era_]
            for k, g in G.groupby(cols):
                r = cif(g)
                k = k if isinstance(k, tuple) else (k,)
                rows.append(dict(variant="/".join(key), level=lvl, cell=" | ".join(map(str, k)), era=era_, n=len(g),
                                 n_ia=int((g.event == 2).sum()),
                                 **{f"IA@{t}": r[t][0] for t in r}, **{f"wd@{t}": r[t][1] for t in r},
                                 at_risk16=r.get(16, (0, 0, 0))[2]))
R = pd.DataFrame(rows)
R.to_pickle(OUT / "c1_cells.pkl")
cen = R[R.variant == "/".join(CENTRAL)]
rng = R.groupby(["level", "cell", "era"])[["IA@12", "IA@16", "IA@20"]].agg(["min", "max"])
rng.columns = [f"{a} {b}" for a, b in rng.columns]
show = cen.set_index(["level", "cell", "era"])[["n", "n_ia", "at_risk16", "IA@8", "IA@12", "IA@16", "IA@20", "wd@12"]].join(rng)
print("== studies stage peer cells: central [redated/lag] with min/max over 10 variants (IA = cumulative P(IA) by quarters in studies)")
print(show[show.index.get_level_values(0).isin(["L0 tech", "L1 tech x size"])].round(2).to_string())
# stability summary per level
R["spread12"] = R.groupby(["level", "cell", "era"])["IA@12"].transform(lambda s: s.max() - s.min())
summ = R[R.variant == "/".join(CENTRAL)].groupby(["level", "era"]).agg(cells=("cell", "size"), median_n=("n", "median"),
                                                                    cells_n50=("n", lambda s: (s >= 50).sum()), median_ia_events=("n_ia", "median"),
                                                                    median_spread12=("spread12", "median"))
print("\n== level summary (central variant; spread = max-min IA@12q across 10 variants)")
print(summ.round(3).to_string())

# bootstrap CI (statistical) for L1 cells, central variant, 2015-19, IA@12
F = first_rows(V[CENTRAL]["panel"]); rng_ = np.random.default_rng(0)
print("\n== L1 2015-19: IA by 12q, central, 95% bootstrap CI (statistical) vs imputation range")
for k, g in F[F.era == "2015-19"].groupby(["tech", "size"]):
    if len(g) < 30: continue
    est = cif(g)[12][0]
    bs = [cif(g.sample(len(g), replace=True, random_state=int(rng_.integers(1e9))))[12][0] for _ in range(200)]
    imp = R[(R.level == "L1 tech x size") & (R.cell == " | ".join(k)) & (R.era == "2015-19")]["IA@12"]
    print(f"{k[0]:8s} {k[1]:7s} n={len(g):4d}  IA@12 {est:.2f}  CI [{np.percentile(bs, 2.5):.2f},{np.percentile(bs, 97.5):.2f}]  imputation range [{imp.min():.2f},{imp.max():.2f}]")

# signer timing benchmark: quarters entry->IA among 2015-19 entrants that signed (successful-project benchmark)
print("\n== successful-project benchmark: quarters in studies to IA among 2015-19 signers (p25/p50/p75), central (p50 range)")
for key in [CENTRAL]:
    pass
allp = []
for key, v in V.items():
    F2 = first_rows(v["panel"]); s = F2[(F2.era == "2015-19") & (F2.event == 2)]
    for t, g in s.groupby("tech"):
        allp.append(dict(variant="/".join(key), tech=t, n=len(g), p25=g.dur.quantile(.25), p50=g.dur.median(), p75=g.dur.quantile(.75)))
A = pd.DataFrame(allp)
c = A[A.variant == "/".join(CENTRAL)].set_index("tech")
c["p50 min"] = A.groupby("tech").p50.min(); c["p50 max"] = A.groupby("tech").p50.max(); c["n min"] = A.groupby("tech").n.min(); c["n max"] = A.groupby("tech").n.max()
print(c.drop(columns="variant").to_string())

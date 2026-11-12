"""G8: post-processing recalibration fitted only on earlier out-of-sample snapshots whose outcomes were already observed."""
from _paths import OUT  # noqa: E402
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
import statsmodels.api as sm
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
D = pd.read_pickle(OUT / "q1_snapshots.pkl")
BINS = [0, .1, .2, .4, .6, .8, 1.0001]; LAB = ["0-10", "10-20", "20-40", "40-60", "60-80", "80-100"]
lg = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))


def auc(p, y):
    if y.sum() in (0, len(y)): return np.nan
    r = pd.Series(p).rank().to_numpy(); n1 = y.sum(); n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def pav(x, y):
    o = np.argsort(x); xs, ys = x[o], y[o].astype(float)
    v, w, xr = list(ys), [1.0] * len(ys), list(xs)
    blocks = [[ys[i], 1.0, xs[i], xs[i]] for i in range(len(ys))]
    st = []
    for b in blocks:
        st.append(b)
        while len(st) > 1 and st[-2][0] > st[-1][0]:
            a2 = st.pop(); a1 = st.pop(); n = a1[1] + a2[1]
            st.append([(a1[0] * a1[1] + a2[0] * a2[1]) / n, n, a1[2], a2[3]])
    lo = np.array([b[2] for b in st]); val = np.array([b[0] for b in st])
    return lambda p: val[np.clip(np.searchsorted(lo, p, side="right") - 1, 0, len(val) - 1)]


def cal_stats(p, y):
    X = sm.add_constant(lg(p)); m = sm.Logit(y, X).fit(disp=0)
    off = sm.GLM(y, np.ones((len(y), 1)), family=sm.families.Binomial(), offset=lg(p)).fit()
    return dict(Brier=np.mean((p - y) ** 2), AUC=auc(p, y), cal_intercept=float(off.params[0]), cal_slope=float(m.params[1]), gap=p.mean() - y.mean())


def outcome(d, kind, h):
    d = d[d.H >= h]
    if kind == "IA": d = d[d.stage == "studies"]; y = ((d.ia_rel >= 1) & (d.ia_rel <= h)); p = d[f"pi{h}"]
    else: y = (d.final == "cod") & (d.exit_rel <= h); p = d[f"pc{h}"]
    return d, p.to_numpy(), y.to_numpy().astype(float)


def run(variant, kind, h, env="Cz trained intercepts"):
    base = D[(D.env == env) & (D.variant == variant) & (D.train_start == "2005Q1") & (D.pos == "position as-is")]
    origins = sorted(base.origin.unique())
    out = []
    for O in origins:
        Oo = pd.Period(O, freq="Q").ordinal
        cal_orig = [o for o in origins if pd.Period(o, freq="Q").ordinal + h <= Oo]
        if len(cal_orig) < 2: continue
        dc, pc, yc = outcome(base[base.origin.isin(cal_orig)], kind, h)
        dt, pt, yt = outcome(base[base.origin == O], kind, h)
        if len(yt) == 0 or yc.sum() < 20: continue
        m = sm.Logit(yc, sm.add_constant(lg(pc))).fit(disp=0)
        platt = 1 / (1 + np.exp(-(m.params[0] + m.params[1] * lg(pt))))
        iso = pav(pc, yc)(pt)
        bc = pd.DataFrame({"b": pd.cut(pc, BINS, labels=LAB, right=False), "y": yc}).groupby("b", observed=False).y.agg(["mean", "size"])
        bt = pd.cut(pt, BINS, labels=LAB, right=False)
        binc = np.array([bc.loc[b, "mean"] if (pd.notna(b) and bc.loc[b, "size"] >= 30) else p for b, p in zip(bt, pt)])
        out.append(pd.DataFrame({"origin": O, "y": yt, "raw": pt, "platt": platt, "isotonic": iso, "bin": binc}))
    return pd.concat(out, ignore_index=True) if out else None


for variant in ["base/observed", "base/lag"]:
    for kind in ["IA", "operation"]:
        for hl, h in [("1y", 4), ("2y", 8), ("3y", 12)]:
            r = run(variant, kind, h)
            if r is None: continue
            print(f"\n==== {kind} within {hl} | data {variant} | test origins {r.origin.min()}..{r.origin.max()} | n={len(r)} events={int(r.y.sum())}")
            rows = {mth: cal_stats(np.clip(r[mth].to_numpy(), 1e-4, 1 - 1e-4), r.y.to_numpy()) for mth in ["raw", "platt", "isotonic", "bin"]}
            print(pd.DataFrame(rows).T.round(4).to_string())
            if variant == "base/observed":
                tab = {}
                for mth in ["raw", "platt", "isotonic"]:
                    g = pd.DataFrame({"b": pd.cut(r[mth], BINS, labels=LAB, right=False), "p": r[mth], "y": r.y}).groupby("b", observed=False).agg(n=("y", "size"), pred=("p", "mean"), obs=("y", "mean"))
                    tab[mth] = g.apply(lambda x: f"n={int(x.n):5d} pred {x.pred:.2f} obs {x.obs:.2f}" if x.n > 0 else "-", axis=1)
                print(pd.DataFrame(tab).to_string())

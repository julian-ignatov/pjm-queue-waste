"""Evaluate historical snapshots: calibration, discrimination, timing, breakdowns, environments, sensitivity."""
from _paths import OUT  # noqa: E402
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 500)
D = pd.read_pickle(OUT / "q1_snapshots.pkl")
D["regime"] = np.where(D.origin <= "2019Q4", "pre-2020 origins", "2020+ origins")
D["stage_grp"] = np.where(D.stage == "ia", "IA signed", np.where(D.age <= 4, "studies, new (<=4q)", "studies, older"))
BINS = [0, .1, .2, .4, .6, .8, 1.0001]; LAB = ["0-10", "10-20", "20-40", "40-60", "60-80", "80-100"]
CENTRAL = dict(variant="base/observed", train_start="2005Q1", pos="position as-is")


def outcome(d, kind, h):
    """(pred, actual) arrays for rows eligible for this outcome/horizon."""
    d = d[d.H >= h]
    if kind in ("IA", "wd before IA"): d = d[d.stage == "studies"]
    ex = d.exit_rel.to_numpy(); ia = d.ia_rel.to_numpy(); fin = d.final.to_numpy()
    if kind == "withdraw": p, y = d[f"pw{h}"], (fin == "withdrawn") & (ex <= h)
    elif kind == "IA": p, y = d[f"pi{h}"], (ia >= 1) & (ia <= h)
    elif kind == "operation": p, y = d[f"pc{h}"], (fin == "cod") & (ex <= h)
    elif kind == "unresolved": p, y = d[f"pu{h}"], ~(ex <= h)
    elif kind == "wd before IA": p, y = d[f"pwbi{h}"], (fin == "withdrawn") & (ex <= h) & ~(ia < ex)
    return d, p.to_numpy(), y.astype(float)


def auc(p, y):
    if y.sum() == 0 or y.sum() == len(y): return np.nan
    r = pd.Series(p).rank().to_numpy(); n1 = y.sum(); n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def scores(p, y):
    pc = np.clip(p, 1e-6, 1 - 1e-6)
    brier = np.mean((p - y) ** 2); ref = np.mean((y.mean() - y) ** 2)
    return dict(n=len(y), events=int(y.sum()), mean_pred=p.mean(), obs=y.mean(), AUC=auc(p, y), Brier=brier,
                BSS=1 - brier / ref if ref > 0 else np.nan, logloss=-np.mean(y * np.log(pc) + (1 - y) * np.log(1 - pc)))


def calib(p, y):
    b = pd.cut(p, BINS, labels=LAB, right=False)
    t = pd.DataFrame({"bin": b, "p": p, "y": y}).groupby("bin", observed=False).agg(n=("y", "size"), mean_pred=("p", "mean"), observed=("y", "mean"))
    return t


def sel(**kw):
    m = np.ones(len(D), bool)
    for k, v in kw.items(): m &= (D[k] == v).to_numpy()
    return D[m]


KINDS = ["withdraw", "IA", "operation", "unresolved", "wd before IA"]
HZ = {"1y": 4, "2y": 8, "3y": 12, "5y": 20}

print("##### 1. ENVIRONMENT COMPARISON (central data, production training window): pooled over origins")
envs = ["A production anchor", "B recent, abnormal excluded", "Cz trained intercepts", "C baseline 2015-19"]
rows = []
for env in envs:
    d0 = sel(env=env, **CENTRAL)
    for reg in ["pre-2020 origins", "2020+ origins", "all"]:
        d1 = d0 if reg == "all" else d0[d0.regime == reg]
        if len(d1) == 0: continue
        for kind in ["withdraw", "IA", "operation"]:
            for hl, h in HZ.items():
                _, p, y = outcome(d1, kind, h)
                if len(y) < 200: continue
                s = scores(p, y); rows.append(dict(env=env, regime=reg, outcome=kind, horizon=hl, **s))
E = pd.DataFrame(rows)
E["calib_gap"] = E.mean_pred - E.obs
print(E[E.regime != "all"].pivot_table(index=["outcome", "horizon", "regime"], columns="env", values="Brier").round(4).to_string())
print("\ncalibration-in-the-large (mean predicted - observed):")
print(E[E.regime != "all"].pivot_table(index=["outcome", "horizon", "regime"], columns="env", values="calib_gap").round(3).to_string())

# choose best env by Brier per regime/outcome/horizon
best = E[E.regime != "all"].loc[E[E.regime != "all"].groupby(["outcome", "horizon", "regime"]).Brier.idxmin()][["outcome", "horizon", "regime", "env"]]
print("\nbest environment by Brier:"); print(best.to_string(index=False))

for env in ["B recent, abnormal excluded", "A production anchor"]:
    print(f"\n##### 2. SCORES, env = {env}, central data: pooled all origins with sufficient follow-up")
    d0 = sel(env=env, **CENTRAL)
    rr = []
    for kind in KINDS:
        for hl, h in HZ.items():
            _, p, y = outcome(d0, kind, h)
            if len(y) < 200: continue
            rr.append(dict(outcome=kind, horizon=hl, **scores(p, y)))
    print(pd.DataFrame(rr).round(3).to_string(index=False))

env = "B recent, abnormal excluded"; d0 = sel(env=env, **CENTRAL)
print(f"\n##### 3. CALIBRATION TABLES, env B, central data (pooled origins)")
for kind in ["withdraw", "IA", "operation", "unresolved"]:
    for hl in ["1y", "3y", "5y"]:
        _, p, y = outcome(d0, kind, HZ[hl])
        if len(y) < 200: continue
        t = calib(p, y)
        print(f"\n-- {kind} within {hl} (n={len(y)}, events={int(y.sum())})"); print(t.round(3).to_string())

print("\n##### 4. BREAKDOWNS, env B, central data: 3-year horizon (2-year where noted)")
for grp in ["tech", "stage_grp", "regime"]:
    rr = []
    for g, dg in d0.groupby(grp):
        for kind in ["withdraw", "IA", "operation"]:
            for hl in ["1y", "3y"]:
                _, p, y = outcome(dg, kind, HZ[hl])
                if len(y) < 150 or y.sum() < 10: continue
                s = scores(p, y); rr.append(dict(group=g, outcome=kind, horizon=hl, n=s["n"], events=s["events"], mean_pred=s["mean_pred"], obs=s["obs"], AUC=s["AUC"], BSS=s["BSS"]))
    print(f"\n-- by {grp}"); print(pd.DataFrame(rr).round(3).to_string(index=False))

print("\n##### 5. TIMING: share of realized IAs (within 5y, origins <=2020Q4) inside the predicted p10-p90 range")
for env_ in ["B recent, abnormal excluded", "A production anchor", "Cz trained intercepts"]:
    d = sel(env=env_, **CENTRAL); d = d[(d.H >= 20) & (d.stage == "studies") & (d.ia_rel >= 1) & (d.ia_rel <= 20)]
    inside = (d.ia_rel >= d.ia_p10) & (d.ia_rel <= d.ia_p90)
    print(f"{env_:28s} n={len(d)} inside {inside.mean():.2f} | earlier than p10 {(d.ia_rel < d.ia_p10).mean():.2f} | later than p90 {(d.ia_rel > d.ia_p90).mean():.2f}")
    dc = sel(env=env_, **CENTRAL); dc = dc[(dc.H >= 20) & (dc.final == "cod") & (dc.exit_rel <= 20)]
    ins = (dc.exit_rel >= dc.cod_p10) & (dc.exit_rel <= dc.cod_p90)
    print(f"{'':28s} operation n={len(dc)} inside {ins.mean():.2f} | earlier {(dc.exit_rel < dc.cod_p10).mean():.2f} | later {(dc.exit_rel > dc.cod_p90).mean():.2f}")

print("\n##### 6. IA-DATA SENSITIVITY (env B): metric by data variant (truth and training from the same variant)")
rr = []
for var in ["base/observed", "base/lag", "base/mid", "redated/observed"]:
    d = sel(env=env, variant=var, train_start="2005Q1", pos="position as-is")
    for kind in ["withdraw", "IA", "operation"]:
        for hl in ["1y", "3y", "5y"]:
            _, p, y = outcome(d, kind, HZ[hl])
            if len(y) < 200: continue
            s = scores(p, y); rr.append(dict(variant=var, outcome=kind, horizon=hl, mean_pred=s["mean_pred"], obs=s["obs"], AUC=s["AUC"], BSS=s["BSS"]))
R = pd.DataFrame(rr)
print(R.pivot_table(index=["outcome", "horizon"], columns="variant", values=["mean_pred", "obs", "BSS"]).round(3).to_string())

print("\n##### 7. QUEUE POSITION: as-is vs neutralized (env B, central data)")
a = sel(env=env, variant="base/observed", train_start="2005Q1", pos="position as-is").reset_index(drop=True)
b = sel(env=env, variant="base/observed", train_start="2005Q1", pos="position neutral").reset_index(drop=True)
for kind in ["withdraw", "IA"]:
    for hl in ["1y", "3y"]:
        _, pa, y = outcome(a, kind, HZ[hl]); _, pb, _ = outcome(b, kind, HZ[hl])
        sa, sb = scores(pa, y), scores(pb, y)
        diff = np.abs(pa - pb); rel = diff / np.maximum(pa, 1e-3)
        print(f"{kind:8s} {hl}: AUC as-is {sa['AUC']:.3f} neutral {sb['AUC']:.3f} | BSS {sa['BSS']:.3f} vs {sb['BSS']:.3f} | share |dP|>5pp {np.mean(diff > .05):.2f}, share relative change >25% {np.mean((rel > .25) & (diff > .01)):.2f}")
for ts in ["2005Q1", "2011Q1"]:
    a2 = sel(env=env, variant="base/observed", train_start=ts, pos="position as-is"); b2 = sel(env=env, variant="base/observed", train_start=ts, pos="position neutral")
    _, pa, y = outcome(a2, "IA", 12); _, pb, _ = outcome(b2, "IA", 12)
    print(f"train from {ts}: IA 3y AUC as-is {auc(pa, y):.3f} neutral {auc(pb, y):.3f}; mean |dP| {np.mean(np.abs(pa - pb)):.3f}")

print("\n##### 8. DELAY VALIDATION: does the B/C ratio anticipate the realized slowdown? (studies projects, IA within 3y)")
for O in ["2019Q4", "2020Q4", "2021Q4", "2022Q4"]:
    db = sel(env="B recent, abnormal excluded", origin=O, **CENTRAL); dc = sel(env="C baseline 2015-19", origin=O, **CENTRAL)
    _, pb, y = outcome(db, "IA", 12); _, pc, _ = outcome(dc, "IA", 12)
    print(f"origin {O}: predicted ratio B/C {pb.mean() / pc.mean():.2f} | realized/C {y.mean() / pc.mean():.2f} | realized IA rate {y.mean():.3f}, B {pb.mean():.3f}, C {pc.mean():.3f}")
for var in ["base/lag", "base/mid"]:
    for O in ["2020Q4", "2022Q4"]:
        db = sel(env="B recent, abnormal excluded", origin=O, variant=var, train_start="2005Q1", pos="position as-is")
        dc = sel(env="C baseline 2015-19", origin=O, variant=var, train_start="2005Q1", pos="position as-is")
        _, pb, y = outcome(db, "IA", 12); _, pc, _ = outcome(dc, "IA", 12)
        print(f"  [{var}] origin {O}: predicted B/C {pb.mean() / pc.mean():.2f} | realized/C {y.mean() / pc.mean():.2f}")
E.to_pickle(OUT / "q2_env.pkl")

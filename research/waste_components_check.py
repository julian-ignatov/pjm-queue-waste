"""Stability check for waste-estimator components: cost if it fails, era and deadline withdrawal
ranges, and the time-in-stage flag. Test only; nothing here feeds the site.

Input: model/out/panel_pjm.parquet (production panel) and model/out/final_model.pkl (production
fit), both read-only. The time-in-stage section re-fits the production ridge spec on data up to
each origin in memory; nothing is written back.
Output: research/outputs/waste_components_check.txt

Conventions (same as research/base_rate_backtest.py)
- Snapshot at origin Y = projects with a panel row at YQ4 that is still active at quarter end
  (outcome "stay"), in the studies or IA-signed stage.
- Withdrawal = withdrawal in any stage within the window (quarters after the origin quarter).
- Quarter precision: time to withdrawal = exit quarter - origin quarter.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from pjmq.features import tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge  # noqa: E402

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)

PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
FIT = ROOT / "model" / "out" / "final_model.pkl"
OUT = ROOT / "research" / "outputs" / "waste_components_check.txt"
ORIGINS = list(range(2011, 2021))
MIN_CELL = 30
BAND = (0.8, 1.25)
lines = []


def pr(*a):
    lines.append(" ".join(str(x) for x in a))


def qn_of(q):
    q = pd.Series(q).astype(str)
    return (q.str[:4].astype(int) * 4 + q.str[-1].astype(int) - 1).to_numpy()


def qlabel(n):
    return f"{n // 4}Q{n % 4 + 1}"


# --- data -------------------------------------------------------------------------------------
P = pd.read_parquet(PANEL)
P["cal_q"] = P["cal_q"].astype(str)
P["qn"] = qn_of(P["cal_q"])
P["tech"] = tech_group(P["type_clean"]).to_numpy()
last = P.groupby("project_key").tail(1).set_index("project_key")
EXIT = pd.DataFrame({"exit_label": last["outcome_label"], "exit_qn": last["qn"]})
STUDY_QN = P.loc[P.stage == "studies", ["project_key", "qn"]]
MAX_QN = P["qn"].max()  # 2025Q4


def snapshot(year, stages=("studies", "ia")):
    o = year * 4 + 3
    s = P[(P.qn == o) & P.stage.isin(stages) & (P.outcome_label == "stay")]
    s = s[["project_key", "stage", "tech", "mw", "age_state"]].join(EXIT, on="project_key")
    s = s.assign(origin=year, o=o)
    s["q_to_wd"] = np.where(s.exit_label == "withdraw", s.exit_qn - o, np.nan)
    # forward study-quarters: studies rows after the origin, up to and including the exit quarter
    fw = STUDY_QN[STUDY_QN.qn > o].merge(s[["project_key", "exit_qn"]], on="project_key")
    fw = fw[fw.qn <= fw.exit_qn].groupby("project_key").size()
    s["fwd_studyq"] = s.project_key.map(fw).fillna(0).astype(int)
    s["mw_years"] = s.mw * s.q_to_wd / 4
    return s


SNAP = {y: snapshot(y) for y in range(1997, 2025)}


def withdrew_within(s, h):
    return (s.exit_label == "withdraw") & (s.q_to_wd <= 4 * h)


def iqr(x):
    return f"{np.nanmedian(x):.1f} [{np.nanpercentile(x, 25):.1f}-{np.nanpercentile(x, 75):.1f}]"


# --- 1. cost if it fails ----------------------------------------------------------------------
H = 5
METRICS = {"q_to_wd": "quarters to wd", "fwd_studyq": "study-quarters", "mw_years": "MW-years"}
pr("=" * 110)
pr(f"1. COST IF IT FAILS: projects active at a Q4 origin 2011-2020 that withdrew within {H} years")
pr("   measured forward from the origin: quarters to withdrawal, study-quarters spent after the origin,")
pr("   MW x years from origin to withdrawal. median [p25-p75]; pooled over origins (a project can appear at")
pr("   several origins); n_proj = distinct withdrawn projects")
pr("=" * 110)
pool = pd.concat([SNAP[y] for y in ORIGINS])
W = pool[withdrew_within(pool, H)]
rows = []
for (st, te), g in W.groupby(["stage", "tech"]):
    rows.append({"stage": st, "tech": te, "n_proj": g.project_key.nunique(), "n_proj_origins": len(g),
                 **{lab: iqr(g[c]) for c, lab in METRICS.items()},
                 "flag": f"<{MIN_CELL}" if g.project_key.nunique() < MIN_CELL else ""})
for st, g in W.groupby("stage"):
    rows.append({"stage": st, "tech": "ALL", "n_proj": g.project_key.nunique(), "n_proj_origins": len(g),
                 **{lab: iqr(g[c]) for c, lab in METRICS.items()}, "flag": ""})
pr(pd.DataFrame(rows).to_string(index=False))
pr("   note: IA-signed projects accrue no study-quarters after the origin by construction")

pr(f"\n1b. BACKTEST of the cell medians (stage x tech; cell < {MIN_CELL} distinct withdrawn projects in history "
   "falls back to the stage median).")
pr(f"   History for origin Y: snapshots S <= Y-{H}, withdrawn within {H}y (window closed by Y). Predicted = median of the")
pr("   cell medians assigned to the projects that actually withdrew within the window; realized = their median.")


def cell_medians(hist, metric):
    hw = hist[withdrew_within(hist, H)]
    cell = hw.groupby(["stage", "tech"]).agg(n=("project_key", "nunique"), med=(metric, "median"))
    stage = hw.groupby("stage")[metric].median()
    return cell, stage


bt = []
for metric, lab in METRICS.items():
    for y in ORIGINS:
        hist = pd.concat([SNAP[s] for s in range(1997, y - H + 1)])
        cell, stage = cell_medians(hist, metric)
        T = SNAP[y]
        T = T[withdrew_within(T, H)].join(cell, on=["stage", "tech"])
        small = T.n.fillna(0) < MIN_CELL
        pred = np.where(small, T.stage.map(stage), T.med)
        for st in ["studies", "ia", "all"]:
            m = (T.stage == st).to_numpy() if st != "all" else np.ones(len(T), bool)
            if m.sum() == 0:
                continue
            pm, rm = np.nanmedian(pred[m]), np.nanmedian(T[metric].to_numpy()[m])
            bt.append({"metric": lab, "stage": st, "origin": f"{y}Q4", "n_wd": int(m.sum()),
                       "fallback": int(small.to_numpy()[m].sum()), "pred": pm, "real": rm,
                       "ratio": pm / rm if rm > 0 else np.nan})
BT = pd.DataFrame(bt)
for lab in METRICS.values():
    for st in ["all", "studies", "ia"]:
        d = BT[(BT.metric == lab) & (BT.stage == st)]
        if d.empty or d.real.eq(0).all():
            continue
        ok = d.ratio.between(*BAND)
        pr(f"\n   {lab} | stage={st} | within {BAND[0]}-{BAND[1]}x: {ok.sum()}/{len(d)} origins")
        t = d.set_index("origin")[["n_wd", "fallback", "pred", "real", "ratio"]].round(2).T
        pr("   " + t.to_string().replace("\n", "\n   "))
SUMMARY = {}
for lab in METRICS.values():
    d = BT[(BT.metric == lab) & (BT.stage == "all")]
    SUMMARY[lab] = int(d.ratio.between(*BAND).sum())

# --- 2. withdrawal by era ---------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("2. WITHDRAWAL BY ERA: share of in-studies projects (active at origin Q4) withdrawing within h years")
pr("=" * 110)
era = []
for y in range(2005, 2023):
    s = SNAP[y][SNAP[y].stage == "studies"]
    r = {"origin": f"{y}Q4", "n": len(s)}
    for h in [1, 3, 5]:
        r[f"{h}y"] = withdrew_within(s, h).mean() if y * 4 + 3 + 4 * h <= MAX_QN else np.nan
    era.append(r)
E = pd.DataFrame(era).set_index("origin")
pr(E.round(3).to_string())
pr("")
summ = []
for h in ["1y", "3y", "5y"]:
    v = E[h].dropna()
    summ.append({"horizon": h, "origins": f"{v.index[0]}-{v.index[-1]}", "mean of origins": round(v.mean(), 3),
                 "min": f"{v.min():.3f} ({v.idxmin()})", "max": f"{v.max():.3f} ({v.idxmax()})",
                 "max/min": round(v.max() / v.min(), 2)})
pr(pd.DataFrame(summ).to_string(index=False))
E["era"] = pd.cut([int(i[:4]) for i in E.index], [2004, 2010, 2015, 2020, 2022],
                  labels=["2005-10", "2011-15", "2016-20", "2021-22"]).astype(str)
pr("\n   era averages (mean of origin shares):")
pr("   " + E.groupby("era")[["1y", "3y", "5y"]].mean().round(3).to_string().replace("\n", "\n   "))

# --- 3. deadline shares -----------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("3. DEADLINE WITHDRAWAL SHARES (all stages). Groups by queue-ID prefix as in 08_g7_withdrawal.py:")
pr("   TC1 = AE1, AE2, AF1, AF2, AG1; TC2 = AG2, AH1")
pr("=" * 110)
pre = P.q_id.astype(str).str.extract(r"^([A-Z]+\d?)-")[0]
P["grp"] = np.select([pre.isin(["AE1", "AE2", "AF1", "AF2", "AG1"]), pre.isin(["AG2", "AH1"])], ["TC1", "TC2"], "other")
dl = []
for grp, dq in [("TC1", "2023Q3"), ("TC2", "2024Q4")]:
    d = qn_of([dq])[0]
    for g in [grp, "other"]:
        at = P[(P.qn == d) & (P.grp == g)]                         # active at start of deadline quarter
        before = P[(P.qn == d - 1) & (P.grp == g)]                 # active at start of the quarter before
        wd_in = lambda keys, lo, hi: keys.map(EXIT.exit_label.eq("withdraw") & EXIT.exit_qn.between(lo, hi)).mean()  # noqa: E731
        dl.append({"deadline": f"{grp} {dq}", "group": g,
                   "n active at D": at.project_key.nunique(),
                   "wd in D": round(float((at.outcome_label == "withdraw").mean()), 3),
                   "wd in D..D+1": round(float(wd_in(at.project_key, d, d + 1)), 3),
                   "n active at D-1": before.project_key.nunique(),
                   "wd in D-1..D+1": round(float(wd_in(before.project_key, d - 1, d + 1)), 3),
                   "n IA-signed at D": int((at.stage == "ia").sum())})
pr(pd.DataFrame(dl).to_string(index=False))
tc2_2025 = P[(P.grp == "TC2")].groupby("project_key").q_date.first()
pr(f"\n   TC2-prefix projects with a 2025 queue date (not active at 2024Q4, so outside the denominator): "
   f"{int((tc2_2025.dt.year == 2025).sum())} of {len(tc2_2025)}")
pr("   Drivers page values (data/outlook_example.json): TC1 11%, TC2 77%, not exposed 3.5%;")
pr("   recorded source: research/pjm_quarterly/outputs/g7_out.txt (TC1 n=1059 0.112; TC2 n=632 0.769; others 0.035),")
pr("   computed on the research base/observed IA-date variant, rows active at the start of the deadline quarter.")

# --- 4. time-in-stage flag --------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("4. TIME-IN-STAGE FLAG: quarterly withdrawal odds, studies stage, 3-4 quarters vs first quarter")
pr("=" * 110)
fit = pd.read_pickle(FIT)["studies"]
b = fit["params"]["withdraw"]
pr(f"   production fit {fit['period']}: exp(b[age_3-4] - b[age_1]) = {np.exp(b['age_3-4'] - b['age_1']):.3f}")
S = P[P.stage == "studies"].copy()
S["ab"] = np.select([S.age_state == 1, S.age_state.between(3, 4)], ["1", "3-4"], "other")
S["wd"] = (S.outcome_label == "withdraw").astype(int)


def raw_or(rows):
    a, c = rows[rows.ab == "3-4"], rows[rows.ab == "1"]
    pa, pc = a.wd.mean(), c.wd.mean()
    orr = (pa / (1 - pa)) / (pc / (1 - pc)) if 0 < pc < 1 and 0 < pa < 1 else np.nan
    return orr, len(a), int(a.wd.sum()), len(c), int(c.wd.sum())


tr = S[S.cal_q.between("2005Q1", "2020Q4")]
o, *_ = raw_or(tr)
pr(f"   raw (unadjusted) odds ratio, same training rows: {o:.3f}")
pr("\n   Out-of-sample: at each origin Y, ridge re-fit on 2005Q1..YQ4 (production spec, lambda 3) gives the")
pr("   predicted ratio; the realized ratio is the raw quarterly odds ratio in the 4 quarters after the origin.")
pr("   'holds' = realized > 1.5. Realized ratio is unadjusted (no other covariates).")
oos = []
for y in range(2011, 2025):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f = fit_stage_ridge(P, "studies", ("2005Q1", f"{y}Q4"), lam=3.0)
    bb = f["params"]["withdraw"]
    pred = float(np.exp(bb["age_3-4"] - bb["age_1"])) if "age_1" in bb else float(np.exp(bb["age_3-4"]))
    nxt = S[(S.qn > y * 4 + 3) & (S.qn <= y * 4 + 7)]
    r, na, wa, nc, wc = raw_or(nxt)
    pa, pc = wa / na, wc / nc
    oos.append({"origin": f"{y}Q4", "window": f"{y + 1}", "pred OR (ridge, pre-origin)": round(pred, 2),
                "realized OR": round(r, 2), "holds >1.5": "yes" if r > 1.5 else "NO",
                "q-rate 3-4": round(pa, 3), "q-rate 1": round(pc, 3), "rows 3-4": na, "wd 3-4": wa,
                "rows 1": nc, "wd 1": wc})
O4 = pd.DataFrame(oos)
pr(O4.to_string(index=False))
held = (O4["holds >1.5"] == "yes").sum()
pr(f"\n   realized ratio > 1.5 in {held}/{len(O4)} origins; 2011-2020 origins only: "
   f"{(O4['holds >1.5'][:10] == 'yes').sum()}/10")

# --- summary ----------------------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("SUMMARY (backtests: origins within 0.8-1.25x, all stages)")
pr("   " + ", ".join(f"{k}: {v}/10" for k, v in SUMMARY.items()))
pr(f"   time-in-stage ratio > 1.5: {held}/{len(O4)} origins")

OUT.parent.mkdir(exist_ok=True)
OUT.write_text("\n".join(lines) + "\n")
print("\n".join(lines))

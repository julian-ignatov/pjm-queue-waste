"""Comparable-project base rates as a replacement for the withdrawal model: leakage-free backtest.

Question: are bin base rates (share of comparable past projects that withdrew within h years)
calibrated well enough to stand in for the production withdrawal model (3y AUC 0.43) in the
waste estimator? Test only; nothing here feeds the site.

Design
- Test sets: PJM projects in the studies stage, still active, at the end of each Q4 origin
  2011Q4..2020Q4 (state as of the panel row at the origin quarter). Outcomes over the next
  1, 3, 5 years (all observable by 2025Q4 for every origin).
- Bin features known at the origin: technology group, MW size band, quarters in current stage
  (production AGE_BINS). Entry cohort is computed and reported but not used for grouping
  (versions A/B/C as specified).
    A fine:   tech x size x stage-age band
    B medium: tech x stage-age band
    C coarse: stage only (all studies projects)
- History for origin O and horizon h: the same snapshot taken at every earlier Q4 S with
  S + h years <= O, so each historical outcome window has closed before O (no leakage; only
  outcomes known at O are used). A historical project can appear at several snapshots; the
  min-bin-size rule counts distinct projects.
- Bin estimates: share withdrawing within h; median quarters from snapshot to withdrawal among
  those withdrawing within h; median total study-quarters among them.
- Sparse bins: a bin with < 30 distinct historical projects falls back to the next coarser
  version (A -> B -> C). The count of test projects affected is reported.
- "Withdrawal" = withdrawal in any stage within the window (a project can sign an IA and then
  withdraw). Operation and still-active are "not withdrawn".

Input: model/out/panel_pjm.parquet (the production panel written by model/run.py). Read-only.
Output: research/outputs/base_rate_backtest.txt
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from pjmq.features import AGE_BINS, age_bin, cohort, tech_group  # noqa: E402

PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
OUT = ROOT / "research" / "outputs" / "base_rate_backtest.txt"
ORIGINS = list(range(2011, 2021))
HORIZONS = [1, 3, 5]
MIN_BIN = 30
VERSIONS = {"A fine": ["tech", "size", "age"], "B medium": ["tech", "age"], "C coarse": ["stage"]}
FALLBACK = {"A fine": "B medium", "B medium": "C coarse", "C coarse": None}
DEADLINE_Q = {"2023Q3": "TC1 deadline", "2024Q4": "TC2 deadline", "2025Q1": "TC2 follow-on"}


def qnum(q):  # "2011Q4" -> integer quarter index
    q = pd.Series(q).astype(str)
    return (q.str[:4].astype(int) * 4 + q.str[-1].astype(int) - 1).to_numpy()


def load():
    P = pd.read_parquet(PANEL)
    P["qn"] = qnum(P["cal_q"])
    last = P.groupby("project_key").tail(1).set_index("project_key")
    ex = pd.DataFrame({
        "exit_label": last["outcome_label"],
        "exit_qn": np.where(last["outcome_label"].isin(["withdraw", "cod"]), last["qn"], np.nan),
        "study_q": P[P.stage == "studies"].groupby("project_key").size(),
    })
    return P, ex


def snapshots(P, ex, year):
    """Projects in studies, still active at the end of `year`Q4, with outcome windows."""
    s = P[(P.cal_q == f"{year}Q4") & (P.stage == "studies") & (P.outcome_label == "stay")].copy()
    s = s.join(ex, on="project_key")
    s["snap"] = year
    s["tech"] = tech_group(s["type_clean"]).to_numpy()
    s["size"] = np.where(s.mw < 50, "<50", np.where(s.mw < 200, "50-199", "200+"))
    s["age"] = age_bin(s["age_state"]).to_numpy()
    s["cohort"] = cohort(s["q_year"]).to_numpy()
    s["stage"] = "studies"
    o = s["qn"].to_numpy()
    wd = (s["exit_label"] == "withdraw").to_numpy()
    for h in HORIZONS:
        within = wd & (s["exit_qn"].to_numpy() - o <= 4 * h)
        s[f"wd{h}"] = within.astype(int)
        s[f"qtw{h}"] = np.where(within, s["exit_qn"].to_numpy() - o, np.nan)
    return s[["project_key", "snap", "tech", "size", "age", "cohort", "stage", "study_q"]
             + [c for c in s.columns if c[:2] in ("wd", "qt") and c[-1].isdigit()]]


def auc(y, p):
    y = np.asarray(y)
    p = np.asarray(p, float)
    n1, n0 = y.sum(), len(y) - y.sum()
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(p).rank().to_numpy()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def bin_table(H, keys, h):
    g = H.groupby(keys)
    t = pd.DataFrame({
        "n_proj": g["project_key"].nunique(),
        "rate": g[f"wd{h}"].mean(),
        "med_qtw": g[f"qtw{h}"].median(),
    })
    w = H[H[f"wd{h}"] == 1]
    t["med_studyq"] = w.groupby(keys)["study_q"].median()
    return t


def predict(T, H, version, h):
    """Bin estimates for test rows T from history H, with fallback for sparse bins."""
    keys = VERSIONS[version]
    t = bin_table(H, keys, h)
    m = T.join(t, on=keys)
    m["small_bin"] = m["n_proj"].fillna(0) < MIN_BIN
    m["used"] = version
    fb = FALLBACK[version]
    if fb is not None and m["small_bin"].any():
        sub = predict(T[m["small_bin"].to_numpy()], H, fb, h)
        cols = ["rate", "med_qtw", "med_studyq", "used"]
        m.loc[m["small_bin"], cols] = sub[cols].to_numpy()
    # bins with no withdrawers in history have no median; fall back to stage-level medians
    for c in ["med_qtw", "med_studyq"]:
        if m[c].isna().any():
            m[c] = m[c].fillna(bin_table(H, ["stage"], h)[c].iloc[0])
    return m


def run():
    P, ex = load()
    snaps = {y: snapshots(P, ex, y) for y in range(1997, 2021)}
    lines = []
    pr = lambda *a: lines.append(" ".join(str(x) for x in a))  # noqa: E731

    pr("BASE-RATE BACKTEST: comparable-project withdrawal rates, PJM studies stage")
    pr(f"panel: {PANEL.relative_to(ROOT)} | origins {ORIGINS[0]}Q4-{ORIGINS[-1]}Q4 | horizons {HORIZONS} years")
    pr(f"history: Q4 snapshots whose h-year window closed by the origin | min bin {MIN_BIN} distinct projects, else fall back A->B->C")
    pr("test projects per origin:", {y: len(snaps[y]) for y in ORIGINS})
    pr("")

    results = {}
    for version in VERSIONS:
        rows = []
        for h in HORIZONS:
            for y in ORIGINS:
                H = pd.concat([snaps[s] for s in range(1997, y - h + 1)], ignore_index=True)
                T = snaps[y]
                m = predict(T, H, version, h)
                m["origin"] = y
                m["h"] = h
                m["y"] = T[f"wd{h}"].to_numpy()
                m["qtw_real"] = T[f"qtw{h}"].to_numpy()
                m["hist_snaps"] = f"{1997}-{y - h}"
                rows.append(m)
        results[version] = pd.concat(rows, ignore_index=True)

    summary = []
    for version, R in results.items():
        pr("=" * 100)
        pr(f"VERSION {version}: bins = {' x '.join(VERSIONS[version])}")
        pr("=" * 100)
        for h in HORIZONS:
            D = R[R.h == h]
            byo = D.groupby("origin").agg(n=("y", "size"), pred=("rate", "mean"), real=("y", "mean"),
                                          small=("small_bin", "sum"))
            byo["ratio"] = byo.pred / byo.real
            byo["auc"] = D.groupby("origin").apply(lambda g: auc(g.y, g.rate), include_groups=False)
            inside = byo.ratio.between(0.8, 1.25)
            worst = byo.ratio.apply(lambda r: abs(np.log(r))).idxmax()
            pooled = D.rate.mean() / D.y.mean()
            pr(f"\n--- {h}-year horizon | pooled pred {D.rate.mean():.3f} vs realized {D.y.mean():.3f} "
               f"= ratio {pooled:.2f} | AUC pooled {auc(D.y, D.rate):.3f} | "
               f"origins within 0.8-1.25x: {inside.sum()}/{len(byo)} | worst {worst}Q4 ({byo.ratio[worst]:.2f}x)")
            show = byo.copy()
            show.index = [f"{o}Q4" for o in show.index]
            show["window"] = [f"{o + 1}-{o + h}" for o in byo.index]
            show["ok"] = np.where(inside, "yes", "NO")
            pr(show[["window", "n", "pred", "real", "ratio", "ok", "auc", "small"]]
               .rename(columns={"small": f"in bins<{MIN_BIN}"}).round(3).to_string())

            # calibration by predicted-rate bucket (5 buckets, pooled origins)
            D = D.copy()
            D["bucket"] = pd.qcut(D.rate.rank(method="first"), 5, labels=["Q1 low", "Q2", "Q3", "Q4", "Q5 high"])
            b = D.groupby("bucket", observed=True).agg(n=("y", "size"), pred_lo=("rate", "min"),
                                                       pred_hi=("rate", "max"), pred=("rate", "mean"),
                                                       real=("y", "mean"))
            b["ratio"] = b.pred / b.real
            pr("  calibration by predicted-rate bucket (pooled origins):")
            pr("  " + b.round(3).to_string().replace("\n", "\n  "))

            # timing among realized withdrawers within the window
            W = D[D.y == 1]
            err = (W.med_qtw - W.qtw_real)
            pr(f"  quarters to withdrawal (withdrawers within {h}y, n={len(W)}): predicted bin median, median over "
               f"projects {W.med_qtw.median():.1f} | realized median {W.qtw_real.median():.1f} | "
               f"median abs error {err.abs().median():.1f} q")
            pr(f"  study-quarters among withdrawers: predicted {W.med_studyq.median():.1f} | "
               f"realized {W.study_q.median():.1f} | median abs error "
               f"{(W.med_studyq - W.study_q).abs().median():.1f} q")
            used = D.used.value_counts().to_dict()
            pr(f"  test project-origins: {len(D)} | in bins with <{MIN_BIN} historical projects: "
               f"{int(D.small_bin.sum())} ({D.small_bin.mean():.1%}) | estimate source after fallback: {used}")
            summary.append({"version": version, "h": h, "pooled_ratio": round(pooled, 2),
                            "origins_ok": f"{inside.sum()}/{len(byo)}", "worst": f"{worst}Q4 {byo.ratio[worst]:.2f}x",
                            "auc": round(auc(D.y, D.rate), 3),
                            "failing": ", ".join(f"{o}Q4 {r:.2f}x" for o, r in byo.ratio[~inside].items())})
        pr("")

    pr("=" * 100)
    pr("SUMMARY")
    pr(pd.DataFrame(summary).to_string(index=False))

    pr("\nCONTEXT: realized withdrawal share by window for test sets, and deadline quarters inside each window")
    for h in [3, 5]:
        for y in ORIGINS:
            win = [q for q in DEADLINE_Q if y + 1 <= int(q[:4]) <= y + h]
            if win:
                pr(f"  {y}Q4 {h}y window {y + 1}-{y + h} contains: {', '.join(f'{q} ({DEADLINE_Q[q]})' for q in win)}")
    # withdrawals by calendar quarter of exit among all test windows (where they concentrate)
    T = pd.concat([snaps[y].assign(origin=y) for y in ORIGINS])
    T = T.join(ex[["exit_qn"]], on="project_key")
    T = T[T.wd5 == 1]
    exit_year = (T.exit_qn // 4).astype(int)
    pr("\n  5y-window withdrawals by exit year (pooled over origins, project-origins):")
    pr("  " + exit_year.value_counts().sort_index().to_string().replace("\n", "\n  "))

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    run()

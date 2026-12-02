"""Per-track IA anchoring: project-level calibration, timing and ranking by process track.
Research only; nothing here feeds production or the site.

Versions (production spec re-fit on 2005Q1..origin at each Q4 origin 2011-2024, production simulator,
env A = intercept shifts solved on the origin's calendar year, as in 04/05_validation_*.py):
  production  one shared shift per stage
  per-track   shifts solved on each track's own origin-year rows (serial/legacy, TC1, TC2,
              unclassified AH2+), applied to that track's projects; a track with no rows in the
              anchor year uses the shared shift. Applied at every origin where the track exists
              (TC1 appears from the 2018Q4 origin), not only from 2021Q4 as in ia_by_track.py.
Track rule: identical to research/ia_by_track.py (queue-ID prefix; source and caveats printed there).

Outcome: IA within h years for projects in the studies stage after the origin (05 convention);
an h-year window is used only where it closes by 2025Q4. Timing range: p10-p90 of the predicted
IA quarter conditional on IA within the simulated horizon (04 convention).

Input (read-only): model/out/panel_pjm.parquet. Output: research/outputs/ia_track_calibration.txt
"""

import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from pjmq import final_model, simulate  # noqa: E402
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor  # noqa: E402
from pjmq.model import STAGES, outcome_index  # noqa: E402

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)

PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
OUT = ROOT / "research" / "outputs" / "ia_track_calibration.txt"
TRACKS = ["serial/legacy", "TC1", "TC2", "unclassified"]
VERSIONS = ["production", "per-track"]
HZ = {"1y": 4, "2y": 8, "3y": 12}
BAND = (0.8, 1.25)
MIN_IA = 20
END_QN = 2025 * 4 + 3
lines = []


def pr(*a):
    lines.append(" ".join(str(x) for x in a))


# --- track rule (same as ia_by_track.py) ------------------------------------------------------
TC1_P = {"AE1", "AE2", "AF1", "AF2", "AG1"}
TC2_P = {"AG2", "AH1"}


def track_of(q, q_year):
    m = re.match(r"^([A-Z]+)(\d?)-", str(q))
    if m:
        pre, letters = m.group(1) + m.group(2), m.group(1)
    else:
        m = re.match(r"^([A-Z]+)\d", str(q))
        if not m:
            return "unclassified"
        pre = letters = m.group(1)
    if pre in TC1_P:
        return "TC1"
    if pre in TC2_P:
        return "TC2"
    if len(letters) == 1 or letters in {"AA", "AB", "AC", "AD"}:
        return "serial/legacy" if q_year < 2021 else "unclassified"
    return "unclassified"


P = pd.read_parquet(PANEL)
P["cal_q"] = P["cal_q"].astype(str)
P["qn"] = P["cal_q"].str[:4].astype(int) * 4 + P["cal_q"].str[-1].astype(int) - 1
first = P.groupby("project_key").agg(q_id=("q_id", "first"), q_year=("q_year", "first"))
P["track"] = P.project_key.map(pd.Series([track_of(q, y) for q, y in zip(first.q_id, first.q_year)],
                                         index=first.index))
IA_QN = P[P.outcome_label == "ia"].groupby("project_key").qn.first()


def solve(f, r, stage):
    return intercept_shift(linear_predictor(f, r), outcome_index(r, stage).to_numpy())[0]


def sim(prof, f_o, sh, H):
    s = simulate.simulate(prof.reset_index(drop=True), H, fits=f_o, shifts=sh)
    return np.cumsum(s["p_ia"].to_numpy().reshape(len(prof), H), axis=1)


def timing(cum):
    tot = cum[:, -1]
    p10 = np.where(tot > 1e-4, np.argmax(cum >= 0.1 * tot[:, None], axis=1) + 1, np.nan)
    p90 = np.where(tot > 1e-4, np.argmax(cum >= 0.9 * tot[:, None], axis=1) + 1, np.nan)
    return p10, p90


recs = []
for Y in range(2011, 2025):
    O = f"{Y}Q4"
    o = Y * 4 + 3
    H = min(20, END_QN - o)
    f_o = {st: fit_stage_ridge(P, st, ("2005Q1", O), lam=final_model.LAM) for st in STAGES}
    act = simulate.active_after(P, O).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    anchor = {st: P[(P.stage == st) & (P.cal_year == Y)] for st in STAGES}
    shared = {st: solve(f_o[st], anchor[st], st) for st in STAGES}
    cum = {"production": sim(prof, f_o, shared, H)}
    cum["per-track"] = cum["production"].copy()
    for tk in TRACKS:
        m = (act.track == tk).to_numpy()
        if not m.any():
            continue
        sh = {st: (solve(f_o[st], anchor[st][anchor[st].track == tk], st)
                   if (anchor[st].track == tk).any() else shared[st]) for st in STAGES}
        cum["per-track"][m] = sim(prof[m], f_o, sh, H)
    sm = (act.stage == "studies").to_numpy()
    rec = pd.DataFrame({"origin": O, "H": H, "track": act.track[sm].to_numpy(),
                        "ia_rel": act.project_key.map(IA_QN).to_numpy(float)[sm] - o})
    for v in VERSIONS:
        for hl, h in HZ.items():
            rec[f"{v}|{hl}"] = cum[v][sm, h - 1] if h <= H else np.nan
        p10, p90 = timing(cum[v][sm])
        rec[f"{v}|p10"], rec[f"{v}|p90"] = p10, p90
    recs.append(rec)
D = pd.concat(recs, ignore_index=True)


def auc(p, y):
    y = np.asarray(y)
    n1, n0 = y.sum(), len(y) - y.sum()
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(p).rank().to_numpy()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def eligible(hl):
    h = HZ[hl]
    d = D[D.H >= h].copy()
    d["y"] = ((d.ia_rel >= 1) & (d.ia_rel <= h)).astype(int)
    return d


pr("IA CALIBRATION BY PROCESS TRACK: per-track anchoring vs production (shared anchor)")
pr("origins 2011Q4-2024Q4 (14); studies-stage projects; window used only where it closes by 2025Q4")
pr("tracks: serial/legacy (before AE1), TC1 (AE1-AG1), TC2 (AG2/AH1), unclassified (AH2+); rule as in ia_by_track.py")
pr(f"cells with fewer than {MIN_IA} realized IAs are flagged '*'\n")

# --- 1. calibration by origin ------------------------------------------------------------------
pr("=" * 110)
pr("1. CALIBRATION: mean predicted P(IA within h) vs realized share, per origin")
pr("=" * 110)
verdict_rows = []
for hl in HZ:
    d = eligible(hl)
    origins = sorted(d.origin.unique())
    pr(f"\n--- IA within {hl}: origins {origins[0]}-{origins[-1]} ({len(origins)})")
    for tk in ["all"] + TRACKS:
        dt = d if tk == "all" else d[d.track == tk]
        if dt.empty:
            continue
        g = dt.groupby("origin")
        t = pd.DataFrame({"n": g.size(), "IAs": g.y.sum(), "real": g.y.mean()})
        for v in VERSIONS:
            t[f"pred {v}"] = g[f"{v}|{hl}"].mean()
            t[f"ratio {v}"] = t[f"pred {v}"] / t.real.replace(0, np.nan)
        ok = {v: t[f"ratio {v}"].between(*BAND) for v in VERSIONS}
        scored = t.IAs > 0
        pooled = {v: (f"{dt[f'{v}|{hl}'].mean() / dt.y.mean():.2f}" if dt.y.sum() else
                      f"n/a (0 IAs; pred mean {dt[f'{v}|{hl}'].mean():.4f})") for v in VERSIONS}
        line = (f"  {tk:14s} pooled real {dt.y.mean():.3f} | " +
                " | ".join(f"{v}: pooled ratio {pooled[v]}, "
                           f"in band {int(ok[v].sum())}/{int(scored.sum())} origins with IAs"
                           for v in VERSIONS))
        if (t.IAs == 0).any():
            line += f" | origins with 0 IAs: {int((t.IAs == 0).sum())} (pred prod {t.loc[t.IAs == 0, 'pred production'].mean():.3f}, per-track {t.loc[t.IAs == 0, 'pred per-track'].mean():.3f})"
        pr(line)
        show = t.copy()
        show["flag"] = np.where(show.IAs < MIN_IA, "*", "")
        pr("  " + show.round(3).to_string().replace("\n", "\n  "))
        for v in VERSIONS:
            verdict_rows.append({"horizon": hl, "track": tk, "version": v,
                                 "pooled ratio": pooled[v],
                                 "in band": f"{int(ok[v].sum())}/{int(scored.sum())}",
                                 "IAs": int(dt.y.sum())})

# --- 1b. reliability buckets -------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("1b. RELIABILITY: 5 buckets of predicted probability (quintiles within track x version), pooled origins")
pr("=" * 110)
for hl in HZ:
    d = eligible(hl)
    pr(f"\n--- IA within {hl}")
    for tk in ["all"] + TRACKS:
        dt = d if tk == "all" else d[d.track == tk]
        if len(dt) < 50:
            continue
        for v in VERSIONS:
            p = dt[f"{v}|{hl}"]
            b = pd.qcut(p.rank(method="first"), 5, labels=["B1 low", "B2", "B3", "B4", "B5 high"])
            t = dt.assign(p=p, b=b).groupby("b", observed=True).agg(n=("y", "size"), IAs=("y", "sum"),
                                                                     pred=("p", "mean"), real=("y", "mean"))
            t["ratio"] = t.pred / t.real.replace(0, np.nan)
            t["flag"] = np.where(t.IAs < MIN_IA, "*", "")
            cells = "  ".join(f"{i}: {r.pred:.3f}/{r.real:.3f}{r.flag}" for i, r in t.iterrows())
            pr(f"  {tk:13s} {v:10s} pred/real  {cells}")

# --- 2. timing ---------------------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("2. TIMING: share of realized IAs inside the predicted 80% range (p10-p90 of IA quarter)")
pr("=" * 110)
for lab, d in [("A. 05 convention: origins <=2020Q4, 5-year horizon", D[(D.H >= 20) & (D.ia_rel >= 1) & (D.ia_rel <= 20)]),
               ("B. origins 2021Q4-2024Q4, horizon = follow-up to 2025Q4 (4-16 quarters; truncated)",
                D[(D.origin >= "2021Q4") & (D.ia_rel >= 1) & (D.ia_rel <= D.H)])]:
    pr(f"\n  {lab}")
    rows = []
    for tk in ["all"] + TRACKS:
        dt = d if tk == "all" else d[d.track == tk]
        if dt.empty:
            continue
        r = {"track": tk, "IAs": len(dt), "flag": "*" if len(dt) < MIN_IA else ""}
        for v in VERSIONS:
            inside = (dt.ia_rel >= dt[f"{v}|p10"]) & (dt.ia_rel <= dt[f"{v}|p90"])
            r[f"inside {v}"] = round(inside.mean(), 3)
            r[f"early {v}"] = round((dt.ia_rel < dt[f"{v}|p10"]).mean(), 3)
            r[f"late {v}"] = round((dt.ia_rel > dt[f"{v}|p90"]).mean(), 3)
        rows.append(r)
    pr("  " + pd.DataFrame(rows).to_string(index=False).replace("\n", "\n  "))

# --- 3. AUC ------------------------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("3. AUC, IA within 1 year (14 origins)")
pr("=" * 110)
d = eligible("1y")
rows = []
for tk in ["all"] + TRACKS:
    dt = d if tk == "all" else d[d.track == tk]
    rows.append({"track": tk, "n": len(dt), "IAs": int(dt.y.sum()), "flag": "*" if dt.y.sum() < MIN_IA else "",
                 **{f"AUC {v}": round(auc(dt[f"{v}|1y"], dt.y), 4) for v in VERSIONS}})
pr(pd.DataFrame(rows).to_string(index=False))
post = d[d.origin >= "2021Q4"]
pr(f"\n  origins 2021Q4-2024Q4 only: AUC production {auc(post['production|1y'], post.y):.4f} | "
   f"per-track {auc(post['per-track|1y'], post.y):.4f}")
by = d.groupby("origin").apply(lambda g: pd.Series({f"AUC {v}": auc(g[f'{v}|1y'], g.y) for v in VERSIONS}),
                               include_groups=False)
pr("  by origin:\n  " + by.round(3).T.to_string().replace("\n", "\n  "))

# --- summary -----------------------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("SUMMARY: pooled ratio and origins within 0.8-1.25x (of origins with at least one IA)")
pr("=" * 110)
V = pd.DataFrame(verdict_rows)
pr(V.pivot_table(index=["track", "horizon"], columns="version", values=["pooled ratio", "in band"],
                 aggfunc="first").to_string())

OUT.parent.mkdir(exist_ok=True)
OUT.write_text("\n".join(lines) + "\n")
print("\n".join(lines))

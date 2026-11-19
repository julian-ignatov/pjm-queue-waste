"""Process-track-aware IA rule for PJM: does zeroing cycle-track IAs fix the 2022-24 over-prediction?
Research only; nothing here feeds production or the site.

Track rule (by queue-ID prefix; source cited in the output):
  serial/legacy  prefix before AE1 (single-letter queues A..Z, then AA1..AD2, plus legacy numeric IDs)
  TC1            AE1, AE2, AF1, AF2, AG1     (repo: research/pjm_quarterly/beta_generator.py,
  TC2            AG2, AH1                     citing the PJM transition rules, FERC ER22-2110, Nov 2022)
  unclassified   AH2 and later, and anything unparseable: the repo documents no track for them
The expedited/fast-lane list is not in the repo or in the LBNL data, so AE1-AG1 is one group
(not split); the LBNL `cluster` field is reported as a cross-check only.

Cycle dates: only dates documented in the repo are used (printed with their source). No
final-agreement window for TC1 or TC2 is documented, so under the strict "known at the origin"
rule the cycle tracks get IA probability 0 in every test year.

Inputs (read-only): model/out/panel_pjm.parquet, model/out/final_model.pkl, and the LBNL workbook
(LBNL_XLSX env var) for the cluster cross-check only.
Output: research/outputs/ia_by_track.txt
"""

import os
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from pjmq import final_model, simulate  # noqa: E402
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor, predict_ridge  # noqa: E402
from pjmq.model import STAGES, TEST, outcome_index, stage_rows  # noqa: E402

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)

PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
FIT = ROOT / "model" / "out" / "final_model.pkl"
OUT = ROOT / "research" / "outputs" / "ia_by_track.txt"
YEARS = [2022, 2023, 2024]
TRACKS = ["serial/legacy", "TC1", "TC2", "unclassified"]
CYCLE = {"TC1", "TC2"}
BAND = (0.8, 1.25)
lines = []


def pr(*a):
    lines.append(" ".join(str(x) for x in a))


# --- 1. classification ------------------------------------------------------------------------
TC1_P = {"AE1", "AE2", "AF1", "AF2", "AG1"}
TC2_P = {"AG2", "AH1"}


def prefix_of(q):
    m = re.match(r"^([A-Z]+)(\d?)-", str(q))
    if m:
        return m.group(1) + m.group(2), m.group(1)
    m = re.match(r"^([A-Z]+)\d", str(q))  # legacy IDs such as A01, R03, S99, A59_W00, B09A
    return (m.group(1), m.group(1)) if m else (None, None)


def track_of(q):
    pre, letters = prefix_of(q)
    if pre is None:
        return "unclassified", "unparseable ID"
    if pre in TC1_P:
        return "TC1", "prefix AE1-AG1"
    if pre in TC2_P:
        return "TC2", "prefix AG2/AH1"
    if len(letters) == 1 or letters in {"AA", "AB", "AC", "AD"}:
        return "serial/legacy", "prefix before AE1"
    return "unclassified", f"prefix {pre}: no documented track"


P = pd.read_parquet(PANEL)
P["cal_q"] = P["cal_q"].astype(str)
P["qn"] = P["cal_q"].str[:4].astype(int) * 4 + P["cal_q"].str[-1].astype(int) - 1
proj = P.groupby("project_key").agg(q_id=("q_id", "first"), q_year=("q_year", "first"))
tr = proj.q_id.map(track_of)
proj["track"], proj["reason"] = tr.str[0], tr.str[1]
# a legacy-looking ID with a 2021+ queue date (e.g. LBNL's single 'C01' record, cluster 'C01') is not a
# legacy serial request; no track is documented for it
odd = (proj.track == "serial/legacy") & (proj.q_year >= 2021)
proj.loc[odd, ["track", "reason"]] = ["unclassified", "legacy-style ID with 2021+ queue date"]
proj["prefix"] = proj.q_id.map(lambda q: prefix_of(q)[0])
P["track"] = P.project_key.map(proj.track)

pr("IA BY PROCESS TRACK (PJM), research only")
pr("=" * 110)
pr("1. TRACK CLASSIFICATION (queue-ID prefix)")
pr("=" * 110)
pr("   rule: serial/legacy = single-letter queues and AA1-AD2 (all before AE1); TC1 = AE1, AE2, AF1, AF2, AG1;")
pr("         TC2 = AG2, AH1; AH2 onward = unclassified (no track documented in the repo)")
pr("   source: research/pjm_quarterly/beta_generator.py (queue_group; comment cites the PJM transition rules,")
pr("           FERC ER22-2110, Nov 2022); same groups in 08_g7_withdrawal.py")
pr("   note: the request text put AG2 with TC1 ('AH1 onward' for TC2); the repo source puts AG2 in TC2, which is used here")
pr("   expedited/fast lane: no list in the repo or in the LBNL fields, so AE1-AG1 is NOT split (treated as one TC1 group)")
pr("")
cnt = proj.groupby(["track", "reason"]).size().rename("projects").reset_index()
pr(cnt.to_string(index=False))
un = proj[proj.track == "unclassified"]
pr(f"\n   unclassified: {len(un)} projects; by prefix: {un.prefix.value_counts().to_dict()}")

# LBNL cluster cross-check
xlsx = os.environ.get("LBNL_XLSX")
if xlsx and Path(xlsx).exists():
    from pjmq.build_panel import add_project_key
    from pjmq.lbnl import load_lbnl
    L = add_project_key(load_lbnl(xlsx))
    L = L[L.region == "PJM"].set_index("project_key")
    proj["cluster"] = L.cluster.reindex(proj.index)
    proj["status"] = L.q_status.reindex(proj.index)
    pr(f"\n   LBNL `cluster` field ({Path(xlsx).name}) by track: the only track-like field in the data")
    x = proj.assign(cluster=proj.cluster.fillna("<blank>")).groupby(["track", "cluster"]).size().unstack(fill_value=0)
    pr("   " + x.to_string().replace("\n", "\n   "))
    y = proj[proj.track.isin(CYCLE)].assign(cluster=lambda d: d.cluster.fillna("<blank>"))
    pr("\n   cycle-track projects: cluster label x LBNL status (blank labels are not identified as fast lane;")
    pr("   the data does not say why they are blank)")
    pr("   " + y.groupby(["track", "cluster", "status"]).size().unstack(fill_value=0).to_string().replace("\n", "\n   "))
else:
    pr("\n   LBNL workbook not available (LBNL_XLSX unset): cluster cross-check skipped")

# --- 2. actual and production-predicted IAs by track -----------------------------------------
fits = pd.read_pickle(FIT)
fit = fits["studies"]
K = STAGES["studies"]["names"].index("ia")
rows = stage_rows(P, "studies", TEST)
y = outcome_index(rows, "studies").to_numpy()
yrs = rows["cal_year"].to_numpy()
trk = rows["track"].to_numpy()


def solve(f, r, stage):
    yy = outcome_index(r, stage).to_numpy()
    return intercept_shift(linear_predictor(f, r), yy)[0]


pred = {v: np.zeros(len(rows)) for v in ["production (shared anchor)", "per-track anchors", "track-aware (strict)"]}
anch = []
for t in np.unique(yrs):
    a = stage_rows(P, "studies", (f"{t - 1}Q1", f"{t - 1}Q4"))
    m = yrs == t
    shared = solve(fit, a, "studies")
    pred["production (shared anchor)"][m] = predict_ridge(fit, rows[m], shared)[:, K]
    for tk in TRACKS:
        mt = m & (trk == tk)
        if not mt.any():
            continue
        ra = a[a.track == tk]
        d = solve(fit, ra, "studies") if len(ra) else shared
        p = predict_ridge(fit, rows[mt], d)[:, K]
        pred["per-track anchors"][mt] = p
        pred["track-aware (strict)"][mt] = 0.0 if tk in CYCLE else p
        anch.append({"test year": t, "track": tk, "anchor rows": len(ra),
                     "anchor IAs": int((ra.outcome_label == "ia").sum()), "IA shift": round(float(d[1]), 2)})

pr("\n" + "=" * 110)
pr("2. IAs BY TRACK: actual 2021-2025 (studies-stage IA events) and production predicted 2022-24")
pr("=" * 110)
allrows = stage_rows(P, "studies", ("2021Q1", "2025Q4"))
act = allrows[allrows.outcome_label == "ia"].groupby(["track", "cal_year"]).size().unstack(fill_value=0)
act = act.reindex(TRACKS, fill_value=0)
prod = pd.DataFrame({t: pd.Series(pred["production (shared anchor)"][yrs == t]).groupby(trk[yrs == t]).sum()
                     for t in YEARS}).reindex(TRACKS).fillna(0)
tab = pd.concat({"actual": act, "predicted (production)": prod.round(1)}, axis=1)
tab.loc["all"] = tab.sum()
pr(tab.to_string())
pr("\n   studies-stage rows by track and year (exposure):")
ex = allrows.groupby(["track", "cal_year"]).size().unstack(fill_value=0).reindex(TRACKS, fill_value=0)
pr("   " + ex.to_string().replace("\n", "\n   "))

# --- 3. cycle timing --------------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("3. CYCLE TIMING: dates documented in the repo only (no outside sources used)")
pr("=" * 110)
timing = pd.DataFrame([
    ["both", "Transition rules approved (TC1/TC2 created)", "Nov 2022 (2022Q4)",
     "beta_generator.py and 08_g7_withdrawal.py comments (FERC ER22-2110)", "no", "yes", "yes"],
    ["TC1", "Decision point / deposit (withdrawal wave)", "2023Q3",
     "beta_generator.py DEADLINE_HISTORY; 08_g7_withdrawal.py; 02_driver_regime_model.py", "no", "no*", "yes"],
    ["TC1", "Final-agreement (IA) window", "NOT IN REPO", "-", "-", "-", "-"],
    ["TC2", "Application deadline (withdrawal wave)", "2024Q4",
     "beta_generator.py DEADLINE_HISTORY; 02_driver_regime_model.py", "no", "no*", "no*"],
    ["TC2", "Withdrawal milestone", "2025Q3", "02_driver_regime_model.py DOC (M_tc2wd_2025Q3)", "no", "no", "no"],
    ["TC2", "Decision Point II (after Phase 2)", "2026Q2-Q3, estimated",
     "beta_generator.py DEADLINES ('PJM IPS materials, Nov 2024; Mar 2026 summary')", "no", "no", "no"],
    ["TC2", "Final-agreement (IA) window", "NOT IN REPO", "-", "-", "-", "-"],
], columns=["track", "decision point", "date", "repo source", "known 2021Q4", "known 2022Q4", "known 2023Q4"])
pr(timing.to_string(index=False))
pr("   * the repo gives the quarter the event happened, not the date it was published. The schedules were presumably")
pr("     set by the Nov 2022 rules, but the repo does not document publication dates, so these are marked unknown")
pr("     at the origin. Gaps left as gaps; the PJM transition documents would be needed to fill them.")
pr("   consequence: no final-agreement window is known at any origin, so the strict track-aware rule sets the")
pr("   cycle tracks' IA probability to 0 in every test year.")

# --- 4. track-aware backtest ------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("4. TRACK-AWARE BACKTEST, IAs 2022-24 (test year t is scored from origin (t-1)Q4, anchors on year t-1)")
pr("   production: one shared anchor | per-track anchors: each track re-anchored on its own prior-year rows |")
pr("   track-aware (strict): serial and unclassified re-anchored on own rows; TC1/TC2 IA = 0 (no window known)")
pr("=" * 110)
pr(pd.DataFrame(anch).set_index(["test year", "track"]).to_string())
summary = []
for v, p in pred.items():
    out = []
    for lab, ym in [(str(t), yrs == t) for t in YEARS] + [("2022-24", np.isin(yrs, YEARS))]:
        r = {"years": lab}
        for tk, tm in [("all", np.ones(len(rows), bool))] + [(tk, trk == tk) for tk in TRACKS]:
            pp, aa = p[ym & tm].sum(), (y[ym & tm] == K).sum()
            r[tk] = f"{pp:.1f}/{aa} = {pp / aa:.2f}x" if aa else f"{pp:.1f}/0"
            if tk == "all":
                r["_ratio"] = pp / aa
        out.append(r)
    D = pd.DataFrame(out).set_index("years")
    pr(f"\n  {v}  (predicted/actual = ratio)")
    pr("  " + D.drop(columns="_ratio").to_string().replace("\n", "\n  "))
    passes = {t: BAND[0] <= D.loc[str(t), "_ratio"] <= BAND[1] for t in YEARS}
    pr("  within 0.8-1.25x: " + ", ".join(f"{t} {'yes' if ok else 'no'} ({D.loc[str(t), '_ratio']:.2f}x)"
                                         for t, ok in passes.items()))
    summary.append((v, passes, D))

# --- 4b. AUC at the 14 validation origins -----------------------------------------------------
pr("\n" + "-" * 110)
pr("4b. AUC, P(IA within 1y), studies-stage projects active after each Q4 origin 2011-2024 (production spec re-fit")
pr("    on 2005Q1..origin, production simulator, env A = shift on the origin's calendar year). Track rules applied")
pr("    from the 2021Q4 origin on, as requested; earlier origins are identical across versions.")
pr("-" * 110)
ia_qn = P[P.outcome_label == "ia"].groupby("project_key").qn.first()


def auc(p, yy):
    yy = np.asarray(yy)
    n1, n0 = yy.sum(), len(yy) - yy.sum()
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(p).rank().to_numpy()
    return (r[yy == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def sim_ia(prof, f_o, sh, H=4):
    s = simulate.simulate(prof.reset_index(drop=True), H, fits=f_o, shifts=sh)
    return s["p_ia"].to_numpy().reshape(len(prof), H).sum(axis=1)


recs = []
for Y in range(2011, 2025):
    O = f"{Y}Q4"
    f_o = {st: fit_stage_ridge(P, st, ("2005Q1", O), lam=final_model.LAM) for st in STAGES}
    act = simulate.active_after(P, O).reset_index(drop=True)
    prof = simulate.profiles_from_rows(act)
    anchor = {st: P[(P.stage == st) & (P.cal_year == Y)] for st in STAGES}
    shared = {st: solve(f_o[st], anchor[st], st) for st in STAGES}
    p_cur = sim_ia(prof, f_o, shared)
    p_trk, p_aware = p_cur.copy(), p_cur.copy()
    if Y >= 2021:
        for tk in TRACKS:
            m = (act.track == tk).to_numpy()
            if not m.any():
                continue
            sh = {st: (solve(f_o[st], anchor[st][anchor[st].track == tk], st)
                       if (anchor[st].track == tk).any() else shared[st]) for st in STAGES}
            p = sim_ia(prof[m], f_o, sh)
            p_trk[m] = p
            p_aware[m] = 0.0 if tk in CYCLE else p
    o = Y * 4 + 3
    iq = act.project_key.map(ia_qn).to_numpy(float) - o
    sm = (act.stage == "studies").to_numpy()
    recs.append(pd.DataFrame({"origin": O, "track": act.track[sm].to_numpy(), "cur": p_cur[sm], "trk": p_trk[sm],
                              "aware": p_aware[sm], "y": ((iq >= 1) & (iq <= 4))[sm].astype(int)}))
R = pd.concat(recs, ignore_index=True)
by = R.groupby("origin").apply(lambda g: pd.Series({
    "n": len(g), "IAs": int(g.y.sum()), "IAs in TC1/TC2": int(g.y[g.track.isin(CYCLE)].sum()),
    "AUC current": auc(g.cur, g.y), "AUC per-track": auc(g.trk, g.y), "AUC track-aware": auc(g.aware, g.y),
    "pred/act current": g.cur.sum() / max(g.y.sum(), 1), "pred/act track-aware": g.aware.sum() / max(g.y.sum(), 1)}),
    include_groups=False)
pr(by.round(3).to_string())
post = R[R.origin >= "2021Q4"]
pr(f"\n  pooled 14 origins (n {len(R)}, IAs {int(R.y.sum())}): AUC current {auc(R.cur, R.y):.4f} | per-track "
   f"{auc(R.trk, R.y):.4f} | track-aware {auc(R.aware, R.y):.4f}")
pr(f"  origins 2021Q4-2024Q4: AUC current {auc(post.cur, post.y):.4f} | per-track {auc(post.trk, post.y):.4f} | "
   f"track-aware {auc(post.aware, post.y):.4f}")
pr("  1-year IAs after 2021Q4-2024Q4 origins by track: "
   + str(post.groupby("track").y.sum().reindex(TRACKS).fillna(0).astype(int).to_dict()))

# --- 5. verdict --------------------------------------------------------------------------------
pr("\n" + "=" * 110)
pr("5. VERDICT LINES")
pr("=" * 110)
for v, passes, D in summary:
    pr(f"  {v}: passes all three years: {'yes' if all(passes.values()) else 'no'} | "
       + ", ".join(f"{t} {D.loc[str(t), '_ratio']:.2f}x" for t in YEARS))

OUT.parent.mkdir(exist_ok=True)
OUT.write_text("\n".join(lines) + "\n")
print("\n".join(lines))

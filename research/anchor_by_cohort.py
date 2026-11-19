"""Does re-anchoring pre-2021 and 2021+ entrants separately fix the IA over-prediction? Research only.

Production (model/pjmq/final_model.py, unchanged here): ridge MNL per stage trained 2005Q1-2020Q4;
each test year t, all intercepts are shifted so predicted counts over year t-1 match actual counts
(one shared shift per stage). The fit has no 2021+ cohort level (it is folded into 2016-20 because
no 2021+ entrant exists in the training window).

Variant tested: the same shift, solved separately on each cohort's own prior-year rows
(pre-2021 entrants vs 2021+ entrants, by queue year) and applied to that cohort's rows.

Zero-event rule: if a cohort has no events of some outcome in the anchor year, its solved shift for
that outcome runs to the -5 clip, which predicts essentially none of that outcome for the whole
next year. A zero in a cohort's first year mostly reflects study timelines (a project entering in
2021 cannot realistically sign an IA in 2021), not a true zero rate, so that outcome's shift falls
back to the shared (production) shift. The rule and every fallback are printed; the unfallen
("clipped") variant is reported as a sensitivity.
Result (2026-11-19 run): the rule is right for 2021 entrants in 2021 but wrong for 2023 and 2024, where
the 2021+ cohort's zero IAs were real (transition-cycle projects signed none), so the clipped
sensitivity is the more faithful version for those years.

Sections
 1. Baseline breakdown: IAs 2022, 2023, 2024 and total, predicted/actual/ratio, overall and by cohort.
 2. Same table with separate anchors.
 3. Project ranking: AUC of P(IA within 1 year), studies-stage projects, at the 05_validation_eval.py
    origins (Q4 2011-2024, production spec re-fit on data up to each origin, production simulator,
    environment A = shift on the origin's calendar year). Shared vs separate anchors. Uses the
    production panel; 04/05 used the research base/observed variant built from the same repaired
    IA dates (their pickles are not on disk).
 4. Verdict lines.

Inputs (read-only): model/out/panel_pjm.parquet, model/out/final_model.pkl.
Output: research/outputs/anchor_by_cohort.txt
"""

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
pd.set_option("display.width", 200)

PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
FIT = ROOT / "model" / "out" / "final_model.pkl"
OUT = ROOT / "research" / "outputs" / "anchor_by_cohort.txt"
YEARS = [2022, 2023, 2024]
COHORTS = ["pre-2021", "2021+"]
BAND = (0.8, 1.25)
lines = []


def pr(*a):
    lines.append(" ".join(str(x) for x in a))


def coh(rows):
    return np.where(rows["q_year"].to_numpy() >= 2021, "2021+", "pre-2021")


P = pd.read_parquet(PANEL)
P["cal_q"] = P["cal_q"].astype(str)
P["coh"] = coh(P)
fits = pd.read_pickle(FIT)


def solve(fit, rows, stage):
    y = outcome_index(rows, stage).to_numpy()
    d, clipped = intercept_shift(linear_predictor(fit, rows), y)
    counts = np.array([(y == k).sum() for k in range(1, len(STAGES[stage]["names"]))])
    return d, clipped, counts


def cohort_shifts(fit, anchor_rows, stage, fallback=True, log=None, tag=""):
    """{cohort: shift}; a cohort's outcome with zero anchor events takes the shared shift."""
    shared, _, _ = solve(fit, anchor_rows, stage)
    out = {}
    names = STAGES[stage]["names"][1:]
    for c in COHORTS:
        r = anchor_rows[anchor_rows.coh == c]
        if len(r) == 0:
            out[c] = shared.copy()
            if log is not None:
                log.append(f"{tag} {stage} {c}: no rows in anchor year -> shared shift")
            continue
        d, clipped, counts = solve(fit, r, stage)
        if fallback:
            zero = counts == 0
            if zero.any():
                d = d.copy()
                d[zero] = shared[zero]
                if log is not None:
                    log.append(f"{tag} {stage} {c}: zero {', '.join(np.array(names)[zero])} in anchor year "
                               f"(n rows {len(r)}) -> shared shift for that outcome")
        out[c] = d
    return shared, out


# --- 1 and 2: production backtest, 2022-24 -----------------------------------------------------
fit = fits["studies"]
rows = stage_rows(P, "studies", TEST)
k = STAGES["studies"]["names"].index("ia")
y = outcome_index(rows, "studies").to_numpy()
years = rows["cal_year"].to_numpy()
rc = rows["coh"].to_numpy()

pred = {"shared": np.zeros(len(rows)), "separate": np.zeros(len(rows)), "separate, clipped": np.zeros(len(rows))}
shift_log, fb_log = [], []
for t in np.unique(years):
    a = stage_rows(P, "studies", (f"{t - 1}Q1", f"{t - 1}Q4"))
    m = years == t
    shared, sep = cohort_shifts(fit, a, "studies", True, fb_log, tag=str(t))
    _, sep_c = cohort_shifts(fit, a, "studies", False)
    pred["shared"][m] = predict_ridge(fit, rows[m], shared)[:, k]
    for c in COHORTS:
        mc = m & (rc == c)
        if mc.any():
            pred["separate"][mc] = predict_ridge(fit, rows[mc], sep[c])[:, k]
            pred["separate, clipped"][mc] = predict_ridge(fit, rows[mc], sep_c[c])[:, k]
    ia_counts = {c: int(((a.coh == c) & (a.outcome_label == "ia")).sum()) for c in COHORTS}
    shift_log.append({"test year": t, "anchor year": t - 1, "shared IA shift": round(shared[1], 2),
                      **{f"{c} IA shift": round(sep[c][1], 2) for c in COHORTS},
                      **{f"{c} anchor IAs": ia_counts[c] for c in COHORTS},
                      **{f"{c} anchor rows": int((a.coh == c).sum()) for c in COHORTS}})

check_p, check_a = final_model.ia_ratio(fits, P)
pr("ANCHOR BY COHORT: IA re-anchoring, studies stage, production fit 2005Q1-2020Q4 (lambda 3)")
pr(f"reproduces production: ia_ratio() = {check_p:.1f} / {check_a:.0f} = {check_p / check_a:.3f}x "
   f"(run_report: 470.7 / 307 = 1.533x)")
pr("cohort = queue year < 2021 ('pre-2021') or >= 2021 ('2021+'); anchor = all studies rows of the prior year\n")


def table(p):
    out = []
    for lab, ym in [(str(t), years == t) for t in YEARS] + [("2022-24", np.isin(years, YEARS))]:
        r = {"years": lab}
        for c, cm in [("all", np.ones(len(rows), bool))] + [(c, rc == c) for c in COHORTS]:
            pp, aa = p[ym & cm].sum(), (y[ym & cm] == k).sum()
            r[f"{c} pred"], r[f"{c} actual"], r[f"{c} ratio"] = round(pp, 1), int(aa), round(pp / aa, 2) if aa else np.nan
        out.append(r)
    return pd.DataFrame(out).set_index("years")


T = {name: table(p) for name, p in pred.items()}
pr("=" * 100)
pr("1. BASELINE: one shared anchor per stage (production)")
pr("=" * 100)
pr(T["shared"].to_string())
pr("\n" + "=" * 100)
pr("2. SEPARATE ANCHORS: each cohort's shifts solved on its own prior-year rows (zero-event fallback)")
pr("=" * 100)
pr(T["separate"].to_string())
pr("\nanchor shifts (IA component) and anchor-year IA counts:")
pr(pd.DataFrame(shift_log).set_index("test year").to_string())
pr("\nzero-event fallbacks applied:")
for s in fb_log or ["none"]:
    pr("  " + s)
pr("\nsensitivity, no fallback (zero-event shifts left at the -5 clip):")
pr(T["separate, clipped"].to_string())

# --- 3: AUC at validation origins ----------------------------------------------------------------
pr("\n" + "=" * 100)
pr("3. RANKING: AUC of P(IA within 1y), studies-stage projects active after each Q4 origin")
pr("   production spec re-fit on 2005Q1..origin; env A (shift on the origin's calendar year)")
pr("=" * 100)
P["qn"] = P["cal_q"].str[:4].astype(int) * 4 + P["cal_q"].str[-1].astype(int) - 1
ia_qn = P[P.outcome_label == "ia"].groupby("project_key").qn.first()


def auc(p, yy):
    yy = np.asarray(yy)
    n1, n0 = yy.sum(), len(yy) - yy.sum()
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(p).rank().to_numpy()
    return (r[yy == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


recs, fb3 = [], []
for Y in range(2011, 2025):
    O = f"{Y}Q4"
    f_o = {st: fit_stage_ridge(P, st, ("2005Q1", O), lam=final_model.LAM) for st in STAGES}
    act = simulate.active_after(P, O).reset_index(drop=True)
    act["coh"] = coh(act)
    anchor = {st: P[(P.stage == st) & (P.cal_year == Y)] for st in STAGES}
    sh_shared, sh_sep = {}, {c: {} for c in COHORTS}
    for st in STAGES:
        s, sep = cohort_shifts(f_o[st], anchor[st], st, True, fb3, tag=O)
        sh_shared[st] = s
        for c in COHORTS:
            sh_sep[c][st] = sep[c]
    prof = simulate.profiles_from_rows(act)
    H = 4
    sim = simulate.simulate(prof, H, fits=f_o, shifts=sh_shared)
    p_sh = sim["p_ia"].to_numpy().reshape(len(prof), H).sum(axis=1)
    p_sep = p_sh.copy()
    for c in COHORTS:
        m = (act.coh == c).to_numpy()
        if m.any() and (act.coh == "2021+").any():
            s2 = simulate.simulate(prof[m].reset_index(drop=True), H, fits=f_o, shifts=sh_sep[c])
            p_sep[m] = s2["p_ia"].to_numpy().reshape(m.sum(), H).sum(axis=1)
    o = Y * 4 + 3
    iq = act.project_key.map(ia_qn).to_numpy(float) - o
    st_mask = (act.stage == "studies").to_numpy()
    recs.append(pd.DataFrame({"origin": O, "coh": act.coh[st_mask].to_numpy(), "p_shared": p_sh[st_mask],
                              "p_sep": p_sep[st_mask], "y": ((iq >= 1) & (iq <= 4))[st_mask].astype(int)}))
R = pd.concat(recs, ignore_index=True)
by = R.groupby("origin").apply(lambda g: pd.Series({
    "n": len(g), "IAs": int(g.y.sum()), "n 2021+": int((g.coh == "2021+").sum()),
    "AUC shared": auc(g.p_shared, g.y), "AUC separate": auc(g.p_sep, g.y),
    "pred/actual shared": g.p_shared.sum() / max(g.y.sum(), 1),
    "pred/actual separate": g.p_sep.sum() / max(g.y.sum(), 1)}), include_groups=False)
pr(by.round(3).to_string())
a_sh, a_sep = auc(R.p_shared, R.y), auc(R.p_sep, R.y)
post = R[R.origin >= "2021Q4"]
a_sh_p, a_sep_p = auc(post.p_shared, post.y), auc(post.p_sep, post.y)
pr(f"\npooled all origins: n {len(R)}, IAs {int(R.y.sum())} | AUC shared {a_sh:.4f} | separate {a_sep:.4f} | "
   f"change {a_sep - a_sh:+.4f}")
pr(f"origins 2021Q4-2024Q4 only (where the 2021+ cohort exists): AUC shared {a_sh_p:.4f} | separate {a_sep_p:.4f} | "
   f"change {a_sep_p - a_sh_p:+.4f}")
pr("(05_validation_eval.py recorded IA 1y AUC 0.753 for env A on the research base/observed panel, "
   "which also requires >= 4 quarters of follow-up; this reproduction uses the production panel)")
pr("zero-event fallbacks at origins:")
for s in sorted(set(fb3)) or ["none"]:
    pr("  " + s)

# --- 4: verdict --------------------------------------------------------------------------------
S = T["separate"]
pr("\n" + "=" * 100)
pr("4. VERDICT LINES")
pr("=" * 100)
for t in YEARS:
    r = S.loc[str(t), "all ratio"]
    pr(f"  {t}: separate-anchor ratio {r:.2f}x -> within {BAND[0]}-{BAND[1]}x: {'yes' if BAND[0] <= r <= BAND[1] else 'no'} "
       f"(shared {T['shared'].loc[str(t), 'all ratio']:.2f}x)")
pr(f"  2022-24 total: separate {S.loc['2022-24', 'all ratio']:.2f}x vs shared {T['shared'].loc['2022-24', 'all ratio']:.2f}x")
pr(f"  pre-2021 cohort 2022-24: separate {S.loc['2022-24', 'pre-2021 ratio']:.2f}x "
   f"(shared {T['shared'].loc['2022-24', 'pre-2021 ratio']:.2f}x)")
pr(f"  2021+ cohort 2022-24: separate {S.loc['2022-24', '2021+ ratio']:.2f}x "
   f"(shared {T['shared'].loc['2022-24', '2021+ ratio']:.2f}x)")
pr(f"  AUC change (pooled origins): {a_sep - a_sh:+.4f}; 2021Q4-2024Q4 origins: {a_sep_p - a_sh_p:+.4f}")

OUT.parent.mkdir(exist_ok=True)
OUT.write_text("\n".join(lines) + "\n")
print("\n".join(lines))

"""Research export for the waste estimator: data/estimator_track.json.

Writes only data/estimator_track.json (and a log in research/outputs/). Production code and its
exports (model/pjmq, model/run.py, estimator_lookup.json, forecast.json, outlook_example.json) are
not touched; this is the only producer of estimator_track.json.

Contents
- IA odds (serial/legacy and TC1 projects in studies): production ridge spec re-fit on 2005Q1-2025Q4,
  intercepts re-anchored per track (research/ia_track_calibration.py) with the thin-anchor rule:
  fewer than 20 studies-stage IAs for the track in 2025 -> anchor on 2023-2025 -> still fewer than 20 ->
  shared shift on all 2025 rows. P(IA within 1/2/3 years) and the 80% timing range (p10-p90 of the IA
  quarter, conditional on IA within 5 years) per profile. Range multipliers = 1/q75 and 1/q25 of the
  track's per-origin calibration ratios (predicted / realized) in research/outputs/ia_track_calibration.txt,
  excluding origins with fewer than 20 realized IAs.
- Cost if it fails: quarters from now to withdrawal among projects that withdrew within 5 years
  (median and IQR by stage x technology), from research/outputs/waste_components_check.txt.
- Era withdrawal ranges and deadline-exposure history: same file.
- PJM Manual 14H deposit schedule (constants, as supplied; rev. 07 effective 2026-08-19).

Inputs (read-only): model/out/panel_pjm.parquet, the two research outputs above.
"""

import itertools
import json
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from pjmq import final_model, simulate  # noqa: E402
from pjmq.export_sim import COHORT_YEAR, TECH_TYPE, _bin_midpoints  # noqa: E402
from pjmq.features import AGE_BINS, TECH_GROUPS  # noqa: E402
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor  # noqa: E402
from pjmq.model import STAGES, outcome_index  # noqa: E402

warnings.filterwarnings("ignore")

PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
CALIB = ROOT / "research" / "outputs" / "ia_track_calibration.txt"
WASTE = ROOT / "research" / "outputs" / "waste_components_check.txt"
OUT_JSON = ROOT / "data" / "estimator_track.json"
LOG = ROOT / "research" / "outputs" / "export_estimator_track.txt"
DATA_Q = "2025Q4"
DATA_YEAR = 2025
H = 20
MIN_ANCHOR_IA = 20
MIN_ORIGIN_IA = 20
MODEL_TRACKS = ["serial/legacy", "TC1"]
TRACK_COHORTS = {"serial/legacy": ["<=2010", "2011-15", "2016-20"], "TC1": ["2016-20"]}
SERVICES = ["NRIS", "ERIS"]
MW_BINS = [("<50", 0, 50), ("50-199", 50, 200), ("200+", 200, np.inf)]
lines = []


def log(*a):
    lines.append(" ".join(str(x) for x in a))


# --- track rule (same as research/ia_by_track.py) ---------------------------------------------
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
first = P.groupby("project_key").agg(q_id=("q_id", "first"), q_year=("q_year", "first"))
P["track"] = P.project_key.map(pd.Series([track_of(q, y) for q, y in zip(first.q_id, first.q_year)],
                                         index=first.index))

# --- model and anchors ------------------------------------------------------------------------
fits = {st: fit_stage_ridge(P, st, ("2005Q1", DATA_Q), lam=final_model.LAM) for st in STAGES}


def solve(st, rows):
    return intercept_shift(linear_predictor(fits[st], rows), outcome_index(rows, st).to_numpy())[0]


def rows_in(st, years, track=None):
    r = P[(P.stage == st) & P.cal_year.isin(years)]
    return r if track is None else r[r.track == track]


shared = {st: solve(st, rows_in(st, [DATA_YEAR])) for st in STAGES}


def n_ia(years, track):
    return int((rows_in("studies", years, track).outcome_label == "ia").sum())


def shifts_for(years, track):
    return {st: (solve(st, rows_in(st, years, track)) if len(rows_in(st, years, track)) else shared[st])
            for st in STAGES}


anchors = {}
for tk in MODEL_TRACKS:
    one, three = [DATA_YEAR], list(range(DATA_YEAR - 2, DATA_YEAR + 1))
    if n_ia(one, tk) >= MIN_ANCHOR_IA:
        anchors[tk] = {"rule": "1-year", "window": "2025", "ias": n_ia(one, tk), "shifts": shifts_for(one, tk)}
    elif n_ia(three, tk) >= MIN_ANCHOR_IA:
        anchors[tk] = {"rule": "widened to 3 years", "window": "2023-2025", "ias": n_ia(three, tk),
                       "ias_1y": n_ia(one, tk), "shifts": shifts_for(three, tk)}
    else:
        anchors[tk] = {"rule": "shared shift", "window": "2025, all projects",
                       "ias": int((rows_in("studies", one).outcome_label == "ia").sum()),
                       "ias_1y": n_ia(one, tk), "ias_3y": n_ia(three, tk), "shifts": shared}
    log(f"anchor {tk}: {anchors[tk]['rule']} ({anchors[tk]['window']}), studies IAs {anchors[tk]['ias']}"
        + (f"; 1-year IAs {anchors[tk]['ias_1y']}" if "ias_1y" in anchors[tk] else ""))


# --- profile grid -----------------------------------------------------------------------------
projects = P.groupby("project_key").first()
median_mw = {b: float(projects.mw[(projects.mw >= lo) & (projects.mw < hi)].median()) for b, lo, hi in MW_BINS}
mid = _bin_midpoints(P)["studies"]
now = P[(P.cal_q == DATA_Q) & (P.stage == "studies")]
ahead = now.groupby("track")[["mw_ahead", "n_ahead"]].median()
grid = []
for tk in MODEL_TRACKS:
    for tech, (mwb, _, _), svc, coh, (age, _, _) in itertools.product(
            TECH_GROUPS, MW_BINS, SERVICES, TRACK_COHORTS[tk], AGE_BINS):
        grid.append({"track": tk, "tech": tech, "mw_bin": mwb, "service_type": svc, "cohort": coh,
                     "stage_age_bin": age, "type_clean": TECH_TYPE[tech], "service": svc,
                     "q_year": COHORT_YEAR[coh], "mw": median_mw[mwb],
                     "mw_ahead": float(ahead.loc[tk, "mw_ahead"]), "n_ahead": float(ahead.loc[tk, "n_ahead"]),
                     "stage": "studies", "quarters_in_stage": mid[age]})
G = pd.DataFrame(grid)


def ia_cum(profiles, sh):
    s = simulate.simulate(profiles[simulate.PROFILE_COLS].reset_index(drop=True), H, fits=fits, shifts=sh)
    return np.cumsum(s["p_ia"].to_numpy().reshape(len(profiles), H), axis=1)


def timing(cum):
    tot = cum[:, -1]
    q = {}
    for p, lab in [(0.1, "p10"), (0.5, "p50"), (0.9, "p90")]:
        q[lab] = np.where(tot > 1e-4, np.argmax(cum >= p * tot[:, None], axis=1) + 1, 0)
    return q


def qlabel(t):
    n = DATA_YEAR * 4 + 3 + int(t)
    return f"{n // 4}Q{n % 4 + 1}"


rows = []
for tk in MODEL_TRACKS:
    g = G[G.track == tk].reset_index(drop=True)
    cum = ia_cum(g, anchors[tk]["shifts"])
    # serial: the page shows a range from the 1-year anchor (low) to the widened anchor (high)
    cum_1y = ia_cum(g, shifts_for([DATA_YEAR], tk)) if anchors[tk]["rule"] != "1-year" else None
    tq = timing(cum)
    for i, r in g.iterrows():
        alt = ({"ia_1y_anchor1y": round(float(cum_1y[i, 3]), 4), "ia_2y_anchor1y": round(float(cum_1y[i, 7]), 4),
                "ia_3y_anchor1y": round(float(cum_1y[i, 11]), 4)} if cum_1y is not None else {})
        rows.append({k: r[k] for k in ["track", "tech", "mw_bin", "service_type", "cohort", "stage_age_bin"]}
                    | {"mw": round(r.mw, 1), "quarters_in_stage": int(r.quarters_in_stage),
                       "ia_1y": round(float(cum[i, 3]), 4), "ia_2y": round(float(cum[i, 7]), 4),
                       "ia_3y": round(float(cum[i, 11]), 4), "ia_5y": round(float(cum[i, 19]), 4), **alt,
                       "timing": ({"p10": qlabel(tq["p10"][i]), "p50": qlabel(tq["p50"][i]),
                                   "p90": qlabel(tq["p90"][i])} if cum[i, -1] > 1e-4 else None)})

# serial: 1-year anchor vs widened anchor (report only)
log("\nserial/legacy IA odds: 1-year anchor (2025 only) vs the anchor actually used")
ser_g = G[G.track == "serial/legacy"].reset_index(drop=True)
act = simulate.active_after(P, DATA_Q)
act = act[(act.track == "serial/legacy") & (act.stage == "studies")].reset_index(drop=True)
act_prof = simulate.profiles_from_rows(act)
cmp_rows = []
for lab, sh in [("1-year anchor (2025)", shifts_for([DATA_YEAR], "serial/legacy")),
                ("widened anchor (2023-2025)", shifts_for(list(range(2023, 2026)), "serial/legacy")),
                ("shared shift (2025, all)", shared)]:
    cg, ca = ia_cum(ser_g, sh), ia_cum(act_prof, sh)
    cmp_rows.append({"anchor": lab, "IA shift": round(float(sh["studies"][1]), 2),
                     "grid mean 1y": round(cg[:, 3].mean(), 4), "grid mean 2y": round(cg[:, 7].mean(), 4),
                     "grid mean 3y": round(cg[:, 11].mean(), 4),
                     f"active ({len(act)}) mean 1y": round(ca[:, 3].mean(), 4),
                     "active 2y": round(ca[:, 7].mean(), 4), "active 3y": round(ca[:, 11].mean(), 4)})
log(pd.DataFrame(cmp_rows).to_string(index=False))

# --- calibration range multipliers ------------------------------------------------------------
txt = CALIB.read_text().split("\n")
sec = tk = None
ratios = {}
for line in txt:
    m = re.match(r"--- IA within (\dy): origins", line)
    if m:
        sec = m.group(1)
        continue
    if line.startswith("1b. RELIABILITY"):
        break
    m = re.match(r"  (all|serial/legacy|TC1|TC2|unclassified)\s+pooled", line)
    if m:
        tk = m.group(1)
        continue
    m = re.match(r"\s+(\d{4}Q4)\s+(.*)", line)
    if m and sec and tk:
        f = m.group(2).split()
        ias, ratio_pt = int(float(f[1])), float(f[6])
        if ias >= MIN_ORIGIN_IA and not np.isnan(ratio_pt):
            ratios.setdefault((tk, sec), []).append((m.group(1), ratio_pt))
calib = {}
for tk in MODEL_TRACKS:
    calib[tk] = {}
    for h in ["1y", "2y", "3y"]:
        v = np.array([r for _, r in ratios[(tk, h)]])
        q25, q75 = np.percentile(v, [25, 75])
        calib[tk][h] = {"n_origins": len(v), "ratio_q25": round(float(q25), 3), "ratio_q75": round(float(q75), 3),
                        "lo_mult": round(float(1 / q75), 3), "hi_mult": round(float(1 / q25), 3)}
        log(f"calibration {tk} {h}: {len(v)} origins, ratio IQR {q25:.2f}-{q75:.2f} -> range x{1 / q75:.2f} to x{1 / q25:.2f}")

# --- cost if it fails, era ranges, deadline history -------------------------------------------
W = WASTE.read_text().split("\n")
fail = {}
for line in W:
    m = re.match(r"\s*(ia|studies)\s+(\S+)\s+(\d+)\s+(\d+)\s+([\d.]+) \[([\d.]+)-([\d.]+)\].*?(<30)?\s*$", line)
    if m and m.group(2) in TECH_GROUPS + ["ALL"]:
        fail[(m.group(1), m.group(2))] = {"n_proj": int(m.group(3)), "median": float(m.group(5)),
                                          "p25": float(m.group(6)), "p75": float(m.group(7)),
                                          "small": m.group(8) is not None}
fail_out = {}
for tech in TECH_GROUPS:
    c = fail[("studies", tech)]
    src = c if not c["small"] else fail[("studies", "ALL")]
    fail_out[tech] = {"median_q": src["median"], "p25_q": src["p25"], "p75_q": src["p75"],
                      "n_withdrawn": src["n_proj"], "source": "technology" if not c["small"] else "all studies"}
log("\ncost if it fails (studies):", json.dumps(fail_out))

era = {}
for line in W:
    m = re.match(r"\s+([135])y (\d{4}Q4)-(\d{4}Q4)\s+([\d.]+) ([\d.]+) \((\d{4}Q4)\) ([\d.]+) \((\d{4}Q4)\)", line)
    if m:
        era[f"{m.group(1)}y"] = {"origins": f"{m.group(2)}-{m.group(3)}", "mean": float(m.group(4)),
                                 "min": float(m.group(5)), "min_origin": m.group(6),
                                 "max": float(m.group(7)), "max_origin": m.group(8)}
era_avg = {}
for line in W:
    m = re.match(r"\s+(2005-10|2011-15|2016-20|2021-22)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+|NaN)", line)
    if m:
        era_avg[m.group(1)] = {"1y": float(m.group(2)), "3y": float(m.group(3)),
                               "5y": None if m.group(4) == "NaN" else float(m.group(4))}
dl = {}
for line in W:
    m = re.match(r"(TC1 2023Q3|TC2 2024Q4)\s+(TC1|TC2|other)\s+(\d+)\s+([\d.]+)", line)
    if m:
        dl[(m.group(1), m.group(2))] = {"n": int(m.group(3)), "share": float(m.group(4))}
log("era:", json.dumps(era), "\ndeadline:", {f"{k[0]}|{k[1]}": v for k, v in dl.items()})

# --- active queue by track (context) ----------------------------------------------------------
aq = simulate.active_after(P, DATA_Q)
queue = (aq.assign(gw=aq.mw / 1000).groupby(["track", "stage"]).agg(n=("project_key", "size"), gw=("gw", "sum"))
         .round(1).reset_index().to_dict("records"))

out = {
    "placeholder": False,
    "data_quarter": DATA_Q,
    "generated_by": "research/export_estimator_track.py",
    "track_rule": {
        "serial/legacy": "Queues before AE1 (single-letter queues, AA1-AD2, older IDs)",
        "TC1": "AE1, AE2, AF1, AF2, AG1 (expedited/fast-lane projects not separated: no list available)",
        "TC2": "AG2, AH1",
        "unclassified": "AH2 and later (AH2, AI1, AI2, AJ1); no track documented",
        "source": "PJM transition rules (FERC ER22-2110, Nov 2022), as recorded in research/pjm_quarterly/beta_generator.py",
    },
    "active_queue": queue,
    "model": {
        "fit": "Production ridge spec (lambda 3) re-fit on 2005Q1-2025Q4; intercepts re-anchored per track",
        "anchor_rule": f"Fewer than {MIN_ANCHOR_IA} IAs in the anchor year: widen to the last 3 years; still fewer: shared shift",
        "anchors": {tk: {k: v for k, v in a.items() if k != "shifts"} for tk, a in anchors.items()},
        "calibration": calib,
        "calibration_source": "research/outputs/ia_track_calibration.txt (origins with at least 20 realized IAs)",
        "timing_note": "80% range of the IA quarter, conditional on an IA within 5 years",
    },
    "rows": rows,
    "cost_if_fails": {
        "studies": fail_out,
        "note": "Quarters from now to withdrawal among in-studies projects that withdrew within 5 years "
                "(Q4 origins 2011-2020). Technology cells with fewer than 30 withdrawn projects use all studies projects.",
        "backtest": "Median within 0.8-1.25x of realized at 7 of 10 origins (in studies); shown as a range only",
    },
    "era": {"by_horizon": era, "era_averages": era_avg,
            "note": "Share of in-studies projects at each Q4 origin that withdrew within the horizon (descriptive)."},
    "deadline": {
        "history": [
            {"label": "TC1 group (AE1-AG1), 2023Q3 decision point", "share": dl[("TC1 2023Q3", "TC1")]["share"],
             "n": dl[("TC1 2023Q3", "TC1")]["n"]},
            {"label": "TC2 group (AG2/AH1), 2024Q4 application deadline", "share": dl[("TC2 2024Q4", "TC2")]["share"],
             "n": dl[("TC2 2024Q4", "TC2")]["n"]},
            {"label": "Neither transition cycle, 2023Q3", "share": dl[("TC1 2023Q3", "other")]["share"],
             "n": dl[("TC1 2023Q3", "other")]["n"]},
            {"label": "Neither transition cycle, 2024Q4", "share": dl[("TC2 2024Q4", "other")]["share"],
             "n": dl[("TC2 2024Q4", "other")]["n"]},
        ],
        "notes": ["Share of projects active at the start of the deadline quarter that withdrew in that quarter.",
                  "387 TC2-prefix records carry a 2025 queue date and were not active at 2024Q4, so they are outside the TC2 denominator."],
        "upcoming": {"TC2": "TC2 Phase II closed June 5, 2026; Decision Point II followed July 7. 278 of 607 projects "
                            "remain, now in Phase III. Next decision point projected January 2027; final agreements "
                            "expected 2027Q1. (Source: Modo Energy, PJM TC2 update, 2026.)"},
        "upcoming_note": "Cycle status is from a 2026 source; the queue data behind this page runs through 2025Q4.",
    },
    "manual_14h": {
        "source": "PJM Manual 14H rev. 07 (effective 2026-08-19), sections 2.5, 2.11, 6.2.1-6.2.3, Exhibits 8, 19, 20",
        "scope": "New cycle process only.",
        "study_deposit": [{"max_mw": 20, "usd": 75000}, {"max_mw": 50, "usd": 200000}, {"max_mw": 100, "usd": 250000},
                          {"max_mw": 250, "usd": 300000}, {"max_mw": 750, "usd": 350000}, {"max_mw": None, "usd": 400000}],
        "study_deposit_nonrefundable": 0.10,
        "rd1_per_mw": 4000,
        "phases": [
            {"key": "before_p1", "label": "Before Phase I", "rd1_at_risk": 0.0},
            {"key": "p1_dp1", "label": "Phase I through close of Decision Point I", "rd1_at_risk": 0.5},
            {"key": "after_dp1", "label": "After Decision Point I", "rd1_at_risk": 1.0},
            {"key": "after_dp2", "label": "After Decision Point II", "rd1_at_risk": 1.0},
        ],
    },
}
OUT_JSON.write_text(json.dumps(out, indent=1) + "\n")
log(f"\nwrote {OUT_JSON.relative_to(ROOT)}: {len(rows)} rows, {OUT_JSON.stat().st_size / 1e6:.2f} MB")
LOG.write_text("\n".join(lines) + "\n")
print("\n".join(lines))

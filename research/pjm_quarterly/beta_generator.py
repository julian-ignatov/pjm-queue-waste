"""SCRATCH quarterly forecast output generator (beta prototype). Not production.

Engine: production ridge competing-risks spec + production simulator (unchanged code), re-fit 2005Q1-2025Q4 on the
plausible IA-data variants (observed, lag, midpoint x base/re-dated legacy) for the sensitivity band.
Default environment: long-run trained intercepts. Scenarios: recent processing (2023Q3+ ex deadline quarters), 2015-19 baseline.
"""
import sys, os, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor
from pjmq.model import STAGES, outcome_index
from pjmq import final_model, simulate

AS_OF = pd.Period("2025Q4", freq="Q")
PLAUSIBLE = [("redated", "lag"), ("base", "observed"), ("base", "lag"), ("base", "mid"), ("redated", "observed"), ("redated", "mid")]
CENTRAL = ("redated", "lag")
DEADLINE_Q = {"2024Q4", "2025Q1"}
TECH_PEER = {"Solar": "Solar", "Battery": "Battery", "Gas": "Gas", "Wind": "Wind", "Solar+Battery": "Solar+Battery"}
WEAK_TECH = {"Gas": "IA timing for gas ranked poorly in validation (AUC ~0.52-0.56); level is calibrated but project-level ranking is weak.",
             "Solar+Battery": "Hybrid IA probabilities were over-predicted in validation (about 2x).",
             "Wind": "Wind IA probabilities were under-predicted in validation (10% predicted vs 17% observed at 3 years).",
             "Battery": "Storage IA probabilities rank well but add little skill over the average rate."}
SHOW_NEXTQ_WITHDRAW = False   # G7 (approved): no project-level withdrawal forecast
# Historical context (PJM 2011-2025, observed panel): annualized withdrawal rate by stage
BASE_RATE = {"studies": "about 18-21%", "ia": "about 14%"}
# G7 (approved): rules-based deadline-exposure registry. Groups follow the PJM transition rules
# (FERC ER22-2110, Nov 2022): AE1-AG1 -> Transition Cycle 1, AG2/AH1 -> Transition Cycle 2.
DEADLINE_HISTORY = "In past PJM decision points the affected group withdrew at 11% (TC1 deposit, 2023Q3) and 77% (TC2 application deadline, 2024Q4) in the deadline quarter, vs 2.9% (2023Q3) and 0.8% (2024Q4) for projects in neither transition cycle."
DEADLINES = {  # queue group -> upcoming documented decision points as of the data date (label estimates as such)
    "TC2": [("2026Q2-2026Q3 (estimated)", "Transition Cycle 2 Decision Point II: opens after Phase 2 (expected to end around June 2026) and runs 30 days; "
                                         "projects must meet DP II requirements or be terminated. Source: PJM IPS materials (Nov 2024; Mar 2026 summary).")],
}


def queue_group(q_id_prefix):
    if q_id_prefix in ("AE1", "AE2", "AF1", "AF2", "AG1"): return "TC1"
    if q_id_prefix in ("AG2", "AH1"): return "TC2"
    return None


def _cache():
    path = OUT / "beta_fits.pkl"
    if path.exists(): return pickle.load(open(path, "rb"))
    V = pickle.load(open(OUT / "variants10.pkl", "rb"))
    out = {}
    for k in PLAUSIBLE:
        P = V[k]["panel"]
        fits = {st: fit_stage_ridge(P, st, ("2005Q1", str(AS_OF)), lam=final_model.LAM) for st in STAGES}
        def sh(sel): return {st: intercept_shift(linear_predictor(f, r := sel(P[P.stage == st])), outcome_index(r, st).to_numpy())[0] for st, f in fits.items()}
        envs = {"long-run (default)": {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits},
                "recent processing": sh(lambda S: S[(S.cal_q >= "2023Q3") & ~S.cal_q.isin(DEADLINE_Q)]),
                "2015-19 baseline": sh(lambda S: S[S.cal_year.between(2015, 2019)]),
                "reference: 2025 anchor": sh(lambda S: S[S.cal_year == 2025])}
        last = P[P.cal_q == str(AS_OF)]
        out[k] = dict(fits=fits, envs=envs, panel=P[["project_key", "stage", "age_state", "outcome", "type_clean", "mw", "q_year", "cal_q"]],
                      pos_median=dict(mw_ahead=float(last.mw_ahead.median()), n_ahead=int(last.n_ahead.median())))
    pickle.dump(out, open(path, "wb"))
    return out


def _peer(panel, tech, mw, stage, age):
    """Historical peers: 2015-19 entrants of the same technology (x size if >=50 projects and >=15 IA events)."""
    S = panel[panel.stage == stage]
    first = S.groupby("project_key").head(1).set_index("project_key"); last = S.groupby("project_key").tail(1).set_index("project_key")
    pool = first[first.q_year.between(2015, 2019) & (first.type_clean == tech)] if stage == "studies" else first[first.type_clean == tech]
    band = pd.cut(pool.mw, [-1, 50, 150, 1e9], labels=["<=50 MW", "50-150 MW", ">150 MW"])
    my = pd.cut([mw], [-1, 50, 150, 1e9], labels=["<=50 MW", "50-150 MW", ">150 MW"])[0]
    target = 2 if stage == "studies" else 3
    cell, level = pool[band == my], f"{tech}, {my}"
    if len(cell) < 50 or (last.loc[cell.index, "outcome"] == target).sum() < 15:
        cell, level = pool, f"{tech} (all sizes)"
    if len(cell) < 50 or (last.loc[cell.index, "outcome"] == target).sum() < 15: return None
    d = last.loc[cell.index, "age_state"].to_numpy(); e = last.loc[cell.index, "outcome"].to_numpy()
    surv, ci = 1.0, 0.0
    for t in range(1, age + 1):
        at = (d >= t).sum()
        if at == 0: break
        ev = ((d == t) & (e == target)).sum(); ex = ((d == t) & (e > 0)).sum()
        ci += surv * ev / at; surv *= 1 - ex / at
    succ = d[e == target]
    return dict(level=level, n=len(cell), events=int((e == target).sum()), reached_by_age=ci, waited_longer_than=float((succ < age).mean()))


def forecast(region, technology, mw, queue_entry, stage="studies", ia_date=None, service="NRIS", location=None,
             mw_ahead=None, n_ahead=None, position_reliable=False, queue_id_prefix=None):
    if region != "PJM": raise ValueError("Only the PJM calibration exists in this beta.")
    C = _cache()
    entry_q = pd.Period(pd.Timestamp(queue_entry), freq="Q")
    start_q = pd.Period(pd.Timestamp(ia_date), freq="Q") + 1 if stage == "ia" else entry_q
    age = AS_OF.ordinal - start_q.ordinal + 1
    res = {"inputs": dict(region=region, technology=technology, mw=mw, queue_entry=str(entry_q), stage=stage, service=service, location=location,
                          quarters_in_stage=age, as_of=str(AS_OF), queue_group=queue_group(queue_id_prefix)), "variants": {}}
    for k, c in C.items():
        pm = c["pos_median"]
        prof = dict(type_clean=technology, service=service, q_year=min(entry_q.year, 2020), mw=float(mw),
                    mw_ahead=float(mw_ahead) if (mw_ahead is not None and position_reliable) else pm["mw_ahead"],
                    n_ahead=int(n_ahead) if (n_ahead is not None and position_reliable) else pm["n_ahead"],
                    stage=stage, quarters_in_stage=age)
        prof_asis = dict(prof, mw_ahead=float(mw_ahead) if mw_ahead is not None else pm["mw_ahead"], n_ahead=int(n_ahead) if n_ahead is not None else pm["n_ahead"])
        out = {}
        for en, sh in c["envs"].items():
            for tag, pf in [("main", prof), ("asis", prof_asis), ("neutral", dict(prof, mw_ahead=pm["mw_ahead"], n_ahead=pm["n_ahead"]))]:
                if tag != "main" and en != "long-run (default)": continue
                s = simulate.simulate(pd.DataFrame([pf]), 20, fits=c["fits"], shifts=sh)
                ci, cc = s.p_ia.cumsum().to_numpy(), s.p_cod.cumsum().to_numpy()
                o = dict(stay=float(s.p_in_studies.iloc[0] if stage == "studies" else s.p_ia_signed.iloc[0]), wd1=float(s.p_withdraw.iloc[0]),
                         ia1=float(s.p_ia.iloc[0]), cod1=float(s.p_cod.iloc[0]),
                         **{f"IA{y}": float(ci[4 * y - 1]) for y in (1, 2, 3)}, **{f"COD{y}": float(cc[4 * y - 1]) for y in (1, 2, 3)},
                         cod5=float(cc[19]), ia5=float(ci[19]))
                for lab, arr in [("ia", ci), ("cod", cc)]:
                    tot = arr[19]
                    o[f"{lab}_t"] = tuple(int(np.argmax(arr >= q * tot) + 1) for q in (0.1, 0.5, 0.9)) if tot > 1e-3 else None
                out[(en, tag)] = o
        res["variants"][k] = dict(out=out, peer=_peer(c["panel"], technology, mw, stage, age))
    return res


def _band(res, en, key, tag="main"):
    v = [res["variants"][k]["out"][(en, tag)][key] for k in PLAUSIBLE]
    return res["variants"][CENTRAL]["out"][(en, tag)][key], min(v), max(v)


def _pct(c, lo, hi, cap=0.40):
    f = lambda x: f"{x * 100:.0f}%"
    if c >= cap: return f"{cap * 100:.0f}%+ (display cap; high probabilities were over-confident in validation)"
    return f"{f(c)} ({f(lo)}-{f(hi)})"


def _coarse(p):
    return "under 5%" if p < .05 else "5-15%" if p < .15 else "15-30%" if p < .30 else "30%+"


def _years(t):
    lo, mid, hi = t
    q = lambda k: str(AS_OF + k)
    yrs = lambda k: f"{k / 4:.2f}".rstrip("0").rstrip(".")
    return (f"between {q(lo)} and {q(hi)} (80% range, about {yrs(lo)}-{yrs(hi)} years); "
            f"central quarter around {q(mid)}")


def render(res):
    i = res["inputs"]; en = "long-run (default)"; st = i["stage"]
    L = [f"PROJECT OUTLOOK - {i['technology']}, {i['mw']:.0f} MW, {i['service']}, {i['region']}" + (f", {i['location']}" if i["location"] else ""),
         f"Stage: {'in studies' if st == 'studies' else 'IA signed'}, {i['quarters_in_stage']} quarters in stage (as of {i['as_of']}). "
         f"Default environment: long-run PJM processing. Ranges show IA-date data sensitivity, not statistical confidence.", "",
         "CURRENT QUARTER"]
    ia1 = _band(res, en, "ia1") if st == "studies" else (0.0, 0.0, 0.0); cod1 = _band(res, en, "cod1")
    if st == "studies": L.append(f"  Reach IA: {ia1[0] * 100:.0f}% ({ia1[1] * 100:.0f}-{ia1[2] * 100:.0f}%)")
    L.append(f"  Reach operation: {_coarse(cod1[0])}")
    L.append(f"  No IA or operation this quarter: {(1 - ia1[0] - cod1[0]) * 100:.0f}%")
    if SHOW_NEXTQ_WITHDRAW: wd = _band(res, en, "wd1"); L.append(f"  Withdraw: {wd[0] * 100:.0f}% ({wd[1] * 100:.0f}-{wd[2] * 100:.0f}%)")
    else: L.append(f"  Withdrawal: not forecast for individual projects. Context: {BASE_RATE[st]} of PJM projects at this stage withdraw "
                   f"in a typical year (2011-2025); administrative deadlines can raise this sharply.")
    L += ["", "1-3 YEAR OUTLOOK"]
    if st == "studies":
        for y in (1, 2, 3): L.append(f"  P(IA) within {y} year{'s' if y > 1 else ''}: {_pct(*_band(res, en, f'IA{y}'))}")
    for y in (1, 2, 3): L.append(f"  P(operation) within {y} year{'s' if y > 1 else ''}: {_coarse(_band(res, en, f'COD{y}')[0])}")
    L += ["", "EXPECTED TIMING"]
    c = res["variants"][CENTRAL]["out"][(en, "main")]
    if st == "studies" and c["ia_t"]: L.append(f"  IA, if it signs within 5 years: {_years(c['ia_t'])}")
    if c["cod_t"] and c["cod5"] >= 0.10: L.append(f"  Operation, if reached within 5 years: {_years(c['cod_t'])}")
    else: L.append("  Operation timing: not shown (insufficient support: under 10% chance of operation within 5 years)")
    L += ["", "HISTORICAL COMPARISON"]
    pr = [res["variants"][k]["peer"] for k in PLAUSIBLE]
    if i["quarters_in_stage"] < 4 or any(p is None for p in pr): L.append("  Not shown (project under 4 quarters in stage, or peer group below 50 projects / 15 events).")
    else:
        p0 = res["variants"][CENTRAL]["peer"]; rb = [p["reached_by_age"] for p in pr]; wl = [p["waited_longer_than"] for p in pr]
        ev = "an IA" if st == "studies" else "operation"
        era = "2015-19 entrants" if st == "studies" else "historical IA signers"
        L.append(f"  Peers: {era}, {p0['level']} ({p0['n']} projects). By {i['quarters_in_stage']} quarters, {p0['reached_by_age'] * 100:.0f}% "
                 f"({min(rb) * 100:.0f}-{max(rb) * 100:.0f}%) of comparable projects had reached {ev}.")
        L.append(f"  Among peers that eventually reached {ev}, this project has already waited longer than about {p0['waited_longer_than'] * 100:.0f}% "
                 f"({min(wl) * 100:.0f}-{max(wl) * 100:.0f}%) of them.")
    L += ["", "SCENARIO COMPARISON (P(IA) within 3 years)" if st == "studies" else "SCENARIO COMPARISON (P(operation) within 3 years)"]
    key = "IA3" if st == "studies" else "COD3"
    for e in ["long-run (default)", "recent processing", "2015-19 baseline"]:
        b = _band(res, e, key); L.append(f"  {e:22s} {_pct(*b) if st == 'studies' else _coarse(b[0])}")
    L += ["", "CONFIDENCE FLAGS"]
    flags = []
    if st == "studies":
        b = _band(res, en, "IA3")
        if b[2] - b[1] > 0.10 or (b[1] > 0 and b[2] / b[1] > 1.5): flags.append(f"IA-date sensitivity: the 3-year IA probability ranges {b[1] * 100:.0f}-{b[2] * 100:.0f}% across plausible IA-date constructions.")
        a = _band(res, en, "IA3", "asis")[0]; n = _band(res, en, "IA3", "neutral")[0]
        if abs(a - n) > 0.05 or (max(a, n) > 0.01 and abs(a - n) / max(min(a, n), 1e-3) > 0.25):
            flags.append(f"Queue-position sensitivity: with the reported queue position the 3-year IA probability would be {a * 100:.0f}% vs {n * 100:.0f}% at a neutral position. "
                         f"Queue position is not yet a verified driver (pending review).")
    g = i.get("queue_group")
    if g in DEADLINES:
        for when, what in DEADLINES[g]:
            flags.append(f"DEADLINE EXPOSURE ({g}): {when}. {what} {DEADLINE_HISTORY} The size of any future wave cannot be forecast from past events.")
    elif g is None and i["stage"] == "studies":
        flags.append("Deadline exposure: unknown (queue group not provided). Projects facing a documented PJM decision point have seen much higher withdrawal in that quarter.")
    if i["technology"] in WEAK_TECH: flags.append("Technology: " + WEAK_TECH[i["technology"]])
    if _band(res, en, "COD3")[0] < 0.05: flags.append("Operation: weak support (under 5% within 3 years); shown coarsely only.")
    flags.append("Calibration: PJM-specific; not transferable to other regions without re-estimation.")
    L += [f"  - {f}" for f in flags]
    L += ["", "NOT SHOWN IN THIS BETA: multi-year withdrawal probability, 5-year forecasts, probability still unresolved, incremental delay, value impact."]
    return "\n".join(L)


if __name__ == "__main__":
    _cache(); print("fits cached")

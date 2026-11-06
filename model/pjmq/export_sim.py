"""Write estimator_lookup.json and forecast.json from the simulator."""

import itertools
import json

import numpy as np
import pandas as pd

from pjmq import export, paths, simulate
from pjmq.features import AGE_BINS, COHORTS, TECH_GROUPS, cohort, tech_group
from pjmq.final_model import reanchored
from pjmq.model import STAGES, TEST, stage_rows

HORIZON = 40
Q_5Y = 20
MAX_BYTES = 2_000_000

# A raw LBNL type that maps to each model technology group.
TECH_TYPE = {"Solar": "Solar", "Wind": "Wind", "Storage": "Battery", "Hybrid": "Solar+Battery",
             "Gas/fossil": "Gas", "Other": "Other"}
COHORT_YEAR = {"<=2010": 2005.0, "2011-15": 2013.0, "2016-20": 2018.0, "2021+": 2022.0}
SCORED_AS = {"2021+": "2016-20"}
SERVICES = ["ERIS", "NRIS"]
STAGE_NAME = {"in_studies": "studies", "ia_signed": "ia"}
STAGE_TEXT = {"in_studies": "in studies", "ia_signed": "after an IA"}
LONG_AGE_LOWS = 9          # "Long time in current stage" only from the 9-12 bin up
AGE_FLAG_OR = 2.0
OTHER_FLAG_OR = 1.25
PACES = {"today": "anchored on 2025", "hist": "no anchoring"}


# --- estimator --------------------------------------------------------------------------------

def _bin_midpoints(panel):
    """{stage: {bin: quarters}}: floored midpoints, and the observed median for the open bin."""
    out = {}
    for stage in STAGES:
        rows = panel[panel["stage"] == stage]
        points = {}
        for label, lo, hi in AGE_BINS:
            if hi >= 10**6:
                points[label] = int(rows.loc[rows["age_state"] >= lo, "age_state"].median())
            else:
                points[label] = (lo + hi) // 2
        out[stage] = points
    return out


def _grid(panel):
    """One row per grid profile, with the frozen covariates for each."""
    projects = panel.groupby("project_key").first()
    mw = projects["mw"]
    median_mw = {b: float(mw[(mw >= lo) & (mw < hi)].median())
                 for b, lo, hi in [("<50", 0, 50), ("50-199", 50, 200), ("200+", 200, np.inf)]}
    panel_cohort = cohort(panel["q_year"])
    ahead = panel.groupby(panel_cohort)[["mw_ahead", "n_ahead"]].median()
    signed = panel[panel["outcome"] == 2]
    prior = signed.groupby(cohort(signed["q_year"]))["age_total"].median()
    midpoint = _bin_midpoints(panel)

    rows = []
    bins = [b[0] for b in AGE_BINS]
    for tech, mw_bin, service, coh, stage, age in itertools.product(
            TECH_GROUPS, median_mw, SERVICES, COHORTS, STAGE_NAME, bins):
        model_stage = STAGE_NAME[stage]
        rows.append({
            "tech": tech, "mw_bin": mw_bin, "service_type": service, "cohort": coh,
            "stage": stage, "stage_age_bin": age, "mw": median_mw[mw_bin],
            "type_clean": TECH_TYPE[tech], "service": service, "q_year": COHORT_YEAR[coh],
            "mw_ahead": float(ahead.loc[coh, "mw_ahead"]), "n_ahead": float(ahead.loc[coh, "n_ahead"]),
            "quarters_in_stage": midpoint[model_stage][age],
            "prior_studies_quarters": float(prior[coh]) if stage == "ia_signed" else 0.0,
            "model_stage": model_stage,
        })
    return pd.DataFrame(rows)


def _flag_lookup(drivers):
    return {(r["stage"], r["factor"], r["level"]): r for r in drivers["rows"]
            if r["source"] == "model"}


def _risk_flags(row, lookup):
    stage_label = export.STAGE_LABEL[row["model_stage"]]
    flags = []
    age = lookup.get((stage_label, "Quarters in current stage", row["stage_age_bin"]))
    if age and age["withdraw_odds_ratio"] > AGE_FLAG_OR:
        low = next(lo for label, lo, _ in AGE_BINS if label == row["stage_age_bin"])
        odds = age["withdraw_odds_ratio"]
        if low >= LONG_AGE_LOWS:
            flags.append(f"Long time in current stage, the strongest withdrawal signal "
                         f"({odds:.2f}× the odds of a first-quarter project).")
        else:
            flags.append(f"At {row['stage_age_bin']} quarters {STAGE_TEXT[row['stage']]}, withdrawal "
                         f"odds run {odds:.2f}× those of a first-quarter project.")
    others = [("Technology", row["tech"], row["tech"]),
              ("Service type", row["service_type"], f"{row['service_type']} service"),
              ("Entry cohort", SCORED_AS.get(row["cohort"], row["cohort"]), None)]
    for factor, level, name in others:
        r = lookup.get((stage_label, factor, level))
        if r and r["withdraw_odds_ratio"] >= OTHER_FLAG_OR and r["ci_lo"] > 1:
            subject = name or f"Entering in {level}"
            flags.append(f"{subject} is associated with {r['withdraw_odds_ratio']:.2f}× the "
                         f"quarterly odds of withdrawing compared with {r['reference']}.")
    return flags


def _pace_fields(grid, sim, suffix, years):
    """Row fields for one pace, one list of dicts in grid order."""
    n = len(grid)
    wide = {c: sim[c].to_numpy().reshape(n, HORIZON)
            for c in ["p_withdraw", "p_cod", "p_waiting", "p_withdraw_ia", "study_q_withdraw"]}
    t = np.arange(1, HORIZON + 1)
    current = (grid["prior_studies_quarters"] + grid["quarters_in_stage"] - 1).to_numpy()
    quarters_lost = (wide["p_withdraw"] * (current[:, None] + t)).sum(axis=1)
    cum_w, cum_c = wide["p_withdraw"].cumsum(axis=1), wide["p_cod"].cumsum(axis=1)
    out = []
    for i in range(n):
        out.append({
            f"p_cod_5y_{suffix}": round(float(cum_c[i, Q_5Y - 1]), 3),
            f"p_withdraw_5y_{suffix}": round(float(cum_w[i, Q_5Y - 1]), 3),
            f"p_waiting_5y_{suffix}": round(float(wide["p_waiting"][i, Q_5Y - 1]), 3),
            f"cum_by_year_{suffix}": [{"year": y, "p_cod": round(float(cum_c[i, 4 * y - 1]), 3),
                                       "p_withdraw": round(float(cum_w[i, 4 * y - 1]), 3)}
                                      for y in years],
            f"exp_quarters_lost_{suffix}": round(float(quarters_lost[i]), 1),
            f"exp_mw_years_wasted_{suffix}": round(float(grid["mw"].iloc[i] * quarters_lost[i] / 4), 1),
            f"exp_study_quarters_{suffix}": round(float(wide["study_q_withdraw"][i].sum()), 1),
            f"p_withdraw_after_ia_{suffix}": round(float(wide["p_withdraw_ia"][i].sum()), 3),
        })
    return out


def _estimator_payload(grid, sims, flags, years):
    pace_rows = {s: _pace_fields(grid, sims[s], s, years) for s in PACES}
    rows = []
    for i, g in enumerate(grid.itertuples()):
        row = {"tech": g.tech, "mw_bin": g.mw_bin, "mw": g.mw, "service_type": g.service_type,
               "cohort": g.cohort, "stage": g.stage, "stage_age_bin": g.stage_age_bin,
               "quarters_in_stage": int(g.quarters_in_stage),
               "prior_studies_quarters": g.prior_studies_quarters}
        # Flags appear only where they apply, to keep the file near 2 MB.
        if g.cohort in SCORED_AS:
            row["scored_as_cohort"] = SCORED_AS[g.cohort]
        if g.stage == "ia_signed":
            row["prior_studies_is_cohort_median"] = True
        for s in PACES:
            row.update(pace_rows[s][i])
        row["risk_flags"] = flags[i]
        row["exp_dollars_lo"] = None
        row["exp_dollars_hi"] = None
        rows.append(row)
    return {
        "placeholder": False,
        "horizon_quarters": HORIZON,
        "cum_years": list(years),
        "notes": [
            "Today's pace uses intercepts anchored on 2025; historical pace uses the model's "
            "trained intercepts with no anchoring.",
            "The model trained on 2005-2020. Entrants from 2021 on are scored as the 2016-20 cohort.",
            "Each row uses the median MW of its bin, the median MW and projects ahead for its "
            "cohort, and a midpoint for its bin of quarters in stage.",
            "IA-signed rows assume the cohort-median quarters in studies before signing.",
            "Quarters lost, MW-years, study quarters and withdrawal after an IA are weighted by the "
            "chance of withdrawing over 40 quarters; they aren't conditional on withdrawal.",
        ],
        "rows": rows,
    }


def export_estimator(panel, fits, drivers):
    grid = _grid(panel)
    profiles = grid.assign(stage=grid["model_stage"])
    sims = {"today": simulate.simulate(profiles, HORIZON, fits=fits,
                                       shifts=simulate.anchored_shifts(fits, panel)),
            "hist": simulate.simulate(profiles, HORIZON, fits=fits, shifts=simulate.zero_shifts())}
    lookup = _flag_lookup(drivers)
    flags = [_risk_flags(row, lookup) for row in grid.to_dict("records")]
    payload = _estimator_payload(grid, sims, flags, [1, 2, 3, 4, 5])
    if len(_dumps(payload)) > MAX_BYTES:
        payload = _estimator_payload(grid, sims, flags, [1, 3, 5])
    return payload


# --- forecast ---------------------------------------------------------------------------------

METRICS = {"ia": "ias", "withdraw": "withdrawals", "cod": "cods"}
FORECAST_NOTES = [
    "No new arrivals: the forecast follows only the projects active at the end of 2025Q4.",
    "Over 2021–25 backtests, the model ran high in years 1–2 and under-predicted IAs for the "
    "existing queue in years 3–5. Treat beyond ~2 years as directional.",
    "The shaded band is the range of past forecast error, not a confidence interval: the forecast "
    "divided by the largest and smallest yearly predicted ÷ actual ratios for 2021–25.",
    "Deadline wave is a stress case. The baseline already reflects the 2024–25 withdrawal spike "
    "through the 2025 anchor.",
]


def one_step_ratios(fits, panel):
    """Yearly predicted ÷ actual per outcome, one-step re-anchored, both stages, 2021-25."""
    parts = []
    for stage, fit in fits.items():
        rows = stage_rows(panel, stage, TEST)
        P = reanchored(fit, panel, stage, rows)
        names = STAGES[stage]["names"]
        for k, name in enumerate(names):
            if name == "stay":
                continue
            parts.append(pd.DataFrame({"year": rows["cal_year"].to_numpy(), "outcome": name,
                                       "pred": P[:, k],
                                       "actual": (rows["outcome"] == STAGES[stage]["codes"][k]).to_numpy(float)}))
    t = pd.concat(parts).groupby(["outcome", "year"])[["pred", "actual"]].sum()
    t["ratio"] = t["pred"] / t["actual"]
    return t.reset_index()


def _history(panel):
    out = []
    for quarter, g in panel[panel["cal_q"] >= TEST[0]].groupby("cal_q"):
        row = {"quarter": quarter, "actual": True}
        for outcome, code in simulate.OUTCOME_CODE.items():
            hit = g["outcome"] == code
            row[METRICS[outcome]] = int(hit.sum())
            row[f"{METRICS[outcome]}_gw"] = round(float(g.loc[hit, "mw"].sum()) / 1000, 2)
        out.append(row)
    return out


def _series(sim, mw, quarters, band):
    """Forecast rows summed across projects, with lo/hi from the error range."""
    per = sim.assign(mw=np.repeat(mw, len(quarters)))
    rows = []
    for i, quarter in enumerate(quarters):
        g = per[per["t"] == i + 1]
        row = {"quarter": quarter, "actual": False}
        for outcome, metric in METRICS.items():
            count = float(g[f"p_{outcome}"].sum())
            gw = float((g[f"p_{outcome}"] * g["mw"]).sum()) / 1000
            lo, hi = band[outcome]["lo_mult"], band[outcome]["hi_mult"]
            row.update({metric: round(count, 1), f"{metric}_lo": round(count * lo, 1),
                        f"{metric}_hi": round(count * hi, 1), f"{metric}_gw": round(gw, 2),
                        f"{metric}_gw_lo": round(gw * lo, 2), f"{metric}_gw_hi": round(gw * hi, 2)})
        rows.append(row)
    return rows


def export_forecast(panel, fits):
    ratios = one_step_ratios(fits, panel)
    band = {}
    for outcome, g in ratios.groupby("outcome"):
        band[outcome] = {"ratio_min": round(float(g["ratio"].min()), 3),
                         "ratio_max": round(float(g["ratio"].max()), 3),
                         "lo_mult": round(float(1 / g["ratio"].max()), 3),
                         "hi_mult": round(float(1 / g["ratio"].min()), 3)}
    wd_2024 = ratios[(ratios["outcome"] == "withdraw") & (ratios["year"] == 2024)].iloc[0]
    odds_mult = float(wd_2024["actual"] / wd_2024["pred"])

    active = simulate.active_after(panel, "2025Q4")
    profiles = simulate.profiles_from_rows(active)
    quarters = [str(q) for q in pd.period_range("2026Q1", "2027Q4", freq="Q")]
    shifts = simulate.anchored_shifts(fits, panel)
    mw = profiles["mw"].to_numpy()
    base = simulate.simulate(profiles, len(quarters), fits=fits, shifts=shifts)
    scenarios = {}
    for i, quarter in enumerate(quarters):
        mult = np.ones(len(quarters))
        mult[i] = odds_mult
        sim = simulate.simulate(profiles, len(quarters), fits=fits, shifts=shifts, withdraw_odds_mult=mult)
        scenarios[quarter] = _series(sim, mw, quarters, band)
    return {
        "placeholder": False,
        "n_active": len(active),
        "active_by_stage": active["stage"].map(export.STAGE_LABEL).value_counts().to_dict(),
        "band_label": "range of past forecast error",
        "band": band,
        "notes": FORECAST_NOTES,
        "rows": _history(panel) + _series(base, mw, quarters, band),
        "deadline_wave": {"label": "Deadline wave (stress case)",
                          "withdraw_odds_multiplier": round(odds_mult, 3),
                          "series_by_shock_quarter": scenarios},
    }


# --- write ------------------------------------------------------------------------------------

def _dumps(payload):
    return json.dumps(payload, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def write_all(panel, projects, fits, drivers):
    estimator = export_estimator(panel, fits, drivers)
    forecast = export_forecast(panel, fits)
    (paths.DATA / "estimator_lookup.json").write_text(_dumps(estimator) + "\n")
    (paths.DATA / "forecast.json").write_text(json.dumps(forecast, indent=2, allow_nan=False,
                                                         ensure_ascii=False) + "\n")
    return estimator, forecast


def _profile_print(rows, **key):
    row = next(r for r in rows if all(r[k] == v for k, v in key.items()))
    print(f"\n{row['tech']}, {row['mw_bin']} (median {row['mw']:.0f} MW), {row['service_type']}, "
          f"{row['cohort']}, {row['stage']}, {row['stage_age_bin']} quarters "
          f"(simulated from quarter {row['quarters_in_stage']}, "
          f"{row['prior_studies_quarters']:.0f} prior studies quarters)")
    for s in PACES:
        print(f"  {s}: COD {row[f'p_cod_5y_{s}']:.1%}  withdraw {row[f'p_withdraw_5y_{s}']:.1%}  "
              f"waiting {row[f'p_waiting_5y_{s}']:.1%} | quarters lost {row[f'exp_quarters_lost_{s}']} | "
              f"MW-years {row[f'exp_mw_years_wasted_{s}']} | study quarters {row[f'exp_study_quarters_{s}']} | "
              f"withdraw after IA {row[f'p_withdraw_after_ia_{s}']:.1%}")
    print(f"  flags: {row['risk_flags']}")


def print_summary(estimator, forecast):
    size = len(_dumps(estimator))
    print(f"\nESTIMATOR: {len(estimator['rows']):,} rows, {size / 1e6:.2f} MB, years {estimator['cum_years']}")
    _profile_print(estimator["rows"], tech="Solar", mw_bin="50-199", service_type="NRIS",
                   cohort="2016-20", stage="in_studies", stage_age_bin="3-4")
    _profile_print(estimator["rows"], tech="Gas/fossil", mw_bin="200+", service_type="NRIS",
                   cohort="2016-20", stage="ia_signed", stage_age_bin="13-20")
    print(f"\nFORECAST: {forecast['n_active']:,} active {forecast['active_by_stage']}")
    print("band:", forecast["band"])
    print("deadline wave odds multiplier:", forecast["deadline_wave"]["withdraw_odds_multiplier"])
    rows = [r for r in forecast["rows"] if not r["actual"]]
    t = pd.DataFrame(rows)
    cols = [c for m in METRICS.values() for c in (m, f"{m}_gw")]
    print(t[["quarter"] + cols].to_string(index=False))
    print("total  ", t[cols].sum().round(1).to_dict())
    for m in METRICS.values():
        print(f"  {m}: {t[m].sum():.0f} ({t[f'{m}_lo'].sum():.0f}-{t[f'{m}_hi'].sum():.0f}), "
              f"{t[f'{m}_gw'].sum():.1f} GW ({t[f'{m}_gw_lo'].sum():.1f}-{t[f'{m}_gw_hi'].sum():.1f})")
    a = pd.DataFrame(forecast["deadline_wave"]["series_by_shock_quarter"]["2026Q1"])
    print(f"stress, shock in 2026Q1: withdrawals total {a['withdrawals'].sum():.0f}, "
          f"first quarter {a['withdrawals'].iloc[0]:.0f}")

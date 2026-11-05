"""Write realized_waste.json and drivers.json to data/ from the panel and final model.

estimator_lookup.json and forecast.json are not written here; they stay placeholder
until the simulator exists.
"""

import json

import numpy as np
import pandas as pd

from pjmq import final_model, paths
from pjmq.features import COHORTS, GROUP_LEVELS, TECH_GROUPS, cohort, tech_group
from pjmq.fitting import group_values
from pjmq.model import stage_rows

DAYS_PER_YEAR = 365.25
STAGE_LABEL = {"studies": "In studies", "ia": "IA signed"}
STAGE_PHRASE = {"studies": "In studies", "ia": "After an IA"}
MW_BINS = ["<50", "50-199", "200+"]     # same labels as estimator_lookup.json


def _gw(mw):
    return round(float(mw) / 1000, 2)


def _kept(projects):
    return projects[projects["drop_reason"].isna()].set_index("project_key")


def withdrawn_table(panel, projects):
    """One row per withdrawn project: the per-project measures everything else sums."""
    wd = _kept(projects)
    wd = wd[wd["final_event"] == "withdrawn"].copy()
    last = panel.groupby("project_key").tail(1).set_index("project_key")
    studies = panel[panel["stage"] == "studies"].groupby("project_key").size()
    # One project has a withdrawal date 5 days before its queue date, in the same quarter.
    days = (wd["exit_date"] - wd["q_date"]).dt.days.clip(lower=0)
    out = pd.DataFrame({
        "mw": wd["mw_1"],
        "time_lost_years": days / DAYS_PER_YEAR,
        "study_quarters": studies.reindex(wd.index, fill_value=0),
        "withdrew_after_ia": last.loc[wd.index, "stage"] == "ia",
        "withdrawal_year": wd["exit_date"].dt.year,
        "cohort": cohort(wd["q_year"]),
        "tech": tech_group(wd["type_clean"]),
        "ia_executed": wd["IA_phase_clean"] == "IA Executed",
    })
    out["mw_years"] = out["mw"] * out["time_lost_years"]
    return out


def _breakdown(wd, key, label, order=None):
    g = wd.groupby(key, sort=True)
    t = pd.DataFrame({"n": g.size(), "withdrawn_mw": g["mw"].sum(), "mw_years": g["mw_years"].sum(),
                      "study_quarters": g["study_quarters"].sum()})
    if order is not None:
        t = t.reindex([o for o in order if o in t.index])
    return [{label: k if isinstance(k, str) else int(k), "n": int(r["n"]),
             "withdrawn_gw": _gw(r["withdrawn_mw"]), "gw_years": _gw(r["mw_years"]),
             "study_quarters": int(r["study_quarters"])} for k, r in t.iterrows()]


def export_realized_waste(panel, projects):
    kept = _kept(projects)
    wd = withdrawn_table(panel, projects)
    after = wd[wd["withdrew_after_ia"]]
    undated = wd[wd["ia_executed"] & ~wd["withdrew_after_ia"]]

    stage = wd.assign(stage=np.where(wd["withdrew_after_ia"], "After IA", "In studies"))
    by_year = _breakdown(wd, "withdrawal_year", "year")
    split = stage.groupby(["withdrawal_year", "stage"])["mw"].sum().unstack(fill_value=0)
    for row in by_year:
        row["in_studies_gw"] = _gw(split.loc[row["year"]].get("In studies", 0))
        row["after_ia_gw"] = _gw(split.loc[row["year"]].get("After IA", 0))

    return {
        "placeholder": False,
        "n_withdrawn": len(wd),
        "total_withdrawn_gw": _gw(wd["mw"].sum()),
        "total_built_gw": _gw(kept.loc[kept["final_event"] == "cod", "mw_1"].sum()),
        "gw_years_wasted": _gw(wd["mw_years"].sum()),
        "median_years_to_withdrawal": round(float(wd["time_lost_years"].median()), 2),
        "study_quarters_wasted": int(wd["study_quarters"].sum()),
        "n_withdrew_after_ia": len(after),
        "gw_withdrew_after_ia": _gw(after["mw"].sum()),
        # LBNL marks these IA Executed, but no usable IA date places them in the IA state,
        # so they count as withdrawing from studies. n_withdrew_after_ia is a lower bound.
        "n_ia_executed_without_usable_date": len(undated),
        "gw_ia_executed_without_usable_date": _gw(undated["mw"].sum()),
        "dollars_forfeited_est": None,
        "by_cohort": _breakdown(wd, "cohort", "cohort", COHORTS),
        "by_tech": _breakdown(wd, "tech", "tech", TECH_GROUPS),
        "by_stage_at_withdrawal": _breakdown(stage, "stage", "stage", ["In studies", "After IA"]),
        "by_withdrawal_year": by_year,
    }


# --- drivers: model ---------------------------------------------------------------------------

GROUP_FACTOR = {"age": "Quarters in current stage", "tech": "Technology",
                "svc": "Service type", "cohort": "Entry cohort"}
NUMERIC = {
    "log_mw_100": ("Project size", "Each doubling of MW", np.log(2),
                   "each doubling of project size is"),
    "log1p_gw_ahead": ("MW ahead in queue", "Each doubling of GW ahead", np.log(2),
                       "each doubling of GW ahead in the queue is"),
    "count_ahead_100": ("Projects ahead in queue", "Each +100 projects", 1.0,
                        "each additional 100 projects ahead in the queue is"),
}


def _level_subject(group, level, ref):
    if group == "tech":
        return f"{level} projects are", ref
    if group == "svc":
        return f"{level} projects are", ref
    if group == "age":
        unit = "quarter" if ref == "1" else "quarters"
        return f"being {level} quarters into the stage is", f"{ref} {unit}"
    return f"entering in {level} is", f"entering in {ref}"


def _sentence(stage, subject, odds, ref=None):
    tail = f" compared with {ref}" if ref else ""
    return (f"{STAGE_PHRASE[stage]}, {subject} associated with {odds:.2f}× the quarterly odds of "
            f"withdrawing{tail}, holding the other factors fixed.")


def _model_row(stage, factor, level, ref, log_or, se, plain, n_rows, n_wd):
    return {"source": "model", "stage": STAGE_LABEL[stage], "factor": factor, "level": level,
            "reference": ref,
            "withdraw_odds_ratio": round(float(np.exp(log_or)), 3),
            "ci_lo": round(float(np.exp(log_or - 1.96 * se)), 3),
            "ci_hi": round(float(np.exp(log_or + 1.96 * se)), 3),
            "withdraw_share": None, "n": n_rows, "n_withdrawn": n_wd,
            "effect_size": round(abs(float(log_or)), 4),
            "plain_language": plain, "suggestion": ""}


def model_rows(fits, panel):
    """Odds ratios from each stage's withdrawal equation (withdraw vs stay)."""
    out = []
    for stage, fit in fits.items():
        cov, cols = final_model.coef_covariance(fit, panel)
        assert fit["params"].columns[0] == "withdraw"
        p = len(cols)
        cov = cov[:p, :p]            # the withdrawal equation comes first
        beta = fit["params"].loc[cols, "withdraw"].to_numpy()
        ix = {c: i for i, c in enumerate(cols)}
        train = stage_rows(panel, stage, fit["period"])
        values = group_values(train)
        hit = train["outcome"] == 1

        for group, levels in GROUP_LEVELS.items():
            merged = fit["collapse"].get(group, {})
            remaining = [lv for lv in levels if lv not in merged]
            v = values[group].replace(merged)
            ref = remaining[0]
            for level in remaining[1:]:
                c = np.zeros(p)
                c[ix[f"{group}_{level}"]], c[ix[f"{group}_{ref}"]] = 1, -1
                log_or, se = c @ beta, float(np.sqrt(c @ cov @ c))
                subject, ref_text = _level_subject(group, level, ref)
                out.append(_model_row(stage, GROUP_FACTOR[group], level, ref, log_or, se,
                                      _sentence(stage, subject, np.exp(log_or), ref_text),
                                      int((v == level).sum()), int((hit & (v == level)).sum())))
        for col, (factor, level, per, subject) in NUMERIC.items():
            k = per / fit["scaler"][col][1]     # coefficients are per training SD
            log_or, se = k * beta[ix[col]], k * float(np.sqrt(cov[ix[col], ix[col]]))
            out.append(_model_row(stage, factor, level, None, log_or, se,
                                  _sentence(stage, subject, np.exp(log_or)), None, None))
    return sorted(out, key=lambda r: -r["effect_size"])


# --- drivers: descriptive ---------------------------------------------------------------------

def _mw_ahead_quartile(entry_mw_ahead):
    gw = entry_mw_ahead / 1000
    edges = gw.quantile([0, .25, .5, .75, 1]).to_numpy()
    labels = [f"Q{i + 1} ({edges[i]:,.0f}–{edges[i + 1]:,.0f} GW)" for i in range(4)]
    return pd.cut(gw, edges, labels=labels, include_lowest=True).astype(str), labels


def descriptive_rows(panel, projects):
    """Raw project-level withdrawal shares. Censored projects count in n."""
    k = _kept(projects)
    grouped = panel.groupby("project_key")
    first_ahead = grouped["mw_ahead"].first().reindex(k.index)
    last_stage = grouped["stage"].last().reindex(k.index).map(STAGE_LABEL)
    mw = k["mw_1"]
    mw_bin = pd.Series(np.where(mw < 50, MW_BINS[0], np.where(mw < 200, MW_BINS[1], MW_BINS[2])),
                       index=k.index)
    quartile, q_labels = _mw_ahead_quartile(first_ahead)
    groups = [
        ("Technology", tech_group(k["type_clean"]), TECH_GROUPS),
        ("MW bin", mw_bin, MW_BINS),
        ("Entry cohort", cohort(k["q_year"]), COHORTS),
        ("Stage at last observation", last_stage, list(STAGE_LABEL.values())),
        ("MW ahead at entry (quartile)", quartile, q_labels),
    ]
    hit = k["final_event"] == "withdrawn"
    overall = float(hit.mean())
    out = []
    for factor, values, levels in groups:
        for level in levels:
            m = values == level
            n = int(m.sum())
            if not n:
                continue
            share = float(hit[m].mean())
            out.append({"source": "descriptive", "stage": None, "factor": factor, "level": level,
                        "reference": None, "withdraw_odds_ratio": None, "ci_lo": None, "ci_hi": None,
                        "withdraw_share": round(share, 4), "n": n, "n_withdrawn": int(hit[m].sum()),
                        "effect_size": round(abs(share - overall), 4),
                        "plain_language": (f"{factor}: {level} is associated with a {share:.0%} "
                                           f"withdrawal share, against {overall:.0%} for all PJM projects."),
                        "suggestion": ""})
    return sorted(out, key=lambda r: -r["effect_size"]), overall


def export_drivers(panel, projects, fits):
    descriptive, overall = descriptive_rows(panel, projects)
    train = next(iter(fits.values()))["period"]
    return {
        "placeholder": False,
        "model": {
            "name": final_model.NAME,
            "train_window": f"{train[0]}-{train[1]}",
            "comparison": "withdraw vs stay in the queue, per quarter",
            "ci_method": "95% interval from the inverse penalized Hessian (ridge lambda 3); "
                         "estimates are shrunk toward 1",
            "not_estimated": ["2021+ entry cohort (no training rows; scored as 2016-20)",
                              "unknown service type (no training rows)"],
        },
        "overall_withdraw_share": round(overall, 4),
        "rows": model_rows(fits, panel) + descriptive,
    }


# --- write ------------------------------------------------------------------------------------

def write_all(panel, projects, fits):
    realized = export_realized_waste(panel, projects)
    drivers = export_drivers(panel, projects, fits)
    for name, payload in [("realized_waste.json", realized), ("drivers.json", drivers)]:
        (paths.DATA / name).write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    return realized, drivers


def print_summary(realized, drivers):
    print("\nREALIZED WASTE TOTALS")
    for k, v in realized.items():
        if not isinstance(v, list) and k != "placeholder":
            print(f"  {k}: {v}")
    print("\nby_stage_at_withdrawal")
    print(pd.DataFrame(realized["by_stage_at_withdrawal"]).to_string(index=False))
    print("\nby_withdrawal_year, 2021 on")
    t = pd.DataFrame(realized["by_withdrawal_year"])
    print(t[t["year"] >= 2021][["year", "n", "withdrawn_gw", "in_studies_gw", "after_ia_gw"]].to_string(index=False))
    rows = pd.DataFrame(drivers["rows"])
    print("\nTOP 10 DRIVERS, MODEL (|log odds ratio|)")
    m = rows[rows["source"] == "model"].head(10)
    print(m[["stage", "factor", "level", "reference", "withdraw_odds_ratio", "ci_lo", "ci_hi"]].to_string(index=False))
    print("\nTOP 10 DRIVERS, DESCRIPTIVE (|share - overall|)")
    d = rows[rows["source"] == "descriptive"].head(10)
    print(d[["factor", "level", "withdraw_share", "n", "n_withdrawn"]].to_string(index=False))
    print(f"overall withdraw share: {drivers['overall_withdraw_share']}")

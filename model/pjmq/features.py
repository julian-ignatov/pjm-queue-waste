"""Design matrix X for the quarterly MNL, quarter-start info only.

Every categorical has fixed levels and a fixed reference, so train, test and
future rows always produce the same columns in the same order.

Columns (reference level in brackets, dropped):
  age_*      age_state bins [1]; studies and IA rows each use their own clock
  tech_*     technology group [Solar]
  log_mw_100 log(MW / 100), so 0 = a 100 MW project
  svc_*      service type [NRIS]
  log1p_gw_ahead   log(1 + GW ahead) - log(1 + 50); 0 = 50 GW ahead
  count_ahead_100  (count ahead - 400) / 100
  (pressure is centred near the training median so the intercept is a typical row)
  cohort_*   entry cohort [<=2010]; entrants before 2000 are folded into <=2010
"""

import numpy as np
import pandas as pd


AGE_BINS = [("1", 1, 1), ("2", 2, 2), ("3-4", 3, 4), ("5-8", 5, 8), ("9-12", 9, 12),
            ("13-20", 13, 20), ("21+", 21, 10**6)]

TECH_GROUPS = ["Solar", "Wind", "Storage", "Hybrid", "Gas/fossil", "Other"]

SERVICE = ["NRIS", "ERIS", "unknown"]

COHORTS = ["<=2010", "2011-15", "2016-20", "2021+"]

TECH_MAP = {
    "Solar": "Solar",
    "Wind": "Wind", "Offshore Wind": "Wind",
    "Battery": "Storage",
    # Solar/Wind + storage hybrids
    "Solar+Battery": "Hybrid", "Wind+Battery": "Hybrid", "Solar+Wind+Battery": "Hybrid",
    "Gas": "Gas/fossil", "Coal": "Gas/fossil", "Oil": "Gas/fossil", "Diesel": "Gas/fossil",
    "Gas+Battery": "Gas/fossil", "Gas+Battery+Diesel": "Gas/fossil",
}  # everything else (Nuclear, Hydro, Other, Solar+Wind, Solar+Gas, ...) -> Other

def age_bin(age):
    out = pd.Series(pd.NA, index=age.index, dtype="object")
    for label, lo, hi in AGE_BINS:
        out[(age >= lo) & (age <= hi)] = label
    return out


def tech_group(type_clean):
    return type_clean.map(TECH_MAP).fillna("Other")


def cohort(q_year):
    return pd.cut(q_year, [-np.inf, 2010, 2015, 2020, np.inf], labels=COHORTS).astype(str)


def _dummies(values, levels, prefix):
    """One column per non-reference level, always the same columns."""
    cat = pd.Categorical(values, categories=levels)
    if pd.isna(cat).any():
        raise ValueError(f"{prefix}: values outside fixed levels: "
                         f"{sorted(set(pd.Series(values)[pd.isna(cat)].astype(str)))}")
    d = pd.get_dummies(cat, prefix=prefix, prefix_sep="_", dtype=float)
    d.index = values.index
    return d.drop(columns=f"{prefix}_{levels[0]}")


GW_CENTRE, COUNT_CENTRE = 50.0, 400

GROUP_LEVELS = {"age": [b[0] for b in AGE_BINS], "tech": TECH_GROUPS, "svc": SERVICE,
                "cohort": COHORTS}

def make_X(rows, collapse=None):
    """X for panel rows (any mix of train / test / future quarters).

    collapse = {group: {level: into_level}} merges a level into another for every
    row (e.g. {"tech": {"Hybrid": "Solar"}}); the merged level's column is absent.
    Groups: age, tech, svc, cohort.
    """
    collapse = collapse or {}
    values = {
        "age": age_bin(rows["age_state"]),
        "tech": tech_group(rows["type_clean"]),
        "svc": rows["service"].where(rows["service"].isin(["NRIS", "ERIS"]), "unknown"),
        "cohort": cohort(rows["q_year"]),
    }
    dummies = {}
    for g, v in values.items():
        m = collapse.get(g, {})
        dummies[g] = _dummies(v.replace(m) if m else v,
                              [lv for lv in GROUP_LEVELS[g] if lv not in m], g)
    parts = [
        dummies["age"], dummies["tech"],
        pd.DataFrame({"log_mw_100": np.log(rows["mw"].clip(lower=0.1) / 100)}, index=rows.index),
        dummies["svc"],
        pd.DataFrame({"log1p_gw_ahead": np.log1p(rows["mw_ahead"] / 1000) - np.log1p(GW_CENTRE),
                      "count_ahead_100": (rows["n_ahead"] - COUNT_CENTRE) / 100},
                     index=rows.index),
        dummies["cohort"],
    ]
    return pd.concat(parts, axis=1)


def collapse_target(column, collapse):
    """(group, level, into) for merging a dummy column into its neighbour level.

    tech and svc merge into the reference level; ordered groups (age, cohort) merge
    into the next lower level that still exists.
    """
    group, level = column.split("_", 1)
    merged = collapse.get(group, {})
    levels = [lv for lv in GROUP_LEVELS[group] if lv not in merged]
    if group in ("tech", "svc"):
        return group, level, levels[0]
    return group, level, levels[levels.index(level) - 1]

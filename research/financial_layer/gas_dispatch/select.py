"""Frozen pilot-plant selection and holdout assignment. Written ONCE to reference/pilot_plants_v1.csv before any
CAMPD hourly data is read; `freeze()` refuses to overwrite an existing selection.

Rule (no outcome data used beyond the EIA sample that defines utilization strata):
  1. heat-rate-eligible CC plants in gas_cc_estimation_sample_v1 with >= 5 eligible years in 2019-2025;
  2. present in CAMPD facility files with ONLY combined-cycle unit types (no co-located boilers);
  3. regional quotas MAAC_East 4, MAAC_West 4, West 4, DOM 3, COMED 2, MAAC_SW 1 (18 plants);
  4. within a region, plants sorted by mean 2019-2025 EIA capacity factor and picked at evenly spaced ranks
     (spans low to high utilization); ties broken by plant_id.
Holdout: within each region, every third selected plant in CF order (ranks 1, 4, ...) is a TEST plant; the rest
are TRAIN plants. Years 2019-2022 are training years, 2023-2025 test years.
"""

from __future__ import annotations

import glob
import hashlib

import numpy as np
import pandas as pd

from .config import CC_SAMPLE, FACILITY_DIR, PILOT_CSV

QUOTA = {"MAAC_East": 4, "MAAC_West": 4, "West": 4, "DOM": 3, "COMED": 2, "MAAC_SW": 1}
MIN_YEARS = 5


def candidates() -> pd.DataFrame:
    cc = pd.read_parquet(CC_SAMPLE)
    e = cc[cc.hr_eligible & cc.year.between(2019, 2025)]
    g = e.groupby("plant_id").agg(zone=("pricing_zone", "first"), region=("region", "first"),
                                  state=("plant_state", "first"), capacity_mw=("plant_capacity_mw", "last"),
                                  vintage_bin=("vintage_bin", "last"), eligible_years=("year", "size"),
                                  cf_mean_eia=("cf_annual", "mean"), hr_mean_eia=("heat_rate_mmbtu_per_mwh", "mean"))
    f = pd.concat([pd.read_csv(x, usecols=["Facility ID", "Unit Type"]) for x in glob.glob(str(FACILITY_DIR / "*.csv"))])
    only_cc = f.groupby("Facility ID")["Unit Type"].apply(lambda s: s.astype(str).str.startswith("Combined cycle").all())
    g["campd_cc_only"] = g.index.map(only_cc).fillna(False).astype(bool)
    return g[(g.eligible_years >= MIN_YEARS) & g.campd_cc_only].reset_index()


def select(c: pd.DataFrame) -> pd.DataFrame:
    out = []
    for region, k in QUOTA.items():
        r = c[c.region == region].sort_values(["cf_mean_eia", "plant_id"]).reset_index(drop=True)
        if len(r) < k:
            raise ValueError(f"{region}: {len(r)} candidates for quota {k}")
        idx = np.unique(np.round(np.linspace(0, len(r) - 1, k)).astype(int))
        s = r.iloc[idx].copy()
        s["rank_in_region"] = range(len(s))
        s["holdout"] = np.where(s.rank_in_region % 3 == 1, "test_plant", "train_plant")
        out.append(s)
    return pd.concat(out, ignore_index=True)


def freeze() -> pd.DataFrame:
    if PILOT_CSV.exists():
        raise FileExistsError(f"{PILOT_CSV} is frozen; delete it deliberately to reselect")
    s = select(candidates())
    PILOT_CSV.parent.mkdir(parents=True, exist_ok=True)
    s.to_csv(PILOT_CSV, index=False, float_format="%.4f")
    return s


def load() -> pd.DataFrame:
    return pd.read_csv(PILOT_CSV)


def fingerprint() -> str:
    return hashlib.sha256(PILOT_CSV.read_bytes()).hexdigest()[:16]

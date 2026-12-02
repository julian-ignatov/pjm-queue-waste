"""CAMPD hourly unit data -> plant-hour panel, unit classification, EPA<->EIA mapping and data-quality checks.

Conventions (EPA Part 75):
  * Date/Hour are LOCAL STANDARD TIME all year (no daylight saving). UTC = local standard + 5 h (Eastern states)
    or + 6 h (Illinois).
  * Gross Load (MW) is the average load while operating; unit-hour gross MWh = Gross Load x Operating Time.
  * Gross load is measured at the generator terminals of the monitored unit (for most CC plants the combustion
    turbine, sometimes with the attributed steam-turbine share). It is NOT EIA net generation; the two are
    compared per plant-year below and never assumed equal.
"""

from __future__ import annotations

import glob
import re

import numpy as np
import pandas as pd

from .config import FACILITY_DIR, HOURLY_DIR, YEARS

UTC_OFFSET_H = {"IL": 6}          # all other pilot states are Eastern (+5)
USE = ["Facility ID", "Unit ID", "Date", "Hour", "Operating Time", "Gross Load (MW)", "Heat Input (mmBtu)",
       "Heat Input Measure Indicator", "Unit Type", "Primary Fuel Type", "Secondary Fuel Type"]


def read_unit_hours(plant_id: int, state: str, years=YEARS) -> pd.DataFrame:
    frames = []
    for y in years:
        f = HOURLY_DIR / f"{state}_{y}.csv.gz"
        if not f.exists():
            continue
        d = pd.read_csv(f, usecols=USE, low_memory=False,
                        dtype={c: str for c in ("Unit ID", "Heat Input Measure Indicator", "Unit Type",
                                                "Primary Fuel Type", "Secondary Fuel Type", "Date")})
        frames.append(d[d["Facility ID"] == plant_id])
    if not frames:
        return pd.DataFrame()
    d = pd.concat(frames, ignore_index=True)
    # rename by name: usecols returns columns in FILE order, not in USE order
    d = d.rename(columns=dict(zip(USE, ["plant_id", "unit_id", "date", "hour", "op_time", "gross_load_mw",
                                        "heat_input_mmbtu", "hi_indicator", "unit_type", "fuel1", "fuel2"])))
    local = pd.to_datetime(d.date) + pd.to_timedelta(d.hour, unit="h")
    d["ts_utc"] = (local + pd.Timedelta(hours=UTC_OFFSET_H.get(state, 5))).dt.tz_localize("UTC")
    d["gross_mwh"] = d.gross_load_mw.fillna(0) * d.op_time.fillna(0)
    d["year_local"] = local.dt.year
    return d


def unit_quality(u: pd.DataFrame) -> pd.DataFrame:
    """Per plant-year-unit record checks."""
    g = u.groupby(["plant_id", "year_local", "unit_id"])
    q = pd.DataFrame({
        "rows": g.size(),
        "op_time_missing": g.op_time.apply(lambda s: int(s.isna().sum())),
        "operating_hours": g.op_time.apply(lambda s: float(s.fillna(0).sum())),
        "op_without_load": g.apply(lambda x: int(((x.op_time > 0) & ~(x.gross_load_mw > 0)).sum()), include_groups=False),
        "op_without_heat_input": g.apply(lambda x: int(((x.op_time > 0) & ~(x.heat_input_mmbtu > 0)).sum()),
                                         include_groups=False),
        "hi_substitute_hours": g.hi_indicator.apply(lambda s: int(s.fillna("").str.contains("Substitute").sum())),
        "unit_type": g.unit_type.agg(lambda s: "|".join(sorted(set(map(str, s))))),
        "fuels": g.apply(lambda x: "|".join(sorted(set(map(str, x.fuel1)) | set(map(str, x.fuel2.dropna())))),
                         include_groups=False),
    }).reset_index()
    q["expected_rows"] = q.year_local.map(lambda y: 8784 if pd.Timestamp(f"{y}-12-31").dayofyear == 366 else 8760)
    q["missing_rows"] = q.expected_rows - q.rows
    return q


def plant_hours(u: pd.DataFrame) -> pd.DataFrame:
    g = u.groupby("ts_utc")
    p = pd.DataFrame({"gross_mwh": g.gross_mwh.sum(), "heat_input_mmbtu": g.heat_input_mmbtu.sum(min_count=1),
                      "units_on": g.op_time.apply(lambda s: int((s.fillna(0) > 0).sum())),
                      "op_time_max": g.op_time.max()}).reset_index()
    p["on"] = p.gross_mwh > 0
    return p


def facility_crosswalk(plant_ids) -> pd.DataFrame:
    """EPA unit -> associated EIA generators and nameplate (from CAMPD facility attribute files, latest year)."""
    f = pd.concat([pd.read_csv(x, dtype={"Unit ID": str}) for x in glob.glob(str(FACILITY_DIR / "*.csv"))])
    f = f[f["Facility ID"].isin(plant_ids)].sort_values("Year").groupby(["Facility ID", "Unit ID"]).last().reset_index()
    rows = []
    for r in f.to_dict("records"):
        gens = r.get("Associated Generators & Nameplate Capacity (MWe)")
        parts = re.findall(r"([^,()]+?)\s*\(([\d.]+)\)", str(gens)) if isinstance(gens, str) else []
        rows.append({"plant_id": r["Facility ID"], "unit_id": r["Unit ID"], "unit_type": r["Unit Type"],
                     "primary_fuel": r["Primary Fuel Type"], "commercial_operation": r["Commercial Operation Date"],
                     "operating_status": r["Operating Status"], "max_hi_mmbtu_hr": r["Max Hourly HI Rate (mmBtu/hr)"],
                     "eia_generators": "|".join(p[0].strip() for p in parts),
                     "assoc_nameplate_mw": sum(float(p[1]) for p in parts) if parts else np.nan})
    return pd.DataFrame(rows)

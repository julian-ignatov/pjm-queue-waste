"""Layer 3, step 7: frozen estimation samples and validation folds (research only, NO model fitting).

Builds the per-technology analysis samples pre-registered in FINANCIAL_MODEL_FEASIBILITY.md (2026-11-26):
solar and onshore-wind generation samples, natural-gas combined-cycle (CC) and combustion-turbine peaker (CT)
research samples, deterministic validation assignments, and a manifest. Every row-level output goes to the
git-ignored outputs/ folder. No PJM price column is carried into any sample.

  py 07_estimation_samples.py extract   one-time read of local EIA workbooks (EIA-860 3_2 wind, 3_3 solar,
                                        EIA-923 Page 1 fuel input for gas prime movers) -> outputs/_raw_07_*.parquet
  py 07_estimation_samples.py build     samples + folds + manifest (reads only parquet caches and the spec registry)

Rules (all fixed constants, none fitted on the data):
  * confident zone = high/medium (06); solar/wind >= 5 MW, gas >= 25 MW; full operating year; positive annual
    net generation with 12 reported months (gen_status ok);
  * capacity-factor sanity bounds (solar 0.05-0.35, wind 0.05-0.60, gas 0 < CF <= 1). Robust (MAD) outlier
    screens are NOT applied here: they must be computed inside training folds (see the spec registry);
  * generator-level EIA-860 design attributes are taken from the same-year report; if absent, from the
    nearest other-year report of the SAME generator (ties: earlier), flagged `backfilled_other_year` with the
    source year kept so rolling-origin evaluation can mask future reports. No other fill is done.
"""

from __future__ import annotations

import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
ROOT = HERE.parents[1]
EIA = ROOT / "data" / "raw" / "eia"
SPEC_PATH = HERE / "model_specs" / "financial_model_specs_v1.json"
YEARS = range(2013, 2026)
GAS_PM = {"CT", "CA", "CS", "GT", "ST", "IC"}
SCHEMA_VERSION = "financial_estimation_samples_v1"
FOLD_SEED = "amplytico/fin-folds/v1"
K_FOLDS = 5

MIN_MW = {"solar": 5.0, "wind_onshore": 5.0, "gas": 25.0}
CF_BOUNDS = {"solar": (0.05, 0.35), "wind_onshore": (0.05, 0.60), "gas": (0.0, 1.0)}
MW_CHANGE_MAX = 0.10            # solar/wind: |MW change vs prior year| (01's partial_year already uses 5%)
GAS_MW_CHANGE_PARTIAL = 0.05    # gas: same 5% rule as 01 uses for solar/wind
HUB_HEIGHT_FT_MIN = 150.0      # generator hub height below this (about 46 m) treated as not reported (unit-entry
                                # error suspected: e.g. 95 reported in the feet field where other years give 312 ft)
DC_AC_BOUNDS = (0.9, 2.0)       # outside -> dc_ac_ratio set missing, raw kept, flagged
COVERAGE_MIN = 0.99             # share of plant AC MW that must carry a generator attribute to aggregate it
HR_PHYSICAL_MIN = 3.412         # MMBtu/MWh = 100% efficiency; below is impossible
HR_CLASS_BOUNDS = {"CC": (5.5, 12.0), "CT_peaker": (8.0, 20.0)}
NG_SHARE_MIN = 0.95             # NG share of gas-prime-mover net generation for heat-rate eligibility
VINTAGE_HOLDOUT_YEAR = 2020
ROLLING_ORIGINS = {"solar": range(2018, 2025), "wind_onshore": range(2016, 2025),
                   "gas_cc": range(2016, 2025), "gas_ct": range(2016, 2025)}

REGION = {"AECO": "MAAC_East", "DPL": "MAAC_East", "JCPL": "MAAC_East", "PECO": "MAAC_East", "PSEG": "MAAC_East",
          "RECO": "MAAC_East", "BGE": "MAAC_SW", "PEPCO": "MAAC_SW", "METED": "MAAC_West", "PENELEC": "MAAC_West",
          "PPL": "MAAC_West", "DOM": "DOM", "COMED": "COMED", "AEP": "West", "APS": "West", "ATSI": "West",
          "DAY": "West", "DEOK": "West", "DUQ": "West", "EKPC": "West", "OVEC": "West"}
ZONE_POOL_MIN_PLANTS = 10       # solar: zones with fewer clean plants pool to their region
REGION_POOL_MIN_PLANTS = 5      # regions with fewer clean plants pool to "pool_small"
SOLAR_VINTAGE_BINS = ([-np.inf, 2014, 2017, 2020, 2023, np.inf], ["<=2014", "2015-17", "2018-20", "2021-23", "2024+"])
WIND_VINTAGE_BINS = ([-np.inf, 2010, 2017, np.inf], ["<=2010", "2011-17", "2018+"])
GAS_VINTAGE_BINS = ([-np.inf, 1990, 2000, 2010, 2017, np.inf], ["<=1990", "1991-2000", "2001-10", "2011-17", "2018+"])

PROHIBITED_COLUMN_PREFIXES = ("price_",)
# zone identifiers are locations, not price observations: renamed out of the price_* namespace before the drop
ZONE_RENAME = {"price_zone": "pricing_zone", "price_pnode_id": "pricing_pnode_id"}


def _norm_cols(df):
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    return df


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_hash(df: pd.DataFrame, keys: list[str]) -> str:
    """Order-independent content hash: sort by keys, hash values (index excluded) and column names."""
    d = df.sort_values(keys).reset_index(drop=True)
    h = hashlib.sha256("|".join(f"{c}:{d[c].dtype}" for c in d.columns).encode())
    h.update(pd.util.hash_pandas_object(d, index=False).values.tobytes())
    return h.hexdigest()


def hours_in_year(y) -> np.ndarray:
    y = np.asarray(y)
    leap = (y % 4 == 0) & ((y % 100 != 0) | (y % 400 == 0))
    return np.where(leap, 8784, 8760)


def _yn(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.upper().eq("Y")


# ====================================================================== extract (local workbooks only)
def _pid(df, col="Plant Code"):
    df = df[df[col].notna() & df[col].astype(str).str.strip().str.isdigit()].copy()
    df["plant_id"] = df[col].astype(int)
    return df


def read_860_solar(y: int) -> pd.DataFrame:
    f = EIA / "860" / f"eia860{y}" / f"3_3_Solar_Y{y}.xlsx"
    d = _pid(_norm_cols(pd.read_excel(f, sheet_name="Operable", header=1, dtype=str)))
    dc_col = "DC Net Capacity (MW)" if "DC Net Capacity (MW)" in d else "Net Capacity Under STC (MW)"
    g = lambda c: d[c] if c in d else pd.Series(pd.NA, index=d.index, dtype="object")  # noqa: E731
    out = pd.DataFrame({
        "plant_id": d.plant_id, "gen_id": d["Generator ID"].astype(str).str.strip(), "year": y,
        "prime_mover": g("Prime Mover"), "mw_3_3": pd.to_numeric(g("Nameplate Capacity (MW)"), errors="coerce"),
        "sat": g("Single-Axis Tracking?"), "dat": g("Dual-Axis Tracking?"), "fixed": g("Fixed Tilt?"),
        "ew_fixed": g("East West Fixed Tilt?"), "bifacial": g("Bifacial?"),
        "dc_mw": pd.to_numeric(d[dc_col], errors="coerce"), "dc_field": dc_col,
        "csi": g("Crystalline Silicon?"), "tf_cdte": g("Thin-Film (CdTe)?"), "tf_asi": g("Thin-Film (A-Si)?"),
        "tf_cigs": g("Thin-Film (CIGS)?"), "tf_other": g("Thin-Film (Other)?"),
        "azimuth": pd.to_numeric(g("Azimuth Angle"), errors="coerce"), "tilt": pd.to_numeric(g("Tilt Angle"), errors="coerce"),
    })
    return out.astype({c: "str" for c in ["prime_mover", "sat", "dat", "fixed", "ew_fixed", "bifacial", "csi",
                                          "tf_cdte", "tf_asi", "tf_cigs", "tf_other"]})


def read_860_wind(y: int) -> pd.DataFrame:
    f = EIA / "860" / f"eia860{y}" / f"3_2_Wind_Y{y}.xlsx"
    d = _pid(_norm_cols(pd.read_excel(f, sheet_name="Operable", header=1, dtype=str)))
    g = lambda c: d[c] if c in d else pd.Series(pd.NA, index=d.index, dtype="object")  # noqa: E731
    out = pd.DataFrame({
        "plant_id": d.plant_id, "gen_id": d["Generator ID"].astype(str).str.strip(), "year": y,
        "prime_mover": g("Prime Mover").astype(str), "mw_3_2": pd.to_numeric(g("Nameplate Capacity (MW)"), errors="coerce"),
        "n_turbines": pd.to_numeric(g("Number of Turbines"), errors="coerce"),
        "turbine_manufacturer": g("Predominant Turbine Manufacturer").astype(str).str.strip(),
        "turbine_model": g("Predominant Turbine Model Number").astype(str).str.strip(),
        "design_wind_speed_mph": pd.to_numeric(g("Design Wind Speed (mph)"), errors="coerce"),
        "wind_quality_class": pd.to_numeric(g("Wind Quality Class"), errors="coerce"),
        "hub_height_ft": pd.to_numeric(g("Turbine Hub Height (Feet)"), errors="coerce"),
    })
    for c in ["turbine_manufacturer", "turbine_model"]:
        out.loc[out[c].isin(["", "nan", "None", "<NA>", "."]), c] = None
    return out


def read_923_gas_fuel(y: int) -> pd.DataFrame:
    f = glob.glob(str(EIA / "923" / f"f923_{y}" / "EIA923_Schedules_2_3_4_5*.xlsx"))[0]
    p = _norm_cols(pd.read_excel(f, sheet_name="Page 1 Generation and Fuel Data", header=5, dtype=str))
    pm = [c for c in p.columns if c.startswith("Reported") and "Prime" in c][0]
    fu = [c for c in p.columns if c.startswith("Reported") and "Fuel" in c][0]
    chp = [c for c in p.columns if c.startswith("Combined Heat")][0]
    p = p[p[pm].isin(GAS_PM)].copy()
    p = p[p["Plant Id"].astype(str).str.strip().str.isdigit()]
    return pd.DataFrame({
        "plant_id": p["Plant Id"].astype(int), "year": y, "pm": p[pm].astype(str), "fuel": p[fu].astype(str),
        "chp": p[chp].astype(str).str.strip().str.upper(),
        "total_fuel_mmbtu": pd.to_numeric(p["Total Fuel Consumption MMBtu"], errors="coerce"),
        "elec_fuel_mmbtu": pd.to_numeric(p["Elec Fuel Consumption MMBtu"], errors="coerce"),
        "netgen_mwh": pd.to_numeric(p["Net Generation (Megawatthours)"], errors="coerce"),
        "source_file": Path(f).name,
    })


def extract():
    solar, wind, gas, sources = [], [], [], []
    for y in YEARS:
        solar.append(read_860_solar(y))
        wind.append(read_860_wind(y))
        gas.append(read_923_gas_fuel(y))
        for p in [EIA / "860" / f"eia860{y}" / f"3_3_Solar_Y{y}.xlsx", EIA / "860" / f"eia860{y}" / f"3_2_Wind_Y{y}.xlsx",
                  Path(glob.glob(str(EIA / "923" / f"f923_{y}" / "EIA923_Schedules_2_3_4_5*.xlsx"))[0])]:
            sources.append({"file": str(p.relative_to(ROOT)).replace("\\", "/"), "sha256": _sha256_file(p)})
        print(f"extract {y}: solar gens={len(solar[-1])} wind gens={len(wind[-1])} gas-PM 923 rows={len(gas[-1])}")
    pd.concat(solar, ignore_index=True).to_parquet(OUT / "_raw_07_860_solar.parquet", index=False)
    pd.concat(wind, ignore_index=True).to_parquet(OUT / "_raw_07_860_wind.parquet", index=False)
    pd.concat(gas, ignore_index=True).to_parquet(OUT / "_raw_07_923_gas_fuel.parquet", index=False)
    (OUT / "_raw_07_sources.json").write_text(json.dumps(sources, indent=1), encoding="utf-8")


# ====================================================================== helpers for generator attributes
def nearest_report(keys: pd.DataFrame, detail: pd.DataFrame, field: str) -> pd.DataFrame:
    """For each (plant_id, gen_id, year) in keys: value of `field` from the same-year report of the same
    generator, else the nearest other year (ties -> earlier). Returns keys + field, field_src_year, field_src."""
    cand = detail.loc[detail[field].notna(), ["plant_id", "gen_id", "year", field]].rename(columns={"year": "src_year"})
    cand = cand.drop_duplicates(["plant_id", "gen_id", "src_year"])
    m = keys[["plant_id", "gen_id", "year"]].merge(cand, on=["plant_id", "gen_id"], how="left")
    m["_dy"] = (m.src_year - m.year).abs()
    m["_late"] = (m.src_year > m.year).astype(int)
    m = m.sort_values(["plant_id", "gen_id", "year", "_dy", "_late"]).drop_duplicates(["plant_id", "gen_id", "year"])
    m[f"{field}_src"] = np.select([m.src_year.isna(), m._dy.eq(0)], ["missing", "observed_same_year"],
                                  "backfilled_other_year")
    m = m.rename(columns={"src_year": f"{field}_src_year"}).drop(columns=["_dy", "_late"])
    out = keys.merge(m, on=["plant_id", "gen_id", "year"], how="left", validate="one_to_one")
    return out


def plant_src(gen_level: pd.DataFrame, field: str) -> pd.DataFrame:
    """Plant-year provenance: missing if any generator missing; backfilled if any backfilled; else observed."""
    s = gen_level.groupby(["plant_id", "year"])[f"{field}_src"].agg(
        lambda x: "missing" if (x == "missing").any() else
        ("backfilled_other_year" if (x == "backfilled_other_year").any() else "observed_same_year"))
    y = gen_level.groupby(["plant_id", "year"])[f"{field}_src_year"].max()
    return pd.DataFrame({f"{field}_src": s, f"{field}_src_year_max": y}).reset_index()


def mw_coverage(gl: pd.DataFrame, field: str) -> pd.Series:
    tot = gl.groupby(["plant_id", "year"]).mw.sum()
    cov = gl[gl[field].notna()].groupby(["plant_id", "year"]).mw.sum()
    return (cov.reindex(tot.index).fillna(0) / tot).rename(f"{field}_mw_coverage")


# ====================================================================== solar / wind
def base_sample(tech: str, matched: pd.DataFrame, panel: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    pcols = ["plant_id", "tech", "year", "cod_year_first", "cod_month_first", "cod_year_wtd", "age", "lat", "lon",
             "n_gens", "mw_change_pct", "first_year", "gens_coded_this_year", "multi_tech", "techs_at_plant",
             "partial_year", "nameplate_mw", "net_gen_mwh"]
    d = matched[matched.tech == tech].merge(panel[pcols], on=["plant_id", "tech", "year"], how="left",
                                           validate="one_to_one", indicator=True)
    assert (d._merge == "both").all(), "matched rows without a panel row"
    assert np.allclose(d.plant_capacity_mw, d.nameplate_mw), "matched capacity != panel nameplate"
    assert (d.plant_partial_year == d.partial_year).all()
    d = d.drop(columns=["_merge", "nameplate_mw", "net_gen_mwh", "partial_year"])
    d["hours_in_year"] = hours_in_year(d.year)
    d["cf_annual"] = d.gen_net_mwh / (d.plant_capacity_mw * d.hours_in_year)
    lo, hi = CF_BOUNDS[tech]
    steps = [("matched_high_medium", np.ones(len(d), bool)),
             (f"capacity_mw_ge_{MIN_MW[tech]:g}", d.plant_capacity_mw >= MIN_MW[tech]),
             ("full_operating_year (01 partial_year: first year | generator coded this year | MW change > 5%)",
              ~d.plant_partial_year),
             ("gen_status_ok_and_positive (12 months reported, annual net MWh > 0)",
              d.gen_status.eq("ok") & (d.gen_net_mwh > 0)),
             (f"mw_change_le_{MW_CHANGE_MAX:g}", ~(d.mw_change_pct.abs() > MW_CHANGE_MAX)),
             (f"cf_sanity_bounds_{lo}_{hi} (fixed constants)", d.cf_annual.between(lo, hi))]
    keep = np.ones(len(d), bool)
    log = []
    for name, mask in steps:
        keep &= np.asarray(mask, bool)
        s = d[keep]
        log.append({"step": name, "rows": int(len(s)), "plants": int(s.plant_id.nunique()),
                    "zones": int(s.price_zone.nunique())})
    return d[keep].copy(), log


def solar_features(s: pd.DataFrame, gens: pd.DataFrame, det: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    keys = gens[(gens.tech == "solar")].merge(s[["plant_id", "year"]], on=["plant_id", "year"])
    keys = keys[["plant_id", "gen_id", "year", "mw"]].copy()
    assert not keys.duplicated(["plant_id", "gen_id", "year"]).any(), "duplicate PV generator-years in 860 extract"
    det = det[det.prime_mover.eq("PV") | det.prime_mover.isin(["nan", "None"])].copy()
    dup = int(det.duplicated(["plant_id", "gen_id", "year"]).sum())
    det = det.drop_duplicates(["plant_id", "gen_id", "year"])
    f = det.copy()
    tr = _yn(f.sat) | _yn(f.dat)
    fx = _yn(f.fixed) | _yn(f.ew_fixed)
    f["config"] = np.select([tr & ~fx, fx & ~tr, tr & fx], ["tracking", "fixed", "mixed"], default=None)
    f["config"] = f.config.where(f.config != "None")
    f["module_known"] = np.where(_yn(f.csi) | _yn(f.tf_cdte) | _yn(f.tf_asi) | _yn(f.tf_cigs) | _yn(f.tf_other), 1.0, np.nan)
    f["csi_y"] = np.where(f.module_known.notna(), _yn(f.csi).astype(float), np.nan)
    f["thin_film_y"] = np.where(f.module_known.notna(),
                                (_yn(f.tf_cdte) | _yn(f.tf_asi) | _yn(f.tf_cigs) | _yn(f.tf_other)).astype(float), np.nan)
    f["bifacial_y"] = np.where(f.bifacial.isin(["Y", "N"]), _yn(f.bifacial).astype(float), np.nan)
    gl = keys.copy()
    for fld in ["config", "dc_mw", "csi_y", "thin_film_y", "bifacial_y"]:
        r = nearest_report(keys[["plant_id", "gen_id", "year"]], f, fld)
        gl = gl.merge(r, on=["plant_id", "gen_id", "year"], how="left", validate="one_to_one")
    grp = gl.groupby(["plant_id", "year"])
    mw = grp.mw.sum().rename("mw_gens_sum")
    w = lambda m: gl.mw.where(m, 0.0)  # noqa: E731
    agg = pd.DataFrame({
        "mw_gens_sum": mw,
        "n_pv_gens": grp.size(),
        "mw_tracking": w(gl.config.eq("tracking")).groupby([gl.plant_id, gl.year]).sum(),
        "mw_mixed": w(gl.config.eq("mixed")).groupby([gl.plant_id, gl.year]).sum(),
        "mw_fixed": w(gl.config.eq("fixed")).groupby([gl.plant_id, gl.year]).sum(),
        "dc_mw_sum": gl.dc_mw.groupby([gl.plant_id, gl.year]).sum(min_count=1),
    })
    agg["config_mw_coverage"] = mw_coverage(gl, "config")
    agg["dc_mw_mw_coverage"] = mw_coverage(gl, "dc_mw")
    known = agg.mw_tracking + agg.mw_mixed + agg.mw_fixed
    ok_cfg = agg.config_mw_coverage >= COVERAGE_MIN
    agg["tracking_share"] = np.where(ok_cfg, (agg.mw_tracking + 0.5 * agg.mw_mixed) / known, np.nan)
    agg["tracking_share_lb"] = np.where(ok_cfg, agg.mw_tracking / known, np.nan)
    agg["mixed_config_share"] = np.where(ok_cfg, agg.mw_mixed / known, np.nan)
    ok_dc = agg.dc_mw_mw_coverage >= COVERAGE_MIN
    agg["dc_mw"] = np.where(ok_dc, agg.dc_mw_sum, np.nan)
    for fld, name in [("csi_y", "csi_share"), ("thin_film_y", "thin_film_share"), ("bifacial_y", "bifacial_share")]:
        cov = mw_coverage(gl, fld)
        val = (gl[fld] * gl.mw).groupby([gl.plant_id, gl.year]).sum(min_count=1) / mw
        agg[name] = np.where(cov >= COVERAGE_MIN, val, np.nan)
    agg = agg.reset_index()
    for fld in ["config", "dc_mw", "csi_y", "bifacial_y"]:
        agg = agg.merge(plant_src(gl, fld), on=["plant_id", "year"], how="left")
    agg = agg.rename(columns={"config_src": "tracking_share_src", "config_src_year_max": "tracking_share_src_year_max",
                              "csi_y_src": "module_tech_src", "csi_y_src_year_max": "module_tech_src_year_max",
                              "bifacial_y_src": "bifacial_share_src", "bifacial_y_src_year_max": "bifacial_share_src_year_max"})
    # plant-level missing when coverage rule fails although some generators were found
    agg.loc[agg.tracking_share.isna(), "tracking_share_src"] = "missing"
    agg.loc[agg.dc_mw.isna(), "dc_mw_src"] = "missing"
    agg.loc[agg.csi_share.isna(), "module_tech_src"] = "missing"
    agg.loc[agg.bifacial_share.isna(), "bifacial_share_src"] = "missing"
    agg = agg.drop(columns=["dc_mw_sum"])
    qa = {"pv_generator_years_joined": int(len(gl)), "duplicate_3_3_rows_dropped": dup,
          "generators_without_any_3_3_report": int(gl.config_src.eq("missing").sum())}
    return agg, qa


def wind_features(s: pd.DataFrame, gens: pd.DataFrame, det: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    keys = gens[(gens.tech == "wind_onshore")].merge(s[["plant_id", "year"]], on=["plant_id", "year"])
    keys = keys[["plant_id", "gen_id", "year", "mw"]].copy()
    assert not keys.duplicated(["plant_id", "gen_id", "year"]).any(), "duplicate WT generator-years in 860 extract"
    det = det[det.prime_mover.isin(["WT", "nan", "None"])].copy()
    dup = int(det.duplicated(["plant_id", "gen_id", "year"]).sum())
    det = det.drop_duplicates(["plant_id", "gen_id", "year"])
    bad_hub = det.hub_height_ft < HUB_HEIGHT_FT_MIN
    bad_hub_in_sample = int(det[bad_hub].merge(keys, on=["plant_id", "gen_id", "year"]).shape[0])
    det.loc[bad_hub, "hub_height_ft"] = np.nan
    gl = keys.copy()
    fields = ["hub_height_ft", "n_turbines", "turbine_manufacturer", "turbine_model", "design_wind_speed_mph",
              "wind_quality_class"]
    for fld in fields:
        r = nearest_report(keys[["plant_id", "gen_id", "year"]], det, fld)
        gl = gl.merge(r, on=["plant_id", "gen_id", "year"], how="left", validate="one_to_one")
    grp = gl.groupby(["plant_id", "year"])
    mw = grp.mw.sum()

    def wmean(fld):
        cov = mw_coverage(gl, fld)
        val = (gl[fld] * gl.mw).groupby([gl.plant_id, gl.year]).sum(min_count=1) / \
            gl.mw.where(gl[fld].notna()).groupby([gl.plant_id, gl.year]).sum()
        return pd.Series(np.where(cov >= COVERAGE_MIN, val, np.nan), index=cov.index)

    def predominant(fld):
        x = gl[gl[fld].notna()].groupby(["plant_id", "year", fld]).mw.sum().reset_index()
        x = x.sort_values(["plant_id", "year", "mw", fld], ascending=[True, True, False, True])
        x = x.drop_duplicates(["plant_id", "year"]).set_index(["plant_id", "year"])[fld]
        cov = mw_coverage(gl, fld)
        return x.reindex(cov.index).where(cov >= COVERAGE_MIN)

    agg = pd.DataFrame({"mw_gens_sum": mw, "n_wt_gens": grp.size()})
    agg["hub_height_m"] = wmean("hub_height_ft") * 0.3048
    agg["design_wind_speed_mph"] = wmean("design_wind_speed_mph")
    ntc = mw_coverage(gl, "n_turbines")
    agg["n_turbines"] = np.where(ntc >= COVERAGE_MIN, gl.n_turbines.groupby([gl.plant_id, gl.year]).sum(min_count=1), np.nan)
    agg["turbine_manufacturer"] = predominant("turbine_manufacturer")
    agg["turbine_model"] = predominant("turbine_model")
    agg["n_turbine_models"] = gl.turbine_model.groupby([gl.plant_id, gl.year]).nunique()
    agg["wind_quality_class"] = predominant("wind_quality_class")
    agg = agg.reset_index()
    for fld in fields:
        agg = agg.merge(plant_src(gl, fld), on=["plant_id", "year"], how="left")
    agg = agg.rename(columns={"hub_height_ft_src": "hub_height_m_src", "hub_height_ft_src_year_max": "hub_height_m_src_year_max"})
    for col, src in [("hub_height_m", "hub_height_m_src"), ("design_wind_speed_mph", "design_wind_speed_mph_src"),
                     ("n_turbines", "n_turbines_src"), ("turbine_manufacturer", "turbine_manufacturer_src"),
                     ("turbine_model", "turbine_model_src"), ("wind_quality_class", "wind_quality_class_src")]:
        agg.loc[agg[col].isna(), src] = "missing"
    qa = {"wt_generator_years_joined": int(len(gl)), "duplicate_3_2_rows_dropped": dup,
          "generators_without_any_3_2_report": int(gl.hub_height_ft_src.eq("missing").sum()),
          "hub_height_below_min_set_missing_all_rows": int(bad_hub.sum()),
          "hub_height_below_min_set_missing_sample_gen_years": bad_hub_in_sample}
    return agg, qa


def pooled_zone(s: pd.DataFrame, min_plants: int) -> pd.Series:
    n = s.groupby("price_zone").plant_id.nunique()
    keep = set(n[n >= min_plants].index)
    return s.price_zone.where(s.price_zone.isin(keep), "pool_" + s.price_zone.map(REGION))


def pooled_region(s: pd.DataFrame) -> pd.Series:
    r = s.price_zone.map(REGION)
    n = s.assign(r=r).groupby("r").plant_id.nunique()
    keep = set(n[n >= REGION_POOL_MIN_PLANTS].index)
    return r.where(r.isin(keep), "pool_small")


def finish_sw(tech: str, s: pd.DataFrame, feat: pd.DataFrame) -> pd.DataFrame:
    d = s.merge(feat, on=["plant_id", "year"], how="left", validate="one_to_one")
    assert np.allclose(d.mw_gens_sum, d.plant_capacity_mw), "generator MW sum != plant capacity (double counting?)"
    d["latitude"] = pd.to_numeric(d.lat, errors="coerce")
    d["longitude"] = pd.to_numeric(d.lon, errors="coerce")
    d["log_mw"] = np.log(d.plant_capacity_mw)
    d["gen_per_mw"] = d.gen_net_mwh / d.plant_capacity_mw
    d["log_gen_per_mw"] = np.log(d.gen_per_mw)
    bins, labels = SOLAR_VINTAGE_BINS if tech == "solar" else WIND_VINTAGE_BINS
    d["vintage_bin"] = pd.cut(d.cod_year_first, bins, labels=labels).astype(str)
    d["region"] = pooled_region(d)
    d["zone_pooled"] = pooled_zone(d, ZONE_POOL_MIN_PLANTS) if tech == "solar" else d["region"]
    d["gen_monthly_status"] = np.select([d.gen_respondent_freq.isin(["M", "AM"]), d.gen_respondent_freq.eq("A")],
                                        ["reported_monthly", "eia_imputed_monthly_annual_total_reported"], "unknown")
    if tech == "solar":
        d["dc_ac_ratio_raw"] = d.dc_mw / d.plant_capacity_mw
        ok = d.dc_ac_ratio_raw.between(*DC_AC_BOUNDS)
        d["dc_ac_ratio_flag"] = np.select([d.dc_ac_ratio_raw.isna(), ~ok], ["missing", "implausible_outside_bounds"], "ok")
        d["dc_ac_ratio"] = d.dc_ac_ratio_raw.where(ok)
        d["dc_ac_ratio_src"] = np.where(d.dc_ac_ratio.isna(), "missing", d.dc_mw_src)
        d["dc_ac_ratio_src_year_max"] = d.dc_mw_src_year_max
    else:
        d["turbine_rating_mw"] = d.plant_capacity_mw / d.n_turbines  # documented derived, not rotor diameter
    d = d.rename(columns=ZONE_RENAME)
    keep = [c for c in d.columns if not c.startswith(PROHIBITED_COLUMN_PREFIXES)
            and c not in ("lat", "lon", "plant_name", "plant_operator", "plant_tdso_name", "plant_ba_code",
                          "gen_status", "plant_partial_year", "gen_cf_realized")]
    d = d[keep].sort_values(["plant_id", "year"]).reset_index(drop=True)
    return d


# ====================================================================== gas
def gas_class(pms: set) -> str:
    if pms & {"CA", "CS"} and pms <= {"CA", "CT", "CS"}:
        return "CC"
    if pms == {"GT"}:
        return "CT_peaker"
    if pms == {"ST"}:
        return "steam"
    if pms == {"IC"}:
        return "IC"
    if pms & {"CA", "CS"}:
        return "CC_plus_other"
    return "mixed_or_ambiguous"


def gas_plant_frame(raw_gen: pd.DataFrame) -> pd.DataFrame:
    g = raw_gen[raw_gen["Energy Source 1"].eq("NG") & raw_gen["Prime Mover"].isin(GAS_PM)].copy()
    g["plant_id"] = pd.to_numeric(g["Plant Code"], errors="coerce").astype("Int64")
    g["mw"] = pd.to_numeric(g["Nameplate Capacity (MW)"], errors="coerce")
    g["op_year"] = pd.to_numeric(g["Operating Year"], errors="coerce")
    g["gen_id"] = g["Generator ID"].astype(str).str.strip()
    assert not g.duplicated(["plant_id", "gen_id", "year"]).any(), "duplicate NG generator-years"
    g["os_sb"] = g["Status"].isin(["OS", "SB"])
    grp = g.groupby(["plant_id", "year"])
    f = pd.DataFrame({
        "capacity_mw_ng_gens": grp.mw.sum(),
        "n_ng_gens": grp.gen_id.nunique(),
        "prime_movers": grp["Prime Mover"].agg(lambda s: "|".join(sorted(set(s)))),
        "gas_class": grp["Prime Mover"].agg(lambda s: gas_class(set(s))),
        "cod_year_first": grp.op_year.min(),
        "cod_year_last": grp.op_year.max(),
        "gens_coded_this_year": g.assign(c=g.op_year.eq(g.year)).groupby(["plant_id", "year"]).c.sum(),
        "mw_out_of_service_or_standby_share": (g.mw.where(g.os_sb, 0.0).groupby([g.plant_id, g.year]).sum()
                                               / grp.mw.sum()),
    })
    f["cod_year_wtd"] = (g.mw * g.op_year).groupby([g.plant_id, g.year]).sum() / grp.mw.sum()
    f = f.reset_index().sort_values(["plant_id", "year"])
    f["mw_prev"] = f.groupby("plant_id").capacity_mw_ng_gens.shift()
    f["mw_change_pct"] = f.capacity_mw_ng_gens / f.mw_prev - 1
    f["partial_year_07"] = (f.cod_year_first.eq(f.year) | (f.gens_coded_this_year > 0)
                            | (f.mw_change_pct.abs() > GAS_MW_CHANGE_PARTIAL))
    f["class_changed_over_panel"] = f.groupby("plant_id").gas_class.transform("nunique") > 1
    return f


def gas_fuel_frame(fuel: pd.DataFrame) -> pd.DataFrame:
    ng = fuel[fuel.fuel.eq("NG")]
    gng = ng.groupby(["plant_id", "year"])
    out = pd.DataFrame({
        "elec_fuel_mmbtu": gng.elec_fuel_mmbtu.sum(min_count=1),
        "total_fuel_mmbtu": gng.total_fuel_mmbtu.sum(min_count=1),
        "netgen_ng_923_annual": gng.netgen_mwh.sum(min_count=1),
    })
    other = fuel[~fuel.fuel.eq("NG")].groupby(["plant_id", "year"]).netgen_mwh.sum(min_count=1)
    out["netgen_other_fuel_gas_pm"] = other.reindex(out.index).fillna(0.0)
    out["chp"] = fuel.assign(c=fuel.chp.eq("Y")).groupby(["plant_id", "year"]).c.any().reindex(out.index).fillna(False)
    pos = out.netgen_ng_923_annual.clip(lower=0) + out.netgen_other_fuel_gas_pm.clip(lower=0)
    out["ng_gen_share"] = np.where(pos > 0, out.netgen_ng_923_annual.clip(lower=0) / pos, np.nan)
    return out.reset_index()


def build_gas(matched: pd.DataFrame, raw_gen: pd.DataFrame, fuel: pd.DataFrame):
    pf = gas_plant_frame(raw_gen)
    d = matched[matched.tech == "gas"].merge(pf, on=["plant_id", "year"], how="left", validate="one_to_one",
                                            indicator=True)
    assert (d._merge == "both").all(), "matched gas rows without an 860 NG generator frame"
    assert np.allclose(d.plant_capacity_mw, d.capacity_mw_ng_gens), "gas capacity mismatch vs 06"
    d = d.drop(columns=["_merge", "capacity_mw_ng_gens"])
    d = d.merge(gas_fuel_frame(fuel), on=["plant_id", "year"], how="left", validate="one_to_one")
    d["hours_in_year"] = hours_in_year(d.year)
    d["cf_annual"] = d.gen_net_mwh / (d.plant_capacity_mw * d.hours_in_year)
    steps_common = [("matched_high_medium", np.ones(len(d), bool)),
                    (f"capacity_mw_ge_{MIN_MW['gas']:g}", d.plant_capacity_mw >= MIN_MW["gas"]),
                    ("full_operating_year_06 (first operating year of the plant)", ~d.plant_partial_year),
                    ("full_operating_year_07 (no generator coded this year, MW change <= 5%)", ~d.partial_year_07),
                    ("gen_status_ok_and_positive", d.gen_status.eq("ok") & (d.gen_net_mwh > 0)),
                    ("cf_le_1 (physical bound)", d.cf_annual <= 1.0)]
    keep = np.ones(len(d), bool)
    log = []
    for name, mask in steps_common:
        keep &= np.asarray(mask, bool)
        s = d[keep]
        log.append({"step": name, "rows": int(len(s)), "plants": int(s.plant_id.nunique()),
                    "by_class_rows": {k: int(v) for k, v in s.gas_class.value_counts().sort_index().items()}})
    elig = d[keep].copy()
    # heat rate (MMBtu/MWh): NG electricity fuel / NG net generation of NG prime movers (annual, EIA-923 Page 1)
    elig["heat_rate_mmbtu_per_mwh"] = np.where((elig.netgen_ng_923_annual > 0) & (elig.elec_fuel_mmbtu > 0),
                                               elig.elec_fuel_mmbtu / elig.netgen_ng_923_annual, np.nan)
    lo = elig.gas_class.map(lambda c: HR_CLASS_BOUNDS.get(c, (np.nan, np.nan))[0])
    hi = elig.gas_class.map(lambda c: HR_CLASS_BOUNDS.get(c, (np.nan, np.nan))[1])
    hr = elig.heat_rate_mmbtu_per_mwh
    elig["chp"] = elig.chp.astype("boolean").fillna(False).astype(bool)
    elig["hr_flag"] = np.select(
        [np.asarray(c, bool) for c in [hr.isna(), hr < HR_PHYSICAL_MIN, elig.chp, elig.ng_gen_share < NG_SHARE_MIN,
                                       (hr < lo) | (hr > hi)]],
        ["no_fuel_or_generation", "physically_impossible", "chp_fuel_allocation", "mixed_fuel_ng_share_lt_0.95",
         "implausible_for_class"], "ok")
    elig["hr_eligible"] = elig.hr_flag.eq("ok")
    elig["gen_923_consistency_ratio"] = elig.netgen_ng_923_annual / elig.gen_net_mwh
    elig["region"] = elig.price_zone.map(REGION)
    elig["vintage_bin"] = pd.cut(elig.cod_year_wtd, GAS_VINTAGE_BINS[0], labels=GAS_VINTAGE_BINS[1]).astype(str)
    elig["age"] = elig.year - elig.cod_year_wtd
    elig["log_mw"] = np.log(elig.plant_capacity_mw)
    elig["gen_monthly_status"] = np.select(
        [elig.gen_respondent_freq.isin(["M", "AM"]), elig.gen_respondent_freq.eq("A")],
        ["reported_monthly", "eia_imputed_monthly_annual_total_reported"], "unknown")
    drop = ("plant_name", "plant_operator", "plant_tdso_name", "plant_ba_code", "gen_status", "plant_partial_year",
            "gen_cf_realized", "mw_prev")
    elig = elig.rename(columns=ZONE_RENAME)
    elig = elig[[c for c in elig.columns if not c.startswith(PROHIBITED_COLUMN_PREFIXES) and c not in drop]]
    excluded = {k: {"rows": int(len(v)), "plants": int(v.plant_id.nunique())}
                for k, v in elig[~elig.gas_class.isin(["CC", "CT_peaker"])].groupby("gas_class")}
    cc = elig[elig.gas_class.eq("CC")].sort_values(["plant_id", "year"]).reset_index(drop=True)
    ct = elig[elig.gas_class.eq("CT_peaker")].sort_values(["plant_id", "year"]).reset_index(drop=True)
    return cc, ct, log, excluded


# ====================================================================== validation folds
def _plant_order(plants, tech: str) -> list:
    return sorted(plants, key=lambda p: hashlib.sha256(f"{FOLD_SEED}|{tech}|{int(p)}".encode()).hexdigest())


def plant_kfold(s: pd.DataFrame, tech: str, strat: str, k: int = K_FOLDS) -> dict:
    """Deterministic plant-grouped, stratum-balanced fold id per plant."""
    pl = s.groupby("plant_id")[strat].agg(lambda x: x.mode().iloc[0])
    fold, i = {}, 0
    for st in sorted(pl.unique()):
        for p in _plant_order(pl.index[pl == st], tech):
            fold[int(p)] = i % k
            i += 1
    return fold


def make_folds(s: pd.DataFrame, tech: str, strat: str, vintage: bool, lozo_col: str) -> pd.DataFrame:
    rows = []
    base = s[["plant_id", "year"]].copy()

    def add(scheme, split, role):
        b = base.assign(tech=tech, scheme=scheme, split_id=str(split), role=role)
        rows.append(b)

    fold = plant_kfold(s, tech, strat)
    fid = s.plant_id.map(fold)
    for f in range(K_FOLDS):
        add("plant_kfold5" if not tech.startswith("gas") else "gas_class_plant_kfold5", f,
            np.where(fid == f, "test", "train"))
    if vintage:
        role = np.select([s.cod_year_first >= VINTAGE_HOLDOUT_YEAR, s.cod_year_first < VINTAGE_HOLDOUT_YEAR],
                         ["test", "train"], "excluded")
        add("vintage_holdout_2020", "cod_ge_2020", role)
    for T in ROLLING_ORIGINS[tech]:
        add("rolling_origin", T, np.select([s.year <= T, s.year == T + 1], ["train", "test"], "excluded"))
        seen = set(s.plant_id[s.year <= T])
        add("rolling_origin_newplant", T,
            np.select([s.year <= T, (s.year == T + 1) & ~s.plant_id.isin(seen)], ["train", "test"], "excluded"))
    for z in sorted(s[lozo_col].unique()):
        add("leave_one_zone_out", z, np.where(s[lozo_col] == z, "test", "train"))
    out = pd.concat(rows, ignore_index=True)
    return out[["tech", "scheme", "split_id", "plant_id", "year", "role"]]


FEATURE_PROVENANCE = {
    "observed": {
        "plant_capacity_mw": "EIA-860 3_1 nameplate, sum of operable generators of the technology",
        "latitude/longitude": "EIA-860 2_Plant", "cod_year_first": "EIA-860 earliest generator operating year",
        "hub_height_m": "EIA-860 3_2 Turbine Hub Height (feet) x 0.3048, MW-weighted over generators; generator "
                        "values < 150 ft treated as not reported (suspected unit-entry error)",
        "design_wind_speed_mph": "EIA-860 3_2, MW-weighted", "wind_quality_class": "EIA-860 3_2, predominant by MW",
        "turbine_manufacturer/turbine_model": "EIA-860 3_2, predominant by MW", "n_turbines": "EIA-860 3_2 (field from 2015)",
        "elec_fuel_mmbtu": "EIA-923 Page 1 'Elec Fuel Consumption MMBtu', NG fuel rows of NG prime movers",
        "chp": "EIA-923 Page 1 Combined Heat and Power flag (any row Y)"},
    "documented_derived": {
        "tracking_share": "MW share of PV generators flagged single/dual-axis (mixed tracking+fixed generators count 0.5); "
                          "requires >= 99% of plant MW with a configuration flag",
        "dc_mw / dc_ac_ratio": "sum of EIA-860 3_3 DC MW (2013-14 field 'Net Capacity Under STC (MW)', 2015+ 'DC Net "
                               "Capacity (MW)') / AC nameplate; requires >= 99% MW coverage; outside [0.9, 2.0] -> missing",
        "csi_share / thin_film_share / bifacial_share": "MW share of generators flagged Y (bifacial field exists 2023+)",
        "turbine_rating_mw": "plant AC MW / number of turbines (not rotor diameter)",
        "heat_rate_mmbtu_per_mwh": "elec_fuel_mmbtu / netgen_ng_923_annual (annual average incl. starts and part load)",
        "ng_gen_share": "NG net generation / all-fuel net generation of NG prime movers",
        "cf_annual": "annual net MWh / (MW x hours in year); TARGET-side, never a predictor (except G-HR part-load term)",
        "vintage_bin / zone_pooled / region": "fixed bin edges and pooling rules (constants in manifest)"},
    "backfilled_other_year": "generator-level design attribute absent in the same-year report, taken from the nearest "
                             "other-year report of the same generator (ties: earlier); *_src_year_max keeps the source year",
    "missing": "no report for >= 99% of plant MW, or rule failed; never filled",
    "eia_imputed_monthly": "annual ('A') respondents: monthly EIA-923 values are EIA imputations; samples keep annual "
                           "totals only; gen_monthly_status marks rows whose monthly profile must not be used",
}

PLANT_GROUPED = {"plant_kfold5", "gas_class_plant_kfold5", "vintage_holdout_2020", "rolling_origin_newplant",
                 "leave_one_zone_out"}


def check_folds(folds: pd.DataFrame) -> dict:
    res = {}
    assert not folds.duplicated(["tech", "scheme", "split_id", "plant_id", "year"]).any(), "duplicate fold rows"
    for (t, sc, sp), d in folds.groupby(["tech", "scheme", "split_id"]):
        tr, te = d[d.role == "train"], d[d.role == "test"]
        if sc in PLANT_GROUPED:
            overlap = set(tr.plant_id) & set(te.plant_id)
            assert not overlap, f"plant leakage {t}/{sc}/{sp}: {len(overlap)} plants in train and test"
        if sc.startswith("rolling_origin") and len(te):
            assert tr.year.max() < te.year.min(), f"temporal leakage {t}/{sc}/{sp}"
        res[f"{t}|{sc}|{sp}"] = {"train_rows": int(len(tr)), "train_plants": int(tr.plant_id.nunique()),
                                 "test_rows": int(len(te)), "test_plants": int(te.plant_id.nunique())}
    for (t, sc), d in folds[folds.scheme.isin(["plant_kfold5", "gas_class_plant_kfold5"])].groupby(["tech", "scheme"]):
        n_test = d[d.role == "test"].groupby(["plant_id", "year"]).size()
        assert (n_test == 1).all(), f"{t}/{sc}: a row is not in exactly one test fold"
    return res


# ====================================================================== spec registry checks
QUEUE_USABLE = {"zone_pooled", "region", "year", "log_mw", "vintage_bin"}
DEVELOPER_DETAIL = {"tracking_share", "dc_ac_ratio", "latitude", "longitude", "hub_height_m", "design_wind_speed_mph",
                    "wind_quality_class", "turbine_rating_mw", "n_turbines"}


def check_specs(spec: dict, samples: dict) -> dict:
    prohibited = set(spec["prohibited_predictors"])
    out = {}
    for tech, key in [("solar", "solar"), ("wind_onshore", "wind_onshore")]:
        cols = set(samples[tech].columns)
        for name, sp in spec[key].items():
            if not isinstance(sp, dict):
                continue
            feats = set(sp["fixed_effects"]) | set(sp["continuous"]) | set(sp.get("bins", []))
            missing = feats - cols
            assert not missing, f"{name}: features not in sample: {missing}"
            bad = feats & prohibited
            assert not bad, f"{name}: prohibited predictors {bad}"
            assert not any(f.startswith(PROHIBITED_COLUMN_PREFIXES) for f in feats), f"{name}: price predictor"
            if sp["class"] == "queue_usable":
                assert feats <= QUEUE_USABLE, f"{name}: queue-usable spec uses {feats - QUEUE_USABLE}"
            usable = samples[tech].dropna(subset=list(feats - {"year"}))
            out[f"{tech}|{name}"] = {"features": sorted(feats), "class": sp["class"],
                                     "complete_case_rows": int(len(usable)),
                                     "complete_case_plants": int(usable.plant_id.nunique())}
    return out


# ====================================================================== missingness / variation
def missingness(s: pd.DataFrame, feats: list[str]) -> dict:
    out = {}
    for f in feats:
        src = f"{f}_src"
        if src in s:
            st = s[src].fillna("missing")
        else:
            st = pd.Series(np.where(s[f].isna(), "missing", "observed_same_year"), index=s.index)
        by_year = pd.crosstab(s.year, st, normalize="index").round(3)
        out[f] = {"overall": {k: round(float(v), 3) for k, v in st.value_counts(normalize=True).items()},
                  "by_year": {int(y): {k: float(v) for k, v in r.items() if v > 0} for y, r in by_year.iterrows()}}
    return out


def variation(s: pd.DataFrame, feats: list[str]) -> dict:
    out = {}
    pl = s.sort_values("year").groupby("plant_id").last()
    for f in feats:
        x = pl[f].dropna()
        if x.empty:
            out[f] = {"plants_non_missing": 0}
            continue
        vc = x.value_counts(normalize=True)
        out[f] = {"plants_non_missing": int(len(x)), "distinct_values": int(x.nunique()),
                  "modal_share": round(float(vc.iloc[0]), 3)}
        if pd.api.types.is_numeric_dtype(x):
            out[f].update({"p10": round(float(x.quantile(.1)), 3), "median": round(float(x.median()), 3),
                           "p90": round(float(x.quantile(.9)), 3), "sd": round(float(x.std()), 3)})
    return out


def describe(s: pd.DataFrame) -> dict:
    return {"rows": int(len(s)), "plants": int(s.plant_id.nunique()), "zones": int(s.pricing_zone.nunique()),
            "years": [int(s.year.min()), int(s.year.max())],
            "rows_by_year": {int(k): int(v) for k, v in s.year.value_counts().sort_index().items()},
            "plants_by_zone": {k: int(v) for k, v in s.groupby("pricing_zone").plant_id.nunique().sort_values(ascending=False).items()},
            "capacity_mw_p10_p50_p90": [round(float(q), 1) for q in s.plant_capacity_mw.quantile([.1, .5, .9])],
            "cf_p05_p50_p95": [round(float(q), 3) for q in s.cf_annual.quantile([.05, .5, .95])],
            "gen_monthly_status_rows": {k: int(v) for k, v in s.gen_monthly_status.value_counts().items()},
            "duplicate_plant_years": int(s.duplicated(["plant_id", "year"]).sum())}


# ====================================================================== build
INPUTS = ["eia_pjm_matched_panel_v1.parquet", "panel_plant_tech_year.parquet", "eia_generators.parquet",
          "_raw_gen.parquet", "_raw_g923_gas.parquet", "_raw_07_860_solar.parquet", "_raw_07_860_wind.parquet",
          "_raw_07_923_gas_fuel.parquet"]


def build_all(out_dir: Path = OUT, write: bool = True) -> dict:
    rd = lambda n: pd.read_parquet(OUT / n)  # noqa: E731
    matched, panel, gens = rd(INPUTS[0]), rd(INPUTS[1]), rd(INPUTS[2])
    raw_gen, sol_det, wind_det, gas_fuel = rd(INPUTS[3]), rd(INPUTS[5]), rd(INPUTS[6]), rd(INPUTS[7])
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    assert not matched.duplicated(["plant_id", "tech", "year"]).any()

    s_base, s_log = base_sample("solar", matched, panel)
    s_feat, s_qa = solar_features(s_base, gens, sol_det)
    solar = finish_sw("solar", s_base, s_feat)
    w_base, w_log = base_sample("wind_onshore", matched, panel)
    w_feat, w_qa = wind_features(w_base, gens, wind_det)
    wind = finish_sw("wind_onshore", w_base, w_feat)
    cc, ct, g_log, g_excl = build_gas(matched, raw_gen, gas_fuel)
    samples = {"solar": solar, "wind_onshore": wind, "gas_cc": cc, "gas_ct": ct}
    for k, s in samples.items():
        assert not s.duplicated(["plant_id", "year"]).any(), f"{k}: duplicate plant-years"
        assert not [c for c in s.columns if c.startswith(PROHIBITED_COLUMN_PREFIXES)], f"{k}: price columns present"

    folds = pd.concat([
        make_folds(solar, "solar", "zone_pooled", True, "zone_pooled"),
        make_folds(wind, "wind_onshore", "region", True, "region"),
        make_folds(cc, "gas_cc", "region", False, "region"),
        make_folds(ct, "gas_ct", "region", False, "region"),
    ], ignore_index=True)
    fold_balance = check_folds(folds)
    spec_check = check_specs(spec, samples)

    feats_solar = ["log_mw", "vintage_bin", "zone_pooled", "latitude", "longitude", "tracking_share", "dc_ac_ratio",
                   "csi_share", "bifacial_share"]
    feats_wind = ["log_mw", "vintage_bin", "region", "hub_height_m", "n_turbines", "turbine_rating_mw",
                  "turbine_manufacturer", "turbine_model", "design_wind_speed_mph", "wind_quality_class"]
    feats_gas = ["log_mw", "vintage_bin", "region", "heat_rate_mmbtu_per_mwh", "elec_fuel_mmbtu", "ng_gen_share"]
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "status": "research only; no model fitted; plant-level outputs git-ignored; no PJM price columns",
        "spec_registry": {"path": str(SPEC_PATH.relative_to(ROOT)).replace("\\", "/"),
                          "sha256": _sha256_file(SPEC_PATH), "version": spec["registry_version"]},
        "code_sha256": _sha256_file(Path(__file__)),
        "inputs": {n: _sha256_file(OUT / n) for n in INPUTS},
        "raw_workbook_sources": json.loads((OUT / "_raw_07_sources.json").read_text(encoding="utf-8"))
        if (OUT / "_raw_07_sources.json").exists() else "missing (run extract)",
        "constants": {"MIN_MW": MIN_MW, "CF_BOUNDS": CF_BOUNDS, "MW_CHANGE_MAX": MW_CHANGE_MAX,
                      "GAS_MW_CHANGE_PARTIAL": GAS_MW_CHANGE_PARTIAL, "DC_AC_BOUNDS": DC_AC_BOUNDS,
                      "COVERAGE_MIN": COVERAGE_MIN, "HUB_HEIGHT_FT_MIN": HUB_HEIGHT_FT_MIN, "HR_PHYSICAL_MIN": HR_PHYSICAL_MIN,
                      "HR_CLASS_BOUNDS": HR_CLASS_BOUNDS, "NG_SHARE_MIN": NG_SHARE_MIN,
                      "VINTAGE_HOLDOUT_YEAR": VINTAGE_HOLDOUT_YEAR, "K_FOLDS": K_FOLDS, "FOLD_SEED": FOLD_SEED,
                      "ROLLING_ORIGINS": {k: list(v) for k, v in ROLLING_ORIGINS.items()},
                      "ZONE_POOL_MIN_PLANTS": ZONE_POOL_MIN_PLANTS, "REGION_POOL_MIN_PLANTS": REGION_POOL_MIN_PLANTS,
                      "REGION": REGION},
        "category_pooling_note": "zone_pooled / region pooling uses clean-sample plant COUNTS only (no target values); frozen here",
        "rolling_origin_note": "developer-detail features flagged backfilled_other_year with *_src_year_max > T are "
                               "future reports for origin T and must be masked to missing in rolling-origin runs",
        "feature_provenance": FEATURE_PROVENANCE,
        "filters": {"solar": s_log, "wind_onshore": w_log, "gas": g_log},
        "gas_excluded_classes": g_excl,
        "join_qa": {"solar": s_qa, "wind_onshore": w_qa},
        "samples": {k: describe(v) for k, v in samples.items()},
        "zone_pooling": {"solar_zone_pooled_plants": {k: int(v) for k, v in solar.groupby("zone_pooled").plant_id.nunique().items()},
                         "wind_region_plants": {k: int(v) for k, v in wind.groupby("region").plant_id.nunique().items()}},
        "missingness": {"solar": missingness(solar, feats_solar), "wind_onshore": missingness(wind, feats_wind),
                        "gas_cc": missingness(cc, feats_gas), "gas_ct": missingness(ct, feats_gas)},
        "variation": {"solar": variation(solar, ["tracking_share", "dc_ac_ratio", "csi_share", "bifacial_share", "latitude"]),
                      "wind_onshore": variation(wind, ["hub_height_m", "design_wind_speed_mph", "wind_quality_class",
                                                       "turbine_rating_mw", "turbine_manufacturer", "n_turbine_models"])},
        "gas_heat_rate": {k: {"hr_flag_rows": {a: int(b) for a, b in v.hr_flag.value_counts().items()},
                              "hr_eligible_rows": int(v.hr_eligible.sum()),
                              "hr_eligible_plants": int(v[v.hr_eligible].plant_id.nunique()),
                              "hr_eligible_p10_p50_p90": [round(float(q), 3) for q in
                                                          v.loc[v.hr_eligible, "heat_rate_mmbtu_per_mwh"].quantile([.1, .5, .9])],
                              "gen_923_consistency_ratio_p01_p50_p99": [round(float(q), 4) for q in
                                                                        v.gen_923_consistency_ratio.quantile([.01, .5, .99])]}
                          for k, v in {"gas_cc": cc, "gas_ct": ct}.items()},
        "spec_check": spec_check,
        "fold_balance": fold_balance,
        "leakage_assertions": ["unique (plant_id, year) per sample", "no price_* columns in samples",
                               "no plant in both train and test for plant-grouped schemes",
                               "rolling origin: max(train year) < min(test year)",
                               "each row in exactly one k-fold test fold",
                               "spec features exist, none prohibited, queue-usable specs use queue-usable features only",
                               "no data-derived screening thresholds in sample build (constants only)"],
    }
    keys = {"solar": ["plant_id", "year"], "wind_onshore": ["plant_id", "year"], "gas_cc": ["plant_id", "year"],
            "gas_ct": ["plant_id", "year"]}
    names = {"solar": "solar_estimation_sample_v1.parquet", "wind_onshore": "wind_estimation_sample_v1.parquet",
             "gas_cc": "gas_cc_estimation_sample_v1.parquet", "gas_ct": "gas_ct_estimation_sample_v1.parquet"}
    manifest["outputs"] = {names[k]: {"content_sha256": content_hash(v, keys[k]), "rows": int(len(v)),
                                      "columns": list(v.columns)} for k, v in samples.items()}
    fk = ["tech", "scheme", "split_id", "plant_id", "year"]
    manifest["outputs"]["financial_validation_folds_v1.parquet"] = {"content_sha256": content_hash(folds, fk),
                                                                    "rows": int(len(folds)),
                                                                    "columns": list(folds.columns)}
    if write:
        for k, v in samples.items():
            v.to_parquet(out_dir / names[k], index=False)
        folds.sort_values(fk).reset_index(drop=True).to_parquet(out_dir / "financial_validation_folds_v1.parquet", index=False)
        for n in list(manifest["outputs"]):
            manifest["outputs"][n]["file_sha256"] = _sha256_file(out_dir / n)
        (out_dir / "financial_sample_manifest_v1.json").write_text(json.dumps(manifest, indent=1, default=str),
                                                                   encoding="utf-8")
    return {"samples": samples, "folds": folds, "manifest": manifest}


def summary(res: dict) -> str:
    m = res["manifest"]
    lines = []
    for t, steps in m["filters"].items():
        lines.append(f"== {t}")
        for s in steps:
            lines.append(f"   {s['step'][:80]:80s} rows={s['rows']:6d} plants={s['plants']:5d}"
                         + (f" zones={s['zones']}" if "zones" in s else f" {s.get('by_class_rows', '')}"))
    for k, d in m["samples"].items():
        lines.append(f"{k}: rows={d['rows']} plants={d['plants']} zones={d['zones']} dup={d['duplicate_plant_years']}")
    return "\n".join(lines)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "extract":
        extract()
    elif cmd == "build":
        r = build_all()
        txt = summary(r)
        print(txt)
        (OUT / "07_build_summary.txt").write_text(txt, encoding="utf-8")
    else:
        raise SystemExit("usage: py 07_estimation_samples.py [extract|build]")

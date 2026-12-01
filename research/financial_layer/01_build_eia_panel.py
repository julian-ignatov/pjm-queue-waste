"""Layer 3, step 1: PJM solar / onshore-wind operating panel from EIA-860 + EIA-923 (2013-2025).

Research only. Reads the original EIA workbooks (canonical source, no PUDL) and writes
row-level outputs to research/financial_layer/outputs/ (git-ignored).

Inputs (not in Git):
  EIA_DIR  folder holding 860/eia860YYYY/ and 923/f923_YYYY/ (unzipped EIA downloads)
           default: data/raw/eia
Outputs:
  outputs/eia_generators.parquet   generator x year, PJM BA, solar/wind (+ other techs at those plants)
  outputs/eia_gen923_monthly.parquet  plant x tech x year x month net generation (Page 1)
  outputs/panel_plant_tech_year.parquet  the analysis panel (grain: EIA plant x tech x year)

Every transformation is listed in TRANSFORMS and echoed to outputs/01_build_log.txt.
"""

import glob
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EIA = Path(os.environ.get("EIA_DIR", ROOT / "data" / "raw" / "eia"))
OUT = HERE / "outputs"
OUT.mkdir(exist_ok=True)
YEARS = range(2013, 2026)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

LOG = []


def log(msg):
    print(msg)
    LOG.append(msg)


TRANSFORMS = [
    "T1  EIA-860 2___Plant and 3_1_Generator (Operable tab) read per year, header row 2 (index 1).",
    "T2  Column names normalised (whitespace/newlines collapsed); only fields present in all years used.",
    "T3  Technology from prime mover: PV -> solar; WT -> wind_onshore; WS (offshore) excluded; "
    "BA/battery etc. kept only to flag multi-technology plants. (860 'Technology' text absent in 2013.)",
    "T4  PJM filter: plant 'Balancing Authority Code' == 'PJM' in that 860 year.",
    "T5  Generator status: Operable tab only (OP, SB, OS, OA). Proposed / retired tabs not used.",
    "T6  Plant x tech x year: nameplate MW = sum of operable generators; COD proxy = capacity-weighted "
    "and earliest/latest generator operating year-month; node field = distinct non-blank strings.",
    "T7  EIA-923 Page 1, header row 6 (index 5): rows with prime mover PV (fuel SUN) -> solar, WT (fuel WND) -> wind. "
    "Monthly 'Netgen' summed to plant x tech x month. Respondent frequency from Page 1 (2014+) or Page 6 plant frame (2013).",
    "T8  Join 860 plant-tech-year to 923 plant-tech-year on (plant id, tech, year). No allocation to generators.",
    "T9  Partial years: plant-tech-year flagged partial if any generator's operating year == panel year "
    "(first-year ramp) or MW changed vs prior year by >5%. Exposure hours count from the earliest COD month for first years.",
    "T10 Realized CF = annual net gen / (nameplate MW x hours of exposure). Full-year CF only for non-partial years.",
    "T11 No values imputed. Missing 923 rows stay missing (gen_status='no_923_row').",
]


def norm_cols(df):
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    return df


def read_860(y):
    d = EIA / "860" / f"eia860{y}"
    plant = norm_cols(pd.read_excel(d / f"2___Plant_Y{y}.xlsx", header=1, dtype=str))
    gen = norm_cols(pd.read_excel(d / f"3_1_Generator_Y{y}.xlsx", sheet_name="Operable", header=1, dtype=str))
    plant = plant[[
        "Plant Code", "Plant Name", "Utility Name", "State", "County", "Latitude", "Longitude",
        "Balancing Authority Code", "Transmission or Distribution System Owner",
        "Transmission or Distribution System Owner ID", "Grid Voltage (kV)",
    ]].copy()
    keep = ["Plant Code", "Generator ID", "Prime Mover", "Energy Source 1", "Nameplate Capacity (MW)",
            "Summer Capacity (MW)", "Status", "Operating Month", "Operating Year",
            "RTO/ISO LMP Node Designation",
            "RTO/ISO Location Designation for Reporting Wholesale Sales Data to FERC"]
    if "Technology" in gen.columns:
        keep.append("Technology")
    gen = gen[keep].copy()
    gen["year"] = y
    plant["year"] = y
    return plant, gen


def tech_of(pm):
    return {"PV": "solar", "WT": "wind_onshore", "WS": "wind_offshore", "BA": "battery"}.get(pm, "other")


def read_923(y):
    f = glob.glob(str(EIA / "923" / f"f923_{y}" / "EIA923_Schedules_2_3_4_5*.xlsx"))[0]
    p1 = norm_cols(pd.read_excel(f, sheet_name="Page 1 Generation and Fuel Data", header=5, dtype=str))
    ren = {}
    for c in p1.columns:
        m = re.match(r"Netgen[ _]?([A-Za-z]+)$", c)
        if m:
            ren[c] = "ng_" + m.group(1)[:3].title()
    p1 = p1.rename(columns=ren)
    pm = [c for c in p1.columns if c.startswith("Reported") and "Prime" in c][0]
    fu = [c for c in p1.columns if c.startswith("Reported") and "Fuel" in c][0]
    freq_col = [c for c in p1.columns if "Respondent" in c]
    ba_col = [c for c in p1.columns if c.startswith("Balancing")]
    p1 = p1[p1[pm].isin(["PV", "WT"])].copy()
    out = pd.DataFrame({
        "plant_id": p1["Plant Id"].astype(int),
        "pm": p1[pm], "fuel": p1[fu],
        "freq": p1[freq_col[0]] if freq_col else np.nan,
        "ba_923": p1[ba_col[0]] if ba_col else np.nan,
    })
    for m in MONTHS:
        out[m] = pd.to_numeric(p1["ng_" + m], errors="coerce").values
    out["year"] = y
    if not freq_col:  # 2013: frequency lives on the Page 6 plant frame
        pf = norm_cols(pd.read_excel(f, sheet_name="Page 6 Plant Frame", header=4, dtype=str))
        fc = [c for c in pf.columns if "Frequency" in c][0]
        idc = [c for c in pf.columns if "Plant Id" in c][0]
        fm = dict(zip(pf[idc].astype(int), pf[fc]))
        out["freq"] = out.plant_id.map(fm)
    return out


def main():
    for t in TRANSFORMS:
        log(t)
    cache = [OUT / f"_raw_{k}.parquet" for k in ("plant", "gen", "g923")]
    if all(c.exists() for c in cache) and not os.environ.get("REBUILD"):
        plant, gen, g9 = (pd.read_parquet(c) for c in cache)
        log("raw EIA reads loaded from cache (set REBUILD=1 to re-read workbooks)")
    else:
        plants, gens, g923 = [], [], []
        for y in YEARS:
            p, g = read_860(y)
            plants.append(p)
            gens.append(g)
            g923.append(read_923(y))
            log(f"read {y}: 860 plants={len(p)} gens={len(g)}; 923 PV/WT rows={len(g923[-1])}")
        plant = pd.concat(plants, ignore_index=True)
        gen = pd.concat(gens, ignore_index=True)
        g9 = pd.concat(g923, ignore_index=True)
        for df, c in zip((plant, gen, g9), cache):
            df.astype({k: str for k in df.columns if df[k].dtype == object}).to_parquet(c, index=False)

    plant = plant.rename(columns={
        "Plant Code": "plant_id", "Plant Name": "plant_name", "Utility Name": "operator_name",
        "State": "state", "County": "county", "Latitude": "lat", "Longitude": "lon",
        "Balancing Authority Code": "ba_code", "Transmission or Distribution System Owner": "tdso_name",
        "Transmission or Distribution System Owner ID": "tdso_id", "Grid Voltage (kV)": "grid_kv"})
    plant = plant[plant.plant_id.notna() & plant.plant_id.str.strip().str.isdigit()]
    plant["plant_id"] = plant.plant_id.astype(int)
    gen = gen.rename(columns={
        "Plant Code": "plant_id", "Generator ID": "gen_id", "Prime Mover": "pm", "Energy Source 1": "es1",
        "Nameplate Capacity (MW)": "mw", "Summer Capacity (MW)": "summer_mw", "Status": "status",
        "Operating Month": "op_month", "Operating Year": "op_year",
        "RTO/ISO LMP Node Designation": "lmp_node",
        "RTO/ISO Location Designation for Reporting Wholesale Sales Data to FERC": "ferc_loc",
        "Technology": "technology_text"})
    gen = gen[gen.plant_id.notna() & gen.plant_id.str.strip().str.isdigit()]
    gen["plant_id"] = gen.plant_id.astype(int)
    for c in ["mw", "summer_mw", "op_month", "op_year"]:
        gen[c] = pd.to_numeric(gen[c], errors="coerce")
    for c in ["lmp_node", "ferc_loc"]:
        gen[c] = gen[c].where(gen[c].notna(), "").astype(str).str.strip()
        gen.loc[gen[c].isin(["", ".", "nan", "None", "N/A", "NA", "X"]), c] = ""
    gen["tech"] = gen.pm.map(tech_of)

    gen = gen.merge(plant, on=["plant_id", "year"], how="left")
    gen_pjm = gen[gen.ba_code.eq("PJM")].copy()
    pjm_plants = set(gen_pjm.plant_id[gen_pjm.tech.isin(["solar", "wind_onshore"])])
    gen_pjm = gen_pjm[gen_pjm.plant_id.isin(pjm_plants)]
    gen_pjm.to_parquet(OUT / "eia_generators.parquet", index=False)
    # also keep same-state non-PJM solar/wind generators as matching candidates (BA label check)
    gen[gen.tech.isin(["solar", "wind_onshore"])].to_parquet(OUT / "eia_generators_all_ba.parquet", index=False)
    log(f"PJM plants with solar/wind generators (any year): {len(pjm_plants)}")

    # ---- plant x tech x year (860)
    st = gen_pjm[gen_pjm.tech.isin(["solar", "wind_onshore"])].copy()
    st["yr"] = st.year
    st["ym"] = st.op_year * 12 + (st.op_month.fillna(6) - 1)
    techs_at_plant = gen_pjm.groupby(["plant_id", "year"]).tech.agg(lambda s: "|".join(sorted(set(s))))

    def agg(g):
        mw = g.mw.sum()
        nodes = sorted(set(g.lmp_node) - {""})
        return pd.Series({
            "plant_name": g.plant_name.iloc[0], "operator_name": g.operator_name.iloc[0],
            "state": g.state.iloc[0], "county": g.county.iloc[0], "lat": g.lat.iloc[0], "lon": g.lon.iloc[0],
            "ba_code": g.ba_code.iloc[0], "tdso_name": g.tdso_name.iloc[0], "tdso_id": g.tdso_id.iloc[0],
            "grid_kv": g.grid_kv.iloc[0],
            "n_gens": len(g), "nameplate_mw": mw, "summer_mw": g.summer_mw.sum(),
            "cod_first_ym": g.ym.min(), "cod_last_ym": g.ym.max(),
            "cod_year_wtd": np.average(g.op_year, weights=g.mw) if mw > 0 else g.op_year.min(),
            "gens_coded_this_year": int((g.op_year == g.yr.iloc[0]).sum()),
            "lmp_node_values": "|".join(nodes), "n_gens_node_filled": int((g.lmp_node != "").sum()),
            "ferc_loc_filled": int((g.ferc_loc != "").sum()),
        })

    pty = st.groupby(["plant_id", "tech", "year"]).apply(agg, include_groups=False).reset_index()
    pty["techs_at_plant"] = [techs_at_plant.get((p, y), "") for p, y in zip(pty.plant_id, pty.year)]
    pty["multi_tech"] = pty.techs_at_plant.str.contains(r"\|")
    pty["cod_year_first"] = (pty.cod_first_ym // 12).astype(int)
    pty["cod_month_first"] = (pty.cod_first_ym % 12 + 1).astype(int)
    pty["age"] = pty.year - pty.cod_year_wtd
    pty = pty.sort_values(["plant_id", "tech", "year"])
    pty["mw_prev"] = pty.groupby(["plant_id", "tech"]).nameplate_mw.shift()
    pty["mw_change_pct"] = (pty.nameplate_mw / pty.mw_prev - 1)
    pty["first_year"] = pty.cod_year_first.eq(pty.year)
    pty["partial_year"] = pty.first_year | (pty.gens_coded_this_year > 0) | (pty.mw_change_pct.abs() > 0.05)

    # ---- 923
    g9["tech"] = g9.pm.map(tech_of)
    g9["fuel_ok"] = ((g9.tech == "solar") & g9.fuel.eq("SUN")) | ((g9.tech == "wind_onshore") & g9.fuel.eq("WND"))
    m9 = g9.groupby(["plant_id", "tech", "year"]).agg(
        **{m: (m, lambda s: s.sum(min_count=1)) for m in MONTHS},
        freq=("freq", "first"), ba_923=("ba_923", "first"), n_923_rows=("pm", "size"),
        fuel_mismatch=("fuel_ok", lambda s: int((~s).sum()))).reset_index()
    m9.to_parquet(OUT / "eia_gen923_monthly.parquet", index=False)
    m9["net_gen_mwh"] = m9[MONTHS].sum(axis=1, min_count=1)
    m9["months_reported"] = m9[MONTHS].notna().sum(axis=1)
    m9["months_nonpos"] = (m9[MONTHS] <= 0).sum(axis=1)

    panel = pty.merge(m9[["plant_id", "tech", "year", "net_gen_mwh", "months_reported", "months_nonpos",
                          "freq", "ba_923", "n_923_rows", "fuel_mismatch"]],
                      on=["plant_id", "tech", "year"], how="left")
    panel["gen_status"] = np.select(
        [panel.net_gen_mwh.isna(), panel.net_gen_mwh <= 0, panel.months_reported < 12],
        ["no_923_row", "nonpositive", "partial_months"], "ok")
    hours = np.where(pd.Series(panel.year).map(lambda y: y % 4 == 0), 8784, 8760)
    first = panel.first_year.values
    month_start = panel.cod_month_first.values
    exp_hours = np.where(first, hours * (13 - month_start) / 12, hours)
    panel["exposure_hours"] = exp_hours
    panel["gen_per_mw"] = panel.net_gen_mwh / panel.nameplate_mw
    panel["cf_realized"] = panel.net_gen_mwh / (panel.nameplate_mw * panel.exposure_hours)
    panel["cf_full_year"] = np.where(~panel.partial_year & panel.gen_status.eq("ok"), panel.cf_realized, np.nan)
    panel["source_860_year"] = panel.year
    panel["source_923_year"] = np.where(panel.net_gen_mwh.notna(), panel.year, np.nan)
    panel["source_923_file"] = panel.year.map(
        lambda y: Path(glob.glob(str(EIA / "923" / f"f923_{y}" / "EIA923_Schedules_2_3_4_5*.xlsx"))[0]).name)
    panel["cf_flag"] = np.select(
        [panel.cf_realized > np.where(panel.tech == "solar", 0.35, 0.60), panel.cf_realized < 0.03],
        ["cf_implausibly_high", "cf_implausibly_low"], "")
    panel.to_parquet(OUT / "panel_plant_tech_year.parquet", index=False)
    log(f"panel rows={len(panel)}  (solar={int((panel.tech=='solar').sum())}, wind={int((panel.tech=='wind_onshore').sum())})")
    (OUT / "01_build_log.txt").write_text("\n".join(LOG), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())

"""CAMPD data-quality checks for the pilot plants -> outputs/gas_dispatch/ (git-ignored).

  qa_units.csv        per plant-year-unit: rows, missing rows, operating hours, load/heat-input gaps,
                      substitute heat-input hours, unit type and fuels
  qa_plant_years.csv  per plant-year: CAMPD gross MWh vs EIA-923 net MWh, CAMPD heat input vs EIA electric fuel,
                      operating hours, hours with any record
  crosswalk.csv       EPA unit -> EIA generators and nameplate vs EIA plant capacity
"""

from __future__ import annotations

import pandas as pd

from .campd import facility_crosswalk, plant_hours, read_unit_hours, unit_quality
from .config import CC_SAMPLE, OUT
from .select import load


def run() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    pilot = load()
    cc = pd.read_parquet(CC_SAMPLE)
    uq, py = [], []
    for p in pilot.itertuples(index=False):
        u = read_unit_hours(int(p.plant_id), p.state)
        if u.empty:
            continue
        uq.append(unit_quality(u))
        ph = plant_hours(u)
        ph["year"] = u.groupby("ts_utc").year_local.first().reindex(ph.ts_utc).to_numpy()
        g = ph.groupby("year").agg(campd_gross_mwh=("gross_mwh", "sum"), campd_heat_input=("heat_input_mmbtu", "sum"),
                                   hours_with_record=("ts_utc", "size"), hours_on=("on", "sum")).reset_index()
        g["plant_id"] = int(p.plant_id)
        py.append(g)
    uq = pd.concat(uq, ignore_index=True)
    py = pd.concat(py, ignore_index=True).merge(
        cc[["plant_id", "year", "gen_net_mwh", "elec_fuel_mmbtu", "total_fuel_mmbtu", "plant_capacity_mw", "cf_annual"]],
        on=["plant_id", "year"], how="left")
    py["gross_to_eia_net"] = py.campd_gross_mwh / py.gen_net_mwh
    py["heat_input_to_eia_elec_fuel"] = py.campd_heat_input / py.elec_fuel_mmbtu
    py["campd_on_share"] = py.hours_on / py.hours_with_record
    cw = facility_crosswalk(pilot.plant_id.tolist())
    cap = cw.groupby("plant_id").assoc_nameplate_mw.sum().rename("campd_assoc_nameplate_mw")
    cwp = pilot.set_index("plant_id")[["capacity_mw"]].join(cap)
    cwp["assoc_to_eia_capacity"] = cwp.campd_assoc_nameplate_mw / cwp.capacity_mw
    uq.to_csv(OUT / "qa_units.csv", index=False)
    py.to_csv(OUT / "qa_plant_years.csv", index=False)
    cw.to_csv(OUT / "crosswalk.csv", index=False)
    cwp.to_csv(OUT / "crosswalk_plant.csv")
    s = py.dropna(subset=["gen_net_mwh"])
    return {
        "plant_years": int(len(py)), "plant_years_with_eia": int(len(s)),
        "unit_years": int(len(uq)), "unit_years_missing_rows": int((uq.missing_rows != 0).sum()),
        "op_without_load_hours": int(uq.op_without_load.sum()), "op_without_heat_input_hours": int(uq.op_without_heat_input.sum()),
        "hi_substitute_hours": int(uq.hi_substitute_hours.sum()), "op_time_missing": int(uq.op_time_missing.sum()),
        "unit_types": uq.unit_type.value_counts().to_dict(),
        "gross_to_net_median": float(s.gross_to_eia_net.median()),
        "gross_to_net_p10_p90": [float(s.gross_to_eia_net.quantile(.1)), float(s.gross_to_eia_net.quantile(.9))],
        "heat_input_ratio_median": float(s.heat_input_to_eia_elec_fuel.median()),
        "heat_input_ratio_p10_p90": [float(s.heat_input_to_eia_elec_fuel.quantile(.1)),
                                     float(s.heat_input_to_eia_elec_fuel.quantile(.9))],
        "assoc_capacity_ratio": cwp.assoc_to_eia_capacity.round(3).to_dict(),
    }

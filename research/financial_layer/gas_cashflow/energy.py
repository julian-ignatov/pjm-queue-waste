"""Energy contribution margin per MW of nameplate, by pricing zone and historical price year.

For each hour: on_t from the frozen self-schedule; dispatched MWh per MW = on_t x availability[month].
  energy revenue   = sum(MWh_t x LMP_t)
  fuel expense     = sum(MWh_t x heat_rate x gas_t)
  variable O&M     = sum(MWh_t x VOM)
  contribution     = revenue - fuel - variable O&M
A zone-year is computed only when the chosen gas basis has a price for EVERY hour; otherwise it is marked
unsupported for that basis (never partially summed, never filled with another basis).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .spec import OUT, YEARS, spec

GAS_BASES = ("state_delivered", "state_delivered_filled", "henry_hub")


def dispatch_year(lmp: np.ndarray, gas: np.ndarray, month: np.ndarray, heat_rate: float,
                  vom: float | None = None, s: dict | None = None) -> dict:
    """Frozen M1+M3 dispatch for one plant-year on 1 MW of nameplate. Returns annual components ($/MW-yr)."""
    from gas_dispatch.model import self_schedule

    s = s or spec()
    vom_dispatch = s["vom_usd_per_mwh"]
    vom_cost = vom_dispatch if vom is None else vom
    lmp, gas, month = np.asarray(lmp, float), np.asarray(gas, float), np.asarray(month, int)
    n = len(lmp)
    covered = bool(n and not np.isnan(gas).any() and not np.isnan(lmp).any())
    if not covered:
        return {"hours": n, "gas_covered": False}
    m = lmp - gas * heat_rate - vom_dispatch
    on = self_schedule(m, np.array([s["start_friction_usd_per_mw_start"]]), int(s["min_run_hours"]))[0]
    avail = np.array([s["availability"][int(x)] for x in range(1, 13)])[month - 1]
    mwh = on * avail
    starts = int(on[0]) + int((on[1:] & ~on[:-1]).sum())
    rev = float((mwh * lmp).sum())
    fuel = float((mwh * heat_rate * gas).sum())
    vomx = float((mwh * vom_cost).sum())
    return {"hours": n, "gas_covered": True, "run_hours": int(on.sum()), "starts": starts,
            "mwh_per_mw": float(mwh.sum()), "capacity_factor": float(mwh.sum() / n),
            "energy_revenue": rev, "fuel_expense": fuel, "vom_expense": vomx,
            "energy_margin": rev - fuel - vomx, "avg_lmp_when_running": rev / mwh.sum() if mwh.sum() else np.nan,
            "avg_gas_when_running": fuel / heat_rate / mwh.sum() if mwh.sum() else np.nan}


def zone_hourly_inputs(store, zone_row, state_monthly, hub_daily) -> pd.DataFrame:
    """Hourly LMP with the three gas bases attached (monthly bases by EPT calendar month; Henry by gas day)."""
    from gas_spread.spread import load_zone_hourly, zone_monthly_gas

    h = load_zone_hourly(store, int(zone_row.pricing_pnode_id))
    h = h[h.year.isin(YEARS)].reset_index(drop=True)
    for col, name in (("price_per_mmbtu", "state_delivered"), ("price_filled_per_mmbtu", "state_delivered_filled")):
        g = zone_monthly_gas(state_monthly, col)
        g = g[g.canonical_zone_id == zone_row.canonical_zone_id][["year", "month", "gas"]]
        h[name] = h.merge(g, on=["year", "month"], how="left").gas.to_numpy()
    hh = hub_daily[hub_daily.hub == "henry_eia"].set_index("gas_day").price
    h["henry_hub"] = h.gas_day.map(hh).to_numpy()
    return h


def build(store=None, heat_rates: dict | None = None) -> pd.DataFrame:
    """All 21 zones x 2013-2025 x gas bases at the frozen heat rate; heat-rate sensitivities on the default basis."""
    from gas_spread.mapping import zone_map
    from gas_spread.prices import load
    from pjm_pricing.prices import PriceStore

    s = spec()
    store = store or PriceStore()
    state, hub = load("gas_state_monthly"), load("gas_hub_daily")
    hr_base = s["heat_rate_new_plant_mmbtu_per_mwh"]
    heat_rates = heat_rates or {"frozen_new_plant": hr_base, "sl_h_class_full_load": 6.266, "plus_0.5": hr_base + 0.5}
    rows = []
    for z in zone_map().itertuples(index=False):
        h = zone_hourly_inputs(store, z, state, hub)
        for y, g in h.groupby("year"):
            for basis in GAS_BASES:
                cases = heat_rates.items() if basis == "state_delivered" else [("frozen_new_plant", hr_base)]
                for hr_name, hr in cases:
                    r = dispatch_year(g.lmp.to_numpy(), g[basis].to_numpy(), g.month.to_numpy(), hr, s=s)
                    rows.append({"zone": z.canonical_zone_id, "year": int(y), "gas_basis": basis,
                                 "heat_rate_case": hr_name, "heat_rate": hr, **r})
    d = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    d.to_parquet(OUT / "energy_zone_year_v1.parquet", index=False)
    return d

"""Historical spark spreads for PJM pricing zones (dispatch *opportunity*, not observed operation).

  fuel cost ($/MWh)    = gas price ($/MMBtu) x heat rate (MMBtu/MWh)
  spark spread ($/MWh) = zonal day-ahead LMP - fuel cost
  net spread ($/MWh)   = spark spread - variable O&M (assumption, config.VOM_PER_MWH)

Gas prices keep their real frequency: a daily hub price is constant over its gas day (10:00-10:00 EPT); a
monthly state price is constant over the calendar month of the operating hour. Nothing here is an hourly gas
observation. "Potential generation" assumes 1 MW available in every net-positive hour (no outages, ramps,
minimum run times or start costs): it is an upper bound on profitable dispatch, not a generation forecast.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import (CC_SAMPLE, GAS_DAY_START_HOUR_EPT, MIN_PLANTS_ZONE_HR, OUT, RAW_GEN_GAS, REFERENCE_HEAT_RATE,
                     VERSION, VOM_PER_MWH, VOM_SENSITIVITY, YEARS)
from .mapping import state_weights, zone_map

QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)


# ------------------------------------------------------------------ formulas
def fuel_cost(gas_per_mmbtu, heat_rate):
    return np.asarray(gas_per_mmbtu, float) * np.asarray(heat_rate, float)


def spark_spread(lmp, gas_per_mmbtu, heat_rate):
    return np.asarray(lmp, float) - fuel_cost(gas_per_mmbtu, heat_rate)


def net_spread(lmp, gas_per_mmbtu, heat_rate, vom=VOM_PER_MWH):
    return spark_spread(lmp, gas_per_mmbtu, heat_rate) - vom


def gas_day(ts_ept: pd.Series) -> pd.Series:
    """Gas day of an hour beginning (EPT, naive): hours before 10:00 belong to the previous gas day."""
    return (pd.to_datetime(ts_ept) - pd.Timedelta(hours=GAS_DAY_START_HOUR_EPT)).dt.normalize()


def period_metrics(lmp, gas, hr, vom=VOM_PER_MWH) -> dict:
    """Metrics for one zone-period. Hours without a gas price are excluded and counted, never zero-filled."""
    lmp = np.asarray(lmp, float)
    gas = np.asarray(gas, float)
    hr = np.broadcast_to(np.asarray(hr, float), lmp.shape)
    ok = ~np.isnan(lmp) & ~np.isnan(gas) & ~np.isnan(hr)
    n_all, n = int(lmp.size), int(ok.sum())
    out = {"hours_total": n_all, "hours_with_gas_price": n, "gas_coverage_share": n / n_all if n_all else np.nan}
    if n == 0:
        return out
    s = spark_spread(lmp[ok], gas[ok], hr[ok])
    ns = s - vom
    out.update({
        "lmp_mean": float(lmp[ok].mean()), "gas_mean": float(gas[ok].mean()), "heat_rate": float(hr[ok].mean()),
        "fuel_cost_mean": float(fuel_cost(gas[ok], hr[ok]).mean()),
        "spark_mean": float(s.mean()), "spark_std": float(s.std()),
        **{f"spark_p{int(q * 100):02d}": float(v) for q, v in zip(QUANTILES, np.quantile(s, QUANTILES))},
        "hours_spark_positive": int((s > 0).sum()), "share_spark_positive": float((s > 0).mean()),
        "hours_net_positive": int((ns > 0).sum()), "share_net_positive": float((ns > 0).mean()),
        # upper bound: 1 MW in every net-positive hour; scaled to the full period if gas coverage < 100%
        "potential_mwh_per_mw": float((ns > 0).sum()),
        "margin_net_per_kw": float(ns[ns > 0].sum() / 1000.0),            # $/kW over the period (covered hours)
        "margin_gross_per_kw": float(s[s > 0].sum() / 1000.0),
    })
    for v in VOM_SENSITIVITY:
        nv = s - v
        out[f"share_net_positive_vom{v:g}"] = float((nv > 0).mean())
        out[f"margin_net_per_kw_vom{v:g}"] = float(nv[nv > 0].sum() / 1000.0)
    return out


# ------------------------------------------------------------------ heat rates (EIA-923 annual, CC sample)
def zone_year_heat_rates(cc: pd.DataFrame | None = None) -> pd.DataFrame:
    """Fuel-weighted annual heat rate (sum elec fuel / sum NG net generation) of hr-eligible CC plants. Zone-years
    with < MIN_PLANTS_ZONE_HR eligible plants use the PJM-wide value for that year (flagged)."""
    cc = pd.read_parquet(CC_SAMPLE) if cc is None else cc
    e = cc[cc.hr_eligible]
    pjm = e.groupby("year").apply(lambda g: g.elec_fuel_mmbtu.sum() / g.netgen_ng_923_annual.sum(),
                                  include_groups=False).rename("hr_pjm")
    z = e.groupby(["pricing_zone", "year"]).agg(fuel=("elec_fuel_mmbtu", "sum"), gen=("netgen_ng_923_annual", "sum"),
                                                n_plants=("plant_id", "nunique")).reset_index()
    z["hr_zone"] = z.fuel / z.gen
    grid = pd.MultiIndex.from_product([zone_map().canonical_zone_id, YEARS], names=["pricing_zone", "year"])
    z = z.set_index(["pricing_zone", "year"]).reindex(grid).reset_index().merge(pjm, on="year", how="left")
    z["n_plants"] = z.n_plants.fillna(0).astype(int)
    use_zone = z.n_plants >= MIN_PLANTS_ZONE_HR
    z["heat_rate"] = np.where(use_zone, z.hr_zone, z.hr_pjm)
    z["heat_rate_basis"] = np.where(use_zone, "zone_cc_fuel_weighted", "pjm_wide_cc_fuel_weighted")
    return z.rename(columns={"pricing_zone": "canonical_zone_id"})[
        ["canonical_zone_id", "year", "n_plants", "heat_rate", "heat_rate_basis"]]


# ------------------------------------------------------------------ assembling gas prices per hour
def zone_monthly_gas(state_monthly: pd.DataFrame, column: str, min_weight: float = 0.75) -> pd.DataFrame:
    """Zone-month price from the zone's state weights. Missing states are dropped and the rest renormalised only
    when the published states still carry >= min_weight of the zone's weight (flagged); otherwise missing."""
    w = state_weights()
    m = w.merge(state_monthly[["state", "year", "month", column]], on="state", how="left")
    m["has"] = m[column].notna()
    m["wp"] = m.weight * m[column]
    g = m.groupby(["canonical_zone_id", "year", "month"])
    out = pd.DataFrame({"wp": g.wp.sum(min_count=1), "w_obs": g.apply(lambda x: x.weight[x.has].sum(),
                                                                       include_groups=False),
                        "n_missing": g.has.apply(lambda x: int((~x).sum()))}).reset_index()
    out["gas"] = np.where(out.w_obs >= min_weight, out.wp / out.w_obs, np.nan)
    out["gas_weight_status"] = np.select([out.n_missing.eq(0), out.w_obs >= min_weight],
                                         ["all_states", "renormalised_partial_states"], "insufficient_states")
    return out[["canonical_zone_id", "year", "month", "gas", "gas_weight_status"]]


def load_zone_hourly(store, pnode: int) -> pd.DataFrame:
    z = store.zone(pnode)
    h = store.hourly(pnode, z.price_coverage_start, z.price_coverage_end)
    ts = pd.to_datetime(h.datetime_beginning_ept)
    return pd.DataFrame({"ts_ept": ts, "year": ts.dt.year, "month": ts.dt.month, "gas_day": gas_day(ts),
                         "lmp": h.total_lmp_da.astype(float).to_numpy()})


# ------------------------------------------------------------------ main build
def build(store=None) -> dict:
    from pjm_pricing.prices import PriceStore
    from .prices import load

    store = store or PriceStore()
    OUT.mkdir(parents=True, exist_ok=True)
    zm = zone_map()
    state = load("gas_state_monthly")
    hub = load("gas_hub_daily")
    hr = zone_year_heat_rates()
    gas_obs = zone_monthly_gas(state, "price_per_mmbtu")
    gas_fill = zone_monthly_gas(state, "price_filled_per_mmbtu")

    rows, month_rows = [], []
    for z in zm.itertuples(index=False):
        h = load_zone_hourly(store, z.pricing_pnode_id)
        h = h[h.year.isin(YEARS)].reset_index(drop=True)
        bases = {}
        for name, g in (("state_delivered", gas_obs), ("state_delivered_filled", gas_fill)):
            gz = g[g.canonical_zone_id == z.canonical_zone_id][["year", "month", "gas"]]
            bases[name] = h.merge(gz, on=["year", "month"], how="left").gas.to_numpy()
        hh = hub[hub.hub == "henry_eia"].set_index("gas_day").price
        bases["henry_hub_national_reference"] = h.gas_day.map(hh).to_numpy()
        if z.regional_hub:
            rh = hub[hub.hub == z.regional_hub].set_index("gas_day").price
            bases[f"regional_hub:{z.regional_hub}"] = h.gas_day.map(rh).to_numpy()
            # same hub, monthly mean of its daily prices: isolates the effect of gas-price frequency
            rm = rh.groupby([rh.index.year, rh.index.month]).mean()
            key = pd.MultiIndex.from_arrays([h.gas_day.dt.year, h.gas_day.dt.month])
            mm = rm.reindex(key).to_numpy()
            bases[f"regional_hub_monthly_mean:{z.regional_hub}"] = np.where(np.isnan(bases[f"regional_hub:{z.regional_hub}"]), np.nan, mm)
        hrz = hr[hr.canonical_zone_id == z.canonical_zone_id].set_index("year")
        for basis, gas in bases.items():
            for hr_name in ("zone_observed", "reference_6.5"):
                for y, idx in h.groupby("year").groups.items():
                    hy = hrz.loc[y, "heat_rate"] if hr_name == "zone_observed" else REFERENCE_HEAT_RATE
                    sel = h.index.get_indexer(idx)
                    m = period_metrics(h.lmp.to_numpy()[sel], gas[sel], hy)
                    rows.append({"canonical_zone_id": z.canonical_zone_id, "year": int(y), "gas_basis": basis,
                                 "heat_rate_case": hr_name,
                                 "heat_rate_basis": hrz.loc[y, "heat_rate_basis"] if hr_name == "zone_observed"
                                 else "assumption_reference_cc", "hub_fit": z.hub_fit if basis.startswith("regional")
                                 else "", **m})
                    if hr_name == "zone_observed" and basis in ("state_delivered", "state_delivered_filled"):
                        sub = h.iloc[sel]
                        for mo, midx in sub.groupby("month").groups.items():
                            s2 = h.index.get_indexer(midx)
                            mm = period_metrics(h.lmp.to_numpy()[s2], gas[s2], hy)
                            month_rows.append({"canonical_zone_id": z.canonical_zone_id, "year": int(y),
                                               "month": int(mo), "gas_basis": basis, **mm})
    zy = pd.DataFrame(rows)
    zy["version"] = VERSION
    zy.to_parquet(OUT / "spark_zone_year_v1.parquet", index=False)
    pd.DataFrame(month_rows).to_parquet(OUT / "spark_zone_month_v1.parquet", index=False)
    hr.to_parquet(OUT / "heat_rate_zone_year_v1.parquet", index=False)
    return {"zone_year_rows": len(zy), "zone_month_rows": len(month_rows)}


# ------------------------------------------------------------------ plant-level opportunity vs observed operation
CC_PM = ("CA", "CT", "CS")


def observed_cc_monthly(cc: pd.DataFrame) -> pd.DataFrame:
    g = pd.read_parquet(RAW_GEN_GAS)
    g = g[g.pm.isin(CC_PM) & g.fuel.eq("NG")]
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    long = g.melt(id_vars=["plant_id", "year", "freq"], value_vars=mon, var_name="mname", value_name="mwh")
    long["month"] = long.mname.map({m: i + 1 for i, m in enumerate(mon)})
    long = long.groupby(["plant_id", "year", "month"]).agg(mwh=("mwh", "sum"), freq=("freq", "first")).reset_index()
    return long


def plant_validation(store=None) -> dict:
    """Plant-month dispatch opportunity (own annual heat rate, own state's delivered gas price, zone DA LMP) vs
    observed CC net generation. Only monthly EIA-923 respondents are used for monthly comparisons."""
    from pjm_pricing.prices import PriceStore
    from .prices import load

    store = store or PriceStore()
    cc = pd.read_parquet(CC_SAMPLE)
    cc = cc[cc.hr_eligible]
    state = load("gas_state_monthly")
    obs = observed_cc_monthly(cc)
    zm = zone_map().set_index("canonical_zone_id")
    rows = []
    for zone, plants in cc.groupby("pricing_zone"):
        h = load_zone_hourly(store, int(zm.loc[zone, "pricing_pnode_id"]))
        for p in plants.itertuples(index=False):
            hy = h[h.year == p.year]
            st = state[state.state == p.plant_state][["year", "month", "price_per_mmbtu"]]
            gas = hy.merge(st, on=["year", "month"], how="left").price_per_mmbtu.to_numpy()
            ns = net_spread(hy.lmp.to_numpy(), gas, p.heat_rate_mmbtu_per_mwh)
            t = pd.DataFrame({"month": hy.month.to_numpy(), "pos": ns > 0, "has": ~np.isnan(gas),
                              "m": np.where(ns > 0, ns, 0.0)})
            agg = t.groupby("month").agg(hours=("pos", "size"), hours_gas=("has", "sum"), pos=("pos", "sum"),
                                         margin=("m", "sum")).reset_index()
            agg["plant_id"], agg["year"], agg["zone"] = int(p.plant_id), int(p.year), zone
            agg["capacity_mw"], agg["heat_rate"] = p.plant_capacity_mw, p.heat_rate_mmbtu_per_mwh
            agg["resp_freq"] = p.gen_respondent_freq
            rows.append(agg)
    pm = pd.concat(rows, ignore_index=True).merge(obs, on=["plant_id", "year", "month"], how="left")
    pm["potential_cf"] = np.where(pm.hours_gas == pm.hours, pm.pos / pm.hours, np.nan)
    pm["observed_cf"] = pm.mwh / (pm.capacity_mw * pm.hours)
    pm.to_parquet(OUT / "plant_month_opportunity_v1.parquet", index=False)
    return summarize_plant_validation(pm)


def summarize_plant_validation(pm: pd.DataFrame) -> dict:
    m = pm[pm.resp_freq.eq("M") & pm.potential_cf.notna() & pm.observed_cf.notna()].copy()
    m["pot_dm"] = m.potential_cf - m.groupby(["plant_id", "year"]).potential_cf.transform("mean")
    m["obs_dm"] = m.observed_cf - m.groupby(["plant_id", "year"]).observed_cf.transform("mean")
    y = pm[pm.potential_cf.notna()].groupby(["plant_id", "year"]).agg(
        pot=("potential_cf", "mean"), obs=("observed_cf", "mean"), n=("month", "size")).reset_index()
    y = y[y.n == 12]
    return {
        "plant_months_monthly_respondents": int(len(m)),
        "monthly_corr_pooled": float(m.potential_cf.corr(m.observed_cf)),
        "monthly_corr_within_plant_year": float(m.pot_dm.corr(m.obs_dm)),
        "monthly_mean_potential_cf": float(m.potential_cf.mean()),
        "monthly_mean_observed_cf": float(m.observed_cf.mean()),
        "plant_years_full_gas_coverage": int(len(y)),
        "annual_corr": float(y.pot.corr(y.obs)),
        "annual_mean_potential_cf": float(y.pot.mean()), "annual_mean_observed_cf": float(y.obs.mean()),
        "annual_share_observed_above_potential": float((y.obs > y.pot).mean()),
    }

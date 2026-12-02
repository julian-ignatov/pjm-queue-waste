"""Validation checks for gas Phase 1 -> outputs/gas/validation_v1.json (git-ignored). Each check reports numbers
and a pass/warn/fail status; warns are documented limitations, fails stop the result from being used."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import CC_SAMPLE, OUT, PRICE_SANITY, VOM_PER_MWH, YEARS
from .prices import citygate_ratio, load
from .spread import period_metrics


def _status(ok: bool, warn: bool = False) -> str:
    return "pass" if ok else ("warn" if warn else "fail")


def henry_cross_source() -> dict:
    t = load("gas_hub_trades")
    ice = t[t.hub == "henry_ice"][["trade_date", "price"]]
    d = load("gas_hub_daily")
    eia = d[d.hub == "henry_eia"].drop_duplicates("trade_date")[["trade_date", "price"]]
    m = ice.merge(eia, on="trade_date", suffixes=("_ice", "_eia"))
    e = (m.price_ice - m.price_eia).abs()
    return {"matched_trade_days": int(len(m)), "mean_abs_diff": float(e.mean()), "p95_abs_diff": float(e.quantile(.95)),
            "corr": float(m.price_ice.corr(m.price_eia)), "status": _status(e.median() < 0.05 and len(m) > 500)}


def hub_vs_state(state: pd.DataFrame) -> dict:
    """2014-03..2017-12 monthly mean hub price vs state delivered price (where published)."""
    d = load("gas_hub_daily")
    d = d.assign(year=d.gas_day.dt.year, month=d.gas_day.dt.month)
    hm = d.groupby(["hub", "year", "month"]).price.mean().rename("hub_price").reset_index()
    out = {}
    for hub, sts in (("tetco_m3", ("NJ", "PA", "MD")), ("chicago_citygates", ("IL",)), ("henry_eia", ("NJ", "PA", "VA", "OH", "IL"))):
        for s in sts:
            x = hm[hm.hub == hub].merge(state[state.state == s], on=["year", "month"])
            x = x[(x.year >= 2014) & (x.year <= 2017)].dropna(subset=["price_per_mmbtu"])
            if len(x) < 6:
                continue
            diff = x.price_per_mmbtu - x.hub_price
            out[f"{hub}~{s}"] = {"months": int(len(x)), "mean_delivered_minus_hub": float(diff.mean()),
                                 "corr": float(x.hub_price.corr(x.price_per_mmbtu))}
    return {"pairs": out, "status": "pass",
            "note": "descriptive basis between hub and state delivered prices; delivered includes transport"}


def delivered_vs_plant_costs(state: pd.DataFrame) -> dict:
    """State delivered price vs EIA-923 published delivered cost at sample CC plants (regulated plants only)."""
    r = load("eia923_ng_receipts")
    cc = pd.read_parquet(CC_SAMPLE)
    ids = set(cc.plant_id.astype(int))
    r = r[r.plant_id.isin(ids) & r.cost_published & (r.quantity > 0)]
    bad = ~r.fuel_cost_per_mmbtu.between(*PRICE_SANITY)       # unit/entry errors in the public file
    n_bad, bad_examples = int(bad.sum()), r[bad].fuel_cost_per_mmbtu.head(5).round(2).tolist()
    r = r[~bad]
    r = r.assign(mmbtu=r.quantity * r.heat_content)
    g = r.groupby(["plant_id", "state", "year", "month"]).apply(
        lambda x: np.average(x.fuel_cost_per_mmbtu, weights=x.mmbtu), include_groups=False).rename("plant_cost")
    g = g.reset_index().merge(state[["state", "year", "month", "price_per_mmbtu"]], on=["state", "year", "month"])
    g = g.dropna(subset=["price_per_mmbtu"])
    diff = g.plant_cost - g.price_per_mmbtu
    return {"plants_with_published_cost": int(g.plant_id.nunique()), "of_sample_cc_plants": len(ids),
            "receipt_rows_outside_price_bounds_dropped": n_bad, "dropped_examples": bad_examples,
            "plant_months": int(len(g)), "mean_plant_minus_state": float(diff.mean()),
            "median_abs_diff": float(diff.abs().median()), "corr": float(g.plant_cost.corr(g.price_per_mmbtu)),
            "by_state": {s: {"plants": int(x.plant_id.nunique()), "mean_diff": float((x.plant_cost - x.price_per_mmbtu).mean())}
                         for s, x in g.groupby("state")},
            "status": _status(g.plant_cost.corr(g.price_per_mmbtu) > 0.8, warn=True)}


def citygate_fill_loyo(state: pd.DataFrame) -> dict:
    """Leave-one-year-out: predict each published delivered month from city-gate x ratio fitted on other years."""
    errs = []
    for y in YEARS:
        ratio = citygate_ratio(state, exclude_year=y)
        t = state[(state.year == y) & state.price_per_mmbtu.notna() & state.citygate_per_mmbtu.notna()]
        t = t[t.state.isin(ratio.index)]
        pred = t.citygate_per_mmbtu * t.state.map(ratio)
        errs.append(pd.DataFrame({"state": t.state, "err": pred - t.price_per_mmbtu, "obs": t.price_per_mmbtu}))
    e = pd.concat(errs)
    mape = (e.err.abs() / e.obs).median()
    return {"months": int(len(e)), "mae_per_mmbtu": float(e.err.abs().mean()), "median_ape": float(mape),
            "p90_abs_err": float(e.err.abs().quantile(.9)),
            "by_state_mae": {s: float(x.err.abs().mean()) for s, x in e.groupby("state")},
            "status": _status(mape < 0.10, warn=True),
            "note": "fill is a modeled approximation; primary results use published months only"}


def coverage(zy: pd.DataFrame) -> dict:
    s = zy[(zy.gas_basis == "state_delivered") & (zy.heat_rate_case == "zone_observed")]
    t = s.pivot_table(index="canonical_zone_id", columns="year", values="gas_coverage_share").round(2)
    full = (t >= 0.999).sum(axis=1)
    return {"state_delivered_full_years_by_zone": {k: int(v) for k, v in full.items()},
            "zones_with_no_full_year": sorted(full[full == 0].index), "status": "warn",
            "note": "zone-years below full coverage are reported with their coverage share; never zero-filled"}


def lmp_hours(zy: pd.DataFrame) -> dict:
    s = zy[(zy.gas_basis == "henry_hub_national_reference") & (zy.heat_rate_case == "zone_observed")]
    exp = s.year.map(lambda y: 8784 if pd.Timestamp(f"{y}-12-31").dayofyear == 366 else 8760)
    bad = s[(s.hours_total != exp)]
    return {"zone_years": int(len(s)), "zone_years_not_full": bad[["canonical_zone_id", "year", "hours_total"]]
            .to_dict("records"), "status": _status(len(bad) == 0, warn=True),
            "note": "EKPC 2013 and OVEC 2013-2018 start later by design (pricing_zones_v1 coverage)"}


def formula_checks() -> dict:
    m = period_metrics([50.0, 20.0, 30.0], [3.0, 3.0, np.nan], 7.0, vom=VOM_PER_MWH)
    ok = (m["hours_with_gas_price"] == 2 and abs(m["spark_mean"] - ((50 - 21) + (20 - 21)) / 2) < 1e-9
          and m["hours_net_positive"] == 1 and abs(m["margin_net_per_kw"] - (29 - VOM_PER_MWH) / 1000) < 1e-12)
    return {"status": _status(ok)}


def month_year_consistency(zy: pd.DataFrame) -> dict:
    zm = pd.read_parquet(OUT / "spark_zone_month_v1.parquet")
    a = zm.groupby(["canonical_zone_id", "year", "gas_basis"])[["hours_net_positive", "hours_with_gas_price"]].sum()
    b = zy[zy.heat_rate_case == "zone_observed"].set_index(["canonical_zone_id", "year", "gas_basis"])[
        ["hours_net_positive", "hours_with_gas_price"]]
    j = a.join(b, rsuffix="_y", how="inner").fillna(0)
    bad = int(((j.hours_net_positive - j.hours_net_positive_y).abs() > 0).sum())
    return {"zone_year_basis_rows": int(len(j)), "mismatches": bad, "status": _status(bad == 0)}


def heat_rates() -> dict:
    h = pd.read_parquet(OUT / "heat_rate_zone_year_v1.parquet")
    return {"range": [float(h.heat_rate.min()), float(h.heat_rate.max())],
            "basis_counts": h.heat_rate_basis.value_counts().to_dict(),
            "status": _status(h.heat_rate.between(5.5, 10).all())}


def price_sanity(state: pd.DataFrame) -> dict:
    t = load("gas_hub_trades")
    flagged = t[t.out_of_sanity_range][["hub", "trade_date", "price"]].astype(str).to_dict("records")
    sf = state[state.out_of_sanity_range][["state", "year", "month", "price_per_mmbtu"]].to_dict("records")
    return {"bounds": list(PRICE_SANITY), "hub_trades_flagged": flagged, "state_months_flagged": sf,
            "status": "pass" if not sf else "warn", "note": "flagged values are kept (real market extremes, e.g. very low 2016 market-area prices)"}


def run() -> dict:
    state = load("gas_state_monthly")
    zy = pd.read_parquet(OUT / "spark_zone_year_v1.parquet")
    res = {"henry_cross_source": henry_cross_source(), "hub_vs_state": hub_vs_state(state),
           "delivered_vs_plant_costs": delivered_vs_plant_costs(state), "citygate_fill_loyo": citygate_fill_loyo(state),
           "coverage": coverage(zy), "lmp_hours": lmp_hours(zy), "formula": formula_checks(),
           "month_year_consistency": month_year_consistency(zy), "heat_rates": heat_rates(),
           "price_sanity": price_sanity(state)}
    res["overall"] = "fail" if any(v.get("status") == "fail" for v in res.values() if isinstance(v, dict)) else "pass"
    (OUT / "validation_v1.json").write_text(json.dumps(res, indent=1, default=str))
    return res

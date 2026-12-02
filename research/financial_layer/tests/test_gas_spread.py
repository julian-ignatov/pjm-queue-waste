"""Tests for gas Phase 1 (gas_spread). Synthetic data only: no price records live in the repository.

Run from the repo root:  py -m pytest research/financial_layer/tests/test_gas_spread.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from gas_spread import mapping, prices, spread  # noqa: E402
from gas_spread.config import PJM_STATES, VOM_PER_MWH  # noqa: E402


# ------------------------------------------------------------------ formulas
def test_fuel_cost_spark_and_net_spread():
    assert spread.fuel_cost(3.0, 7.0) == pytest.approx(21.0)
    assert spread.spark_spread(30.0, 3.0, 7.0) == pytest.approx(9.0)
    assert spread.net_spread(30.0, 3.0, 7.0, vom=3.0) == pytest.approx(6.0)
    assert spread.net_spread([10.0], [3.0], [7.0], vom=0.0)[0] == pytest.approx(-11.0)   # negative kept


def test_period_metrics_excludes_hours_without_gas_and_never_zero_fills():
    m = spread.period_metrics([50.0, 20.0, 30.0, 25.0], [3.0, 3.0, np.nan, 3.0], 7.0, vom=VOM_PER_MWH)
    assert m["hours_total"] == 4 and m["hours_with_gas_price"] == 3
    assert m["gas_coverage_share"] == pytest.approx(0.75)
    s = np.array([29.0, -1.0, 4.0])
    assert m["spark_mean"] == pytest.approx(s.mean())
    assert m["hours_spark_positive"] == 2
    assert m["hours_net_positive"] == int((s - VOM_PER_MWH > 0).sum())
    assert m["margin_net_per_kw"] == pytest.approx((s - VOM_PER_MWH)[s - VOM_PER_MWH > 0].sum() / 1000)
    assert m["potential_mwh_per_mw"] == m["hours_net_positive"]


def test_period_metrics_with_no_gas_returns_coverage_only():
    m = spread.period_metrics([40.0, 41.0], [np.nan, np.nan], 7.0)
    assert m["hours_with_gas_price"] == 0 and "spark_mean" not in m


def test_gas_day_starts_at_10_ept():
    ts = pd.Series(pd.to_datetime(["2020-01-02 09:00", "2020-01-02 10:00", "2020-01-02 23:00"]))
    assert list(spread.gas_day(ts).dt.day) == [1, 2, 2]


# ------------------------------------------------------------------ price assignment
def test_henry_trade_date_maps_to_following_gas_days_including_weekend():
    hh = pd.DataFrame({"date": pd.to_datetime(["2020-01-03", "2020-01-06"]), "value": [2.0, 2.5]})  # Fri, Mon
    d = prices.henry_trade_to_gas_days(hh).set_index("gas_day").price
    assert d[pd.Timestamp("2020-01-04")] == 2.0 and d[pd.Timestamp("2020-01-06")] == 2.0   # Sat..Mon from Friday
    assert d[pd.Timestamp("2020-01-07")] == 2.5
    assert pd.Timestamp("2020-01-03") not in d.index                                         # no look-back


def test_ice_delivery_window_expansion_and_later_trade_wins():
    t = pd.DataFrame({"hub": ["tetco_m3"] * 2, "trade_date": pd.to_datetime(["2016-01-08", "2016-01-11"]),
                      "delivery_start": pd.to_datetime(["2016-01-09", "2016-01-11"]),
                      "delivery_end": pd.to_datetime(["2016-01-11", "2016-01-11"]), "price": [1.5, 1.9]})
    d = prices.expand_ice_delivery(t).set_index("gas_day")
    assert list(d.index.day) == [9, 10, 11]
    assert d.loc["2016-01-11", "price"] == 1.9
    assert d.loc["2016-01-09", "assignment"] == "ice_multi_day_delivery_window"


def test_ice_parser_skips_electricity_workbooks_and_other_hubs():
    elec = pd.DataFrame({"Price hub": ["PJM WH Real Time Peak"], "Wtd avg price $/MWh": [30.0]})
    assert prices.parse_ice_frame(elec, "x").empty
    gas = pd.DataFrame({"Price hub": ["TETCO-M3", "Malin"], "Trade date": ["2015-01-02"] * 2,
                        "Delivery start date": ["2015-01-03"] * 2, "Delivery \nend date": ["2015-01-05"] * 2,
                        "High price $/MMBtu": [3, 3], "Low price $/MMBtu": [2, 2], "Wtd avg price $/MMBtu": [2.5, 2.6],
                        "Daily volume MMBtu": ["1,000", "5"], "Number of trades": [3, 1]})
    p = prices.parse_ice_frame(gas, "f")
    assert list(p.hub) == ["tetco_m3"] and p.volume_mmbtu.iloc[0] == 1000


def _state_grid(price=None, citygate=None):
    rows = []
    for s in PJM_STATES:
        for y in (2019, 2020, 2021):
            for m in range(1, 13):
                rows.append({"state": s, "year": y, "month": m,
                             "price_per_mmbtu": price(s, y, m) if price else 3.0,
                             "citygate_per_mmbtu": citygate(s, y, m) if citygate else 4.0})
    return pd.DataFrame(rows)


def test_citygate_fill_uses_own_state_ratio_and_never_overwrites_observed():
    st = _state_grid(price=lambda s, y, m: np.nan if (s == "VA" and y == 2021) else 3.0)
    f = prices.add_citygate_ratio_fill(st)
    va21 = f[(f.state == "VA") & (f.year == 2021)]
    assert (va21.fill_status == "modeled_citygate_ratio_fill").all()
    assert va21.price_filled_per_mmbtu.iloc[0] == pytest.approx(4.0 * 0.75)
    assert va21.price_per_mmbtu.isna().all()                                      # observed column untouched
    obs = f[(f.state == "PA")]
    assert (obs.fill_status == "observed").all() and (obs.price_filled_per_mmbtu == 3.0).all()


def test_citygate_fill_requires_enough_overlap():
    st = _state_grid(price=lambda s, y, m: (3.0 if (y == 2019 and m <= 6) else np.nan) if s == "DE" else 3.0)
    f = prices.add_citygate_ratio_fill(st)
    assert (f[(f.state == "DE") & f.price_per_mmbtu.isna()].fill_status == "unavailable").all()


# ------------------------------------------------------------------ mapping
def test_zone_map_never_assigns_henry_as_regional_hub_and_covers_21_zones():
    zm = mapping.zone_map()
    assert len(zm) == 21 and zm.canonical_zone_id.is_unique
    assert not zm.regional_hub.str.contains("henry").any()
    assert set(zm.loc[zm.regional_hub == "", "hub_fit"]) == {"none_public"}
    assert zm.set_index("canonical_zone_id").loc["DOM", "regional_hub"] == ""      # no TETCO substitution for DOM


def test_state_weights_sum_to_one_and_fall_back_only_for_zones_without_plants():
    cc = pd.DataFrame({"plant_id": [1, 2, 3], "year": [2020] * 3, "pricing_zone": ["AEP", "AEP", "PSEG"],
                       "plant_state": ["OH", "IN", "NJ"], "plant_capacity_mw": [300.0, 100.0, 500.0]})
    w = mapping.state_weights(cc)
    assert w.groupby("canonical_zone_id").weight.sum().round(9).eq(1).all()
    aep = w[w.canonical_zone_id == "AEP"].set_index("state").weight
    assert aep["OH"] == pytest.approx(0.75)
    assert w[w.canonical_zone_id == "DOM"].weight_basis.iloc[0] == "no_sample_cc_plant_documented_state"


def test_zone_monthly_gas_renormalises_only_above_threshold(monkeypatch):
    w = pd.DataFrame({"canonical_zone_id": ["Z", "Z"], "state": ["OH", "IN"], "mw": [80.0, 20.0],
                      "weight": [0.8, 0.2], "weight_basis": "sample_cc_capacity"})
    monkeypatch.setattr(spread, "state_weights", lambda: w)
    st = pd.DataFrame({"state": ["OH", "IN", "OH", "IN"], "year": [2020] * 4, "month": [1, 1, 2, 2],
                       "price_per_mmbtu": [2.0, np.nan, 2.0, 3.0]})
    g = spread.zone_monthly_gas(st, "price_per_mmbtu").set_index("month")
    assert g.loc[1, "gas"] == pytest.approx(2.0) and g.loc[1, "gas_weight_status"] == "renormalised_partial_states"
    assert g.loc[2, "gas"] == pytest.approx(0.8 * 2 + 0.2 * 3)
    g2 = spread.zone_monthly_gas(st.assign(price_per_mmbtu=[np.nan, 3.0, 2.0, 3.0]), "price_per_mmbtu").set_index("month")
    assert np.isnan(g2.loc[1, "gas"]) and g2.loc[1, "gas_weight_status"] == "insufficient_states"


def test_heat_rate_falls_back_to_pjm_wide_when_zone_has_too_few_plants():
    cc = pd.DataFrame({"plant_id": [1, 2, 3], "year": [2020] * 3, "pricing_zone": ["AEP", "AEP", "PSEG"],
                       "hr_eligible": [True] * 3, "elec_fuel_mmbtu": [700.0, 800.0, 900.0],
                       "netgen_ng_923_annual": [100.0, 100.0, 100.0]})
    h = spread.zone_year_heat_rates(cc)
    r = h[h.year == 2020].set_index("canonical_zone_id")
    assert r.loc["AEP", "heat_rate"] == pytest.approx(7.5) and r.loc["AEP", "heat_rate_basis"] == "zone_cc_fuel_weighted"
    assert r.loc["PSEG", "heat_rate"] == pytest.approx(8.0) and r.loc["PSEG", "heat_rate_basis"] == "pjm_wide_cc_fuel_weighted"


def test_package_never_imports_engine_or_website_code():
    src = " ".join(p.read_text() for p in (HERE / "gas_spread").glob("*.py"))
    for forbidden in ("pjmq", "pjm_quarterly", "engine.", "financial_impact", "web/src"):
        assert forbidden not in src

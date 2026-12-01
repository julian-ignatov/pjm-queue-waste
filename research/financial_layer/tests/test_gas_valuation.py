"""Phase 3.5: inflation, escalation, long-run capacity, nominal PV and the Waste Estimator adapter (synthetic energy).

Run from the repo root:  py -m pytest research/financial_layer/tests/test_gas_valuation.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from financial_impact import core  # noqa: E402
from gas_cashflow import adapter, energy, valuation as v  # noqa: E402

PPL = 51299
DPL = 51293


def _baseline(em=80.0, rev=230.0, fuel=130.0, vom=20.0):
    return {"status": "calculated", "years_used": [2024], "capacity_factor": 0.7, "mwh_per_mw": 6100.0,
            "per_kw_2025usd": {"energy_revenue": rev, "fuel_expense": fuel, "vom_expense": vom, "energy_margin": em}}


def _energy():
    rows = []
    for zone, covered in (("PPL", True), ("DPL", False)):
        for y in range(2019, 2026):
            for basis in energy.GAS_BASES:
                rows.append({"zone": zone, "year": y, "gas_basis": basis, "heat_rate_case": "frozen_new_plant",
                             "gas_covered": covered, "energy_revenue": 200e3, "fuel_expense": 110e3, "vom_expense": 18e3,
                             "energy_margin": 72e3, "mwh_per_mw": 6000.0, "capacity_factor": 0.685,
                             "run_hours": 8300, "starts": 3})
    return pd.DataFrame(rows)


SIM = {"forecast_origin": "2025Q4", "horizon_quarters": 12,
       "operation_timing": {"shown": True, "histogram": [{"quarter": "2028Q3", "count": 1}, {"quarter": "2029Q1", "count": 2},
                                                         {"quarter": "2030Q2", "count": 3}]}}
PROJECT = {"technology": "Gas", "mw": 600, "pricing_pnode_id": PPL, "service_type": "NRIS"}
INPUTS = {"gas_configuration": "combined_cycle", "price_scenario": "average_2019_2025", "discount_rate_pct": 8,
          "reference_cod_quarter": "2029Q1"}


# ------------------------------------------------------------------ inflation and escalation
def test_cpi_deflation_to_2025_dollars():
    c = v.cpi()
    assert v.to_2025_dollars(100.0, 2025) == pytest.approx(100.0)
    assert v.to_2025_dollars(100.0, 2013) == pytest.approx(100.0 * c[2025] / c[2013])
    assert c[2013] == pytest.approx(232.957) and c[2022] == pytest.approx(292.655)     # BLS CPI-U annual averages
    with pytest.raises(KeyError):
        v.to_2025_dollars(1.0, 2030)


def test_fixed_om_converted_from_2023_dollars():
    c = v.cpi()
    assert v.fixed_om_2025() == pytest.approx(12.12 * c[2025] / c[2023])


def test_escalation_is_anchored_at_the_2025_price_level():
    assert v.escalation_factor(2025.5, 0.025) == 1.0
    assert v.escalation_factor(2029.5, 0.025) == pytest.approx(1.025 ** 4)


def test_zero_escalation_reproduces_the_existing_level_annuity_formula():
    """g = 0 and no capacity: the schedule PV must equal financial_impact.core's level-annuity PV."""
    b = _baseline()
    s = v.schedule(b, "PPL", cod_date=2029.0, valuation_date=2026.0, rate=0.08, g=0.0, capacity_eligible=False)
    level = b["per_kw_2025usd"]["energy_margin"] - v.fixed_om_2025()
    assert s.pv.sum() == pytest.approx(core.pv_at_valuation(level, 0.08, 3.0))


def test_inflation_not_double_counted_when_escalation_equals_nominal_rate():
    """With g = r every year's PV is identical (real flows discounted at a zero real rate)."""
    s = v.schedule(_baseline(), "PPL", 2029.0, 2026.0, rate=0.03, g=0.03, capacity_eligible=False)
    assert s.pv.round(9).nunique() == 1
    level = 80.0 - v.fixed_om_2025()
    assert s.pv.iloc[0] == pytest.approx(level * 1.03 ** (2029.5 - 2025.5) / 1.03 ** 4)


def test_schedule_components_add_up_and_scale():
    s = v.schedule(_baseline(), "PPL", 2029.0, 2026.0, 0.08)
    assert (s.energy_margin - (s.energy_revenue - s.fuel_expense - s.vom_expense)).abs().max() < 1e-9
    assert (s.operating_cash_flow - (s.energy_margin + s.capacity_revenue - s.fixed_om)).abs().max() < 1e-9
    assert len(s) == core.OPERATING_LIFE_YEARS
    assert s.t_years_from_valuation.tolist() == [3.0 + k for k in range(1, 26)]


# ------------------------------------------------------------------ capacity: cleared vs long-run
def test_cleared_capacity_is_nominal_unescalated_and_long_run_starts_after_2028_29():
    a = v.capacity_for_period("PPL", 2027.0, 2028.0, True, lr_real=30.0, g=0.025)
    b = v.capacity_for_period("PPL", 2027.0, 2028.0, True, lr_real=30.0, g=0.10)
    assert a["long_run"] == 0.0 and a["cleared"] == pytest.approx(b["cleared"])        # g does not touch cleared prices
    c = v.capacity_for_period("PPL", 2029.0, 2030.0, True, lr_real=30.0, g=0.025)
    assert c["cleared"] > 0 and c["long_run"] > 0                                        # Jan-May 2029 cleared, Jun-Dec long-run
    d = v.capacity_for_period("PPL", 2031.0, 2032.0, True, lr_real=30.0, g=0.0)
    assert d["cleared"] == 0.0 and d["long_run"] == pytest.approx(30.0)
    assert v.capacity_for_period("PPL", 2029.0, 2030.0, False, 30.0, 0.025)["cleared"] == 0.0


def test_long_run_cases_are_labelled_hypothetical():
    for case in v.LONG_RUN_CAPACITY.values():
        assert case["label"].startswith("HYPOTHETICAL")
    assert v.long_run_capacity_real("PPL", "lr_none", 0.025) == 0.0
    assert v.long_run_capacity_real("PPL", "lr_cp_history", 0.025) > 0


# ------------------------------------------------------------------ adapter
def test_adapter_end_to_end_and_reproducible():
    e = _energy()
    r1 = adapter.compute_gas(PROJECT, INPUTS, SIM, True, e)
    r2 = adapter.compute_gas(PROJECT, INPUTS, SIM, True, e)
    assert r1["status"] == "ok" and r1 == r2
    assert r1["inputs"]["zone"] == "PPL" and r1["inputs"]["discount_rate"] == 0.08 and r1["inputs"]["discount_rate_basis"] == "nominal"
    loss = {q["cod_quarter"]: q["pv_loss"] for q in r1["pv_loss"]["by_quarter"]}
    assert loss["2029Q1"] == 0.0 and loss["2030Q2"] > 0 and loss["2028Q3"] < 0
    total = sum(x["pv"] for x in r1["schedule_reference_cod_usd"])
    assert r1["pv_reference"] == pytest.approx(total)
    assert "not a cash expense" in r1["dispatch"]["start_friction_note"]


def test_adapter_respects_eris_and_service_type_default():
    e = _energy()
    eris = adapter.compute_gas(PROJECT | {"service_type": "ERIS"}, INPUTS, SIM, True, e)
    assert eris["inputs"]["capacity_eligibility"] == "eris"
    assert all(x["capacity_revenue"] == 0.0 for x in eris["schedule_reference_cod_usd"])
    conflict = adapter.compute_gas(PROJECT | {"service_type": "ERIS"}, INPUTS | {"capacity_eligibility": "capacity_rights"},
                                   SIM, True, e)
    assert any("Capacity Interconnection Rights" in w for w in conflict["warnings"])


def test_adapter_refuses_unsupported_region_and_wrong_technology():
    e = _energy()
    r = adapter.compute_gas(PROJECT | {"pricing_pnode_id": DPL}, INPUTS, SIM, True, e)
    assert r["status"] == "unsupported_region" and "Henry Hub is not substituted" in r["reason"]
    with pytest.raises(core.FinancialInputError):
        adapter.compute_gas(PROJECT | {"technology": "Solar"}, INPUTS, SIM, True, e)
    with pytest.raises(core.FinancialInputError):
        adapter.compute_gas(PROJECT | {"pricing_pnode_id": 1}, INPUTS, SIM, True, e)          # PJM-RTO never accepted
    with pytest.raises(core.FinancialInputError):
        adapter.compute_gas(PROJECT, INPUTS | {"reference_cod_quarter": "2025Q2"}, SIM, True, e)


def test_adapter_local_research_mode_only():
    assert adapter.compute_gas(PROJECT, INPUTS, SIM, False, _energy())["status"] == "unavailable"


def test_existing_waste_estimator_still_disables_gas():
    assert core.technology_status("Gas")["enabled"] is False
    r = core.compute({"technology": "Gas", "mw": 100}, {}, {}, {"status": "available", "value": 40}, True)
    assert r["status"] == "disabled"


# ------------------------------------------------------------------ Waste Estimator integration (financial_impact.__main__)
def test_non_combined_cycle_gas_is_never_valued():
    for conf in ("simple_cycle", "other", "", None):
        with pytest.raises(core.FinancialInputError, match="combined-cycle"):
            adapter.compute_gas(PROJECT, INPUTS | {"gas_configuration": conf}, SIM, True, _energy())


def test_unknown_service_type_requires_explicit_capacity_eligibility():
    with pytest.raises(core.FinancialInputError, match="capacity eligibility"):
        adapter.compute_gas(PROJECT | {"service_type": None}, INPUTS, SIM, True, _energy())
    r = adapter.compute_gas(PROJECT | {"service_type": None}, INPUTS | {"capacity_eligibility": "eris"}, SIM, True, _energy())
    assert r["inputs"]["capacity_eligibility"] == "eris" and r["inputs"]["capacity_eligibility_source"] == "developer"


def test_gas_result_matches_chart_contract_and_sensitivities():
    r = adapter.compute_gas(PROJECT, INPUTS | {"escalation_pct": "2.5", "long_run_capacity": "lr_cp_history"}, SIM, True, _energy())
    q = r["pv_loss"]["by_quarter"][0]
    assert {"cod_quarter", "conditional_share", "delay_years", "npv_at_cod", "pv_loss"} <= set(q)
    groups = {s["group"] for s in r["sensitivities"]}
    assert groups == {"dispatch", "capacity"}
    eris = next(s for s in r["sensitivities"] if "ERIS" in s["case"])
    assert eris["pv_change"] < 0


def test_handler_routes_gas_only_in_research_mode_and_leaves_solar_path_alone(monkeypatch):
    from financial_impact.__main__ import handle
    off = handle({"project": PROJECT, "assumptions": INPUTS, "simulation": SIM, "research_mode": False})
    assert off["ok"] and off["result"]["status"] == "unavailable" and "local research mode" in off["result"]["reason"]
    monkeypatch.setattr(adapter, "load_energy", lambda: _energy())
    on = handle({"project": PROJECT, "assumptions": INPUTS, "simulation": SIM, "research_mode": True})
    assert on["ok"] and on["result"]["status"] == "ok" and on["result"]["technology"] == "Gas"
    bad = handle({"project": PROJECT, "assumptions": INPUTS | {"gas_configuration": "simple_cycle"}, "simulation": SIM, "research_mode": True})
    assert bad["ok"] is False and "combined-cycle" in bad["error"]
    solar = handle({"project": {"technology": "Solar", "mw": 100}, "assumptions": {"capacity_factor_pct": 22, "operating_margin_pct": 60,
                    "discount_rate_pct": 8, "reference_cod_quarter": "2027Q1", "price_basis": "user_entered", "user_price_per_mwh": 40},
                    "simulation": {"forecast_origin": "2025Q4"}, "research_mode": False})
    assert solar["ok"] and solar["result"]["calc_version"] == core.CALC_VERSION

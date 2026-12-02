"""Tests for the annual CC cash-flow model (gas_cashflow). Synthetic prices only.

Run from the repo root:  py -m pytest research/financial_layer/tests/test_gas_cashflow.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from gas_cashflow import capacity, cashflow, energy, spec  # noqa: E402


def test_frozen_spec_matches_validated_phase2_values():
    s = spec.spec()
    assert s["start_friction_usd_per_mw_start"] == 320.0 and s["min_run_hours"] == 12
    assert s["vom_usd_per_mwh"] == 3.0 and s["heat_rate_new_plant_mmbtu_per_mwh"] == pytest.approx(6.6929)
    assert len(s["availability"]) == 12 and all(0 < v <= 1 for v in s["availability"].values())
    assert s["pilot_selection_fingerprint"] == "8be2a7089ff813f3"
    assert "NOT a cash expense" in s["start_friction_meaning"]


def test_dispatch_components_add_up_and_friction_is_not_an_expense():
    n = 24 * 31
    lmp = np.full(n, 40.0)
    gas = np.full(n, 3.0)
    month = np.ones(n, int)
    r = energy.dispatch_year(lmp, gas, month, heat_rate=7.0)
    a = spec.spec()["availability"][1]
    assert r["run_hours"] == n and r["starts"] == 1
    assert r["mwh_per_mw"] == pytest.approx(n * a)
    assert r["energy_revenue"] == pytest.approx(n * a * 40.0)
    assert r["fuel_expense"] == pytest.approx(n * a * 7.0 * 3.0)
    assert r["vom_expense"] == pytest.approx(n * a * 3.0)
    # margin = revenue - fuel - VOM only; the 320 $/MW start friction is not subtracted
    assert r["energy_margin"] == pytest.approx(r["energy_revenue"] - r["fuel_expense"] - r["vom_expense"])


def test_dispatch_refuses_partial_gas_coverage():
    r = energy.dispatch_year(np.full(48, 40.0), np.r_[np.full(47, 3.0), np.nan], np.ones(48, int), 7.0)
    assert r["gas_covered"] is False and "energy_margin" not in r


def test_dispatch_stays_off_when_spread_never_covers_start_friction():
    r = energy.dispatch_year(np.full(10, 22.0), np.full(10, 2.5), np.ones(10, int), 7.0)   # margin 1.5 $/MWh x 10 h < 320
    assert r["run_hours"] == 0 and r["energy_margin"] == 0.0


def _bra():
    return pd.DataFrame({
        "delivery_year": ["2023/24", "2024/25", "2024/25", "2025/26"],
        "lda_group": ["RTO;COMED", "RTO;COMED", "BGE", "RTO and all other LDAs"],
        "product": ["Capacity Performance"] * 4, "price_usd_per_mw_day_ucap": [34.13, 28.92, 73.00, 269.92],
        "source_doc": ["x"] * 4, "source_location": ["x"] * 4, "verified": ["Y"] * 4})


def test_capacity_calendar_year_blend_and_lda_fallback(tmp_path):
    p = tmp_path / "bra.csv"
    _bra().to_csv(p, index=False)
    b = capacity.bra_table(p)
    r = capacity.calendar_year_revenue("COMED", 2024, 0.78, b=b)
    assert r["capacity_revenue"] == pytest.approx((34.13 * 152 + 28.92 * 214) / 1000 * 0.78)    # 2024 is a leap year
    bge = capacity.calendar_year_revenue("BGE", 2025, 0.78, b=b)
    assert bge["price_jan_may"] == 73.00 and bge["price_jun_dec"] == 269.92                        # BGE, then RTO
    assert capacity.calendar_year_revenue("COMED", 2024, 0.78, eris=True, b=b)["capacity_revenue"] == 0.0


def test_capacity_never_invents_prices_without_cleared_auction(tmp_path):
    p = tmp_path / "bra.csv"
    _bra().to_csv(p, index=False)
    b = capacity.bra_table(p)
    assert capacity.delivery_year_price("PPL", "2030/31", b)["status"] == "no_cleared_auction"
    assert np.isnan(capacity.calendar_year_revenue("PPL", 2026, 0.78, b=b)["capacity_revenue"])


def test_unverified_bra_rows_are_ignored(tmp_path):
    d = _bra()
    d.loc[0, "verified"] = "N"
    p = tmp_path / "bra.csv"
    d.to_csv(p, index=False)
    assert capacity.delivery_year_price("COMED", "2023/24", capacity.bra_table(p))["status"] == "no_cleared_auction"


def test_accreditation_values_are_the_documented_pjm_ratings():
    a = spec.assumptions()["accreditation_gas_cc_elcc"]["values_by_delivery_year"]
    assert a == {"2025/26": 0.79, "2026/27": 0.74, "2027/28": 0.74, "2028/29": 0.78}
    assert capacity.accreditation(case="base") == 0.78
    assert capacity.accreditation(case="low") == 0.74 and capacity.accreditation(case="high") == 0.79


def _energy_table():
    rows = []
    for zone, covered in (("PPL", True), ("DPL", False)):
        for y in range(2019, 2026):
            for basis in energy.GAS_BASES:
                rows.append({"zone": zone, "year": y, "gas_basis": basis, "heat_rate_case": "frozen_new_plant",
                             "gas_covered": covered, "energy_revenue": 200e3, "fuel_expense": 110e3, "vom_expense": 18e3,
                             "energy_margin": 72e3, "mwh_per_mw": 6000.0, "capacity_factor": 0.685,
                             "run_hours": 8300, "starts": 3})
    return pd.DataFrame(rows)


def test_estimate_separates_components_and_scales_linearly(monkeypatch):
    monkeypatch.setattr(cashflow, "capacity_component", lambda *a, **k: {"capacity_revenue": 30.0, "status": "observed"})
    e = _energy_table()
    r = cashflow.estimate(e, "PPL", mw=500)
    k = r["per_kw_yr"]
    assert k["energy_contribution_margin"] == pytest.approx(72.0)
    assert k["operating_cash_flow"] == pytest.approx(72.0 + 30.0 - 12.12)
    assert r["project_usd_per_yr"]["operating_cash_flow"] == pytest.approx(k["operating_cash_flow"] * 500 * 1000)
    lo, hi = r["dispatch_error_band_energy_margin_per_kw"]
    assert lo < 72.0 < hi


def test_unsupported_region_is_refused_and_henry_not_substituted(monkeypatch):
    monkeypatch.setattr(cashflow, "capacity_component", lambda *a, **k: {"capacity_revenue": 30.0, "status": "observed"})
    e = _energy_table()
    with pytest.raises(cashflow.UnsupportedRegion, match="Henry Hub is not substituted"):
        cashflow.estimate(e, "DPL")
    with pytest.raises(cashflow.UnsupportedRegion):
        cashflow.estimate(e, "PPL", gas_basis="state_delivered_filled")          # modeled gas needs opt-in
    r = cashflow.estimate(e, "PPL", gas_basis="state_delivered_filled", allow_modeled_gas=True)
    assert "MODELED" in r["gas_flag"]


def test_support_table_levels():
    e = _energy_table()
    s = cashflow.support_table(e).set_index("zone")
    assert s.loc["PPL", "support"] == "supported" and s.loc["DPL", "support"] == "unsupported"


def test_package_never_imports_engine_website_or_solar_wind_code():
    files = list((HERE / "gas_cashflow").glob("*.py"))
    src = " ".join(p.read_text() for p in files)
    for forbidden in ("pjmq", "pjm_quarterly", "web/src", "08_solar"):
        assert forbidden not in src
    # financial_impact is used read-only by the adapter (timing helpers) and valuation (quarter parsing) only
    users = {p.name for p in files if "financial_impact" in p.read_text()}
    assert users <= {"adapter.py", "valuation.py"}
    # the solar/wind valuation entry point is never imported or called (helpers only)
    import re
    imports = re.findall(r"from financial_impact[^\n]*import \(?([^)]*?)\)?\n", src, flags=re.S)
    names = {n.strip() for block in imports for n in block.replace("\n", " ").split(",")}
    assert "compute" not in names and "core.compute(" not in src.replace('"""', "")

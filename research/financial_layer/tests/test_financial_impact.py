"""Tests for the local Financial Impact prototype (research_financial_layer/financial_impact).

Run from the repo root:  py -m pytest research/financial_layer/tests -q
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from financial_impact import benchmark as bm  # noqa: E402
from financial_impact import core  # noqa: E402
from financial_impact.__main__ import handle  # noqa: E402

PROJECT = {"technology": "Solar", "mw": 100, "pricing_pnode_id": "34964545"}
ASSUME = {"capacity_factor_pct": 25, "operating_margin_pct": 50, "discount_rate_pct": 8, "reference_cod_quarter": "2027Q1",
          "price_basis": "user_entered", "user_price_per_mwh": 40}


def sim(hist, origin="2025Q4", labels=("2026Q1", "2028Q4"), shown=True):
    return {"forecast_origin": origin, "horizon_quarters": 12, "operation_band": "10-25%",
            "quarter_axis": {"labels": list(labels)},
            "operation_timing": {"shown": shown, "histogram": [{"quarter": q, "count": c} for q, c in hist],
                                 "reason": "P(operation within 12 quarters) under 10%"}}


def run(hist=(("2027Q1", 10),), research=True, project=PROJECT, assume=ASSUME, **kw):
    return core.compute(project, assume, sim(list(hist), **kw), bm.user_price(assume.get("user_price_per_mwh")), research)


# ---------------------------------------------------------------- arithmetic
def test_mw_to_mwh():
    assert core.annual_mwh(100, 0.25) == 100 * 8760 * 0.25 == 219_000
    r = run()
    assert r["generation"]["annual_mwh"] == 219_000
    assert r["revenue"]["annual_gross_revenue"] == 219_000 * 40
    assert r["revenue"]["annual_operating_cash_flow"] == 219_000 * 40 * 0.5


def test_annuity_and_operating_life():
    r = 0.08
    direct = sum((1 + r) ** -k for k in range(1, 26))
    assert core.annuity_factor(r) == pytest.approx(direct, rel=1e-12)
    assert core.annuity_factor(0.0) == 25
    assert core.OPERATING_LIFE_YEARS == 25
    # PV at valuation of a stream starting 2 years out = annuity x discount
    assert core.pv_at_valuation(1.0, r, 2.0) == pytest.approx(direct / 1.08 ** 2)
    # explicit year-by-year cash flows give the same PV
    assert core.pv_at_valuation(1.0, r, 1.25) == pytest.approx(sum(1.08 ** -(1.25 + k) for k in range(1, 26)))


def test_fractional_year_timing():
    assert core.years_between("2025Q4", "2027Q1") == 1.25
    assert core.years_between("2025Q4", "2025Q4") == 0
    assert core.years_between("2026Q2", "2026Q1") == -0.25
    assert core.next_quarter("2025Q4") == "2026Q1" and core.next_quarter("2026Q2") == "2026Q3"
    with pytest.raises(core.FinancialInputError):
        core.quarter_index("2027-01")


def test_later_earlier_and_identical_cod():
    cf, r = 1_000_000.0, 0.08
    later = core.pv_loss(cf, r, 1.25, 2.25)
    earlier = core.pv_loss(cf, r, 1.25, 0.75)
    assert later > 0 and earlier < 0
    assert core.pv_loss(cf, r, 1.25, 1.25) == 0
    # one-year delay loses exactly PV_ref * (1 - 1/(1+r))
    pv_ref = core.pv_at_valuation(cf, r, 1.25)
    assert later == pytest.approx(pv_ref * (1 - 1 / 1.08))
    d = run(hist=(("2027Q1", 5),))["pv_loss"]
    assert d["mean"] == 0 and d["conditional_share_same_quarter"] == 1


def test_zero_discount_rate_means_no_timing_loss():
    d = run(assume={**ASSUME, "discount_rate_pct": 0}, hist=(("2028Q1", 5), ("2026Q2", 5)))["pv_loss"]
    assert all(abs(x["pv_loss"]) < 1e-6 for x in d["by_quarter"])


def test_distribution_weights_and_quantiles():
    d = run(hist=(("2026Q3", 10), ("2027Q1", 20), ("2028Q2", 70)))["pv_loss"]
    shares = {x["cod_quarter"]: x["conditional_share"] for x in d["by_quarter"]}
    assert shares == pytest.approx({"2026Q3": 0.1, "2027Q1": 0.2, "2028Q2": 0.7})
    assert d["p50"] == pytest.approx([x for x in d["by_quarter"] if x["cod_quarter"] == "2028Q2"][0]["pv_loss"])
    assert d["p10"] < 0 and d["conditional_share_earlier_than_reference"] == pytest.approx(0.1)
    assert "paths" not in d["by_quarter"][0]               # absolute counts never returned


def test_unresolved_paths_are_excluded_not_zero():
    d = run(hist=(("2028Q2", 30), ("2027Q1", 0)))["pv_loss"]
    assert len(d["by_quarter"]) == 1 and d["mean"] > 0      # zero-count quarter ignored, no zero-loss mass invented
    assert d["censored_lower_bound"]["earliest_possible_cod"] == "2029Q1"
    none = run(hist=(("2027Q1", 0),))["pv_loss"]
    assert none["status"] == "no_cod_paths"
    hidden = run(shown=False)["pv_loss"]
    assert hidden["status"] == "unavailable"


def test_consistent_valuation_date():
    r = run(hist=(("2028Q1", 1),))
    assert r["timing"]["valuation_quarter"] == "2026Q1"      # origin 2025Q4 -> first simulated quarter 2026Q1
    assert r["timing"]["years_to_reference_cod"] == 1.0
    t_ref, t_sim = 1.0, 2.0
    expect = core.pv_at_valuation(r["revenue"]["annual_operating_cash_flow"], 0.08, t_ref) - \
        core.pv_at_valuation(r["revenue"]["annual_operating_cash_flow"], 0.08, t_sim)
    assert r["pv_loss"]["mean"] == pytest.approx(expect)
    with pytest.raises(core.FinancialInputError, match="before the valuation date"):
        run(assume={**ASSUME, "reference_cod_quarter": "2025Q4"})
    assert run(assume={**ASSUME, "reference_cod_quarter": "2026Q1"}, hist=(("2026Q1", 1),))["pv_loss"]["mean"] == 0


def test_negative_price_and_negative_cash_flow_are_not_forced_positive():
    r = core.compute(PROJECT, ASSUME, sim([("2028Q1", 1)]), bm.user_price(-5), True)
    assert r["revenue"]["annual_gross_revenue"] < 0 and r["revenue"]["sign_note"]
    assert r["pv_loss"]["mean"] < 0                        # delaying a loss-making stream reduces PV of losses
    m = run(assume={**ASSUME, "operating_margin_pct": -20}, hist=(("2028Q1", 1),))
    assert m["revenue"]["annual_operating_cash_flow"] < 0 and m["revenue"]["sign_note"]
    z = core.compute(PROJECT, ASSUME, sim([("2028Q1", 1)]), bm.user_price(0), True)
    assert z["revenue"]["annual_gross_revenue"] == 0 and z["pv_loss"]["mean"] == 0


def test_guardrail_blocks_value_outputs_outside_research_mode():
    r = run(research=False, hist=(("2028Q1", 3),))
    assert r["pv_loss"]["status"] == "blocked" and "mean" not in r["pv_loss"]
    assert r["generation"]["annual_mwh"] == 219_000           # non-value outputs still shown
    out = handle({"project": PROJECT, "assumptions": {**ASSUME, "price_basis": "historical_zonal_da"},
                  "simulation": sim([("2028Q1", 3)]), "research_mode": False})
    assert out["ok"] and out["result"]["price"]["status"] == "unavailable"
    assert "value" not in out["result"]["price"]
    assert "research mode" in out["result"]["price"]["reason"]


def _have_local_prices():
    try:
        return bm.zonal_benchmark(34964545)["status"] == "available"
    except Exception:
        return False


@pytest.mark.skipif(not _have_local_prices(), reason="validated local PJM price copy not present (data/raw/pjm_lmp)")
def test_research_mode_uses_validated_pjm_zonal_price():
    # usage rights confirmed 2026-11-27: research mode serves the validated zonal DA benchmark, unchanged
    rs = handle({"project": PROJECT, "assumptions": {**ASSUME, "price_basis": "historical_zonal_da"},
                 "simulation": sim([("2028Q1", 3)]), "research_mode": True})
    p = rs["result"]["price"]
    assert rs["ok"] and p["status"] == "available" and p["basis"] == "historical_zonal_da" and p["zone"] == "DOM"
    assert p["value"] == bm.zonal_benchmark(34964545)["value"] and p["years"] == [2019, 2025]
    assert rs["result"]["revenue"]["annual_gross_revenue"] == pytest.approx(rs["result"]["generation"]["annual_mwh"] * p["value"])
    assert rs["result"]["pv_loss"]["status"] == "calculated"
    # PJM-RTO is never substituted, and an unknown pricing node is not priced
    bad = handle({"project": {**PROJECT, "pricing_pnode_id": "1"}, "assumptions": {**ASSUME, "price_basis": "historical_zonal_da"},
                  "simulation": sim([("2028Q1", 3)]), "research_mode": True})
    assert bad["result"]["price"]["status"] == "unavailable" and "value" not in bad["result"]["price"]


def test_research_mode_shows_pv_loss_with_hypothetical_price():
    out = handle({"project": PROJECT, "assumptions": ASSUME, "simulation": sim([("2028Q1", 3)]), "research_mode": True})
    r = out["result"]
    assert r["price"]["basis"] == "user_entered" and r["pv_loss"]["status"] == "calculated"
    assert r["pv_loss"]["p50"] > 0 and "conditional" in r["pv_loss"]["label"]


def test_technology_scope_gas_disabled():
    g = run(project={**PROJECT, "technology": "Gas"})
    assert g["status"] == "disabled" and "dispatch" in g["reason"]
    assert run(project={**PROJECT, "technology": "Battery"})["status"] == "disabled"
    assert run(project={**PROJECT, "technology": "Wind"})["status"] == "ok"


@pytest.mark.parametrize("patch,msg", [({"capacity_factor_pct": 0}, "Capacity factor"), ({"capacity_factor_pct": 120}, "Capacity factor"),
                                       ({"discount_rate_pct": -1}, "discount"), ({"operating_margin_pct": 150}, "margin"),
                                       ({"reference_cod_quarter": "soon"}, "Quarter")])
def test_input_validation(patch, msg):
    with pytest.raises(core.FinancialInputError, match=f"(?i){msg}"):
        run(assume={**ASSUME, **patch})


# ---------------------------------------------------------------- price benchmark
class FakeStore:
    def __init__(self, rows, zone_ok=True):
        self.rows, self.zone_ok = rows, zone_ok

    def zone(self, pid):
        from pjm_pricing.prices import PricingZoneError
        if not self.zone_ok:
            raise PricingZoneError("pnode 1 is not one of the 21 validated transmission-zone pricing nodes")
        return pd.Series({"canonical_zone_id": "ZZ", "pjm_pnode_name": "ZZ", "price_coverage_start": "2013-01-01"}, name=999)

    def annual(self, pid):
        return pd.DataFrame(self.rows)


def _rows(years, status="complete", lmp=30.0):
    return [{"year": y, "avg_lmp": lmp + (y - 2019), "observed_hours": 8760 + (24 if y % 4 == 0 else 0),
             "coverage_status": status} for y in years]


def test_benchmark_hour_weighted_and_years():
    b = bm.zonal_benchmark(999, store=FakeStore(_rows(range(2013, 2026))))
    rows = [r for r in _rows(range(2019, 2026))]
    expect = sum(r["avg_lmp"] * r["observed_hours"] for r in rows) / sum(r["observed_hours"] for r in rows)
    assert b["status"] == "available" and b["value"] == pytest.approx(expect) and b["years"] == [2019, 2025]


def test_benchmark_missing_coverage_never_substitutes():
    b = bm.zonal_benchmark(999, store=FakeStore(_rows(range(2020, 2026))))
    assert b["status"] == "unavailable" and "2019" in b["reason"] and "not substituted" in b["reason"]
    b2 = bm.zonal_benchmark(999, store=FakeStore(_rows([2019], status="complete_since_location_began") + _rows(range(2020, 2026))))
    assert b2["status"] == "unavailable"
    b3 = bm.zonal_benchmark(1, store=FakeStore([], zone_ok=False))
    assert b3["status"] == "unavailable" and "value" not in b3


def test_benchmark_real_store_zone_selection():
    from pjm_pricing.prices import PriceStore
    try:
        s = PriceStore()
        s.annual(34964545)
    except Exception:
        pytest.skip("local validated price panel not present")
    dom, pseg = bm.zonal_benchmark(34964545, store=s), bm.zonal_benchmark(51301, store=s)
    assert dom["status"] == pseg["status"] == "available"
    assert dom["zone"] == "DOM" and pseg["zone"] == "PSEG" and dom["value"] != pseg["value"]
    assert bm.zonal_benchmark(1, store=s)["status"] == "unavailable"          # PJM-RTO is not a pricing zone


# ---------------------------------------------------------------- isolation from forecasting / simulation
def test_module_does_not_import_engine_or_simulation():
    for f in (HERE / "financial_impact").glob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        mods = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | \
               {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(m.startswith(("engine", "pjmq", "research.pjm_quarterly")) for m in mods), f.name


def test_cli_bridge_roundtrip():
    req = {"project": PROJECT, "assumptions": ASSUME, "simulation": sim([("2028Q1", 2)]), "research_mode": False}
    p = subprocess.run([sys.executable, "-m", "financial_impact"], input=json.dumps(req), capture_output=True, text=True,
                       cwd=HERE, timeout=60)
    out = json.loads(p.stdout)
    assert out["ok"] and out["result"]["pv_loss"]["status"] == "blocked"
    bad = subprocess.run([sys.executable, "-m", "financial_impact"], input=json.dumps({**req, "assumptions": {}}),
                         capture_output=True, text=True, cwd=HERE, timeout=60)
    assert json.loads(bad.stdout)["ok"] is False


def test_npv_by_quarter_and_per_quarter_delay_cost():
    r = run(hist=(("2026Q3", 1), ("2027Q1", 1), ("2028Q2", 1)))
    d = r["pv_loss"]
    for q in d["by_quarter"]:
        assert q["npv_at_cod"] == pytest.approx(d["pv_reference"] - q["pv_loss"])
    npvs = [q["npv_at_cod"] for q in sorted(d["by_quarter"], key=lambda x: x["cod_quarter"])]
    assert npvs == sorted(npvs, reverse=True)                     # later COD -> lower NPV (positive cash flow)
    t_ref = core.years_between("2026Q1", ASSUME["reference_cod_quarter"])
    expect = core.pv_loss(r["revenue"]["annual_operating_cash_flow"], 0.08, t_ref, t_ref + 0.25)
    assert d["loss_per_quarter_of_delay"] == pytest.approx(expect)


def test_missing_local_price_copy_gives_clean_message(monkeypatch, tmp_path):
    # Ticket 20: without data/raw/pjm_lmp the PJM price basis is "unavailable" with a plain reason, never an exception
    from pjm_pricing import prices
    monkeypatch.setattr(prices, "DEFAULT_DATA", tmp_path / "no_pjm_lmp_here")
    assert not bm.local_prices_available()
    out = handle({"project": PROJECT, "assumptions": {**ASSUME, "price_basis": "historical_zonal_da"},
                  "simulation": sim([("2028Q1", 3)]), "research_mode": True})
    assert out["ok"], out
    p = out["result"]["price"]
    assert p["status"] == "unavailable" and "value" not in p
    assert p["reason"] == "PJM price data isn't on this machine. Use your own price."

"""Tests: pricing-zone lookup, price access, forecast/simulation invariance, EIA x PJM matching.

Run from the repo root:  py -m pytest research/financial_layer/pjm_pricing/tests -q
Tests that need local validated data or the pjm_beta_v1 artifact skip when those are absent.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

FIN = Path(__file__).resolve().parents[2]
REPO = FIN.parents[1]
sys.path.insert(0, str(FIN))
from pjm_pricing.prices import CoverageError, PriceStore, PricingZoneError  # noqa: E402

ZONES = pd.read_csv(FIN / "pjm_pricing" / "reference" / "pricing_zones_v1.csv", keep_default_na=False)
XWALK = pd.read_csv(FIN / "pjm_pricing" / "reference" / "queue_zone_crosswalk_v1.csv", keep_default_na=False)
PNODES = pd.read_csv(FIN / "lmp_ingest" / "reference" / "pnode_lookup_v1.csv", keep_default_na=False)
HAVE_PRICES = (REPO / "data" / "raw" / "pjm_lmp" / "derived" / "lmp_da_zone_year_2013_2025.parquet").exists()
need_prices = pytest.mark.skipif(not HAVE_PRICES, reason="validated PJM price data not present locally")


# ------------------------------------------------------------------ lookup
def test_lookup_has_21_unique_transmission_zones():
    assert len(ZONES) == 21
    assert ZONES.canonical_zone_id.is_unique and ZONES.pricing_pnode_id.is_unique
    assert not ZONES.pricing_pnode_id.isin([1, 3]).any()  # PJM-RTO and MID-ATL/APS are not transmission zones


def test_lookup_ids_and_names_come_from_validated_pnode_table():
    official = PNODES[PNODES.location_class == "zonal_aggregate"].set_index("zone_code")
    for r in ZONES.itertuples():
        o = official.loc[r.canonical_zone_id]
        assert int(o.pnode_id) == r.pricing_pnode_id
        assert o.pnode_name == r.pjm_pnode_name
        assert "pnode_lookup_v1.csv" in r.source and r.lookup_version == "pricing_zones_v1"
        assert "live_verified" in o.confirmed


def test_coverage_restrictions_recorded():
    z = ZONES.set_index("canonical_zone_id")
    assert z.loc["EKPC", "price_coverage_start"] == "2013-06-01"
    assert z.loc["OVEC", "price_coverage_start"] == "2018-12-01"
    assert z.loc["DOM", "price_coverage_start"] == "2013-01-01" and z.loc["DOM", "price_coverage_end"] == "2025-12-31"
    assert "did not exist" in z.loc["OVEC", "known_limitations"]


def test_crosswalk_exact_aliases_are_one_to_one_and_rest_need_confirmation():
    ex = XWALK[XWALK.mapping_status == "exact_alias"]
    assert len(ex) == 21 and ex.canonical_zone_id.is_unique
    assert set(ex.canonical_zone_id) == set(ZONES.canonical_zone_id)
    rest = XWALK[XWALK.mapping_status != "exact_alias"]
    assert (rest.mapping_status == "confirm_required").all() and (rest.pricing_pnode_id == "").all()
    assert {"Duke", "UGI", "ODEC", "SMECO"} <= set(rest.queue_zone)


def test_web_export_in_sync_with_csv():
    ts = (REPO / "web" / "src" / "app" / "compare" / "pricingZones.ts").read_text(encoding="utf-8")
    ids = re.findall(r'"pnodeId": (\d+)', ts)
    assert sorted(map(int, ids)) == sorted(ZONES.pricing_pnode_id)


# ------------------------------------------------------------------ price access
@need_prices
def test_missing_or_unsupported_zone_blocks():
    s = PriceStore()
    for bad in (None, "", "abc", 1, 3, 51288):  # none, junk, PJM-RTO, MID-ATL/APS, a hub
        with pytest.raises(PricingZoneError):
            s.annual(bad)


@need_prices
def test_annual_and_monthly_lookup_match_validated_hourly():
    s = PriceStore()
    a = s.annual(34964545, 2020).iloc[0]
    h = s.hourly(34964545, "2020-01-01", "2020-12-31")
    assert a.observed_hours == len(h) == 8784 and a.coverage_status == "complete"
    assert abs(a.avg_lmp - h.total_lmp_da.astype(float).mean()) < 1e-9
    m = s.monthly(34964545, 2020, 3).iloc[0]
    assert m.observed_hours == 743  # spring-forward month
    assert s.provenance(34964545).canonical_zone_id == "DOM"


@need_prices
def test_dst_day_hours():
    s = PriceStore()
    assert len(s.hourly(51301, "2021-03-14", "2021-03-14")) == 23
    assert len(s.hourly(51301, "2021-11-07", "2021-11-07")) == 25


@need_prices
def test_historical_coverage_restrictions():
    s = PriceStore()
    with pytest.raises(CoverageError):
        s.annual(1709725933, 2016)  # OVEC did not exist
    with pytest.raises(CoverageError):
        s.hourly(1709725933, "2018-11-30", "2018-12-02")
    with pytest.raises(CoverageError):
        s.hourly(34964545, "2025-12-30", "2026-01-02")  # beyond the validated window
    assert s.annual(970242670, 2013).iloc[0].coverage_status == "complete_since_location_began"


@need_prices
def test_no_silent_rto_substitution():
    s = PriceStore()
    assert 1 not in set(s.annual_all_zones().pnode_id)
    b = s.system_benchmark_annual()
    assert set(b.pnode_id) == {1} and (b.role == "system_benchmark_not_a_zone").all()


# ------------------------------------------------------------------ forecast / simulation invariance
ENGINE = REPO / "research" / "pjm_quarterly"


def _engine():
    sys.path.insert(0, str(ENGINE))
    try:
        from engine import api
        api.load_artifact(api.MODEL_VERSION)
    except Exception as e:  # pragma: no cover
        pytest.skip(f"pjm_beta_v1 engine not available: {e}")
    return api


def _profiles(pricing):
    base = {"technology": "Solar", "mw": 100, "service_type": "NRIS", "current_stage": "studies", "state": "VA",
            "zone": "Dominion", "county": None, "queue_id": None, "expected_queue_entry_quarter": None,
            "queue_entry_quarter": "2019Q3", "ia_quarter": None}
    out = []
    for i, p in enumerate(pricing):
        f = dict(base, mw=100 + 100 * i)
        if p is not None:  # even if a financial field leaked into the engine request, outputs must not move
            f["pricing_pnode_id"] = p
        out.append({"label": f"P{i}", "source": "user", "form": f})
    return out


@pytest.fixture
def api(monkeypatch):
    a = _engine()
    monkeypatch.setattr(a, "_now", lambda: "2026-01-01T00:00:00Z")
    return a


def test_forecast_identical_when_only_pricing_zone_changes(api):
    r0 = api.compare({"profiles": _profiles([None, None])})
    r1 = api.compare({"profiles": _profiles(["34964545", "51301"])})
    r2 = api.compare({"profiles": _profiles(["51301", "1709725933"])})
    assert json.dumps(r0, sort_keys=True, default=str) == json.dumps(r1, sort_keys=True, default=str) \
        == json.dumps(r2, sort_keys=True, default=str)
    assert [p["provenance"]["output_sha256"] for p in r0["projects"]] == [p["provenance"]["output_sha256"] for p in r2["projects"]]
    assert [x["comparison_status"] for x in r0["pairwise"]] == [x["comparison_status"] for x in r1["pairwise"]]


def test_simulation_streams_identical_when_only_pricing_zone_changes(api):
    sim = sys.modules["engine.api"].sim
    n = min(api.PATH_PRESETS)
    kw = {"n_paths": n, "horizon_quarters": 12, "seed": sim.DEFAULT_SEED}
    s0 = api.simulate({"profiles": _profiles([None, None]), **kw})
    s1 = api.simulate({"profiles": _profiles(["34964545", "51301"]), **kw})
    assert s0["output_sha256"] == s1["output_sha256"]
    assert json.dumps(s0, sort_keys=True, default=str) == json.dumps(s1, sort_keys=True, default=str)


# ------------------------------------------------------------------ EIA x PJM matching
OUT = FIN / "outputs"
need_panel = pytest.mark.skipif(not (OUT / "eia_pjm_matched_panel_v1.parquet").exists(), reason="run 06_eia_pjm_match.py build")


def _m06():
    spec = importlib.util.spec_from_file_location("m06", FIN / "06_eia_pjm_match.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_confidence_rules():
    c = _m06().confidence
    assert c("auto_direct", "M1_node_field_zone_name") == "high"
    assert c("auto_to", "M2_TO_owner+M3_agrees") == "high"
    assert c("auto_to", "M2_TO_owner") == "medium"
    assert c("auto_county", "M3_county_single_zone") == "low_provisional"
    assert c("ambiguous", "county_zones=AEP|DOM") == "unassigned"
    assert c("review", "conflict_TO=AEP_county=DOM") == "unassigned"


@need_panel
def test_unmatched_plants_stay_unmatched():
    a = pd.read_parquet(OUT / "eia_pjm_zone_assignment_v1.parquet")
    un = a[a.zone_class.isin(["ambiguous", "review"])]
    assert len(un) > 0 and un.pjm_zone.isna().all() and un.pricing_pnode_id.isna().all()
    assert (un.match_confidence == "unassigned").all()
    p = pd.read_parquet(OUT / "eia_pjm_matched_panel_v1.parquet")
    keys = set(zip(un.plant_id, un.tech)) | set(zip(a[a.match_confidence == "low_provisional"].plant_id,
                                                    a[a.match_confidence == "low_provisional"].tech))
    assert not (set(zip(p.plant_id, p.tech)) & keys)
    assert set(p.match_confidence) <= {"high", "medium"}


@need_panel
def test_every_assignment_has_zone_evidence_not_state():
    a = pd.read_parquet(OUT / "eia_pjm_zone_assignment_v1.parquet")
    got = a[a.pjm_zone.notna()]
    assert got.zone_method.str.match(r"^(M1_|M2_|M3_)").all()
    assert set(got.pjm_zone) <= set(ZONES.canonical_zone_id)


@need_panel
def test_matched_panel_prices_and_no_revenue_columns():
    p = pd.read_parquet(OUT / "eia_pjm_matched_panel_v1.parquet")
    assert not [c for c in p.columns if "revenue" in c.lower() or "margin" in c.lower()]
    assert p.groupby(["plant_id", "tech", "year"]).size().max() == 1
    s = PriceStore()
    r = p[(p.price_zone == "DOM") & (p.year == 2020)].iloc[0]
    assert abs(r.price_avg_lmp - s.annual(34964545, 2020).iloc[0].avg_lmp) < 1e-12
    assert (p.price_pnode_id.astype(int).isin(ZONES.pricing_pnode_id)).all()

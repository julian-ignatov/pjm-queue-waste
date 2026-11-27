"""Tests for 07_estimation_samples.py (research only; no model fitting).

Unit tests use synthetic frames. Integration tests rebuild the samples in memory from the git-ignored local
caches and are skipped when those caches are absent (e.g. on a machine without the EIA extracts).
Run from the repo root:  py -m pytest research/financial_layer/tests -q
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("es07", HERE / "07_estimation_samples.py")
es = importlib.util.module_from_spec(spec)
spec.loader.exec_module(es)

HAVE_DATA = all((es.OUT / n).exists() for n in es.INPUTS)
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="local EIA caches not present (run 07 extract)")


# ---------------------------------------------------------------- unit
def test_hours_in_year():
    assert list(es.hours_in_year([2023, 2024, 2100, 2000])) == [8760, 8784, 8760, 8784]


def test_gas_class_rules():
    assert es.gas_class({"CT", "CA"}) == "CC"
    assert es.gas_class({"CS"}) == "CC"
    assert es.gas_class({"GT"}) == "CT_peaker"
    assert es.gas_class({"ST"}) == "steam"
    assert es.gas_class({"IC"}) == "IC"
    assert es.gas_class({"CT", "CA", "GT"}) == "CC_plus_other"
    assert es.gas_class({"CT"}) == "mixed_or_ambiguous"      # CT without its steam part is ambiguous
    assert es.gas_class({"GT", "IC"}) == "mixed_or_ambiguous"


def test_nearest_report_same_year_then_nearest_earlier_on_tie():
    keys = pd.DataFrame({"plant_id": [1, 1, 1, 2], "gen_id": ["a", "a", "a", "b"], "year": [2015, 2017, 2019, 2015]})
    det = pd.DataFrame({"plant_id": [1, 1, 1], "gen_id": ["a", "a", "a"], "year": [2015, 2016, 2018],
                        "x": [10.0, 16.0, 18.0]})
    r = es.nearest_report(keys, det, "x").set_index(["plant_id", "year"])
    assert r.loc[(1, 2015), "x"] == 10 and r.loc[(1, 2015), "x_src"] == "observed_same_year"
    assert r.loc[(1, 2017), "x"] == 16 and r.loc[(1, 2017), "x_src"] == "backfilled_other_year"  # tie 2016/2018 -> earlier
    assert r.loc[(1, 2019), "x"] == 18 and r.loc[(1, 2019), "x_src_year"] == 2018
    assert pd.isna(r.loc[(2, 2015), "x"]) and r.loc[(2, 2015), "x_src"] == "missing"
    assert len(r) == len(keys)                                                                    # no fan-out


def _toy_sample(n_plants=40, years=range(2015, 2021)):
    rng = np.random.default_rng(0)
    rows = [{"plant_id": p, "year": y, "zone_pooled": f"z{p % 4}", "region": f"r{p % 3}",
             "cod_year_first": 2012 + p % 12} for p in range(n_plants) for y in years]
    return pd.DataFrame(rows).sample(frac=1, random_state=int(rng.integers(1e6))).reset_index(drop=True)


def test_folds_isolate_plants_and_are_deterministic():
    s = _toy_sample()
    f1 = es.make_folds(s, "solar", "zone_pooled", True, "zone_pooled")
    f2 = es.make_folds(s.sample(frac=1, random_state=7), "solar", "zone_pooled", True, "zone_pooled")
    k = ["tech", "scheme", "split_id", "plant_id", "year"]
    assert es.content_hash(f1, k) == es.content_hash(f2, k)      # row order of the input does not matter
    es.check_folds(f1)                                           # raises on any leakage
    kf = f1[f1.scheme == "plant_kfold5"]
    per_plant = kf[kf.role == "test"].groupby("plant_id").split_id.nunique()
    assert (per_plant == 1).all()
    sizes = kf[kf.role == "test"].groupby("split_id").plant_id.nunique()
    assert sizes.max() - sizes.min() <= 1                        # balanced plant counts


def test_check_folds_detects_leakage():
    bad = pd.DataFrame({"tech": "solar", "scheme": "plant_kfold5", "split_id": "0", "plant_id": [1, 1],
                        "year": [2015, 2016], "role": ["train", "test"]})
    with pytest.raises(AssertionError, match="plant leakage"):
        es.check_folds(bad)
    bad_t = pd.DataFrame({"tech": "solar", "scheme": "rolling_origin", "split_id": "2016", "plant_id": [1, 2],
                          "year": [2017, 2017], "role": ["train", "test"]})
    with pytest.raises(AssertionError, match="temporal leakage"):
        es.check_folds(bad_t)


def test_vintage_holdout_rule():
    s = _toy_sample()
    f = es.make_folds(s, "solar", "zone_pooled", True, "zone_pooled")
    v = f[f.scheme == "vintage_holdout_2020"].merge(s, on=["plant_id", "year"])
    assert (v[v.role == "test"].cod_year_first >= 2020).all()
    assert (v[v.role == "train"].cod_year_first <= 2019).all()


def test_content_hash_order_independent():
    d = pd.DataFrame({"plant_id": [2, 1], "year": [2020, 2020], "v": [1.0, 2.0]})
    assert es.content_hash(d, ["plant_id", "year"]) == es.content_hash(d.iloc[::-1], ["plant_id", "year"])


def test_spec_registry_has_no_prohibited_or_price_features():
    reg = json.loads(es.SPEC_PATH.read_text(encoding="utf-8"))
    prohibited = set(reg["prohibited_predictors"])
    for tech in ["solar", "wind_onshore"]:
        for name, sp in reg[tech].items():
            if not isinstance(sp, dict):
                continue
            feats = set(sp["fixed_effects"]) | set(sp["continuous"]) | set(sp.get("bins", []))
            assert not feats & prohibited, name
            assert not any(f.startswith("price_") or f.startswith("gen_") or "cf" in f for f in feats), name
            if sp["class"] == "queue_usable":
                assert feats <= es.QUEUE_USABLE, name
    assert reg["solar"]["S2"]["extends"] == "S1"


def test_screening_thresholds_are_constants():
    """Sample-build screens must be fixed constants, never quantiles/MAD of the data (fit-in-fold rule)."""
    src = (HERE / "07_estimation_samples.py").read_text(encoding="utf-8")
    body = src.split("def base_sample", 1)[1].split("def solar_features", 1)[0]
    for forbidden in ["quantile(", ".median(", "mad", ".std("]:
        assert forbidden not in body.lower(), f"data-derived threshold '{forbidden}' in base_sample"


# ---------------------------------------------------------------- integration
@pytest.fixture(scope="module")
def built():
    if not HAVE_DATA:
        pytest.skip("local caches missing")
    return es.build_all(write=False)


@needs_data
def test_sample_sizes_reproduce_audit(built):
    s, w = built["samples"]["solar"], built["samples"]["wind_onshore"]
    assert (len(s), s.plant_id.nunique()) == (2032, 333)
    assert (len(w), w.plant_id.nunique()) == (847, 82)
    assert built["samples"]["gas_cc"].gas_class.eq("CC").all()
    assert built["samples"]["gas_ct"].gas_class.eq("CT_peaker").all()


@needs_data
def test_unique_keys_and_no_price_columns(built):
    for k, d in built["samples"].items():
        assert not d.duplicated(["plant_id", "year"]).any(), k
        assert not [c for c in d.columns if c.startswith("price_")], k


@needs_data
def test_filters_hold(built):
    s, w = built["samples"]["solar"], built["samples"]["wind_onshore"]
    for d, t in [(s, "solar"), (w, "wind_onshore")]:
        assert (d.plant_capacity_mw >= 5).all() and (d.gen_net_mwh > 0).all()
        assert d.cf_annual.between(*es.CF_BOUNDS[t]).all()
        assert d.match_confidence.isin(["high", "medium"]).all()
        assert (d.gen_months_reported == 12).all()
    for k in ["gas_cc", "gas_ct"]:
        g = built["samples"][k]
        assert (g.plant_capacity_mw >= 25).all() and (~g.partial_year_07).all() and (g.cf_annual <= 1).all()


@needs_data
def test_no_generator_double_counting_and_units(built):
    s, w = built["samples"]["solar"], built["samples"]["wind_onshore"]
    for d in (s, w):
        assert np.allclose(d.mw_gens_sum, d.plant_capacity_mw)
        assert np.allclose(d.gen_per_mw * d.plant_capacity_mw, d.gen_net_mwh)
        assert np.allclose(d.cf_annual, d.gen_net_mwh / (d.plant_capacity_mw * d.hours_in_year))
    assert (s.dc_ac_ratio.dropna().between(*es.DC_AC_BOUNDS)).all()
    assert s.tracking_share.dropna().between(0, 1).all()
    assert w.hub_height_m.dropna().between(30, 200).all()          # metres, not feet


@needs_data
def test_eia_join_matches_generator_level_source(built):
    """Recompute one solar attribute straight from the generator extract for a sample of plant-years."""
    s = built["samples"]["solar"]
    det = pd.read_parquet(es.OUT / "_raw_07_860_solar.parquet")
    gens = pd.read_parquet(es.OUT / "eia_generators.parquet")
    obs = s[s.dc_mw_src.eq("observed_same_year")].sample(25, random_state=1)
    for r in obs.itertuples():
        g = gens[(gens.plant_id == r.plant_id) & (gens.year == r.year) & (gens.tech == "solar")]
        d = det[(det.plant_id == r.plant_id) & (det.year == r.year) & det.gen_id.isin(g.gen_id)]
        assert np.isclose(d.dc_mw.sum(), r.dc_mw)


@needs_data
def test_gas_heat_rate_units(built):
    for k, (lo, hi) in [("gas_cc", (6.0, 9.0)), ("gas_ct", (9.0, 14.0))]:
        g = built["samples"][k]
        e = g[g.hr_eligible]
        assert np.allclose(e.heat_rate_mmbtu_per_mwh, e.elec_fuel_mmbtu / e.netgen_ng_923_annual)
        assert lo < e.heat_rate_mmbtu_per_mwh.median() < hi, k     # MMBtu/MWh (= thousand Btu/kWh)
        assert not e.chp.any() and (e.ng_gen_share >= es.NG_SHARE_MIN).all()
        assert (g.loc[g.heat_rate_mmbtu_per_mwh < es.HR_PHYSICAL_MIN, "hr_eligible"] == False).all()  # noqa: E712
        assert np.allclose(g.gen_923_consistency_ratio.dropna(), 1.0, atol=1e-6)


@needs_data
def test_folds_frozen_and_isolated(built):
    f = built["folds"]
    es.check_folds(f)
    for tech, key in [("solar", "solar"), ("wind_onshore", "wind_onshore")]:
        v = f[(f.tech == tech) & (f.scheme == "vintage_holdout_2020")].merge(
            built["samples"][key][["plant_id", "year", "cod_year_first"]], on=["plant_id", "year"])
        assert (v[v.role == "test"].cod_year_first >= 2020).all()
        assert (v[v.role == "train"].cod_year_first <= 2019).all()


@needs_data
def test_deterministic_rebuild_and_manifest_consistency(built):
    again = es.build_all(write=False)
    for name, meta in built["manifest"]["outputs"].items():
        assert again["manifest"]["outputs"][name]["content_sha256"] == meta["content_sha256"], name
    mp = es.OUT / "financial_sample_manifest_v1.json"
    if mp.exists():
        disk = json.loads(mp.read_text(encoding="utf-8"))
        for name, meta in built["manifest"]["outputs"].items():
            assert disk["outputs"][name]["content_sha256"] == meta["content_sha256"], f"stale output {name}"
            assert disk["outputs"][name]["file_sha256"] == es._sha256_file(es.OUT / name), name
        assert disk["spec_registry"]["sha256"] == es._sha256_file(es.SPEC_PATH)
        for t, steps in disk["filters"].items():
            assert steps == built["manifest"]["filters"][t]

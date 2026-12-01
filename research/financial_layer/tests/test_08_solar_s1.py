"""Statistical and reproducibility tests for 08_solar_s1.py (research only).

Synthetic tests check the estimators (smearing, variance components, quantiles, marginalisation rules).
Integration tests use the frozen git-ignored outputs of 07/08 and are skipped when they are absent.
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
_spec = importlib.util.spec_from_file_location("s08", HERE / "08_solar_s1.py")
s8 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s8)

HAVE = s8.SAMPLE.exists() and s8.FOLDS.exists()
needs_data = pytest.mark.skipif(not HAVE, reason="frozen 07 outputs not present")


def synth(n_plants=300, years=range(2015, 2023), s_p=0.10, s_w=0.12, seed=1):
    rng = np.random.default_rng(seed)
    zones = ["A", "B", "C", "D"]
    zeff = dict(zip(zones, [0.0, 0.05, -0.05, 0.1]))
    veff = dict(zip(s8.VINTAGE_ORDER, [0.0, 0.03, 0.06, 0.09, 0.12]))
    yrng = np.random.default_rng(0)                     # same weather years in train and test draws
    yeff = {y: yrng.normal(0, 0.03) for y in years}
    rows = []
    for p in range(n_plants):
        z = zones[p % 4]
        v = s8.VINTAGE_ORDER[p % 5]
        lmw = rng.uniform(np.log(5), np.log(200))
        u = rng.normal(0, s_p)
        cod = 2012 + 3 * (p % 5)
        for y in years:
            yv = 7.4 + zeff[z] + veff[v] + 0.02 * lmw + yeff[y] + u + rng.normal(0, s_w)
            rows.append({"plant_id": p, "year": y, "zone_pooled": z, "vintage_bin": v, "log_mw": lmw,
                         "plant_capacity_mw": np.exp(lmw), "cod_year_first": cod, "log_gen_per_mw": yv,
                         "gen_per_mw": np.exp(yv), "hours_in_year": 8760})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- estimator units
def test_weighted_quantile_matches_unweighted_and_respects_weights():
    x = np.arange(1, 101, dtype=float)
    assert np.isclose(s8.wquantile(x, np.ones(100), 0.5), 50.5)
    w = np.where(x > 50, 3.0, 1.0)               # upper half three times as heavy
    assert s8.wquantile(x, w, 0.5) > 60


def test_variance_components_recover_truth():
    d = synth(n_plants=400, s_p=0.10, s_w=0.12, seed=3)
    resid = d.log_gen_per_mw - d.groupby("plant_id").log_gen_per_mw.transform("mean").mean()
    # remove the fixed part exactly using a fitted model, then decompose
    m = s8.FoldModel("S1").fit(d)
    xb, _ = m._xb(d, year_known=True)
    vc = s8.variance_components(d.log_gen_per_mw.to_numpy() - xb, d.plant_id.to_numpy())
    assert abs(np.sqrt(vc["s2_plant"]) - 0.10) < 0.015
    assert abs(np.sqrt(vc["s2_within"]) - 0.12) < 0.01
    del resid


def test_smearing_gives_unbiased_level_for_new_plants():
    tr, te = synth(seed=5), synth(seed=6)
    m = s8.FoldModel("S1").fit(tr)
    p = m.predict(te)
    ratio = p.pred_mean.mean() / te.gen_per_mw.mean()
    assert abs(ratio - 1) < 0.02                          # bias-corrected mean ~ unbiased
    naive = p.pred_median.mean() / te.gen_per_mw.mean()
    assert naive < ratio                                  # exp(xb) alone is biased low (Jensen)
    assert m.smear > 1.0


def test_intervals_calibrated_on_well_specified_synthetic_data():
    tr, te = synth(seed=7), synth(seed=8)
    m = s8.FoldModel("S1").fit(tr)
    p = pd.concat([te.reset_index(drop=True), m.predict(te).reset_index(drop=True)], axis=1)
    mt = s8.metrics(p, m.gbar_train, m.ybar_train)
    assert abs(mt["coverage80_empirical"] - 0.80) < 0.05
    assert abs(mt["coverage90_empirical"] - 0.90) < 0.04


def test_year_marginalisation_rule_and_unseen_categories():
    tr = synth(seed=9)
    m = s8.FoldModel("S1").fit(tr)
    assert np.isclose(m.year_marg, np.mean(list(m.year_eff.values())))
    te = tr[tr.plant_id < 10].copy()
    base, _ = m._xb(te, year_known=False)
    te2 = te.assign(zone_pooled="UNSEEN", vintage_bin="2099+")
    xb2, fl = m._xb(te2, year_known=False)
    assert fl.zone_unseen.all() and fl.vintage_mapped.all()
    zp = tr.groupby("zone_pooled").plant_id.nunique()
    zmarg = sum(m.zone_eff[z] * zp[z] for z in m.zones) / zp.sum()
    expect = base - te.zone_pooled.map(m.zone_eff).to_numpy() + zmarg \
        - te.vintage_bin.map(m.vint_eff).to_numpy() + m.vint_eff[m.vints[-1]]
    assert np.allclose(xb2, expect)
    # predictions for a future year do not depend on which calendar year the row carries
    te3 = te.assign(year=2099)
    assert np.allclose(m._xb(te3, year_known=False)[0], base)


def test_mad_screen_is_training_only_and_keeps_test_untouched():
    tr = synth(seed=11)
    tr.loc[tr.index[:5], "log_gen_per_mw"] -= 2.0          # gross low outliers in training
    m = s8.FoldModel("S1").fit(tr)
    assert m.n_screened >= 5
    te = synth(seed=12)
    te.loc[te.index[:3], "gen_per_mw"] = 1.0              # outliers in test are predicted, never dropped
    assert len(m.predict(te)) == len(te)


def test_fit_is_invariant_to_test_targets():
    d = synth(seed=13)
    tr, te = d[d.plant_id % 5 != 0], d[d.plant_id % 5 == 0]
    p1 = s8.FoldModel("S1").fit(tr).predict(te)
    te_shift = te.assign(log_gen_per_mw=te.log_gen_per_mw + 1.0, gen_per_mw=te.gen_per_mw * 3)
    p2 = s8.FoldModel("S1").fit(tr).predict(te_shift)
    pd.testing.assert_frame_equal(p1, p2)


def test_coverage_metric_counts_correctly():
    d = pd.DataFrame({"plant_id": [1, 2, 3, 4], "gen_per_mw": [1.0, 2.0, 3.0, 4.0], "hours_in_year": 8760,
                      "pred_mean": [1.0, 2.0, 3.0, 4.0], "pred_median": [1.0, 2.0, 3.0, 4.0],
                      "xb_marg": np.log([1.0, 2.0, 3.0, 4.0])})
    for k in (80, 90):
        for pre in ("pi", "gpi"):
            d[f"{pre}{k}_lo"] = [0.5, 2.5, 2.0, 5.0]
            d[f"{pre}{k}_hi"] = [1.5, 3.0, 4.0, 6.0]
    mt = s8.metrics(d, 2.5, float(np.log([1, 2, 3, 4]).mean()))
    assert mt["coverage80_empirical"] == 0.5 and mt["below80_empirical"] == 0.5
    assert mt["mae_mwh_per_mw"] == 0.0


# ---------------------------------------------------------------- integration on frozen data
@pytest.fixture(scope="module")
def frozen():
    if not HAVE:
        pytest.skip("frozen outputs missing")
    return pd.read_parquet(s8.SAMPLE), pd.read_parquet(s8.FOLDS)


@needs_data
def test_frozen_inputs_match_07_manifest(frozen):
    import importlib.util as iu
    sp = iu.spec_from_file_location("es07", HERE / "07_estimation_samples.py")
    es = iu.module_from_spec(sp)
    sp.loader.exec_module(es)
    man = json.loads(s8.MANIFEST.read_text(encoding="utf-8"))
    sample, folds = frozen
    assert es.content_hash(sample, ["plant_id", "year"]) == man["outputs"]["solar_estimation_sample_v1.parquet"]["content_sha256"]
    fk = ["tech", "scheme", "split_id", "plant_id", "year"]
    assert es.content_hash(folds, fk) == man["outputs"]["financial_validation_folds_v1.parquet"]["content_sha256"]


@needs_data
def test_two_implementations_agree_on_full_sample(frozen):
    sample, _ = frozen
    _, tab, _, _, _ = s8.full_sample_fit(sample, "S1")
    m = s8.FoldModel("S1").fit(sample)
    assert np.allclose(m.beta.reindex(tab.index).to_numpy(), tab.coef.to_numpy(), atol=1e-8)
    assert (tab.se_cluster_plant > 0).all()


@needs_data
def test_real_fold_ignores_test_targets(frozen):
    sample, folds = frozen
    f = folds[(folds.tech == "solar") & (folds.scheme == "plant_kfold5") & (folds.split_id == "0")]
    tr = sample.merge(f[f.role == "train"][["plant_id", "year"]], on=["plant_id", "year"])
    te = sample.merge(f[f.role == "test"][["plant_id", "year"]], on=["plant_id", "year"])
    assert not set(tr.plant_id) & set(te.plant_id)
    p1 = s8.FoldModel("S1").fit(tr).predict(te)
    p2 = s8.FoldModel("S1").fit(tr).predict(te.assign(log_gen_per_mw=0.0, gen_per_mw=1.0))
    pd.testing.assert_frame_equal(p1, p2)


@needs_data
def test_deterministic_and_metrics_consistent_with_saved_outputs(frozen):
    r = s8.run(write=False)
    mp = s8.OUT / "solar_s1_metrics_v1.json"
    if not mp.exists():
        pytest.skip("08 outputs not written yet")
    disk = json.loads(mp.read_text(encoding="utf-8"))
    for k, v in r["summary"]["by_scheme"].items():
        for mk in ["mae_mwh_per_mw", "coverage80_empirical", "coverage90_empirical", "r2_oos_log"]:
            assert np.isclose(v[mk], disk["by_scheme"][k][mk]), (k, mk)
    saved = pd.read_parquet(s8.OUT / "solar_s1_predictions_v1.parquet")
    k = saved[(saved.scheme == "plant_kfold5") & (saved.model == "S1")]
    assert len(k) == 2032 and k.groupby(["plant_id", "year"]).size().max() == 1   # each row predicted once
    assert np.isclose((k.pred_mean - k.gen_per_mw).abs().mean(), disk["by_scheme"]["plant_kfold5|S1"]["mae_mwh_per_mw"])

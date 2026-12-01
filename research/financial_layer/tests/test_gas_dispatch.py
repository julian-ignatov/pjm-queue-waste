"""Tests for the gas dispatch validation pilot (gas_dispatch). Synthetic data only.

Run from the repo root:  py -m pytest research/financial_layer/tests/test_gas_dispatch.py -q
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from gas_dispatch import campd, select  # noqa: E402
from gas_dispatch.model import classification, errors, self_schedule  # noqa: E402


def _value(on, m, S):
    on = np.asarray(on, int)
    starts = int(on[0]) + int(((on[1:] == 1) & (on[:-1] == 0)).sum())
    return float((on * m).sum() - S * starts)


def _feasible(on, L):
    i, n = 0, len(on)
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]:
                j += 1
            if j - i < L and j < n:          # only the horizon may cut a run short
                return False
            i = j
        else:
            i += 1
    return True


def test_self_schedule_matches_brute_force():
    rng = np.random.default_rng(7)
    for _ in range(150):
        m = rng.normal(0, 5, 8)
        S, L = float(rng.choice([0.0, 3.0, 8.0])), int(rng.integers(1, 4))
        on = self_schedule(m, np.array([S]), L)[0]
        best = max(_value(o, m, S) for o in itertools.product([0, 1], repeat=8) if _feasible(o, L))
        assert _feasible(on, L) and _value(on, m, S) == pytest.approx(best)


def test_self_schedule_zero_cost_equals_positive_spread_rule_and_bridges_with_start_cost():
    m = np.array([5.0, -1.0, 5.0, -3.0])
    assert self_schedule(m, np.array([0.0]), 1)[0].tolist() == [True, False, True, False]
    assert self_schedule(m, np.array([2.0]), 1)[0].tolist() == [True, True, True, False]     # bridge the dip
    assert not self_schedule(m, np.array([20.0]), 1)[0].any()                             # never worth a start


def test_self_schedule_forces_nan_hours_off():
    on = self_schedule(np.array([5.0, np.nan, 5.0]), np.array([0.0]), 1)[0]
    assert on.tolist() == [True, False, True]


def test_classification_and_errors():
    c = classification([1, 1, 0, 0], [1, 0, 0, 1])
    assert c["accuracy"] == 0.5 and c["recall_on"] == 0.5 and c["specificity_off"] == 0.5
    assert c["balanced_accuracy"] == 0.5 and c["precision_on"] == 0.5
    e = errors(pd.Series([0.5, 0.7]), pd.Series([0.4, 0.8]))
    assert e["mae"] == pytest.approx(0.1) and e["bias"] == pytest.approx(0.0)


def test_campd_local_standard_time_to_utc(tmp_path, monkeypatch):
    rows = pd.DataFrame({"Facility ID": [1, 1], "Unit ID": ["CT1", "CT1"], "Date": ["2023-07-01", "2023-07-01"],
                         "Hour": [0, 1], "Operating Time": [1.0, 0.5], "Gross Load (MW)": [200.0, 100.0],
                         "Heat Input (mmBtu)": [1500.0, 400.0], "Heat Input Measure Indicator": ["Measured"] * 2,
                         "Unit Type": ["Combined cycle"] * 2, "Primary Fuel Type": ["Pipeline Natural Gas"] * 2,
                         "Secondary Fuel Type": [None, None]})
    rows.to_csv(tmp_path / "IL_2023.csv.gz", index=False)
    rows.to_csv(tmp_path / "PA_2023.csv.gz", index=False)
    monkeypatch.setattr(campd, "HOURLY_DIR", tmp_path)
    il = campd.read_unit_hours(1, "IL", years=[2023])
    pa = campd.read_unit_hours(1, "PA", years=[2023])
    assert il.ts_utc.iloc[0] == pd.Timestamp("2023-07-01 06:00", tz="UTC")     # CST, no daylight saving
    assert pa.ts_utc.iloc[0] == pd.Timestamp("2023-07-01 05:00", tz="UTC")     # EST, no daylight saving
    assert pa.gross_mwh.tolist() == [200.0, 50.0]                               # load x operating time
    p = campd.plant_hours(pa)
    assert p.on.tolist() == [True, True]


def test_selection_rule_is_deterministic_and_respects_quotas():
    rows = []
    for region, k in select.QUOTA.items():
        for i in range(k + 3):
            rows.append({"plant_id": hash((region, i)) % 100000, "region": region, "cf_mean_eia": i / 10})
    c = pd.DataFrame(rows)
    a, b = select.select(c), select.select(c.sample(frac=1, random_state=3))
    assert a.plant_id.tolist() == b.plant_id.tolist()
    assert a.groupby("region").size().to_dict() == select.QUOTA
    assert set(a.holdout) == {"train_plant", "test_plant"}


def test_frozen_selection_exists_and_is_not_overwritten():
    if not select.PILOT_CSV.exists():
        pytest.skip("selection not frozen in this checkout")
    with pytest.raises(FileExistsError):
        select.freeze()
    p = select.load()
    assert 15 <= len(p) <= 20 and p.plant_id.is_unique


def test_package_never_imports_engine_or_website_code():
    src = " ".join(p.read_text() for p in (HERE / "gas_dispatch").glob("*.py"))
    for forbidden in ("pjmq", "pjm_quarterly", "financial_impact", "web/src"):
        assert forbidden not in src

import json
from datetime import date

import pandas as pd

from conftest import FakeSession, ept_day_start, make_rows
from lmp_ingest.panel import _expected_hours, audit, summaries
from lmp_ingest.pipeline import Unit, run_unit
from test_validation_pipeline import _server


def test_expected_hours_dst_and_existence():
    assert _expected_hours("2000-01-01", 2024) == 8784          # leap year, DST nets to 0
    assert _expected_hours("2000-01-01", 2023, 3) == 743         # spring forward
    assert _expected_hours("2000-01-01", 2023, 11) == 721        # fall back
    assert _expected_hours("2018-11-30", 2018, 11) == 24         # OVEC first day
    assert _expected_hours("2018-11-30", 2018, 10) == 0


def test_summary_and_audit_on_one_month(make_client, settings, monkeypatch):
    import lmp_ingest.panel as panel
    first = {1: "2004-05-01", 51301: "1998-04-01"}
    monkeypatch.setattr(panel, "zone_type_set", lambda: ([1, 51301], first))
    start = ept_day_start(2026, 10, 1)
    data = {1: make_rows(1, start, 744, base=-5.0), 51301: make_rows(51301, start, 744, name="PSEG")}
    m = run_unit(make_client(FakeSession(_server(data))), Unit((1, 51301), "2026-10-01", "2026-10-31"))
    assert m["status"] == "validated"
    res = summaries(settings, 2026, 2026)
    mo = pd.read_parquet(res["month"]["path"])
    oct_ = mo[mo.month == 10].set_index("pnode_id")
    assert (oct_.coverage_status == "complete").all() and (oct_.observed_hours == 744).all()
    assert oct_.loc[1, "negative_share"] > 0
    yr = pd.read_parquet(res["year"]["path"])
    assert (yr.coverage_status == "incomplete").all()  # only one month present
    rep = audit(settings, 2026, 2026)
    assert not rep["integrity_issues"] and not rep["checksum_mismatches"]
    assert {(g["year"], g["month"]) for g in rep["gaps"]} == {(2026, mm) for mm in range(1, 13) if mm != 10}
    assert all(g["classification"] == "not_attempted" for g in rep["gaps"])

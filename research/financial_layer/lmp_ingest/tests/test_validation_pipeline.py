import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from conftest import FAKE_KEY, FakeResponse, FakeSession, ept_day_start, make_rows, paged_handler
from lmp_ingest.pipeline import (Unit, load_smoke_reference, archive_cutoff, ept_days_to_utc, month_units, plan_requests,
                                 pull, run_unit, smoke)
from lmp_ingest.schema import dedupe, to_staging
from lmp_ingest.validate import hours_in_eastern_day, validate

TOL = 0.01

# Synthetic reference record (NOT a real PJM price): components sum to the total within rounding.
SYNTH_REF = {"datetime_beginning_utc": "2026-11-20T00:00:00", "pnode_id": 1, "total_lmp_da": 41.234567,
             "system_energy_price_da": 37.5, "congestion_price_da": 3.123456, "marginal_loss_price_da": 0.611111}


def _validate(rows, pnodes, d0, d1, reference=None):
    typed, td = to_staging(rows)
    staged, dd = dedupe(typed)
    return validate(typed, staged, td, dd, requested_pnodes=pnodes, date_from=d0, date_to=d1,
                    identity_tol=TOL, reference=reference), staged


def _failed(rep):
    return {c.name for c in rep.checks if not c.passed}


# ------------------------------------------------------------------ validation
def test_clean_day_passes():
    rep, staged = _validate(make_rows(1, ept_day_start(2026, 11, 20), 24), [1], "2026-11-20", "2026-11-20")
    assert rep.status == "passed", rep.summary()
    assert str(staged["ts_utc"].dt.tz) == "UTC" and staged["datetime_beginning_ept"].notna().all()


def test_dst_spring_forward_23_hours():
    assert hours_in_eastern_day(date(2026, 3, 8)) == 23
    rep, _ = _validate(make_rows(1, ept_day_start(2026, 3, 8), 23), [1], "2026-03-08", "2026-03-08")
    assert rep.ok, rep.summary()
    rep24, _ = _validate(make_rows(1, ept_day_start(2026, 3, 8), 24), [1], "2026-03-08", "2026-03-08")
    assert "no_out_of_window_rows" in _failed(rep24)  # a forced 24th hour spills into 3/9


def test_dst_fall_back_25_hours_with_repeated_ept_hour():
    assert hours_in_eastern_day(date(2026, 11, 1)) == 25
    rows = make_rows(1, ept_day_start(2026, 11, 1), 25)
    assert rows[1]["datetime_beginning_ept"] == rows[2]["datetime_beginning_ept"]  # 01:00 EPT twice
    rep, staged = _validate(rows, [1], "2026-11-01", "2026-11-01")
    assert rep.ok, rep.summary()
    assert len(staged) == 25  # not collapsed: UTC is the key
    rep24, _ = _validate(rows[:24], [1], "2026-11-01", "2026-11-01")
    assert "hourly_coverage" in _failed(rep24)


def test_missing_hour_detected():
    rows = make_rows(1, ept_day_start(2026, 11, 20), 24)
    del rows[7]
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert "hourly_coverage" in _failed(rep) and not rep.ok


def test_missing_lmp_detected():
    rows = make_rows(1, ept_day_start(2026, 11, 20), 24)
    rows[3]["total_lmp_da"] = None
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert "prices_present" in _failed(rep)


def test_lmp_identity_violation_and_tolerance():
    rows = make_rows(1, ept_day_start(2026, 11, 20), 24)
    rows[0]["total_lmp_da"] += 0.000002  # rounding-size residual: OK
    rows[5]["total_lmp_da"] += 0.50      # real error
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    c = next(c for c in rep.checks if c.name == "lmp_identity")
    assert not c.passed and c.details["violations"] == 1


def test_negative_prices_are_kept():
    rows = make_rows(1, ept_day_start(2026, 11, 20), 24, base=-40.0)
    rep, staged = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert rep.ok and (staged["total_lmp_da"] < 0).any()
    assert next(c for c in rep.checks if c.name == "negative_prices").details["rows"] > 0


def test_duplicates_and_current_version():
    start = ept_day_start(2026, 11, 20)
    v1 = make_rows(1, start, 24, version=1, current=False, base=10)
    v2 = make_rows(1, start, 24, version=2, current=True, base=20)
    rows = v1 + v2 + v2[:3]  # superseded versions + exact duplicates
    rep, staged = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert rep.ok, rep.summary()
    assert len(staged) == 24 and (staged["version_nbr"] == 2).all()
    dd = next(c for c in rep.checks if c.name == "duplicate_keys_after_dedup").details
    assert dd["exact_duplicates_dropped"] == 3


def test_two_current_rows_fail():
    start = ept_day_start(2026, 11, 20)
    rows = make_rows(1, start, 24, version=1) + make_rows(1, start, 1, version=2, base=99)
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert "current_version_unique" in _failed(rep)


def test_dedup_is_deterministic_under_shuffle():
    start = ept_day_start(2026, 11, 20)
    rows = make_rows(1, start, 24, version=1, current=False) + make_rows(1, start, 24, version=2)
    a = dedupe(to_staging(rows)[0])[0]
    b = dedupe(to_staging(list(reversed(rows)))[0])[0]
    pd.testing.assert_frame_equal(a, b)


def test_node_id_mismatch_and_unstable_name():
    start = ept_day_start(2026, 11, 20)
    rows = make_rows(1, start, 24) + make_rows(999, start, 24, name="SOMEBUS")
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert "node_ids_match_request" in _failed(rep)
    rows = make_rows(1, start, 24)
    rows[4]["pnode_name"] = "RENAMED"
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert "node_attributes_stable" in _failed(rep)


def test_ept_utc_mismatch_detected():
    rows = make_rows(1, ept_day_start(2026, 11, 20), 24)
    rows[2]["datetime_beginning_ept"] = rows[3]["datetime_beginning_ept"]
    rep, _ = _validate(rows, [1], "2026-11-20", "2026-11-20")
    assert "ept_matches_utc" in _failed(rep)


def test_missing_column_raises_schema_issue():
    from lmp_ingest.schema import SchemaIssue
    rows = make_rows(1, ept_day_start(2026, 11, 20), 2)
    for r in rows:
        r.pop("congestion_price_da")
    with pytest.raises(SchemaIssue):
        to_staging(rows)


def test_reference_record_check():
    rows = make_rows(1, datetime(2026, 11, 20, 0, tzinfo=timezone.utc), 1)
    rows[0].update({k: v for k, v in SYNTH_REF.items() if k.endswith("_da")})
    rep, _ = _validate(rows, [1], None, None, reference=SYNTH_REF)
    assert next(c for c in rep.checks if c.name == "reference_record").passed
    assert next(c for c in rep.checks if c.name == "lmp_identity").passed  # 37.5+3.123456+0.611111 vs 41.234567
    bad = dict(SYNTH_REF, total_lmp_da=41.3)  # a reference that disagrees with the data fails the check
    rep, _ = _validate(rows, [1], None, None, reference=bad)
    assert not next(c for c in rep.checks if c.name == "reference_record").passed


# ------------------------------------------------------------------ planning / archive
def test_ept_days_to_utc_and_dst():
    s, e = ept_days_to_utc("2026-11-01", "2026-11-01")
    assert (e - s) == timedelta(hours=24)  # 25 hour-beginnings
    s, e = ept_days_to_utc("2026-03-08", "2026-03-08")
    assert (e - s) == timedelta(hours=22)


def test_month_units_split():
    u = month_units([51301, 1], "2026-01-30", "2026-03-02")
    assert [(x.d0, x.d1) for x in u] == [("2026-01-30", "2026-01-31"), ("2026-02-01", "2026-02-28"),
                                         ("2026-03-01", "2026-03-02")]
    assert u[0].pnode_ids == (1, 51301)


def test_archive_plan_uses_type_not_pnode_and_splits_utc_year():
    cut = archive_cutoff(date(2026, 11, 24))
    u = Unit((51301,), "2023-12-01", "2023-12-31", archive_type="ZONE")
    plans = plan_requests(u, cut)
    assert all(p.mode == "archive" for p in plans) and len(plans) == 2  # Dec 31 EPT evening = Jan 1 UTC
    for p in plans:
        assert "pnode_id" not in p.params and "sort" not in p.params and p.params["type"] == "ZONE"
        assert p.utc_start.year == p.utc_end.year


def test_archive_plan_requires_type():
    with pytest.raises(ValueError, match="archive"):
        plan_requests(Unit((1,), "2023-06-14", "2023-06-14"), archive_cutoff(date(2026, 11, 24)))


def test_plan_splits_at_cutoff():
    cut = archive_cutoff(date(2026, 11, 24))  # 2024-11-23 UTC
    plans = plan_requests(Unit((1,), "2024-11-01", "2024-11-30", "ZONE"), cut)
    assert [p.mode for p in plans] == ["archive", "standard"]
    assert plans[0].utc_end < cut <= plans[1].utc_start
    assert plans[1].params["pnode_id"] == "1" and plans[1].params["sort"] == "datetime_beginning_ept"


def test_archive_unit_filters_locally(make_client):
    day = ept_day_start(2023, 6, 14)
    rows = (make_rows(51301, day, 24, name="PSEG", zone="PSEG") + make_rows(51291, day, 24, name="AECO", zone="AECO"))
    rows.sort(key=lambda r: r["datetime_beginning_utc"])
    sess = FakeSession(paged_handler(rows))
    c = make_client(sess)
    m = run_unit(c, Unit((51301,), "2023-06-14", "2023-06-14", "ZONE"), cutoff=archive_cutoff(date(2026, 11, 24)))
    assert m["status"] == "validated", m.get("validation")
    assert m["rows_dropped_other_pnodes_archive"] == 24 and m["row_count"] == 24
    assert "pnode_id" not in sess.calls[0]["params"]


def test_archive_rejection_reported(make_client):
    sess = FakeSession(handler=lambda p: FakeResponse(400, text="The API request contains invalid attribute(s) for archived data - Pnode_Id"))
    c = make_client(sess)
    m = run_unit(c, Unit((1,), "2023-06-14", "2023-06-14", "ZONE"), cutoff=archive_cutoff(date(2026, 11, 24)))
    assert m["status"] == "fetch_failed" and "archived" in m["error"]["snippet"]


# ------------------------------------------------------------------ end to end
def _server(by_pnode):
    """Standard-pattern fake: honours pnode_id filter and UTC window."""
    def h(p):
        ids = {int(x) for x in p["pnode_id"].split(";")}
        a, b = p["datetime_beginning_utc"].split("to")
        a = datetime.strptime(a, "%m/%d/%Y %H:%M").strftime("%Y-%m-%dT%H:%M:%S")
        b = datetime.strptime(b, "%m/%d/%Y %H:%M").strftime("%Y-%m-%dT%H:%M:%S")
        rows = sorted([r for pid in ids for r in by_pnode.get(pid, []) if a <= r["datetime_beginning_utc"] <= b],
                      key=lambda r: (r["datetime_beginning_utc"], r["pnode_id"]))
        return paged_handler(rows)(p)
    return h


def test_pull_publish_idempotent_resume_and_revision(make_client, settings):
    start = ept_day_start(2026, 10, 1)
    hours = 31 * 24 + 1  # October 2026 has no DST change; +1 spills to Nov 1 (not requested)
    data = {1: make_rows(1, start, hours), 51301: make_rows(51301, start, hours, name="PSEG", zone="PSEG")}
    c = make_client(FakeSession(_server(data)))
    res = pull(c, [1, 51301], "2026-10-01", "2026-10-31")
    assert [m["status"] for m in res] == ["validated"]
    assert sorted(x["outcome"] for x in res[0]["publish"]) == ["created", "created"]
    vfile = settings.path("validated", "da_hrl_lmps", "year=2026", "month=10", "pnode_51301.parquet")
    assert len(pd.read_parquet(vfile)) == 744
    man = json.loads(open(res[0]["manifest_path"]).read())
    assert man["credentials_stored"] is False and FAKE_KEY not in json.dumps(man)
    assert man["validation"]["status"] == "passed" and man["staging"]["sha256"]

    # resume / idempotency: complete units are skipped, no request made
    c2 = make_client(FakeSession(_server(data)))
    assert pull(c2, [1, 51301], "2026-10-01", "2026-10-31")[0]["status"] == "skipped_complete"
    assert c2.session.calls == []
    # refresh with identical data -> unchanged
    r = pull(make_client(FakeSession(_server(data))), [51301], "2026-10-01", "2026-10-31", refresh=True)
    assert r[0]["publish"][0]["outcome"] == "unchanged"

    # PJM revision: version 2 with different prices -> blocked unless accepted
    rev = make_rows(51301, start, hours, name="PSEG", zone="PSEG", version=2, base=55)
    d2 = {**data, 51301: rev}
    r = pull(make_client(FakeSession(_server(d2))), [51301], "2026-10-01", "2026-10-31", refresh=True)
    assert r[0]["status"] == "revision_blocked"
    assert (pd.read_parquet(vfile)["version_nbr"] == 1).all()  # not silently overwritten
    r = pull(make_client(FakeSession(_server(d2))), [51301], "2026-10-01", "2026-10-31", refresh=True,
             accept_revisions=True)
    assert r[0]["publish"][0]["outcome"] == "revised"
    assert (pd.read_parquet(vfile)["version_nbr"] == 2).all()
    assert list(settings.path("validated", "da_hrl_lmps", "_superseded").glob("*.parquet"))


def test_failed_validation_quarantined_not_published(make_client, settings):
    start = ept_day_start(2026, 10, 1)
    rows = make_rows(1, start, 24)
    rows[10]["total_lmp_da"] = 999.0
    m = run_unit(make_client(FakeSession(_server({1: rows}))), Unit((1,), "2026-10-01", "2026-10-01"))
    assert m["status"] == "validation_failed"
    assert (settings.path("quarantine", "da_hrl_lmps") / m["pull_id"] / "diagnostics.json").exists()
    assert not settings.path("validated").exists()


def test_extension_of_partial_month(make_client, settings):
    start = ept_day_start(2026, 10, 1)
    data = {1: make_rows(1, start, 31 * 24)}
    pull(make_client(FakeSession(_server(data))), [1], "2026-10-01", "2026-10-10")
    r = pull(make_client(FakeSession(_server(data))), [1], "2026-10-01", "2026-10-20")
    assert r[0]["publish"][0]["outcome"] == "extended"
    vfile = settings.path("validated", "da_hrl_lmps", "year=2026", "month=10", "pnode_1.parquet")
    assert len(pd.read_parquet(vfile)) == 20 * 24


def test_smoke_with_reference(make_client):
    start = ept_day_start(2026, 11, 19)
    rows = make_rows(1, start, 48)
    for r in rows:
        if r["datetime_beginning_utc"] == "2026-11-20T00:00:00":
            r.update({k: v for k, v in SYNTH_REF.items() if k.endswith("_da")})
    m = smoke(make_client(FakeSession(_server({1: rows}))), reference=SYNTH_REF)
    assert m["status"] == "validated_not_published", m.get("validation")
    assert next(c for c in m["validation"]["checks"] if c["name"] == "reference_record")["passed"]


def test_smoke_reference_loaded_from_local_file(make_client, settings):
    import json
    assert load_smoke_reference(settings) is None  # absent file -> smoke runs without a reference check
    f = settings.path("reference", "smoke_reference.json")
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps(SYNTH_REF))
    assert load_smoke_reference(settings) == SYNTH_REF
    rows = make_rows(1, ept_day_start(2026, 11, 19), 48)
    for r in rows:
        if r["datetime_beginning_utc"] == "2026-11-20T00:00:00":
            r.update({k: v for k, v in SYNTH_REF.items() if k.endswith("_da")})
    m = smoke(make_client(FakeSession(_server({1: rows}))))
    assert next(c for c in m["validation"]["checks"] if c["name"] == "reference_record")["passed"]
    f.write_text(json.dumps({"pnode_id": 1}))
    with pytest.raises(ValueError):
        load_smoke_reference(settings)


# ------------------------------------------------------------------ per-pnode validation / existence dates
def test_one_bad_pnode_is_quarantined_alone(make_client, settings):
    start = ept_day_start(2026, 10, 1)
    good = make_rows(1, start, 24)
    bad = make_rows(51301, start, 24, name="PSEG")
    del bad[5]  # missing hour only for PSEG
    m = run_unit(make_client(FakeSession(_server({1: good, 51301: bad}))), Unit((1, 51301), "2026-10-01", "2026-10-01"))
    assert m["status"] == "partially_validated" and m["quarantined_pnodes"] == [51301]
    assert [p["path"].endswith("pnode_1.parquet") for p in m["publish"]] == [True]
    assert m["validation_by_pnode"]["51301"]["status"] == "failed"


def test_existence_dates_limit_units_and_expected_hours(make_client, settings):
    units = month_units([1, 1709725933], "2018-10-01", "2018-12-31", "ZONE", {1709725933: "2018-11-30", 1: "2004-05-01"})
    assert [u.pnode_ids for u in units] == [(1,), (1, 1709725933), (1, 1709725933)]
    assert units[1].first_dates == {1709725933: "2018-11-30"} and units[2].first_dates == {}
    # OVEC data only from 11/30 validates for November
    start = ept_day_start(2026, 11, 1)
    rto = make_rows(1, start, 30 * 24 + 1)
    ovec = make_rows(1709725933, ept_day_start(2026, 11, 30), 24, name="OVEC")
    u = Unit((1, 1709725933), "2026-11-01", "2026-11-30", None, {1709725933: "2026-11-30"})
    m = run_unit(make_client(FakeSession(_server({1: rto, 1709725933: ovec}))), u)
    assert m["status"] == "validated", m["validation"]


def test_archive_cutoff_is_eastern_midnight_measured_live():
    # 2026-11-26: 11/25/2024 04:00 UTC archived, 05:00 UTC standard (probed live)
    assert archive_cutoff(date(2026, 11, 26)) == datetime(2024, 11, 25, 5, tzinfo=timezone.utc)
    plans = plan_requests(Unit((1,), "2024-11-01", "2024-11-30", "ZONE"), archive_cutoff(date(2026, 11, 26)))
    assert plans[0].params["datetime_beginning_utc"].endswith("11/25/2024 04:00")
    assert plans[1].params["datetime_beginning_utc"].startswith("11/25/2024 05:00")


def test_blank_and_null_text_are_equivalent():
    rows = make_rows(1709725933, ept_day_start(2018, 12, 1), 48, name="OVEC", zone="")
    for r in rows[24:]:
        r["zone"] = None
    rep, staged = _validate(rows, [1709725933], "2018-12-01", "2018-12-02")
    assert rep.ok, rep.summary()
    assert staged["zone"].isna().all()

import json
import logging

import pytest
import requests

from conftest import FAKE_KEY, FakeResponse, FakeSession, ept_day_start, make_rows, paged_handler
from lmp_ingest import auth
from lmp_ingest.errors import (AuthError, IncompleteRetrievalError, InconsistentTotalError, MalformedResponseError,
                               MissingAPIKeyError, PaginationError, RepeatedPageError, RequestError,
                               RetryExhaustedError)

ROWS24 = make_rows(1, ept_day_start(2026, 11, 20), 24)


# ------------------------------------------------------------------ auth
def test_missing_key_raises_clear_error(settings):
    from lmp_ingest.client import PJMClient
    with pytest.raises(MissingAPIKeyError) as e:
        PJMClient(settings, session=FakeSession())
    assert "PJM_API_KEY" in str(e.value) and "portal" in str(e.value)


def test_placeholder_key_in_env_file_is_rejected(settings):
    settings.env_file.write_text("PJM_API_KEY=your-key-here\n")
    with pytest.raises(MissingAPIKeyError):
        auth.load_api_key(settings.env_file)


def test_key_from_env_file_sent_only_in_header(settings):
    settings.env_file.write_text('# comment\nPJM_API_KEY="from-dotenv-123456"\n')
    from lmp_ingest.client import PJMClient
    sess = FakeSession(paged_handler(ROWS24))
    c = PJMClient(settings, session=sess, sleep=lambda s: None)
    res = c.fetch_all("da_hrl_lmps", {"pnode_id": "1"})
    call = sess.calls[0]
    assert call["headers"][auth.HEADER] == "from-dotenv-123456"
    assert "from-dotenv-123456" not in json.dumps(call["params"])
    assert "from-dotenv-123456" not in json.dumps(res.request_log)
    assert "from-dotenv-123456" not in repr(c)


def test_env_var_takes_precedence(settings, monkeypatch):
    settings.env_file.write_text("PJM_API_KEY=file-key-aaaaaaaa\n")
    monkeypatch.setenv("PJM_API_KEY", "env-key-bbbbbbbb")
    assert auth.load_api_key(settings.env_file) == "env-key-bbbbbbbb"


def test_redaction_in_logs(caplog):
    auth.register_secret(FAKE_KEY)
    lg = logging.getLogger("lmp_ingest.test")
    lg.addFilter(auth.RedactingFilter())
    with caplog.at_level(logging.INFO, logger="lmp_ingest.test"):
        lg.info("oops %s", FAKE_KEY)
    assert FAKE_KEY not in caplog.text and "REDACTED" in caplog.text


def test_401_unauthorized_not_retried(make_client):
    sess = FakeSession(queue=[FakeResponse(401, text="")])
    with pytest.raises(AuthError) as e:
        make_client(sess).get_json("da_hrl_lmps", {"pnode_id": 1})
    assert len(sess.calls) == 1 and e.value.details["status"] == 401
    assert FAKE_KEY not in str(e.value.to_dict())


# ------------------------------------------------------------------ retries
def test_429_then_success_with_backoff(make_client):
    sleeps = []
    ok = FakeResponse(200, {"items": [], "totalRows": 0, "links": []})
    sess = FakeSession(queue=[FakeResponse(429, headers={"Retry-After": "0.005"}), ok])
    c = make_client(sess)
    c._sleep = sleeps.append
    body = c.get_json("da_hrl_lmps", {})
    assert body["totalRows"] == 0 and len(sess.calls) == 2 and sleeps  # backed off once


def test_temporary_5xx_then_success(make_client):
    ok = FakeResponse(200, {"items": [], "totalRows": 0, "links": []})
    sess = FakeSession(queue=[FakeResponse(503), requests.ConnectionError("boom"), FakeResponse(502), ok])
    assert make_client(sess).get_json("da_hrl_lmps", {})["totalRows"] == 0
    assert len(sess.calls) == 4


def test_retry_exhausted(make_client):
    sess = FakeSession(handler=lambda p: FakeResponse(500))
    with pytest.raises(RetryExhaustedError):
        make_client(sess).get_json("da_hrl_lmps", {})
    assert len(sess.calls) == 4  # 1 + max_retries(3)


def test_backoff_is_exponential_and_capped(make_client, settings):
    settings.backoff_base_s, settings.backoff_max_s = 1, 5
    c = make_client(FakeSession())
    assert [c._backoff(i, None) for i in range(5)] == [1, 2, 4, 5, 5]


def test_400_is_structured_request_error(make_client):
    sess = FakeSession(queue=[FakeResponse(400, text="The API request contains invalid attribute(s) for archived data - Pnode_Id")])
    with pytest.raises(RequestError) as e:
        make_client(sess).get_json("da_hrl_lmps", {"pnode_id": 1})
    assert "archived" in e.value.details["snippet"] and len(sess.calls) == 1


def test_throttle_spaces_requests(settings):
    from lmp_ingest.client import PJMClient
    settings.min_interval_s = 10
    now = [0.0]
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        now[0] += s
    c = PJMClient(settings, session=FakeSession(paged_handler(ROWS24)), api_key=FAKE_KEY, sleep=sleep,
                  clock=lambda: now[0])
    c.get_json("da_hrl_lmps", {"startRow": 1, "rowCount": 5})
    c.get_json("da_hrl_lmps", {"startRow": 6, "rowCount": 5})
    assert sleeps == [10]


# ------------------------------------------------------------------ malformed
def test_malformed_non_json(make_client):
    with pytest.raises(MalformedResponseError):
        make_client(FakeSession(queue=[FakeResponse(200, None, text="<html>maintenance</html>")])).get_json("x", {})


def test_malformed_missing_items(make_client):
    with pytest.raises(MalformedResponseError):
        make_client(FakeSession(queue=[FakeResponse(200, {"rows": []})])).get_json("x", {})


# ------------------------------------------------------------------ pagination
def test_pagination_collects_all_pages(make_client):
    sess = FakeSession(paged_handler(ROWS24))
    res = make_client(sess).fetch_all("da_hrl_lmps", {"pnode_id": "1"}, row_count=10)
    assert len(res.rows) == 24 and res.pages == 3 and res.total_rows == 24
    assert [c["params"]["startRow"] for c in sess.calls] == [1, 11, 21]
    assert all(c["params"]["pnode_id"] == "1" for c in sess.calls)


def test_repeated_page_detected(make_client):
    def h(p):  # server ignores startRow and keeps serving page 1
        return FakeResponse(200, {"items": ROWS24[:10], "totalRows": 24,
                                  "links": [{"rel": "next", "href": f"https://api.pjm.com/x?startRow={int(p['startRow']) + 10}"}]})
    with pytest.raises(RepeatedPageError):
        make_client(FakeSession(h)).fetch_all("da_hrl_lmps", {}, row_count=10)


def test_inconsistent_total_detected(make_client):
    base = paged_handler(ROWS24)

    def h(p):
        r = base(p)
        if int(p["startRow"]) > 1:
            r._body["totalRows"] = 30
        return r
    with pytest.raises(InconsistentTotalError):
        make_client(FakeSession(h)).fetch_all("da_hrl_lmps", {}, row_count=10)


def test_incomplete_retrieval_detected(make_client):
    # server claims 24 rows but stops after 20 with no next link
    def h(p):
        s = int(p["startRow"])
        items = ROWS24[s - 1:min(s - 1 + 10, 20)]
        links = [{"rel": "next", "href": f"https://api.pjm.com/x?startRow={s + 10}"}] if s < 11 else []
        return FakeResponse(200, {"items": items, "totalRows": 24, "links": links})
    with pytest.raises(IncompleteRetrievalError) as e:
        make_client(FakeSession(h)).fetch_all("da_hrl_lmps", {}, row_count=10)
    assert e.value.details["retrieved"] == 20


def test_next_link_offset_mismatch(make_client):
    def h(p):
        return FakeResponse(200, {"items": ROWS24[:10], "totalRows": 24,
                                  "links": [{"rel": "next", "href": "https://api.pjm.com/x?startRow=15&rowCount=10"}]})
    with pytest.raises(PaginationError):
        make_client(FakeSession(h)).fetch_all("da_hrl_lmps", {}, row_count=10)


def test_debug_dump_has_no_secret(make_client, tmp_path):
    d = tmp_path / "dbg"
    make_client(FakeSession(paged_handler(ROWS24))).fetch_all("da_hrl_lmps", {}, row_count=50, debug_dir=d)
    txt = "".join(p.read_text() for p in d.glob("*.json"))
    assert txt and FAKE_KEY not in txt and auth.HEADER not in txt

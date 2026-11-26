import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # research/financial_layer

from lmp_ingest.config import Settings  # noqa: E402

ET = ZoneInfo("America/New_York")
FAKE_KEY = "test-key-0123456789abcdef"


def make_rows(pnode_id, utc_start, hours, *, name="PJM-RTO", typ="ZONE", zone="", version=1, current=True,
              base=30.0):
    out = []
    t = utc_start
    for i in range(hours):
        sysp, cong, loss = round(base + i * 0.5, 6), round(1.25 - i * 0.1, 6), round(0.3 + 0.01 * i, 6)
        out.append({
            "datetime_beginning_utc": t.strftime("%Y-%m-%dT%H:%M:%S"),
            "datetime_beginning_ept": t.astimezone(ET).strftime("%Y-%m-%dT%H:%M:%S"),
            "pnode_id": pnode_id, "pnode_name": name, "voltage": None, "equipment": None, "type": typ, "zone": zone,
            "system_energy_price_da": sysp, "total_lmp_da": round(sysp + cong + loss, 6),
            "congestion_price_da": cong, "marginal_loss_price_da": loss,
            "row_is_current": current, "version_nbr": version,
        })
        t += timedelta(hours=1)
    return out


def ept_day_start(y, m, d):
    return datetime(y, m, d, tzinfo=ET).astimezone(timezone.utc)


class FakeResponse:
    def __init__(self, status=200, body=None, text=None, headers=None):
        self.status_code = status
        self._body = body
        self.text = text if text is not None else ("" if body is None else "json")
        self.headers = headers or {}

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class FakeSession:
    """Responds via `handler(params) -> FakeResponse` or a queue of responses. Records every call."""

    def __init__(self, handler=None, queue=None):
        self.handler, self.queue, self.calls = handler, list(queue or []), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": dict(params or {}), "headers": dict(headers or {}), "timeout": timeout})
        if self.queue:
            r = self.queue.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return self.handler(dict(params or {}))


def paged_handler(rows, total=None):
    """Serve `rows` honouring startRow/rowCount, with PJM-like totalRows and links."""
    def h(p):
        start, rc = int(p["startRow"]), int(p["rowCount"])
        items = rows[start - 1:start - 1 + rc]
        links = [{"rel": "self", "href": f"https://api.pjm.com/api/v1/da_hrl_lmps?startRow={start}&rowCount={rc}"}]
        if start - 1 + rc < len(rows):
            links.append({"rel": "next", "href": f"https://api.pjm.com/api/v1/da_hrl_lmps?startRow={start + rc}&rowCount={rc}"})
        return FakeResponse(200, {"items": items, "totalRows": len(rows) if total is None else total, "links": links})
    return h


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.delenv("PJM_API_KEY", raising=False)
    s = Settings()
    s.data_dir = tmp_path / "pjm_lmp"
    s.env_file = tmp_path / ".env"
    s.min_interval_s = 0
    s.backoff_base_s = 0.001
    s.backoff_max_s = 0.01
    s.max_retries = 3
    return s


@pytest.fixture
def make_client(settings):
    from lmp_ingest.client import PJMClient

    def _mk(session, **kw):
        return PJMClient(settings, session=session, api_key=FAKE_KEY, sleep=lambda s: None, **kw)
    return _mk

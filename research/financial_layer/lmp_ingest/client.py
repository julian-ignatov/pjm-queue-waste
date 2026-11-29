"""PJM Data Miner 2 API client: throttling, retries, pagination with integrity checks.

Pagination contract (PJM API JSON format): request `startRow` (1-based) and `rowCount`; the body
carries `items`, `totalRows` and `links` (rel `next` while more rows remain). We never follow a
`next` href blindly: we compute the next startRow ourselves and cross-check it against the link,
so a server-side anomaly surfaces as an error instead of silently skipping or repeating rows.
"""

from __future__ import annotations

import email.utils
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

from . import auth
from .config import Settings
from .errors import (AuthError, IncompleteRetrievalError, InconsistentTotalError, MalformedResponseError,
                     PaginationError, RepeatedPageError, RequestError, RetryExhaustedError)

log = logging.getLogger("lmp_ingest.client")
RETRY_STATUS = {429, 500, 502, 503, 504}


@dataclass
class FetchResult:
    feed: str
    params: dict
    rows: list[dict]
    total_rows: int | None
    pages: int
    requests_made: int
    retrieved_at: str
    request_log: list[dict] = field(default_factory=list)  # sanitized: params, status, timing only


def _fingerprint(items: list[dict]) -> str:
    return hashlib.sha256(json.dumps(items, sort_keys=True, default=str).encode()).hexdigest()


class PJMClient:
    def __init__(self, settings: Settings | None = None, session=None, api_key: str | None = None,
                 sleep=time.sleep, clock=time.monotonic):
        self.s = settings or Settings()
        self._key = api_key if api_key is not None else auth.load_api_key(self.s.env_file)
        auth.register_secret(self._key)
        self.session = session or requests.Session()
        self._sleep, self._clock = sleep, clock
        self._last_call: float | None = None
        self.requests_made = 0

    def __repr__(self) -> str:  # never expose the key
        return f"PJMClient(api_base={self.s.api_base!r}, min_interval_s={self.s.min_interval_s})"

    # ------------------------------------------------------------------ one request
    def _throttle(self) -> None:
        if self._last_call is not None:
            wait = self.s.min_interval_s - (self._clock() - self._last_call)
            if wait > 0:
                self._sleep(wait)
        self._last_call = self._clock()

    def _backoff(self, attempt: int, resp) -> float:
        delay = self.s.backoff_base_s * (2 ** attempt)
        ra = resp.headers.get("Retry-After") if resp is not None else None
        if ra:
            try:
                delay = max(delay, float(ra))
            except ValueError:
                try:
                    dt = email.utils.parsedate_to_datetime(ra)
                    delay = max(delay, (dt - datetime.now(timezone.utc)).total_seconds())
                except (TypeError, ValueError):
                    pass
        return min(delay, self.s.backoff_max_s)

    def get_json(self, feed: str, params: dict, request_log: list | None = None) -> dict:
        url = f"{self.s.api_base}/{feed}"
        headers = {auth.HEADER: self._key, "Accept": "application/json"}
        last = None
        for attempt in range(self.s.max_retries + 1):
            self._throttle()
            t0 = self._clock()
            resp, status = None, None
            try:
                resp = self.session.get(url, params=params, headers=headers,
                                        timeout=(self.s.connect_timeout_s, self.s.read_timeout_s))
                status = resp.status_code
            except (requests.ConnectionError, requests.Timeout) as e:
                last = type(e).__name__
            self.requests_made += 1
            if request_log is not None:
                request_log.append({"feed": feed, "params": dict(params), "attempt": attempt + 1,
                                    "status": status, "elapsed_s": round(self._clock() - t0, 3)})
            log.info("GET %s startRow=%s status=%s attempt=%d", feed, params.get("startRow"), status, attempt + 1)

            if status is not None and 200 <= status < 300:
                try:
                    body = resp.json()
                except ValueError as e:
                    raise MalformedResponseError("Response body is not valid JSON", feed=feed, status=status,
                                                 snippet=auth.redact((resp.text or "")[:200])) from e
                if not isinstance(body, dict) or not isinstance(body.get("items"), list):
                    keys = sorted(body) if isinstance(body, dict) else type(body).__name__
                    raise MalformedResponseError("Response JSON lacks an 'items' list", feed=feed,
                                                 status=status, keys=keys)
                return body
            if status in (401, 403):
                raise AuthError(f"PJM API returned {status}: key missing, invalid, expired or not "
                                "subscribed to the Data Miner API product", feed=feed, status=status)
            if status is not None and status not in RETRY_STATUS:
                raise RequestError(f"PJM API returned {status}", feed=feed, status=status, params=dict(params),
                                   snippet=auth.redact((resp.text or "")[:300]))
            if status is not None:
                last = f"HTTP {status}"
            if attempt < self.s.max_retries:
                d = self._backoff(attempt, resp)
                log.warning("retryable %s on %s; backing off %.1fs", last, feed, d)
                self._sleep(d)
        raise RetryExhaustedError(f"Gave up after {self.s.max_retries + 1} attempts ({last})",
                                  feed=feed, params=dict(params))

    # ------------------------------------------------------------------ pagination
    def fetch_all(self, feed: str, params: dict, row_count: int | None = None,
                  debug_dir: Path | None = None) -> FetchResult:
        rc = int(row_count or self.s.row_count)
        start, rows, pages, total = 1, [], 0, None
        seen: dict[str, int] = {}
        rlog: list[dict] = []
        retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        while True:
            if pages >= self.s.max_pages:
                raise PaginationError(f"Exceeded max_pages={self.s.max_pages}", feed=feed, rows_so_far=len(rows))
            p = {**params, "rowCount": rc, "startRow": start}
            body = self.get_json(feed, p, rlog)
            pages += 1
            items = body["items"]
            if debug_dir is not None:
                Path(debug_dir).mkdir(parents=True, exist_ok=True)
                dump = {"feed": feed, "params": p, "body": body}  # no headers, hence no key
                (Path(debug_dir) / f"page_{pages:04d}.json").write_text(
                    auth.redact(json.dumps(dump, default=str)), encoding="utf-8")

            t = body.get("totalRows")
            if t is not None:
                if isinstance(t, bool) or not isinstance(t, int) or t < 0:
                    raise MalformedResponseError("totalRows is not a non-negative integer", feed=feed, totalRows=t)
                if total is not None and t != total:
                    raise InconsistentTotalError("totalRows changed between pages (data revised mid-pull?)",
                                                 feed=feed, first=total, now=t, page=pages)
                total = t
            if len(items) > rc:
                raise MalformedResponseError("Page has more rows than rowCount", feed=feed, n=len(items), rowCount=rc)
            if items:
                fp = _fingerprint(items)
                if fp in seen:
                    raise RepeatedPageError("Page content identical to an earlier page", feed=feed,
                                            page=pages, same_as_page=seen[fp], startRow=start)
                seen[fp] = pages
            rows.extend(items)

            nxt = self._next_link(body)
            if nxt is not None and nxt.get("startRow") is not None and nxt["startRow"] != start + rc:
                raise PaginationError("next link startRow disagrees with computed offset", feed=feed,
                                      link_startRow=nxt["startRow"], expected=start + rc)
            if not items:
                break
            if total is not None and len(rows) >= total:
                break
            if total is None and nxt is None:
                break  # no total and no next link: last page
            if total is not None and nxt is None and len(items) < rc:
                break  # short final page; the count check below decides completeness
            start += rc

        if total is not None and len(rows) != total:
            raise IncompleteRetrievalError("Retrieved row count differs from totalRows", feed=feed,
                                           retrieved=len(rows), totalRows=total, pages=pages)
        return FetchResult(feed, dict(params), rows, total, pages, len(rlog), retrieved_at, rlog)

    @staticmethod
    def _next_link(body: dict) -> dict | None:
        for link in body.get("links") or []:
            if isinstance(link, dict) and str(link.get("rel", "")).lower() == "next" and link.get("href"):
                u = urlparse(link["href"])
                q = {k.lower(): v[0] for k, v in parse_qs(u.query).items()}
                out = {"host": u.netloc}
                try:
                    out["startRow"] = int(q["startrow"])
                except (KeyError, ValueError):
                    pass
                return out
        return None


def ept_day_window(d0: str, d1: str) -> str:
    """Data Miner datetime filter covering whole Eastern operating days d0..d1 (YYYY-MM-DD) inclusive."""
    a = datetime.strptime(d0, "%Y-%m-%d").strftime("%m/%d/%Y")
    b = datetime.strptime(d1, "%Y-%m-%d").strftime("%m/%d/%Y")
    return f"{a} 00:00to{b} 23:59"

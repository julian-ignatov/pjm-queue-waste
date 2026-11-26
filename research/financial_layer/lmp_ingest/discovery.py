"""Archive discovery: small, metadata-only probes of how da_hrl_lmps serves data older than the cutoff.

Writes discovery/archive_probe_<date>_<stamp>.json with, per probe: the params, HTTP outcome, totalRows,
rows returned, distinct pnode_ids/types, and PJM's error text (sanitized). No price data is persisted
beyond what the probe needs for its counts. Never bulk-downloads: every probe uses a tiny rowCount
except the single-day by-type probes (~hundreds of rows).
"""

from __future__ import annotations

import io
import logging
import math
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from . import auth
from .client import PJMClient
from .config import FEED_DA
from .errors import PJMError
from .pipeline import archive_cutoff, ept_days_to_utc, fmt_utc_range
from .storage import atomic_write_json, utc_stamp

log = logging.getLogger("lmp_ingest.discovery")


def _probe(client: PJMClient, name: str, params: dict, row_count: int, want: list[int] | None = None) -> dict:
    out = {"probe": name, "params": {**params, "rowCount": row_count, "startRow": 1}}
    try:
        body = client.get_json(FEED_DA, {**params, "rowCount": row_count, "startRow": 1})
    except PJMError as e:
        d = e.to_dict()
        out.update(ok=False, status=d.get("status"), error=d.get("error"),
                   message=auth.redact(str(d.get("snippet") or d.get("message")))[:400])
        return out
    items = body["items"]
    df = pd.DataFrame(items)
    out.update(ok=True, totalRows=body.get("totalRows"), rows_returned=len(items),
               has_next_link=any(str(l.get("rel", "")).lower() == "next" for l in body.get("links") or []),
               fields=sorted(df.columns) if len(df) else [])
    if len(df):
        out["distinct_pnode_ids"] = int(df["pnode_id"].nunique()) if "pnode_id" in df else None
        out["types"] = sorted(map(str, df["type"].dropna().unique())) if "type" in df else None
        out["utc_min_max"] = [str(df["datetime_beginning_utc"].min()), str(df["datetime_beginning_utc"].max())] \
            if "datetime_beginning_utc" in df else None
        if want is not None and "pnode_id" in df:
            ids = set(pd.to_numeric(df["pnode_id"], errors="coerce").dropna().astype(int))
            out["requested_present"] = {str(p): p in ids for p in want}
            out["pnode_filter_honored"] = ids <= set(want) if "pnode_id" in params else None
        if len(df) > 50:
            buf = io.BytesIO()
            df.to_parquet(buf, index=False)
            out["parquet_bytes_per_row_sample"] = round(buf.tell() / len(df), 1)
    return out


def discover(client: PJMClient, archive_day: str = "2023-06-14", recent_day: str | None = None,
             pnodes: tuple[int, ...] = (1, 51301), types: tuple[str, ...] = ("ZONE", "HUB", "AGGREGATE")) -> dict:
    s = client.s
    cut = archive_cutoff()
    a0, a1 = ept_days_to_utc(archive_day, archive_day)
    if a1 >= cut:
        raise ValueError(f"{archive_day} is not older than the archive cutoff ({cut:%Y-%m-%d})")
    recent_day = recent_day or (datetime.now(timezone.utc).date() - timedelta(days=4)).isoformat()
    r0, r1 = ept_days_to_utc(recent_day, recent_day)
    day = fmt_utc_range(a0, a1)
    ids = ";".join(map(str, pnodes))
    yr = date.fromisoformat(archive_day).year
    month_start = datetime(yr, date.fromisoformat(archive_day).month, 1, tzinfo=timezone.utc)
    month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(hours=1)
    probes = [
        _probe(client, "standard_recent_pnode_filter", {"pnode_id": ids, "datetime_beginning_utc": fmt_utc_range(r0, r1),
                                                         "sort": "datetime_beginning_ept", "order": "asc"}, 100, list(pnodes)),
        _probe(client, "standard_recent_all_locations_count", {"datetime_beginning_utc": fmt_utc_range(r0, r1)}, 1),
        _probe(client, "archive_pnode_filter", {"pnode_id": ids, "datetime_beginning_utc": day}, 100, list(pnodes)),
        _probe(client, "archive_pnode_filter_ept", {"pnode_id": ids, "datetime_beginning_ept":
                                                    f"{date.fromisoformat(archive_day):%m/%d/%Y} 00:00to"
                                                    f"{date.fromisoformat(archive_day):%m/%d/%Y} 23:59"}, 100, list(pnodes)),
        *[_probe(client, f"archive_type_{t}_day", {"type": t, "datetime_beginning_utc": day}, 5000, list(pnodes))
          for t in types],
        _probe(client, "archive_type_ZONE_row_is_current", {"type": "ZONE", "row_is_current": "TRUE",
                                                             "datetime_beginning_utc": day}, 1),
        _probe(client, "archive_sort_param", {"type": "ZONE", "datetime_beginning_utc": day,
                                              "sort": "datetime_beginning_ept", "order": "asc"}, 1),
        _probe(client, "archive_cross_year", {"type": "ZONE", "datetime_beginning_utc":
                                              f"12/31/{yr} 00:00to01/01/{yr + 1} 23:00"}, 1),
        _probe(client, "archive_type_ZONE_month_count", {"type": "ZONE", "datetime_beginning_utc":
                                                         fmt_utc_range(month_start, month_end)}, 1),
        _probe(client, "archive_all_locations_day_count", {"datetime_beginning_utc": day}, 1),
    ]
    rep = {"generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "feed": FEED_DA,
           "archive_cutoff_utc_estimate": cut.isoformat(), "archive_day_ept": archive_day,
           "recent_day_ept": recent_day, "pnodes": list(pnodes), "probes": probes,
           "requests_made": client.requests_made, "estimates": estimate(probes, s.row_count)}
    path = s.path("discovery", f"archive_probe_{archive_day}_{utc_stamp()}.json")
    atomic_write_json(rep, path)
    rep["report_path"] = str(path)
    return rep


def estimate(probes: list[dict], row_count: int = 50000, years: tuple[int, int] = (2013, 2025)) -> dict:
    """Request and storage estimates for years[0]..years[1] from observed totalRows (None where unknown)."""
    by = {p["probe"]: p for p in probes}
    n_years = years[1] - years[0] + 1
    hours = sum(366 if (y % 4 == 0 and (y % 100 or y % 400 == 0)) else 365 for y in range(years[0], years[1] + 1)) * 24
    out = {"years": list(years), "hours": hours}
    month = by.get("archive_type_ZONE_month_count", {}).get("totalRows")
    if month:
        out["zone_rows_per_month"] = month
        out["zone_requests_per_month"] = math.ceil(month / row_count)
        out["zone_requests_total"] = math.ceil(month / row_count) * 12 * n_years
        out["zone_rows_total_approx"] = month * 12 * n_years
    allday = by.get("archive_all_locations_day_count", {}).get("totalRows")
    if allday:
        out["all_locations_rows_per_day"] = allday
        out["all_locations_rows_total_approx"] = allday * hours // 24
        out["all_locations_requests_total"] = math.ceil(allday * hours / 24 / row_count)
    bpr = next((p.get("parquet_bytes_per_row_sample") for p in probes if p.get("parquet_bytes_per_row_sample")), None)
    if bpr:
        out["parquet_bytes_per_row_sample"] = bpr
        if month:
            out["zone_storage_mb_upper"] = round(out["zone_rows_total_approx"] * bpr / 1e6, 1)
        if allday:
            out["all_locations_storage_gb_upper"] = round(out["all_locations_rows_total_approx"] * bpr / 1e9, 1)
        out["storage_note"] = ("bytes/row measured on a small single-day sample; large partitions compress "
                               "better, so treat these as upper bounds")
    return out

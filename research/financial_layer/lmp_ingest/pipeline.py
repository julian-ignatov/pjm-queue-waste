"""Orchestration: incremental, idempotent pulls of da_hrl_lmps by pnode set and Eastern operating month.

Unit of work = (pnode_ids, Eastern operating days inside one calendar month). For each unit the Eastern
days are converted to an explicit UTC hour range (UTC is the canonical key, and it avoids the ambiguous
repeated EPT hour in November). The range is then split into API requests:

  * standard pattern (data newer than the archive cutoff): `pnode_id=a;b;c` + `datetime_beginning_utc`
    + `sort=datetime_beginning_ept&order=asc` (live feed metadata: only datetime_beginning_ept, pnode_id
    and zone are sortable; datetime_beginning_utc is filter-only);
  * archive pattern (older than PJM's rolling 731-day cutoff): PJM rejects `pnode_id`, `sort` and `order`
    on archived data and requires the range to stay within one UTC calendar year, so we request
    `type=<pnode type>` + `datetime_beginning_utc` per UTC year and keep only the requested pnode_ids
    locally. This is a by-type pull (e.g. all ~23 ZONE aggregates), never an all-locations pull.

A request never spans the archive cutoff. Every unit writes a manifest, pass or fail. Re-running skips units
whose validated files already have full hourly coverage (resume after failure) unless refresh=True.
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from . import __version__, auth
from .client import PJMClient
from .config import FEED_DA, Settings
from .errors import PJMError, StorageConflictError
from .schema import SchemaIssue, dedupe, to_staging
from .storage import (atomic_write_json, atomic_write_parquet, publish_partition, utc_stamp, validated_path,
                      write_raw)
from .validate import Report, hours_in_eastern_day, validate

log = logging.getLogger("lmp_ingest.pipeline")
ET = ZoneInfo("America/New_York")
ARCHIVE_CUTOFF_DAYS = 731  # PJM Data Miner API Guide (rev. 2026-02-10) section V, da_hrl_lmps


@dataclass
class Unit:
    pnode_ids: tuple[int, ...]
    d0: str
    d1: str
    archive_type: str | None = None  # `type` value used for archived requests (e.g. ZONE, HUB)
    # First Eastern day each pnode exists (from the lookup's effective_date). Coverage is expected only from
    # that day; a pnode is not requested at all for months that end before it.
    first_dates: dict = field(default_factory=dict)

    @property
    def year(self) -> int:
        return int(self.d0[:4])

    @property
    def month(self) -> int:
        return int(self.d0[5:7])


@dataclass
class RequestPlan:
    mode: str  # standard | archive
    params: dict
    utc_start: datetime
    utc_end: datetime  # inclusive hour beginning
    keep_pnodes: tuple[int, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------------- planning
def month_units(pnodes: list[int], d0: str, d1: str, archive_type: str | None = None,
                first_dates: dict | None = None) -> list[Unit]:
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    if b < a:
        raise ValueError("date_to is before date_from")
    fd = {int(k): v for k, v in (first_dates or {}).items()}
    out, cur = [], a
    while cur <= b:
        nxt = (cur.replace(day=1) + timedelta(days=32)).replace(day=1)
        end = min(b, nxt - timedelta(days=1))
        active = tuple(sorted(int(p) for p in pnodes if fd.get(int(p), "0000-00-00") <= end.isoformat()))
        if active:
            out.append(Unit(active, cur.isoformat(), end.isoformat(), archive_type,
                            {p: fd[p] for p in active if p in fd and fd[p] > cur.isoformat()}))
        cur = end + timedelta(days=1)
    return out


def ept_days_to_utc(d0: str, d1: str) -> tuple[datetime, datetime]:
    """UTC hour-beginning range [start, end] covering Eastern operating days d0..d1 inclusive."""
    a = date.fromisoformat(d0)
    b = date.fromisoformat(d1) + timedelta(days=1)
    s = datetime(a.year, a.month, a.day, tzinfo=ET).astimezone(timezone.utc)
    e = datetime(b.year, b.month, b.day, tzinfo=ET).astimezone(timezone.utc) - timedelta(hours=1)
    return s, e


def fmt_utc_range(s: datetime, e: datetime) -> str:
    return f"{s:%m/%d/%Y %H:%M}to{e:%m/%d/%Y %H:%M}"


def archive_cutoff(today_et: date | None = None, days: int = ARCHIVE_CUTOFF_DAYS) -> datetime:
    """First UTC instant served by the *standard* store; older hours are archived.

    Measured live on 2026-11-26: the boundary is Eastern midnight of (today's Eastern date - 731 days).
    11/25/2024 04:00 UTC was archived and 05:00 UTC (= 00:00 EST) was standard; any request straddling it is
    rejected as "spans over archived and standard data". The cutoff rolls daily, so a run crossing Eastern
    midnight can hit one such rejection; it is reported as fetch_failed and the same command resumes it."""
    t = today_et or datetime.now(ET).date()
    c = t - timedelta(days=days)
    return datetime(c.year, c.month, c.day, tzinfo=ET).astimezone(timezone.utc)


def plan_requests(u: Unit, cutoff: datetime) -> list[RequestPlan]:
    s, e = ept_days_to_utc(u.d0, u.d1)
    segs = []
    if s < cutoff:
        segs.append(("archive", s, min(e, cutoff - timedelta(hours=1))))
    if e >= cutoff:
        segs.append(("standard", max(s, cutoff), e))
    plans = []
    for mode, a, b in segs:
        if mode == "standard":
            plans.append(RequestPlan(mode, {"pnode_id": ";".join(map(str, u.pnode_ids)),
                                            "datetime_beginning_utc": fmt_utc_range(a, b),
                                            "sort": "datetime_beginning_ept", "order": "asc"}, a, b, u.pnode_ids))
            continue
        if not u.archive_type:
            raise ValueError("Unit reaches archived data (older than the cutoff) but no archive_type is set; "
                             "archived da_hrl_lmps cannot be filtered by pnode_id. Pass --archive-type "
                             "(e.g. ZONE or HUB) after confirming it with `discover-archive`.")
        y = a.year
        while a <= b:  # archived requests must start and end in the same UTC calendar year
            y_end = datetime(y + 1, 1, 1, tzinfo=timezone.utc) - timedelta(hours=1)
            bb = min(b, y_end)
            plans.append(RequestPlan(mode, {"type": u.archive_type, "datetime_beginning_utc": fmt_utc_range(a, bb)},
                                     a, bb, u.pnode_ids))
            a, y = bb + timedelta(hours=1), y + 1
    return plans


def unit_complete(s: Settings, feed: str, u: Unit) -> bool:
    for p in u.pnode_ids:
        vp = validated_path(s.path(), feed, u.year, u.month, p)
        if not vp.exists():
            return False
        cnt = pd.read_parquet(vp, columns=["ts_utc", "ept_date"]).groupby("ept_date")["ts_utc"].nunique()
        d, end = date.fromisoformat(max(u.d0, u.first_dates.get(p, u.d0))), date.fromisoformat(u.d1)
        while d <= end:
            if int(cnt.get(d, 0)) != hours_in_eastern_day(d):
                return False
            d += timedelta(days=1)
    return True


# ---------------------------------------------------------------------- execution
def run_unit(client: PJMClient, u: Unit, *, feed: str = FEED_DA, accept_revisions: bool = False,
             reference: dict | None = None, publish: bool = True, tag: str = "pull",
             cutoff: datetime | None = None) -> dict:
    s = client.s
    pnode_tag = "-".join(map(str, u.pnode_ids)) if len(u.pnode_ids) <= 3 else f"{len(u.pnode_ids)}nodes"
    pull_id = f"{tag}_{feed}_p{pnode_tag}_{u.d0}_{u.d1}_{utc_stamp()}"
    man_path = s.path("manifests", feed, f"{pull_id}.json")
    man = {"pull_id": pull_id, "source": "PJM Data Miner 2 API", "feed": feed, "endpoint": f"GET /api/v1/{feed}",
           "date_range_ept": [u.d0, u.d1], "pnode_ids": list(u.pnode_ids), "archive_type": u.archive_type,
           "pipeline": f"lmp_ingest {__version__}", "credentials_stored": False, "requests": [], "fetches": [],
           "manifest_path": str(man_path)}
    try:
        plans = plan_requests(u, cutoff or archive_cutoff())
    except ValueError as e:
        man.update(status="plan_failed", error={"message": str(e)})
        atomic_write_json(man, man_path)
        return man

    rows: list[dict] = []
    dropped_other = 0
    for i, pl in enumerate(plans, 1):
        dbg = s.path("debug", feed, pull_id, f"req{i}") if s.debug_dump else None
        try:
            res = client.fetch_all(feed, pl.params, debug_dir=dbg)
        except PJMError as e:
            man.update(status="fetch_failed", error=e.to_dict(), plan=[p.params for p in plans])
            atomic_write_json(man, man_path)
            log.error("%s: fetch failed (%s request): %s", pull_id, pl.mode, auth.redact(str(e)))
            return man
        raw_p = s.path("raw", feed, pull_id, f"req{i}_{pl.mode}.parquet")
        man["fetches"].append({"mode": pl.mode, "params": pl.params, "retrieved_at_utc": res.retrieved_at,
                               "total_rows_reported": res.total_rows, "rows_received": len(res.rows),
                               "pages": res.pages, "raw": {"path": str(raw_p), "sha256": write_raw(res.rows, raw_p)}})
        man["requests"].extend(res.request_log)
        keep = set(pl.keep_pnodes)
        if pl.mode == "archive":  # by-type pull: keep only the requested pnodes, count the rest
            kept = [r for r in res.rows if _int(r.get("pnode_id")) in keep]
            dropped_other += len(res.rows) - len(kept)
            rows.extend(kept)
        else:
            rows.extend(res.rows)
    man["rows_dropped_other_pnodes_archive"] = dropped_other

    try:
        typed, tdiag = to_staging(rows)
    except SchemaIssue as e:
        man.update(status="validation_failed", validation={"status": "failed", "checks": [
            {"name": "schema_columns", "passed": False, "severity": "error", "details": {"message": str(e)}}]})
        atomic_write_json(man, man_path)
        return man
    # Validation is per pnode, so one bad location quarantines only itself. A unit-level check catches rows
    # that belong to no requested pnode (or have no key), which would indicate a filtering failure.
    req = set(u.pnode_ids)
    stray = typed[typed["pnode_id"].isna() | ~typed["pnode_id"].isin(list(req))]
    unit_rep = Report()
    unit_rep.add("unit_rows_belong_to_request", stray.empty, stray_rows=int(len(stray)),
                 stray_pnodes=sorted({int(x) for x in stray["pnode_id"].dropna().unique()})[:20])
    per: dict[int, tuple[Report, pd.DataFrame, dict]] = {}
    staged_parts = []
    for p in u.pnode_ids:
        t_p = typed[typed["pnode_id"] == p]
        st_p, dd_p = dedupe(t_p)
        first = max(u.d0, u.first_dates.get(p, u.d0))
        rep_p = validate(t_p, st_p, tdiag, dd_p, requested_pnodes=[p], date_from=first, date_to=u.d1,
                         identity_tol=s.identity_tol, reference=reference if reference and int(reference["pnode_id"]) == p else None)
        per[p] = (rep_p, st_p, dd_p)
        staged_parts.append(st_p)
    staged = pd.concat(staged_parts, ignore_index=True) if staged_parts else typed.iloc[0:0]
    stg_p = s.path("staging", feed, f"{pull_id}.parquet")
    man["staging"] = {"path": str(stg_p), "sha256": atomic_write_parquet(staged, stg_p)}
    man.update(unit_validation=unit_rep.to_dict(), row_count=int(len(staged)),
               validation_by_pnode={str(p): {**r.to_dict(), "dedup": dd, "rows": int(len(st)),
                                             "expected_from": max(u.d0, u.first_dates.get(p, u.d0))}
                                    for p, (r, st, dd) in per.items()},
               version_nbr_range=[_int(staged["version_nbr"].min()), _int(staged["version_nbr"].max())],
               pnode_attributes=staged[["pnode_id", "pnode_name", "type", "zone"]].drop_duplicates()
               .astype(str).to_dict("records"))
    passed = [p for p, (r, _, _) in per.items() if r.ok and unit_rep.ok]
    failed = [p for p in u.pnode_ids if p not in passed]
    # Back-compatible single summary: the merged checks of all pnodes (a check fails if it fails anywhere).
    merged = Report(list(unit_rep.checks))
    for name in dict.fromkeys(c.name for r, _, _ in per.values() for c in r.checks):
        cs = [c for r, _, _ in per.values() for c in r.checks if c.name == name]
        bad = [c for c in cs if not c.passed]
        merged.add(name, not bad, cs[0].severity, failing_pnodes=[int(p) for p, (r, _, _) in per.items()
                                                                  if any(c.name == name and not c.passed for c in r.checks)])
    man["validation"] = merged.to_dict()

    if failed:
        q = s.path("quarantine", feed, pull_id)
        q.mkdir(parents=True, exist_ok=True)
        staged[staged["pnode_id"].isin(failed)].to_parquet(q / "staging_failed_pnodes.parquet", index=False)
        atomic_write_json({"unit": unit_rep.to_dict(), **{str(p): per[p][0].to_dict() for p in failed}},
                          q / "diagnostics.json")
        man.update(quarantine=str(q), quarantined_pnodes=failed)
        log.error("%s: validation failed for pnodes %s: %s", pull_id, failed,
                  "; ".join(f"{p}:{per[p][0].summary()}" for p in failed[:5]) if per else unit_rep.summary())
    if not passed:
        man["status"] = "validation_failed"
    elif not publish:
        man["status"] = "validated_not_published" if not failed else "partially_validated_not_published"
        log.info("%s: %s (not published)", pull_id, merged.summary())
    else:
        pubs, blocked = [], []
        for p in passed:
            vp = validated_path(s.path(), feed, u.year, u.month, p)
            try:
                pubs.append(publish_partition(per[p][1], vp, accept_revisions=accept_revisions,
                                              superseded_dir=s.path("validated", feed, "_superseded")))
            except StorageConflictError as e:
                blocked.append(e.to_dict())
        man["publish"] = pubs
        if blocked:
            man["revision_conflicts"] = blocked
        man["status"] = ("revision_blocked" if blocked else "partially_validated" if failed else "validated")
        log.info("%s: %s -> %s", pull_id, man["status"], dict(pd.Series([x["outcome"] for x in pubs]).value_counts()))
    atomic_write_json(man, man_path)
    return man


def _int(v):
    try:
        return None if v is None or pd.isna(v) else int(v)
    except (TypeError, ValueError):
        return None


def pull(client: PJMClient, pnodes: list[int], d0: str, d1: str, *, archive_type: str | None = None,
         accept_revisions=False, refresh=False, feed: str = FEED_DA, first_dates: dict | None = None) -> list[dict]:
    if date.fromisoformat(d1) > datetime.now(ET).date() + timedelta(days=1):
        raise ValueError("date_to is in the future; day-ahead results exist at most through tomorrow")
    out = []
    units = month_units(pnodes, d0, d1, archive_type, first_dates)
    for i, u in enumerate(units, 1):
        log.info("unit %d/%d: %s..%s (%d pnodes)", i, len(units), u.d0, u.d1, len(u.pnode_ids))
        if not refresh and unit_complete(client.s, feed, u):
            log.info("skip %s %s..%s: validated and complete", u.pnode_ids, u.d0, u.d1)
            out.append({"status": "skipped_complete", "pnode_ids": list(u.pnode_ids), "date_range_ept": [u.d0, u.d1]})
            continue
        out.append(run_unit(client, u, feed=feed, accept_revisions=accept_revisions))
    return out


# ---------------------------------------------------------------------- smoke test
# An optional known record (e.g. one hour copied from a manual PJM portal check) lets the smoke test confirm
# that the live response matches it exactly. PJM prices are not redistributable, so the record lives in a
# local, git-ignored JSON file, never in code:
#   <PJM_LMP_DIR>/reference/smoke_reference.json  (or the path in PJM_SMOKE_REFERENCE)
#   {"datetime_beginning_utc": "YYYY-MM-DDTHH:00:00", "pnode_id": 1, "total_lmp_da": ...,
#    "system_energy_price_da": ..., "congestion_price_da": ..., "marginal_loss_price_da": ...}
REFERENCE_FIELDS = ("datetime_beginning_utc", "pnode_id", "total_lmp_da", "system_energy_price_da",
                    "congestion_price_da", "marginal_loss_price_da")


def load_smoke_reference(s: Settings) -> dict | None:
    import json
    import os
    from pathlib import Path
    p = Path(os.environ.get("PJM_SMOKE_REFERENCE") or s.path("reference", "smoke_reference.json"))
    if not p.is_file():
        return None
    ref = json.loads(p.read_text(encoding="utf-8"))
    missing = [k for k in REFERENCE_FIELDS if k not in ref]
    if missing:
        raise ValueError(f"smoke reference {p} lacks {missing}")
    return ref


def smoke(client: PJMClient, pnode_id: int = 1, d0: str = "2026-11-19", d1: str = "2026-11-20",
          feed: str = FEED_DA, reference: dict | None = None) -> dict:
    """Validate a short window for one pnode; never publishes. If a reference record is given (or found in the
    local smoke_reference.json) and falls inside the window for this pnode, it must match exactly."""
    ref = reference if reference is not None else load_smoke_reference(client.s)
    if ref is not None:
        ts = ref["datetime_beginning_utc"]
        s_utc, e_utc = ept_days_to_utc(d0, d1)
        t = pd.Timestamp(ts, tz="UTC")
        if int(ref["pnode_id"]) != int(pnode_id) or not (s_utc <= t <= e_utc):
            ref = None
    return run_unit(client, Unit((int(pnode_id),), d0, d1), feed=feed, publish=False, tag="smoke", reference=ref)

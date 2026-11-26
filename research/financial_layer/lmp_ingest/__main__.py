"""CLI. Run from research/financial_layer/:

    py -m lmp_ingest check-key
    py -m lmp_ingest smoke [--pnode 1] [--from 2026-11-19 --to 2026-11-20]
    py -m lmp_ingest pull --pnodes 1,51301 --from 2026-10-01 --to 2026-10-31 [--archive-type ZONE]
                          [--accept-revisions] [--refresh]
    py -m lmp_ingest discover-archive [--date 2023-06-14] [--pnodes 1,51301]
    py -m lmp_ingest verify-locations
    py -m lmp_ingest pull --zones --from 2013-01-01 --to 2025-12-31     (all type=ZONE aggregates, existence-aware)
    py -m lmp_ingest annual [--from-year 2013 --to-year 2025]          (offline: annual + monthly zonal summaries)
    py -m lmp_ingest audit  [--from-year 2013 --to-year 2025]          (offline: final quality audit)
    py -m lmp_ingest plan --pnodes 51301 --from 2013-01-01 --to 2025-12-31 --archive-type ZONE   (offline)

Add --debug-dump to save raw responses (no headers, no key) under debug/. Exit code 1 if anything failed.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

import pandas as pd

from . import auth
from .config import Settings
from .errors import MissingAPIKeyError, PJMError


def _setup_logging(verbose: bool) -> None:
    h = logging.StreamHandler(sys.stderr)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
    h.addFilter(auth.RedactingFilter())
    root = logging.getLogger("lmp_ingest")
    root.handlers[:] = [h]
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    logging.getLogger("urllib3").setLevel(logging.WARNING)  # urllib3 never logs headers at WARNING


def _ints(s: str) -> list[int]:
    return [int(x) for x in s.replace(";", ",").split(",") if x.strip()]


def _brief(m: dict) -> dict:
    v = m.get("validation", {})
    return {k: m.get(k) for k in ["pull_id", "status", "date_range_ept", "pnode_ids", "row_count", "manifest_path",
                                  "quarantined_pnodes"]} | {
        "validation": v.get("status"), "failed_checks": [c["name"] for c in v.get("checks", []) if not c["passed"]],
        "error": (m.get("error") or {}).get("message")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="lmp_ingest")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--debug-dump", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-key")
    sm = sub.add_parser("smoke")
    sm.add_argument("--pnode", type=int, default=1)
    sm.add_argument("--from", dest="d0", default="2026-11-19")
    sm.add_argument("--to", dest="d1", default="2026-11-20")
    for name in ("pull", "plan"):
        p = sub.add_parser(name)
        g = p.add_mutually_exclusive_group(required=True)
        g.add_argument("--pnodes", type=_ints)
        g.add_argument("--zones", action="store_true",
                       help="all type=ZONE aggregates in the lookup (21 zones, PJM-RTO, MID-ATL/APS), existence-aware, "
                            "archive type ZONE")
        p.add_argument("--from", dest="d0", required=True)
        p.add_argument("--to", dest="d1", required=True)
        p.add_argument("--archive-type", default=None)
        if name == "pull":
            p.add_argument("--accept-revisions", action="store_true")
            p.add_argument("--refresh", action="store_true")
    da = sub.add_parser("discover-archive")
    da.add_argument("--date", default="2023-06-14")
    da.add_argument("--pnodes", type=_ints, default=[1, 51301])
    sub.add_parser("verify-locations")
    for name in ("annual", "audit"):  # offline: read validated files only
        p = sub.add_parser(name)
        p.add_argument("--from-year", type=int, default=2013)
        p.add_argument("--to-year", type=int, default=2025)
    a = ap.parse_args(argv)
    _setup_logging(a.verbose)
    s = Settings()
    first_dates = None
    if getattr(a, "zones", False):
        from .locations import zone_type_set
        a.pnodes, first_dates = zone_type_set()
        a.archive_type = a.archive_type or "ZONE"
    if a.debug_dump:
        s.debug_dump = True

    if a.cmd == "annual":
        from .panel import summaries
        print(json.dumps(summaries(s, a.from_year, a.to_year), indent=2, default=str))
        return 0
    if a.cmd == "audit":
        from .panel import audit
        rep = audit(s, a.from_year, a.to_year)
        brief = {k: v for k, v in rep.items() if k not in ("gaps", "integrity_issues", "checksum_mismatches")}
        brief.update(gaps=len(rep["gaps"]), gap_examples=rep["gaps"][:15], integrity_issues=rep["integrity_issues"][:15],
                     checksum_mismatches=len(rep["checksum_mismatches"]))
        print(json.dumps(brief, indent=2, default=str))
        return 0 if rep["passed"] else 1
    if a.cmd == "plan":  # offline: shows request plan, no key needed
        from .pipeline import archive_cutoff, month_units, plan_requests
        cut = archive_cutoff()
        plans = [pl for u in month_units(a.pnodes, a.d0, a.d1, a.archive_type, first_dates) for pl in plan_requests(u, cut)]
        print(json.dumps({"archive_cutoff_utc": cut.isoformat(), "requests": len(plans),
                          "archive_requests": sum(p.mode == "archive" for p in plans),
                          "standard_requests": sum(p.mode == "standard" for p in plans),
                          "minutes_at_throttle": round(len(plans) * s.min_interval_s / 60, 1),
                          "first": [p.params for p in plans[:3]]}, indent=2))
        return 0

    from .client import PJMClient
    try:
        client = PJMClient(s)
    except MissingAPIKeyError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if a.cmd == "check-key":
        print("PJM_API_KEY is configured (value not shown).")
        return 0
    try:
        if a.cmd == "smoke":
            from .pipeline import smoke
            m = smoke(client, a.pnode, a.d0, a.d1)
            out = _brief(m)
            out["checks"] = {c["name"]: c["passed"] for c in m.get("validation", {}).get("checks", [])}
            ref = next((c for c in m.get("validation", {}).get("checks", []) if c["name"] == "reference_record"), None)
            if ref:
                out["reference_record"] = ref
            out["pnode_attributes"] = m.get("pnode_attributes")
            print(json.dumps(out, indent=2, default=str))
            return 0 if m.get("status") == "validated_not_published" else 1
        if a.cmd == "pull":
            from .pipeline import pull
            res = pull(client, a.pnodes, a.d0, a.d1, archive_type=a.archive_type,
                       accept_revisions=a.accept_revisions, refresh=a.refresh, first_dates=first_dates)
            out = [_brief(m) for m in res]
            print(json.dumps(out if len(out) <= 6 else {
                "units": len(out), "by_status": pd.Series([m["status"] for m in out]).value_counts().to_dict(),
                "not_validated": [m for m in out if m["status"] not in ("validated", "skipped_complete")]},
                indent=2, default=str))
            return 0 if all(m.get("status") in ("validated", "skipped_complete") for m in res) else 1
        if a.cmd == "discover-archive":
            from .discovery import discover
            rep = discover(client, a.date, pnodes=tuple(a.pnodes))
            print(json.dumps({"report": rep["report_path"], "estimates": rep["estimates"],
                              "probes": [{k: p.get(k) for k in ("probe", "ok", "status", "totalRows", "rows_returned",
                                                                 "requested_present", "types", "message")}
                                         for p in rep["probes"]]}, indent=2, default=str))
            return 0
        if a.cmd == "verify-locations":
            from .locations import verify_live
            m = verify_live(client)
            cols = [c for c in ["pnode_id", "pnode_name", "live_pnode_name", "live_pnode_subtype", "live_found",
                                "name_matches", "subtype_matches"] if c in m]
            print(m[cols].to_string(index=False))
            return 0 if bool(m["live_found"].all()) else 1
    except PJMError as e:
        print(json.dumps(e.to_dict(), indent=2, default=str), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

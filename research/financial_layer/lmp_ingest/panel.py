"""Annual (and monthly) zonal DA LMP summaries and the final quality audit. Reads validated files only.

Price basis: simple (unweighted) mean of hourly day-ahead LMPs over the Eastern calendar year (or month),
the same calendar as EIA-860/923. This is a market price statistic, NOT any plant's realized revenue:
it ignores generation timing, curtailment, nodal basis, contracts/hedges and real-time deviations.
Outputs go to data/raw/pjm_lmp/derived/ (git-ignored; PJM-derived, not for redistribution).
"""

from __future__ import annotations

import glob
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .config import FEED_DA, Settings
from .locations import load_lookup, zone_type_set
from .schema import PRICE_COLS
from .validate import hours_in_eastern_day

BASIS = "DA hourly LMP, simple mean over Eastern calendar period; market statistic, not plant realized revenue"


def _expected_hours(first: str, y: int, m: int | None = None) -> int:
    a = date(y, m or 1, 1)
    b = (date(y, m, 1) + timedelta(days=32)).replace(day=1) - timedelta(days=1) if m else date(y, 12, 31)
    a = max(a, date.fromisoformat(first))
    if a > b:
        return 0
    return sum(hours_in_eastern_day(a + timedelta(days=i)) for i in range((b - a).days + 1))


def load_validated(s: Settings, y0: int, y1: int, pnodes: list[int] | None = None) -> pd.DataFrame:
    files = []
    for y in range(y0, y1 + 1):
        files += glob.glob(str(s.path("validated", FEED_DA, f"year={y:04d}", "month=*", "pnode_*.parquet")))
    if pnodes is not None:
        keep = {f"pnode_{p}.parquet" for p in pnodes}
        files = [f for f in files if Path(f).name in keep]
    if not files:
        raise SystemExit("no validated files in range")
    return pd.concat((pd.read_parquet(f) for f in sorted(files)), ignore_index=True)


def _stats(g: pd.DataFrame) -> pd.Series:
    t = g["total_lmp_da"].astype(float)
    return pd.Series({
        "avg_lmp": t.mean(), "median_lmp": t.median(), "std_lmp": t.std(ddof=1),
        "min_lmp": t.min(), "max_lmp": t.max(),
        "negative_hours": int((t < 0).sum()), "negative_share": float((t < 0).mean()),
        "avg_system_energy": g["system_energy_price_da"].astype(float).mean(),
        "avg_congestion": g["congestion_price_da"].astype(float).mean(),
        "avg_marginal_loss": g["marginal_loss_price_da"].astype(float).mean(),
        "observed_hours": int(g["ts_utc"].nunique()),
    })


def summaries(s: Settings | None = None, y0: int = 2013, y1: int = 2025) -> dict:
    s = s or Settings()
    ids, first = zone_type_set()
    lk = load_lookup().set_index("pnode_id")
    df = load_validated(s, y0, y1, ids)
    out_dir = s.path("derived")
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {}
    for level, keys in (("year", ["year"]), ("month", ["year", "month"])):
        g = df.groupby(["pnode_id"] + keys, sort=True).apply(_stats, include_groups=False).reset_index()
        # complete grid: every pnode x period in range, including periods with no data at all
        periods = [(y,) for y in range(y0, y1 + 1)] if level == "year" else \
                  [(y, m) for y in range(y0, y1 + 1) for m in range(1, 13)]
        grid = pd.DataFrame([(p, *k) for p in ids for k in periods], columns=["pnode_id"] + keys)
        g = grid.merge(g.astype({k: "int64" for k in keys} | {"pnode_id": "int64"}), how="left",
                       on=["pnode_id"] + keys)
        g["observed_hours"] = g["observed_hours"].fillna(0).astype(int)
        g["expected_hours"] = [_expected_hours(first[p], y, (m if level == "month" else None))
                               for p, y, m in zip(g.pnode_id, g.year, g.month if level == "month" else [None] * len(g))]
        g["coverage_ratio"] = np.where(g.expected_hours > 0, g.observed_hours / g.expected_hours.clip(lower=1), np.nan)
        start = (g.year.astype(str) + "-01-01") if level == "year" else \
            (g.year.astype(str) + "-" + g.month.astype(int).map("{:02d}".format) + "-01")
        began_inside = g.pnode_id.map(first) > start
        full = g.observed_hours == g.expected_hours
        g["coverage_status"] = np.select(
            [g.expected_hours == 0, full & began_inside, full],
            ["location_not_in_existence", "complete_since_location_began", "complete"], "incomplete")
        g.insert(1, "pnode_name", g.pnode_id.map(lk["pnode_name"]))
        g.insert(2, "zone_code", g.pnode_id.map(lk["zone_code"]))
        g.insert(3, "location_class", g.pnode_id.map(lk["location_class"]))
        g["location_first_day"] = g.pnode_id.map(first)
        g["validation_status"] = np.where(g.observed_hours > 0, "validated_hourly_inputs", "no_data")
        g["price_basis"] = BASIS
        name = f"lmp_da_zone_{level}_{y0}_{y1}"
        g.to_parquet(out_dir / f"{name}.parquet", index=False)
        g.to_csv(out_dir / f"{name}.csv", index=False, float_format="%.6f")
        res[level] = {"path": str(out_dir / f"{name}.parquet"), "rows": int(len(g)),
                      "status_counts": g.coverage_status.value_counts().to_dict()}
    return res


# ---------------------------------------------------------------------- audit
def _sha(p: str) -> str:
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def audit(s: Settings | None = None, y0: int = 2013, y1: int = 2025, tol: float | None = None) -> dict:
    s = s or Settings()
    tol = s.identity_tol if tol is None else tol
    ids, first = zone_type_set()
    lk = load_lookup().set_index("pnode_id")

    # manifests: latest published sha per file; failures per (pnode, year, month)
    latest_sha, fails, n_req, n_retry, n_429, statuses = {}, {}, 0, 0, 0, {}
    # Chronological order (pull_id ends with the UTC stamp); alphabetical order would let an older manifest
    # override the sha of a file a later pull extended.
    for mf in sorted(glob.glob(str(s.path("manifests", FEED_DA, "pull_*.json"))), key=lambda f: Path(f).stem[-16:]):
        m = json.load(open(mf))
        d0 = m.get("date_range_ept", ["0000"])[0]
        if not (str(y0) <= d0[:4] <= str(y1)):
            continue
        statuses[m.get("status")] = statuses.get(m.get("status"), 0) + 1
        for r in m.get("requests", []):
            n_req += 1
            n_retry += r.get("attempt", 1) > 1
            n_429 += r.get("status") == 429
        for p in m.get("publish", []):
            latest_sha[str(Path(p["path"]).resolve())] = p["sha256"]
        bad = m.get("quarantined_pnodes") or (m.get("pnode_ids") if m.get("status") in
                                               ("fetch_failed", "validation_failed", "plan_failed") else [])
        for p in bad or []:
            fails.setdefault((int(p), int(d0[:4]), int(d0[5:7])), []).append(m.get("status"))

    issues, gaps, checksum_bad, files = [], [], [], 0
    names_seen: dict[int, set] = {}
    rows_total, neg_total = 0, 0
    max_resid = 0.0
    for p in ids:
        for y in range(y0, y1 + 1):
            for mo in range(1, 13):
                exp = _expected_hours(first[p], y, mo)
                f = s.path("validated", FEED_DA, f"year={y:04d}", f"month={mo:02d}", f"pnode_{p}.parquet")
                if not f.exists():
                    if exp:
                        gaps.append({"pnode_id": p, "year": y, "month": mo, "expected_hours": exp, "observed": 0,
                                     "classification": "failed_ingestion" if (p, y, mo) in fails else "not_attempted",
                                     "manifest_statuses": fails.get((p, y, mo))})
                    continue
                files += 1
                df = pd.read_parquet(f)
                rows_total += len(df)
                ok_sha = latest_sha.get(str(f.resolve()))
                if ok_sha is None or ok_sha != _sha(str(f)):
                    checksum_bad.append(str(f))
                names_seen.setdefault(p, set()).update(map(str, df.pnode_name.unique()))
                ts = pd.to_datetime(df.ts_utc, utc=True)
                if df.duplicated(["pnode_id", "ts_utc"]).any():
                    issues.append({"file": str(f), "issue": "duplicate keys"})
                if not df.row_is_current.fillna(False).all():
                    issues.append({"file": str(f), "issue": "non-current rows in validated"})
                if set(df.pnode_id.unique()) != {p}:
                    issues.append({"file": str(f), "issue": "foreign pnode_id"})
                if df[PRICE_COLS].isna().any().any():
                    issues.append({"file": str(f), "issue": "null prices"})
                resid = (df.total_lmp_da - df.system_energy_price_da - df.congestion_price_da
                         - df.marginal_loss_price_da).abs().astype(float)
                max_resid = max(max_resid, float(resid.max()))
                if (resid > tol).any():
                    issues.append({"file": str(f), "issue": f"identity violations {int((resid > tol).sum())}"})
                loc = ts.dt.tz_convert("America/New_York")
                if not (loc.dt.tz_localize(None) == pd.to_datetime(df.ts_ept)).all():
                    issues.append({"file": str(f), "issue": "EPT/UTC mismatch"})
                if not ((loc.dt.year == y) & (loc.dt.month == mo)).all():
                    issues.append({"file": str(f), "issue": "rows outside partition month"})
                per_day = loc.dt.date.value_counts()
                d = max(date(y, mo, 1), date.fromisoformat(first[p]))
                bad_days = []
                while d.month == mo and d.year == y:
                    if int(per_day.get(d, 0)) != hours_in_eastern_day(d):
                        bad_days.append(d.isoformat())
                    d += timedelta(days=1)
                obs = int(ts.nunique())
                neg_total += int((df.total_lmp_da < 0).sum())
                if bad_days or obs != exp:
                    gaps.append({"pnode_id": p, "year": y, "month": mo, "expected_hours": exp, "observed": obs,
                                 "bad_days": bad_days[:10],
                                 "classification": "failed_ingestion" if (p, y, mo) in fails else "partial_file"})
    # DST spot check: count 23- and 25-hour days observed in validated data for PJM-RTO
    renamed = {p: sorted(v) for p, v in names_seen.items() if len(v) > 1}
    rep = {"years": [y0, y1], "pnodes": len(ids), "validated_files": files, "rows": rows_total,
           "negative_price_hours": neg_total, "max_identity_residual": max_resid, "identity_tolerance": tol,
           "gaps": gaps, "integrity_issues": issues, "checksum_mismatches": checksum_bad,
           "pnodes_with_multiple_names": renamed,
           "manifest_status_counts": statuses, "api_requests": n_req, "retried_requests": n_retry,
           "http_429": n_429,
           "passed": not gaps and not issues and not checksum_bad and not renamed}
    out = s.path("derived", f"audit_{y0}_{y1}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    rep["report_path"] = str(out)
    return rep

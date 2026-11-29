"""Validation of one pull. A single failed `error` check blocks publication to validated/.

Checks (name: severity):
  schema_columns, schema_types           error   required fields present and parseable
  utc_key_valid                          error   every row has a UTC timestamp and pnode_id
  ept_matches_utc                        error   published EPT == UTC converted to America/New_York
  hour_aligned                           error   timestamps fall on the hour
  current_version_unique                 error   at most one row_is_current per (pnode, UTC hour)
  current_version_present                warn    every key has a current row (else highest version used)
  duplicate_keys_after_dedup             error   staged frame is unique on (pnode_id, ts_utc)
  node_ids_match_request                 error   returned pnode_ids == requested pnode_ids
  node_attributes_stable                 error   one pnode_name / type / zone per pnode_id in the pull
  hourly_coverage                        error   per pnode per Eastern day, hours == 23/24/25 as the DST
                                                 calendar dictates (never forced to 24)
  no_out_of_window_rows                  error   rows outside the requested Eastern days
  prices_present                         error   no null LMP components
  lmp_identity                           error   |total - (system + congestion + loss)| <= tolerance
  negative_prices                        info    counted and kept (legitimate market outcomes)
  reference_record                       error   optional: a known record matches (smoke test only)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from .schema import KEY, PRICE_COLS, REQUIRED, TZ_EASTERN

ET = ZoneInfo(TZ_EASTERN)


@dataclass
class Check:
    name: str
    passed: bool
    severity: str  # error | warn | info
    details: dict = field(default_factory=dict)


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)

    def add(self, name, passed, severity="error", **details):
        self.checks.append(Check(name, bool(passed), severity, details))

    @property
    def status(self) -> str:
        if any(not c.passed and c.severity == "error" for c in self.checks):
            return "failed"
        if any(not c.passed and c.severity == "warn" for c in self.checks):
            return "passed_with_warnings"
        return "passed"

    @property
    def ok(self) -> bool:
        return self.status != "failed"

    def to_dict(self) -> dict:
        return {"status": self.status, "checks": [asdict(c) for c in self.checks]}

    def summary(self) -> str:
        bad = [f"{c.name}({c.severity})" for c in self.checks if not c.passed]
        return f"{self.status}" + (f": {', '.join(bad)}" if bad else "")


def hours_in_eastern_day(d: date) -> int:
    # Convert to UTC before subtracting: same-tzinfo aware subtraction in Python is wall-clock (always 24h).
    a = datetime(d.year, d.month, d.day, tzinfo=ET).astimezone(timezone.utc)
    nd = d + timedelta(days=1)
    b = datetime(nd.year, nd.month, nd.day, tzinfo=ET).astimezone(timezone.utc)
    return int((b - a).total_seconds() // 3600)


def _dates(d0: str, d1: str) -> list[date]:
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def validate(staged_raw: pd.DataFrame, staged: pd.DataFrame, typing_diag: dict, dedup_diag: dict, *,
             requested_pnodes: list[int], date_from: str | None, date_to: str | None,
             identity_tol: float, reference: dict | None = None, max_examples: int = 10) -> Report:
    """`staged_raw` = typed rows before dedup; `staged` = after dedupe(). Dates are Eastern operating days."""
    r = Report()
    r.add("schema_columns", not typing_diag.get("missing_columns"), missing=typing_diag.get("missing_columns"),
          extra=typing_diag.get("extra_columns"))
    unp = {k: v for k, v in typing_diag.get("unparseable", {}).items() if v}
    r.add("schema_types", not unp, unparseable_counts=unp)

    nullkey = staged_raw[KEY].isna().any(axis=1)
    r.add("utc_key_valid", not nullkey.any(), rows_with_null_key=int(nullkey.sum()))

    ok = staged_raw.dropna(subset=["ts_utc", "ts_ept"])
    exp_local = ok["ts_utc"].dt.tz_convert(TZ_EASTERN).dt.tz_localize(None)
    mism = ok[exp_local != ok["ts_ept"]]
    r.add("ept_matches_utc", mism.empty, mismatches=int(len(mism)),
          examples=mism[["datetime_beginning_utc", "datetime_beginning_ept"]].head(max_examples)
          .astype(str).to_dict("records"))

    off = ok[(ok["ts_utc"].dt.minute != 0) | (ok["ts_utc"].dt.second != 0)]
    r.add("hour_aligned", off.empty, off_hour_rows=int(len(off)))

    r.add("current_version_unique", dedup_diag.get("keys_with_multiple_current_rows", 0) == 0,
          keys=dedup_diag.get("keys_with_multiple_current_rows", 0))
    r.add("current_version_present", dedup_diag.get("keys_without_current_row", 0) == 0, severity="warn",
          keys=dedup_diag.get("keys_without_current_row", 0),
          note="superseded versions dropped: %d" % dedup_diag.get("superseded_rows_dropped", 0))
    dup = staged.dropna(subset=KEY).duplicated(subset=KEY).sum()
    r.add("duplicate_keys_after_dedup", dup == 0, duplicates=int(dup),
          exact_duplicates_dropped=dedup_diag.get("exact_duplicates_dropped", 0))

    got = set(int(x) for x in staged["pnode_id"].dropna().unique())
    want = set(int(x) for x in requested_pnodes)
    r.add("node_ids_match_request", got == want, requested=sorted(want), returned_unexpected=sorted(got - want),
          requested_missing=sorted(want - got))

    unstable = {}
    for c in ["pnode_name", "type", "zone"]:
        n = staged.groupby("pnode_id")[c].nunique(dropna=False)
        if (n > 1).any():
            unstable[c] = {int(k): sorted(map(str, staged.loc[staged.pnode_id == k, c].unique()))
                           for k in n[n > 1].index}
    r.add("node_attributes_stable", not unstable, unstable=unstable)

    if date_from and date_to:
        days = _dates(date_from, date_to)
        st = staged.dropna(subset=KEY)
        out_win = st[(st["ept_date"] < days[0]) | (st["ept_date"] > days[-1])]
        r.add("no_out_of_window_rows", out_win.empty, rows=int(len(out_win)))
        cnt = st.groupby(["pnode_id", "ept_date"])["ts_utc"].nunique()
        gaps = []
        for p in sorted(want):
            for d in days:
                exp = hours_in_eastern_day(d)
                obs = int(cnt.get((p, d), 0))
                if obs != exp:
                    gaps.append({"pnode_id": p, "ept_date": d.isoformat(), "expected_hours": exp, "observed": obs})
        dst = {d.isoformat(): hours_in_eastern_day(d) for d in days if hours_in_eastern_day(d) != 24}
        r.add("hourly_coverage", not gaps, gaps=len(gaps), examples=gaps[:max_examples], dst_days_in_window=dst)

    nulls = {c: int(staged[c].isna().sum()) for c in PRICE_COLS if staged[c].isna().any()}
    r.add("prices_present", not nulls, null_counts=nulls)

    comp = staged[PRICE_COLS].dropna()
    resid = (comp["total_lmp_da"] - (comp["system_energy_price_da"] + comp["congestion_price_da"]
                                     + comp["marginal_loss_price_da"])).abs()
    bad = resid > identity_tol
    r.add("lmp_identity", not bad.any(), tolerance=identity_tol, max_abs_residual=float(resid.max()) if len(resid) else None,
          violations=int(bad.sum()))

    neg = staged["total_lmp_da"] < 0
    r.add("negative_prices", True, severity="info", rows=int(neg.fillna(False).sum()),
          min_total_lmp=float(staged["total_lmp_da"].min()) if len(staged) else None)

    if reference:
        name, passed, sev, det = _reference_check(staged, reference)
        r.add(name, passed, sev, **det)
    return r


def _reference_check(staged: pd.DataFrame, ref: dict, tol: float = 1e-6):
    ts = pd.Timestamp(ref["datetime_beginning_utc"], tz="UTC")
    m = staged[(staged["pnode_id"] == int(ref["pnode_id"])) & (staged["ts_utc"] == ts)]
    if len(m) != 1:
        return "reference_record", False, "error", {"found_rows": int(len(m)), "ref": ref}
    row = m.iloc[0]
    diffs = {c: float(row[c]) - float(ref[c]) for c in PRICE_COLS if c in ref}
    passed = all(abs(v) <= tol for v in diffs.values())
    return "reference_record", passed, "error", {"diffs": diffs, "tolerance": tol,
                                                  "version_nbr": int(row["version_nbr"])}

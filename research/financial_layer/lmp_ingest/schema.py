"""da_hrl_lmps schema, typing and deterministic de-duplication.

Canonical hourly key: (pnode_id, ts_utc). `datetime_beginning_utc` is parsed as UTC; the published
Eastern Prevailing Time string is preserved unchanged (`datetime_beginning_ept`) and also parsed to a
naive wall-clock column (`ts_ept`). EPT is ambiguous for the repeated hour on the November DST day,
so it is never used as a key.
"""

from __future__ import annotations

import pandas as pd

TZ_EASTERN = "America/New_York"

REQUIRED = [
    "datetime_beginning_utc", "datetime_beginning_ept", "pnode_id", "pnode_name", "type", "zone",
    "system_energy_price_da", "total_lmp_da", "congestion_price_da", "marginal_loss_price_da",
    "row_is_current", "version_nbr",
]
PRICE_COLS = ["system_energy_price_da", "total_lmp_da", "congestion_price_da", "marginal_loss_price_da"]
OPTIONAL = ["voltage", "equipment"]  # present in the feed definition; carried through when returned
KEY = ["pnode_id", "ts_utc"]

STAGING_ORDER = (["ts_utc", "ts_ept", "ept_date", "year", "month"] + REQUIRED + OPTIONAL)


class SchemaIssue(Exception):
    pass


def _to_bool(s: pd.Series) -> pd.Series:
    m = {True: True, False: False, "true": True, "false": False, "True": True, "False": False,
         1: True, 0: False, "1": True, "0": False}
    out = s.map(lambda v: m.get(v, m.get(str(v).strip().lower()) if v is not None else None))
    return out.astype("boolean")


def to_staging(rows: list[dict] | pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Type the raw rows. Returns (frame, typing_diagnostics). Raises SchemaIssue on missing columns."""
    df = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame.from_records(rows)
    diag: dict = {"rows_in": int(len(df))}
    missing = [c for c in REQUIRED if c not in df.columns]
    diag["missing_columns"] = missing
    diag["extra_columns"] = sorted(set(df.columns) - set(REQUIRED) - set(OPTIONAL))
    if missing:
        raise SchemaIssue(f"missing required columns: {missing}")

    out = pd.DataFrame(index=df.index)
    utc = pd.to_datetime(df["datetime_beginning_utc"], errors="coerce", utc=True)
    ept = pd.to_datetime(df["datetime_beginning_ept"], errors="coerce")
    if getattr(ept.dt, "tz", None) is not None:
        ept = ept.dt.tz_localize(None)
    out["ts_utc"] = utc
    out["ts_ept"] = ept
    local = utc.dt.tz_convert(TZ_EASTERN)
    out["ept_date"] = local.dt.date
    out["year"] = local.dt.year.astype("Int16")
    out["month"] = local.dt.month.astype("Int8")
    out["datetime_beginning_utc"] = df["datetime_beginning_utc"].astype("string")
    out["datetime_beginning_ept"] = df["datetime_beginning_ept"].astype("string")
    out["pnode_id"] = pd.to_numeric(df["pnode_id"], errors="coerce").astype("Int64")
    for c in ["pnode_name", "type", "zone"]:
        # PJM is inconsistent between "" and null for absent text (seen live: OVEC zone, Dec 2018).
        out[c] = df[c].astype("string").str.strip().replace("", pd.NA)
    for c in PRICE_COLS:
        out[c] = pd.to_numeric(df[c], errors="coerce").astype("Float64")
    out["row_is_current"] = _to_bool(df["row_is_current"])
    out["version_nbr"] = pd.to_numeric(df["version_nbr"], errors="coerce").astype("Int32")
    for c in OPTIONAL:
        out[c] = (df[c].astype("string").str.strip().replace("", pd.NA) if c in df.columns
                  else pd.Series(pd.NA, index=df.index, dtype="string"))

    diag["unparseable"] = {
        "datetime_beginning_utc": int((utc.isna() & df["datetime_beginning_utc"].notna()).sum()),
        "datetime_beginning_ept": int((ept.isna() & df["datetime_beginning_ept"].notna()).sum()),
        "pnode_id": int((out["pnode_id"].isna() & df["pnode_id"].notna()).sum()),
        "row_is_current": int((out["row_is_current"].isna() & df["row_is_current"].notna()).sum()),
        "version_nbr": int((out["version_nbr"].isna() & df["version_nbr"].notna()).sum()),
        **{c: int((out[c].isna() & df[c].notna()).sum()) for c in PRICE_COLS},
    }
    return out[STAGING_ORDER], diag


def dedupe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Deterministic de-duplication.

    1. Drop exact duplicate rows (same values in every column), e.g. a row served twice.
    2. Per key (pnode_id, ts_utc) keep the row with row_is_current == True; ties or no current row
       fall back to the highest version_nbr. Superseded versions are counted, not kept.
    Rows with a null key are left in place for validation to report.
    """
    d: dict = {}
    cols = [c for c in df.columns]
    before = len(df)
    df = df.drop_duplicates(subset=cols, keep="first")
    d["exact_duplicates_dropped"] = int(before - len(df))
    keyed = df.dropna(subset=KEY)
    nullkey = df[df[KEY].isna().any(axis=1)]
    grp = keyed.groupby(KEY, sort=False)
    sizes = grp.size()
    d["keys_with_multiple_versions"] = int((sizes > 1).sum())
    cur = keyed["row_is_current"].fillna(False).astype(bool)
    n_cur = cur.groupby([keyed["pnode_id"], keyed["ts_utc"]]).sum()
    d["keys_with_multiple_current_rows"] = int((n_cur > 1).sum())
    d["keys_without_current_row"] = int((n_cur == 0).sum())
    ordered = keyed.assign(_cur=cur.astype(int)).sort_values(
        ["pnode_id", "ts_utc", "_cur", "version_nbr"], ascending=[True, True, False, False], kind="mergesort")
    kept = ordered.drop_duplicates(subset=KEY, keep="first").drop(columns="_cur")
    d["superseded_rows_dropped"] = int(len(keyed) - len(kept))
    out = pd.concat([kept, nullkey]).sort_values(["pnode_id", "ts_utc"], kind="mergesort", na_position="last")
    return out.reset_index(drop=True), d

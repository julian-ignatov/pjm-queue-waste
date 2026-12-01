"""Parquet storage: raw / staging / validated / quarantine, manifests, checksums, revision-safe publish.

Validated partitioning: validated/<feed>/year=YYYY/month=MM/pnode_<id>.parquet, where year/month are the
Eastern operating month of the hour (matches EIA-923 monthly calendar). One file per pnode per month keeps
files small (<= 745 rows) and makes incremental merges cheap.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .errors import StorageConflictError
from .schema import KEY, PRICE_COLS

COMPARE_COLS = PRICE_COLS + ["version_nbr", "row_is_current", "pnode_name", "type", "zone"]


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_hash(df: pd.DataFrame) -> str:
    """Order-independent hash of the economically relevant content (stable across parquet writers)."""
    cols = KEY + COMPARE_COLS
    d = df[cols].sort_values(KEY, kind="mergesort").copy()
    d["ts_utc"] = d["ts_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return hashlib.sha256(d.to_csv(index=False, float_format="%.6f").encode()).hexdigest()


def atomic_write_parquet(df: pd.DataFrame, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)
    return sha256_file(path)


def atomic_write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


def write_raw(rows: list[dict], path: Path) -> str:
    """Rows exactly as received; every column stored as string so nothing is coerced before staging."""
    df = pd.DataFrame.from_records(rows)
    df = df.astype("string") if len(df.columns) else df
    return atomic_write_parquet(df, path)


def validated_path(base: Path, feed: str, year: int, month: int, pnode_id: int) -> Path:
    return base / "validated" / feed / f"year={year:04d}" / f"month={month:02d}" / f"pnode_{pnode_id}.parquet"


def publish_partition(new: pd.DataFrame, path: Path, *, accept_revisions: bool, superseded_dir: Path) -> dict:
    """Merge `new` (validated, unique on KEY) into the validated file at `path`.

    Outcomes: created | unchanged | extended (new hours only, overlap identical) | revised (overlap differed
    and accept_revisions=True; the old file is moved to `superseded_dir`, never deleted). Without
    accept_revisions a differing overlap raises StorageConflictError and nothing is written.
    """
    if not path.exists():
        return {"outcome": "created", "path": str(path), "sha256": atomic_write_parquet(new, path),
                "rows": int(len(new)), "content_hash": content_hash(new)}
    old = pd.read_parquet(path)
    old["ts_utc"] = pd.to_datetime(old["ts_utc"], utc=True)
    m = old.merge(new, on=KEY, how="inner", suffixes=("_old", "_new"))
    changed = pd.Series(False, index=m.index)
    for c in COMPARE_COLS:
        a, b = m[f"{c}_old"], m[f"{c}_new"]
        if c in PRICE_COLS:
            diff = (a.astype("Float64") - b.astype("Float64")).abs() > 1e-9
            diff = diff.fillna(a.isna() != b.isna())
        else:
            diff = (a.astype("string") != b.astype("string")).fillna(a.isna() != b.isna())
        changed |= diff.astype(bool)
    n_changed = int(changed.sum())
    new_keys = new.merge(old[KEY], on=KEY, how="left", indicator=True)
    n_new = int((new_keys["_merge"] == "left_only").sum())

    if n_changed and not accept_revisions:
        ex = m.loc[changed, KEY + ["version_nbr_old", "version_nbr_new", "total_lmp_da_old", "total_lmp_da_new"]]
        raise StorageConflictError("Validated data would change (PJM revision?). Re-run with "
                                   "--accept-revisions to supersede it.", path=str(path), changed_rows=n_changed,
                                   examples=ex.head(5).astype(str).to_dict("records"))
    if not n_changed and not n_new:
        return {"outcome": "unchanged", "path": str(path), "sha256": sha256_file(path), "rows": int(len(old)),
                "content_hash": content_hash(old)}
    if n_changed:
        superseded_dir.mkdir(parents=True, exist_ok=True)
        dest = superseded_dir / f"{path.parent.parent.name}_{path.parent.name}_{path.stem}_{utc_stamp()}.parquet"
        shutil.copy2(path, dest)
        keep_old = old.merge(new[KEY], on=KEY, how="left", indicator=True)
        keep_old = keep_old[keep_old["_merge"] == "left_only"].drop(columns="_merge")
        merged, outcome = pd.concat([keep_old, new]), "revised"
    else:
        merged, outcome = pd.concat([old, new.merge(old[KEY], on=KEY, how="left", indicator=True)
                                     .query("_merge == 'left_only'").drop(columns="_merge")]), "extended"
    merged = merged.sort_values(KEY, kind="mergesort").reset_index(drop=True)
    res = {"outcome": outcome, "path": str(path), "sha256": atomic_write_parquet(merged, path),
           "rows": int(len(merged)), "changed_rows": n_changed, "new_rows": n_new,
           "content_hash": content_hash(merged)}
    if n_changed:
        res["superseded_copy"] = str(dest)
    return res

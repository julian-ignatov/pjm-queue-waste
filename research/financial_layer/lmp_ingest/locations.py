"""Versioned pnode lookup (reference/pnode_lookup_v1.csv) and live verification against the PJM pnode feed.

location_class keeps aggregates and buses distinguishable:
  system_aggregate   PJM-RTO
  regional_aggregate e.g. MID-ATL/APS
  zonal_aggregate    one per transmission zone (load-weighted aggregate pnode)
  hub                trading hubs
  bus                any individual bus (never in this table by default)
A da_hrl_lmps row with zone = PSEG is NOT necessarily the PSEG zonal aggregate: thousands of buses carry
zone = PSEG. Only pnode_id identifies a location; names and zone fields are descriptive.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .client import PJMClient

LOOKUP = Path(__file__).resolve().parent / "reference" / "pnode_lookup_v1.csv"
CLASSES = {"system_aggregate", "regional_aggregate", "zonal_aggregate", "hub", "bus"}


def load_lookup(path: Path = LOOKUP) -> pd.DataFrame:
    d = pd.read_csv(path, dtype={"pnode_id": "int64"}, keep_default_na=False)
    bad = set(d["location_class"]) - CLASSES
    if bad:
        raise ValueError(f"unknown location_class values: {bad}")
    if d["pnode_id"].duplicated().any():
        raise ValueError("duplicate pnode_id in lookup")
    if ((d["location_class"] == "zonal_aggregate") & (d["zone_code"] == "")).any():
        raise ValueError("zonal_aggregate rows need a zone_code")
    return d


def select(priority_max: int = 1, classes: tuple[str, ...] = ("system_aggregate", "zonal_aggregate", "hub"),
           path: Path = LOOKUP) -> pd.DataFrame:
    d = load_lookup(path)
    return d[(d["priority"].astype(int) <= priority_max) & d["location_class"].isin(classes)]


def verify_live(client: PJMClient, path: Path = LOOKUP) -> pd.DataFrame:
    """Compare the lookup against the live PJM pnode feed (active rows). Returns one row per lookup pnode."""
    d = load_lookup(path)
    rows = []
    for chunk in [d["pnode_id"].tolist()[i:i + 20] for i in range(0, len(d), 20)]:
        res = client.fetch_all("pnode", {"pnode_id": ";".join(map(str, chunk))}, row_count=1000)
        rows.extend(res.rows)
    live = pd.DataFrame(rows)
    if live.empty:
        return d.assign(live_found=False)
    live["pnode_id"] = pd.to_numeric(live["pnode_id"]).astype("int64")
    # The feed returns effective-dated history; compare against the active row, report history length.
    hist = live.groupby("pnode_id").size().rename("live_history_rows")
    term = live.get("termination_date", pd.Series("", index=live.index)).astype(str)
    live = live[term.str.startswith("9999")].drop_duplicates("pnode_id").merge(hist, on="pnode_id")
    keep = [c for c in ["pnode_id", "pnode_name", "pnode_type", "pnode_subtype", "zone", "effective_date",
                        "termination_date", "live_history_rows"] if c in live.columns]
    m = d.merge(live[keep].add_prefix("live_").rename(columns={"live_pnode_id": "pnode_id", "live_live_history_rows": "live_history_rows"}), on="pnode_id", how="left")
    m["live_found"] = m["live_pnode_name"].notna() if "live_pnode_name" in m else False
    if "live_pnode_name" in m:
        m["name_matches"] = m["live_pnode_name"].astype(str).str.upper().str.strip() == m["pnode_name"].str.upper()
    if "live_pnode_subtype" in m:
        m["subtype_matches"] = m["live_pnode_subtype"].astype(str).str.upper() == m["pjm_pnode_subtype"].str.upper()
    return m


def zone_type_set(path: Path = LOOKUP) -> tuple[list[int], dict[int, str]]:
    """All aggregates PJM reports with type = ZONE (system, regional, zonal), and each one's first day (ISO)."""
    d = load_lookup(path)
    d = d[d["location_class"].isin(["system_aggregate", "regional_aggregate", "zonal_aggregate"])]
    # First day with DA prices: the later of the pnode effective date and any first priced day observed live
    # (OVEC: effective 2018-11-30, first DA price 2018-12-01).
    first = {}
    for r in d.itertuples():
        f = pd.to_datetime(r.effective_date, format="%m/%d/%Y").date().isoformat()
        obs = str(getattr(r, "da_first_price_date_observed", "") or "")
        first[int(r.pnode_id)] = max(f, obs) if obs else f
    return sorted(first), first

"""Gas benchmark <-> PJM pricing-zone mapping.

Three price bases, never mixed:
  state_delivered   EIA monthly price of gas delivered to electric power consumers, weighted across the states where
                    the zone's sample CC capacity sits (zones without sample CC plants use one documented state).
                    The only basis covering 2013-2025 for every zone.
  regional_hub      ICE daily hub (TETCO-M3 or Chicago Citygates) only where the hub fits the zone, 2014-03-18 to
                    2017-12-31. Zones without a public hub stay empty; Henry Hub is never put in their place.
  henry_hub         National reference (EIA RNGWHHD daily). Reported separately and always labelled as national.
"""

from __future__ import annotations

import pandas as pd

from .config import CC_SAMPLE, ZONE_MAP_CSV


def zone_map() -> pd.DataFrame:
    return pd.read_csv(ZONE_MAP_CSV, dtype={"pricing_pnode_id": "int64"}, keep_default_na=False)


def state_weights(cc: pd.DataFrame | None = None) -> pd.DataFrame:
    """zone x state weights = share of the zone's sample CC capacity (latest year per plant) in each state.
    Time-invariant on purpose: weights must not move with the dispatch outcome being studied."""
    zm = zone_map()
    cc = pd.read_parquet(CC_SAMPLE) if cc is None else cc
    p = cc.sort_values("year").groupby("plant_id").last()
    w = p.groupby(["pricing_zone", "plant_state"]).plant_capacity_mw.sum().rename("mw").reset_index()
    w["weight"] = w.mw / w.groupby("pricing_zone").mw.transform("sum")
    w = w.rename(columns={"pricing_zone": "canonical_zone_id", "plant_state": "state"})
    w["weight_basis"] = "sample_cc_capacity"
    missing = sorted(set(zm.canonical_zone_id) - set(w.canonical_zone_id))
    fb = zm[zm.canonical_zone_id.isin(missing)][["canonical_zone_id", "fallback_state"]].rename(
        columns={"fallback_state": "state"})
    fb = fb.assign(mw=0.0, weight=1.0, weight_basis="no_sample_cc_plant_documented_state")
    return pd.concat([w, fb], ignore_index=True)[["canonical_zone_id", "state", "mw", "weight", "weight_basis"]]


"""Capacity revenue from observed PJM Base Residual Auction (BRA) clearing prices x gas-CC accreditation.

  capacity revenue ($/kW-yr of nameplate) = BRA price ($/MW-day UCAP) x days / 1000 x accreditation

* Price: the most specific LDA in the zone's chain that the auction priced separately, else the RTO price.
  Only rows with verified = Y in pjm_bra_prices.csv; the Capacity Performance product where both exist.
* Calendar year: Jan-May use delivery year (y-1)/y, Jun-Dec use y/(y+1), weighted by days.
* Observed vs future: delivery years up to 2028/29 have cleared auctions (observed, including the forward
  2025/26-2028/29 auctions held already). No price is assumed for any delivery year without a cleared auction.
* Energy-only (ERIS) projects have no capacity revenue.
"""

from __future__ import annotations

import calendar

import numpy as np
import pandas as pd

from .spec import BRA_CSV, assumptions

LDA_CHAIN = {"PSEG": ["PSEG", "PS", "EMAAC", "MAAC"], "RECO": ["EMAAC", "MAAC"], "JCPL": ["EMAAC", "MAAC"],
             "AECO": ["EMAAC", "MAAC"], "PECO": ["EMAAC", "MAAC"], "DPL": ["EMAAC", "MAAC"], "PPL": ["PPL", "MAAC"],
             "METED": ["MAAC"], "PENELEC": ["MAAC"], "PEPCO": ["PEPCO", "SWMAAC", "MAAC"],
             "BGE": ["BGE", "SWMAAC", "MAAC"], "ATSI": ["ATSI"], "COMED": ["COMED"], "DEOK": ["DEOK"],
             "DAY": ["DAY"], "DOM": ["DOM"]}
PRODUCT_PREF = ("Capacity Performance", "Annual", "single RCP")


def bra_table(path=BRA_CSV) -> pd.DataFrame:
    b = pd.read_csv(path)
    b = b[b.verified.eq("Y") & b.price_usd_per_mw_day_ucap.notna()].copy()
    b["tokens"] = b.lda_group.astype(str).str.split(";").apply(lambda t: [x.strip() for x in t])
    b["pref"] = b["product"].apply(lambda p: next((i for i, k in enumerate(PRODUCT_PREF) if str(p).startswith(k)), 9))
    return b[b.pref < 9]


def delivery_year_price(zone: str, dy: str, b: pd.DataFrame | None = None) -> dict:
    b = bra_table() if b is None else b
    rows = b[b.delivery_year == dy].sort_values("pref")
    if rows.empty:
        return {"price": np.nan, "lda": None, "status": "no_cleared_auction"}
    for lda in LDA_CHAIN.get(zone, []) + ["RTO"]:
        for r in rows.itertuples():
            if lda in r.tokens or (lda == "RTO" and any(t.startswith("RTO") for t in r.tokens)):
                return {"price": float(r.price_usd_per_mw_day_ucap), "lda": lda if lda != "RTO" else r.lda_group,
                        "product": r.product, "status": "observed_auction"}
    return {"price": np.nan, "lda": None, "status": "zone_not_priced"}


def dy_label(start_year: int) -> str:
    return f"{start_year}/{str(start_year + 1)[2:]}"


def accreditation(dy: str | None = None, case: str = "base") -> float:
    a = assumptions()["accreditation_gas_cc_elcc"]
    if case == "delivery_year" and dy in a["values_by_delivery_year"]:
        return a["values_by_delivery_year"][dy]
    if case == "low":
        return min(a["sensitivity"])
    if case == "high":
        return max(a["sensitivity"])
    return a["base_for_historical_price_scenarios"]


def calendar_year_revenue(zone: str, year: int, accred: float, eris: bool = False, b=None) -> dict:
    """$/kW-yr of nameplate for a calendar year from the two delivery years that overlap it."""
    if eris:
        return {"capacity_revenue": 0.0, "status": "energy_only_eris_no_capacity"}
    jan_may = sum(calendar.monthrange(year, m)[1] for m in range(1, 6))
    jun_dec = sum(calendar.monthrange(year, m)[1] for m in range(6, 13))
    p1, p2 = delivery_year_price(zone, dy_label(year - 1), b), delivery_year_price(zone, dy_label(year), b)
    if np.isnan(p1["price"]) or np.isnan(p2["price"]):
        return {"capacity_revenue": np.nan, "status": "incomplete_auction_prices"}
    rev = (p1["price"] * jan_may + p2["price"] * jun_dec) / 1000 * accred
    return {"capacity_revenue": rev, "status": "observed_auction", "lda_jan_may": p1["lda"], "lda_jun_dec": p2["lda"],
            "price_jan_may": p1["price"], "price_jun_dec": p2["price"], "accreditation": accred}


def forward_cleared(zone: str, eris: bool = False, b=None) -> pd.DataFrame:
    """Already-cleared forward delivery years (observed auction results), each with its own ELCC rating."""
    rows = []
    for dy in ("2025/26", "2026/27", "2027/28", "2028/29"):
        p = delivery_year_price(zone, dy, b)
        acc = accreditation(dy, "delivery_year")
        days = 366 if dy in ("2027/28",) else 365     # June 2027 - May 2028 contains Feb 29, 2028
        rows.append({"delivery_year": dy, "price_usd_per_mw_day": p["price"], "lda": p["lda"], "elcc": acc,
                     "capacity_revenue": 0.0 if eris else p["price"] * days / 1000 * acc, "status": p["status"]})
    return pd.DataFrame(rows)

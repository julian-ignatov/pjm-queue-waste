"""Parse the downloaded gas-price files into tidy tables at their true observation frequency.

Outputs (all in data/raw/gas_prices/processed/, git-ignored):
  gas_hub_trades_v1.parquet      one row per ICE trade date and hub (as published; daily trading days)
  gas_hub_daily_v1.parquet       one row per hub and *gas day* the price applies to, with how it was assigned
  gas_state_monthly_v1.parquet   EIA state price of gas delivered to electric power consumers, $/Mcf -> $/MMBtu
  eia923_ng_receipts_v1.parquet  EIA-923 Page 5 natural gas receipts (heat content; cost only where EIA publishes it)

A gas day is never filled from another hub, and Henry Hub is never written into a regional hub's column.
"""

from __future__ import annotations

import glob
import re

import numpy as np
import pandas as pd

from .config import EIA923, ICE_HUBS_PJM, NG_HEAT_CONTENT_FALLBACK, PJM_STATES, PRICE_SANITY, PROCESSED, SOURCE, YEARS


# ------------------------------------------------------------------ ICE hubs (EIA republication)
def _norm_cols(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d.columns = [re.sub(r"\s+", " ", str(c).replace("\n", " ")).strip() for c in d.columns]
    return d


def parse_ice_frame(d: pd.DataFrame, source_file: str) -> pd.DataFrame:
    """One ICE workbook sheet -> trade rows for the PJM-relevant gas hubs (others dropped)."""
    d = _norm_cols(d)
    if "Wtd avg price $/MMBtu" not in d.columns:      # electricity-only workbook
        return pd.DataFrame()
    d = d[d["Price hub"].isin(ICE_HUBS_PJM)]
    out = pd.DataFrame({
        "hub": d["Price hub"].map(ICE_HUBS_PJM),
        "trade_date": pd.to_datetime(d["Trade date"]).dt.normalize(),
        "delivery_start": pd.to_datetime(d["Delivery start date"]).dt.normalize(),
        "delivery_end": pd.to_datetime(d["Delivery end date"]).dt.normalize(),
        "price": pd.to_numeric(d["Wtd avg price $/MMBtu"], errors="coerce"),
        "high": pd.to_numeric(d["High price $/MMBtu"], errors="coerce"),
        "low": pd.to_numeric(d["Low price $/MMBtu"], errors="coerce"),
        "volume_mmbtu": pd.to_numeric(d["Daily volume MMBtu"].astype(str).str.replace(",", ""), errors="coerce"),
        "n_trades": pd.to_numeric(d["Number of trades"], errors="coerce"),
        "source_file": source_file,
    })
    return out.dropna(subset=["price"]).reset_index(drop=True)


def expand_ice_delivery(trades: pd.DataFrame) -> pd.DataFrame:
    """Trade rows -> one row per hub x gas day using the published delivery window (weekend packages cover
    Sat-Mon). If two trades deliver the same day, the later trade date wins (and is counted)."""
    rows = []
    for r in trades.itertuples(index=False):
        for day in pd.date_range(r.delivery_start, r.delivery_end, freq="D"):
            rows.append((r.hub, day, r.price, r.trade_date, (r.delivery_end - r.delivery_start).days + 1))
    d = pd.DataFrame(rows, columns=["hub", "gas_day", "price", "trade_date", "delivery_window_days"])
    d = d.sort_values(["hub", "gas_day", "trade_date"])
    dup = d.duplicated(["hub", "gas_day"], keep="last")
    d = d[~dup].copy()
    d["assignment"] = np.where(d.delivery_window_days > 1, "ice_multi_day_delivery_window", "ice_delivery_day")
    d["observation_frequency"] = "daily (trading days)"
    return d.reset_index(drop=True)


# ------------------------------------------------------------------ EIA dnav series
def parse_dnav(path) -> pd.DataFrame:
    d = pd.read_excel(path, sheet_name="Data 1", header=2)
    d.columns = ["date", "value"]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d["value"] = pd.to_numeric(d["value"], errors="coerce")       # withheld ("W") or blank -> NaN, kept as missing
    return d.dropna(subset=["date"]).reset_index(drop=True)


def henry_trade_to_gas_days(hh: pd.DataFrame) -> pd.DataFrame:
    """EIA RNGWHHD is dated by trade date (checked against ICE: trade-date alignment matches better). A trade on
    day t flows from t+1 until the next trade's flow day, so a Friday trade covers Sat, Sun and Mon."""
    hh = hh.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    starts = hh.date + pd.Timedelta(days=1)
    ends = starts.shift(-1) - pd.Timedelta(days=1)
    ends.iloc[-1] = starts.iloc[-1]
    rows = []
    for t, s, e, p in zip(hh.date, starts, ends, hh.value):
        n = (e - s).days + 1
        for day in pd.date_range(s, e, freq="D"):
            rows.append(("henry_eia", day, p, t, n))
    d = pd.DataFrame(rows, columns=["hub", "gas_day", "price", "trade_date", "delivery_window_days"])
    d["assignment"] = np.where(d.delivery_window_days > 1, "trade_date_plus_1_through_next_trade", "trade_date_plus_1")
    d["observation_frequency"] = "daily (trading days)"
    return d


# ------------------------------------------------------------------ EIA-923 Page 5 receipts
_P5 = {"year": ["year"], "month": ["month"], "plant_id": ["plant_id"], "state": ["plant_state", "state"],
       "energy_source": ["energy_source"], "fuel_group": ["fuel_group"], "quantity": ["quantity"],
       "heat_content": ["average_heat_content"], "fuel_cost": ["fuel_cost"], "regulated": ["regulated"],
       "purchase_type": ["purchase_type", "contract_type"]}


def _snake(c) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_")


def read_receipts_year(year: int) -> pd.DataFrame:
    f = [p for p in glob.glob(str(EIA923 / f"f923_{year}" / "*Schedules_2_3_4_5*.xls*"))]
    if not f:
        raise FileNotFoundError(f"EIA-923 schedules 2-5 workbook for {year} not found under {EIA923}")
    head = pd.read_excel(f[0], sheet_name="Page 5 Fuel Receipts and Costs", header=None, nrows=12)
    hdr = next(i for i, r in head.iterrows() if any(_snake(v) == "year" for v in r.values))
    d = pd.read_excel(f[0], sheet_name="Page 5 Fuel Receipts and Costs", header=hdr)
    d.columns = [_snake(c) for c in d.columns]
    cols = {}
    for k, cands in _P5.items():
        hit = next((c for c in cands if c in d.columns), None)
        if hit is None:
            raise KeyError(f"{year}: column for {k} not found in Page 5 ({list(d.columns)[:12]}...)")
        cols[k] = hit
    d = d[list(cols.values())].rename(columns={v: k for k, v in cols.items()})
    d = d[d.energy_source.astype(str).str.upper().eq("NG")].copy()
    for c in ("year", "month", "plant_id", "quantity", "heat_content", "fuel_cost"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["fuel_cost_per_mmbtu"] = d.fuel_cost / 100.0                  # EIA reports cents/MMBtu
    d["cost_published"] = d.fuel_cost.notna()
    return d.drop(columns=["fuel_cost", "fuel_group"]).reset_index(drop=True)


def state_month_heat_content(receipts: pd.DataFrame) -> pd.DataFrame:
    """Quantity-weighted MMBtu/Mcf of NG received by power plants per state-month (all plants, cost or not)."""
    r = receipts.dropna(subset=["quantity", "heat_content"])
    r = r[(r.quantity > 0) & r.heat_content.between(0.8, 1.3)]
    g = r.assign(w=r.quantity * r.heat_content).groupby(["state", "year", "month"])
    return (g.w.sum() / g.quantity.sum()).rename("heat_content_mmbtu_per_mcf").reset_index()


def build_state_monthly(receipts: pd.DataFrame) -> pd.DataFrame:
    hc = state_month_heat_content(receipts)
    rows = []
    for s in PJM_STATES:
        d = parse_dnav(SOURCE / "eia_dnav" / f"N3045{s}3m.xls")
        d = d[d.date.dt.year.isin(YEARS)]
        c = parse_dnav(SOURCE / "eia_dnav" / f"N3050{s}3m.xls")
        c = c[c.date.dt.year.isin(YEARS)]
        e = pd.DataFrame({"state": s, "year": d.date.dt.year, "month": d.date.dt.month, "price_per_mcf": d.value})
        g = pd.DataFrame({"state": s, "year": c.date.dt.year, "month": c.date.dt.month,
                          "citygate_per_mcf": c.value})
        rows.append(e.merge(g, on=["state", "year", "month"], how="outer"))
    st = pd.concat(rows, ignore_index=True)
    # complete the state x month grid so withheld or absent months are explicit
    grid = pd.MultiIndex.from_product([PJM_STATES, YEARS, range(1, 13)], names=["state", "year", "month"])
    st = st.set_index(["state", "year", "month"]).reindex(grid).reset_index()
    st = st.merge(hc, on=["state", "year", "month"], how="left")
    yr = hc.groupby(["state", "year"]).heat_content_mmbtu_per_mcf.mean().rename("hc_year")
    st = st.merge(yr, on=["state", "year"], how="left")
    st["heat_content_basis"] = np.select(
        [st.heat_content_mmbtu_per_mcf.notna(), st.hc_year.notna()],
        ["eia923_receipts_state_month", "eia923_receipts_state_year_mean"], "national_fallback_1.036")
    st["heat_content_mmbtu_per_mcf"] = st.heat_content_mmbtu_per_mcf.fillna(st.hc_year).fillna(NG_HEAT_CONTENT_FALLBACK)
    st["price_per_mmbtu"] = st.price_per_mcf / st.heat_content_mmbtu_per_mcf
    # city-gate gas is converted with the same power-plant receipts heat content (approximation, documented)
    st["citygate_per_mmbtu"] = st.citygate_per_mcf / st.heat_content_mmbtu_per_mcf
    st["status"] = np.where(st.price_per_mcf.isna(), "withheld_or_not_published", "observed")
    st["citygate_status"] = np.where(st.citygate_per_mcf.isna(), "withheld_or_not_published", "observed")
    st = add_citygate_ratio_fill(st)
    st["observation_frequency"] = "monthly"
    st["out_of_sanity_range"] = st.price_per_mmbtu.notna() & ~st.price_per_mmbtu.between(*PRICE_SANITY)
    return st.drop(columns=["hc_year"])


MIN_RATIO_MONTHS = 24   # a state needs >= 24 months with both prices published before its ratio may fill gaps


def citygate_ratio(st: pd.DataFrame, exclude_year: int | None = None) -> pd.Series:
    """Per-state median of delivered/city-gate over months where both are published (optionally leaving one
    year out, for validation). States with fewer than MIN_RATIO_MONTHS overlapping months get no ratio."""
    b = st.dropna(subset=["price_per_mmbtu", "citygate_per_mmbtu"])
    if exclude_year is not None:
        b = b[b.year != exclude_year]
    r = (b.price_per_mmbtu / b.citygate_per_mmbtu).groupby(b.state)
    n = r.size()
    return r.median()[n >= MIN_RATIO_MONTHS]


def add_citygate_ratio_fill(st: pd.DataFrame) -> pd.DataFrame:
    """Modeled fill for withheld delivered months: city-gate x the state's own delivered/city-gate ratio. Kept in
    separate columns (`price_filled_per_mmbtu`, `fill_status`); the observed column is never overwritten."""
    st = st.copy()
    ratio = citygate_ratio(st)
    st["citygate_ratio_state"] = st.state.map(ratio)
    fill = st.citygate_per_mmbtu * st.citygate_ratio_state
    st["price_filled_per_mmbtu"] = st.price_per_mmbtu.fillna(fill)
    st["fill_status"] = np.select(
        [st.price_per_mmbtu.notna(), fill.notna()], ["observed", "modeled_citygate_ratio_fill"], "unavailable")
    return st


def build(receipts_cache: bool = True) -> dict:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    frames = []
    for f in sorted(glob.glob(str(SOURCE / "ice" / "*"))):
        x = pd.ExcelFile(f)
        for s in x.sheet_names:
            frames.append(parse_ice_frame(x.parse(s), f.replace("\\", "/").split("/")[-1]))
    trades = pd.concat([t for t in frames if len(t)], ignore_index=True)
    trades["out_of_sanity_range"] = ~trades.price.between(*PRICE_SANITY)
    trades.to_parquet(PROCESSED / "gas_hub_trades_v1.parquet", index=False)

    hh = parse_dnav(SOURCE / "eia_dnav" / "RNGWHHDd.xls")
    hh = hh[(hh.date >= "2012-12-01") & (hh.date <= "2026-01-31")]
    daily = pd.concat([expand_ice_delivery(trades), henry_trade_to_gas_days(hh)], ignore_index=True)
    daily["out_of_sanity_range"] = ~daily.price.between(*PRICE_SANITY)
    daily.to_parquet(PROCESSED / "gas_hub_daily_v1.parquet", index=False)

    rc = PROCESSED / "eia923_ng_receipts_v1.parquet"
    if receipts_cache and rc.exists():
        receipts = pd.read_parquet(rc)
    else:
        receipts = pd.concat([read_receipts_year(y) for y in YEARS], ignore_index=True)
        receipts.to_parquet(rc, index=False)
    state = build_state_monthly(receipts)
    state.to_parquet(PROCESSED / "gas_state_monthly_v1.parquet", index=False)
    return {"hub_trades": len(trades), "hub_gas_days": len(daily), "state_months": len(state),
            "receipts_rows": len(receipts)}


def load(name: str) -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / f"{name}_v1.parquet")

"""Paths, sources and fixed assumptions for gas Phase 1. Every number here is an assumption, not an estimate."""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
FIN = HERE.parent                                   # research/financial_layer
REPO = FIN.parents[1]
RAW = REPO / "data" / "raw" / "gas_prices"          # git-ignored (data/raw/)
SOURCE = RAW / "source"                             # downloaded files, unchanged
PROCESSED = RAW / "processed"                       # parsed price tables
OUT = FIN / "outputs" / "gas"                       # git-ignored (outputs/.gitignore = *)
EIA923 = REPO / "data" / "raw" / "eia" / "923"
CC_SAMPLE = FIN / "outputs" / "gas_cc_estimation_sample_v1.parquet"
RAW_GEN_GAS = FIN / "outputs" / "_raw_g923_gas.parquet"
ZONE_MAP_CSV = HERE / "reference" / "gas_zone_map_v1.csv"

YEARS = range(2013, 2026)
VERSION = "gas_spread_v1"

# ------------------------------------------------------------------ sources (downloaded by `acquire`)
EIA_WHOLESALE = "https://www.eia.gov/electricity/wholesale/xls/archive"
EIA_DNAV = "https://www.eia.gov/dnav/ng/hist_xls"
PJM_STATES = ("PA", "NJ", "MD", "DE", "VA", "WV", "OH", "IL", "KY", "MI", "IN", "NC", "DC", "TN")


def source_files() -> list[dict]:
    """Every file `acquire` downloads: local relative path, URL, dataset id."""
    f = []
    for y in (2014, 2015, 2016):
        f.append({"dataset": "eia_ice_natgas_daily", "path": f"ice/ice_natgas-{y}final.xls",
                  "url": f"{EIA_WHOLESALE}/ice_natgas-{y}final.xls"})
    f.append({"dataset": "eia_ice_natgas_daily", "path": "ice/ice_natgas-2017final.xlsx",
              "url": f"{EIA_WHOLESALE}/ice_natgas-2017final.xlsx"})
    # 2018+ EIA files carry electricity hubs only (checked 2026-11-27); kept to document that absence.
    for y in range(2018, 2026):
        f.append({"dataset": "eia_ice_electric_daily (no gas hubs)", "path": f"ice/ice_electric-{y}final.xlsx",
                  "url": f"{EIA_WHOLESALE}/ice_electric-{y}final.xlsx"})
    f.append({"dataset": "eia_henry_hub_daily", "path": "eia_dnav/RNGWHHDd.xls", "url": f"{EIA_DNAV}/RNGWHHDd.xls"})
    for s in PJM_STATES:
        f.append({"dataset": "eia_state_electric_power_price_monthly", "path": f"eia_dnav/N3045{s}3m.xls",
                  "url": f"{EIA_DNAV}/N3045{s}3m.xls"})
        f.append({"dataset": "eia_state_citygate_price_monthly", "path": f"eia_dnav/N3050{s}3m.xls",
                  "url": f"{EIA_DNAV}/N3050{s}3m.xls"})
    return f


# ------------------------------------------------------------------ hub names
ICE_HUBS_PJM = {"TETCO-M3": "tetco_m3", "Chicago Citygates": "chicago_citygates", "Henry": "henry_ice"}
HUB_LABEL = {"tetco_m3": "TETCO-M3 (ICE via EIA)", "chicago_citygates": "Chicago Citygates (ICE via EIA)",
             "henry_ice": "Henry Hub (ICE via EIA)", "henry_eia": "Henry Hub spot (EIA RNGWHHD)"}

# ------------------------------------------------------------------ assumptions (documented in the report)
GAS_DAY_START_HOUR_EPT = 10      # NAESB gas day 9:00 CT = 10:00 ET; hours before 10:00 EPT belong to the prior gas day
VOM_PER_MWH = 3.00               # nominal $/MWh variable O&M for a combined cycle (assumption; sensitivity 2 and 5)
VOM_SENSITIVITY = (2.00, 5.00)
REFERENCE_HEAT_RATE = 6.50       # MMBtu/MWh, an efficient modern CC at full load (assumption, scenario only)
MIN_PLANTS_ZONE_HR = 2           # zone-year heat rate needs >= 2 eligible CC plants, else the PJM-wide year value
NG_HEAT_CONTENT_FALLBACK = 1.036 # MMBtu/Mcf, only if a state has no EIA-923 receipts heat content (flagged)
PRICE_SANITY = (0.5, 60.0)       # $/MMBtu bounds for daily/monthly gas prices; outside -> flagged, not dropped

"""Zone x period summary tables from spark_zone_year_v1 -> outputs/gas/summary_*.csv (git-ignored).

Primary table: state_delivered gas (published months only), zone observed CC heat rate, VOM assumption, and
only zone-years with a gas price for every hour (partial years would be biased by which months are withheld).
"""

from __future__ import annotations

import pandas as pd

from .config import OUT

PERIODS = {"2013-15": (2013, 2015), "2016-19": (2016, 2019), "2020-22": (2020, 2022), "2023-25": (2023, 2025)}
COLS = ["lmp_mean", "gas_mean", "heat_rate", "spark_mean", "spark_p10", "spark_p50", "spark_p90",
        "share_spark_positive", "share_net_positive", "potential_mwh_per_mw", "margin_net_per_kw"]


def _period(y: int) -> str:
    return next(k for k, (a, b) in PERIODS.items() if a <= y <= b)


def zone_period(zy: pd.DataFrame, basis: str, hr_case: str = "zone_observed", full_only: bool = True) -> pd.DataFrame:
    s = zy[(zy.gas_basis == basis) & (zy.heat_rate_case == hr_case)].copy()
    full_year = s.hours_total >= 8760
    if full_only:
        s = s[(s.gas_coverage_share >= 0.999) & full_year]
    s["period"] = s.year.map(_period)
    g = s.groupby(["canonical_zone_id", "period"])
    out = g[COLS].mean()
    out["years"] = g.size()
    return out.reset_index()


def build() -> dict:
    zy = pd.read_parquet(OUT / "spark_zone_year_v1.parquet")
    tables = {
        "summary_state_delivered_zone_period": zone_period(zy, "state_delivered"),
        "summary_state_delivered_filled_zone_period": zone_period(zy, "state_delivered_filled"),
        "summary_state_delivered_ref65_zone_period": zone_period(zy, "state_delivered", "reference_6.5"),
        "summary_henry_reference_zone_period": zone_period(zy, "henry_hub_national_reference"),
    }
    hub = zy[zy.gas_basis.str.startswith("regional_hub") & (zy.heat_rate_case == "zone_observed")
             & zy.year.between(2015, 2017)]
    cmp = []
    for b in ("state_delivered", "henry_hub_national_reference"):
        o = zy[(zy.gas_basis == b) & (zy.heat_rate_case == "zone_observed") & zy.year.between(2015, 2017)]
        cmp.append(o)
    both = pd.concat([hub] + cmp)
    both = both[both.canonical_zone_id.isin(hub.canonical_zone_id.unique())]
    both = both.assign(basis=both.gas_basis.str.split(":").str[0])
    tables["summary_hub_vs_state_2015_17"] = both.pivot_table(
        index="canonical_zone_id", columns="basis",
        values=["gas_mean", "share_net_positive", "margin_net_per_kw", "gas_coverage_share"], aggfunc="mean").round(3)
    for name, t in tables.items():
        t.to_csv(OUT / f"{name}.csv")
    return {k: len(v) for k, v in tables.items()}

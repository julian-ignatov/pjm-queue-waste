"""Constant-2025-dollar baseline, nominal escalation, long-run capacity and nominal present value.

Method (one inflation adjustment in each direction, so inflation is never counted twice):
  1. Historical observations are nominal dollars of their year. They are kept as-is for audit and converted to
     constant 2025 dollars with BLS CPI-U annual averages: real_2025 = nominal_y x CPI_2025 / CPI_y.
  2. The scenario baseline (energy margin, fixed O&M, long-run capacity) is in 2025 dollars.
  3. Projected nominal cash flow for an operating year = baseline_2025 x (1 + g) ^ (midpoint of that operating year
     - 2025.5), where 2025.5 is the mid-point of the CPI 2025 annual average and g is ONE uniform escalation rate
     (default 2.5%, configurable). Uniform escalation is a simplifying assumption, not a forecast: power, fuel,
     capacity and O&M costs can escalate differently.
  4. Already-cleared capacity auction prices are nominal for their delivery year and are used unescalated.
  5. Nominal cash flows are discounted at the developer's NOMINAL discount rate, end of each operating year.
Time axis: decimal calendar years (2027Q3 start = 2027.5). COD at the start of its quarter; the valuation date is the
start of the quarter after the forecast origin (same convention as financial_impact.core).
"""

from __future__ import annotations

import calendar
from functools import lru_cache

import numpy as np
import pandas as pd

from .capacity import accreditation, bra_table, delivery_year_price, dy_label
from .spec import HERE, assumptions

BASE_YEAR = 2025
BASE_DATE = 2025.5                      # mid-point of the 2025 annual-average price level
DEFAULT_ESCALATION = 0.025
OPERATING_LIFE_YEARS = 25
LAST_CLEARED_DY_START = 2028            # 2028/29 is the last delivery year with a cleared auction (in the reference table)
CPI_CSV = HERE / "reference" / "cpi_u_annual_v1.csv"

LONG_RUN_CAPACITY = {
    "lr_cp_history": {"label": "HYPOTHETICAL: average Capacity Performance clearing price of delivery years 2018/19-2024/25 "
                               "for the zone's LDA, in 2025 dollars, held flat in real terms",
                      "delivery_years": list(range(2018, 2025))},
    "lr_forward_cleared_level": {"label": "HYPOTHETICAL: the 2025/26-2028/29 cleared level (in 2025 dollars via the escalation "
                                          "assumption) persists in real terms after 2028/29", "delivery_years": list(range(2025, 2029))},
    "lr_none": {"label": "HYPOTHETICAL: no capacity revenue after the last cleared delivery year", "delivery_years": []},
}
DEFAULT_LONG_RUN_CAPACITY = "lr_cp_history"


@lru_cache(maxsize=1)
def cpi() -> pd.Series:
    return pd.read_csv(CPI_CSV).set_index("year").cpi_u_annual_avg


def to_2025_dollars(nominal: float, year: int) -> float:
    c = cpi()
    if year not in c.index:
        raise KeyError(f"no CPI-U annual average for {year}")
    return float(nominal) * c[BASE_YEAR] / c[year]


def escalation_factor(at_date: float, g: float, base_date: float = BASE_DATE) -> float:
    return (1.0 + g) ** (at_date - base_date)


def quarter_to_date(q: str) -> float:
    from financial_impact.core import quarter_index
    i = quarter_index(q)
    return i // 4 + (i % 4) / 4.0


# ------------------------------------------------------------------ capacity: cleared (nominal) and long-run (2025$)
def long_run_capacity_real(zone: str, case: str, g: float, b=None) -> float:
    """$/kW-yr of nameplate in 2025 dollars for the hypothetical long-run capacity case."""
    spec_ = LONG_RUN_CAPACITY[case]
    if not spec_["delivery_years"]:
        return 0.0
    b = bra_table() if b is None else b
    acc = accreditation(case="base")
    vals = []
    for y0 in spec_["delivery_years"]:
        p = delivery_year_price(zone, dy_label(y0), b)["price"]
        if np.isnan(p):
            continue
        mid = y0 + 0.5 + 5 / 12               # delivery year June y0 - May y0+1: mid-point about Dec 1 of y0
        if y0 + 1 <= BASE_YEAR:               # historical: deflate with CPI (average of the two calendar years)
            real = p * (cpi()[BASE_YEAR] / ((cpi()[y0] + cpi()[y0 + 1]) / 2))
        else:                                 # cleared future delivery year: deflate with the escalation assumption
            real = p / escalation_factor(mid, g)
        vals.append(real * 365 / 1000 * acc)
    return float(np.mean(vals)) if vals else float("nan")


def capacity_for_period(zone: str, start: float, end: float, eligible: bool, lr_real: float, g: float, b=None) -> dict:
    """Nominal capacity revenue ($/kW) earned between two decimal dates, month by month.
    Cleared delivery years (<= 2028/29): cleared price x days x that year's ELCC, unescalated (already nominal).
    Later months: hypothetical long-run 2025$ value x days/365 x escalation to the month mid-point."""
    if not eligible:
        return {"cleared": 0.0, "long_run": 0.0, "status": "energy_only_eris_no_capacity"}
    b = bra_table() if b is None else b
    cleared = long_run = 0.0
    t = start
    while t < end - 1e-9:
        y = int(np.floor(t + 1e-9))
        m = int(round((t - y) * 12)) + 1
        days = calendar.monthrange(y, m)[1]
        nxt = y + m / 12
        dy0 = y if m >= 6 else y - 1
        if dy0 <= LAST_CLEARED_DY_START:
            p = delivery_year_price(zone, dy_label(dy0), b)["price"]
            acc = accreditation(dy_label(dy0), "delivery_year") if dy0 >= 2025 else accreditation(case="base")
            cleared += p * days / 1000 * acc
        else:
            long_run += lr_real * days / 365 * escalation_factor((t + nxt) / 2, g)
        t = nxt
    return {"cleared": cleared, "long_run": long_run, "status": "observed_cleared_and_hypothetical_long_run"}


# ------------------------------------------------------------------ real baseline and nominal schedule
def real_baseline(energy: pd.DataFrame, zone: str, years, gas_basis="state_delivered",
                  heat_rate_case="frozen_new_plant", min_years: int = 5) -> dict:
    """Energy components in 2025 dollars per kW-yr (mean over the scenario's covered years), plus the nominal audit."""
    e = energy[(energy.zone == zone) & (energy.gas_basis == gas_basis) & (energy.heat_rate_case == heat_rate_case)
               & energy.year.isin(years) & energy.gas_covered]
    if len(e) < (1 if len(years) == 1 else min_years):
        return {"status": "unsupported", "years_used": e.year.tolist()}
    cols = ["energy_revenue", "fuel_expense", "vom_expense", "energy_margin"]
    audit = []
    real = {c: 0.0 for c in cols}
    for r in e.itertuples():
        row = {"year": int(r.year), "cpi_factor_to_2025": cpi()[BASE_YEAR] / cpi()[r.year]}
        for c in cols:
            nom = getattr(r, c) / 1000.0
            row[f"{c}_nominal"] = nom
            row[f"{c}_2025usd"] = to_2025_dollars(nom, r.year)
            real[c] += row[f"{c}_2025usd"] / len(e)
        audit.append(row)
    return {"status": "calculated", "years_used": e.year.tolist(), "per_kw_2025usd": real,
            "mwh_per_mw": float(e.mwh_per_mw.mean()), "capacity_factor": float(e.capacity_factor.mean()),
            "nominal_audit": audit}


def fixed_om_2025(case: str = "base") -> float:
    f = assumptions()["fixed_om"]
    v = f["base_usd_per_kw_yr"] if case == "base" else f["alternative_usd_per_kw_yr"]
    return to_2025_dollars(v, f["dollar_year"])


def schedule(baseline: dict, zone: str, cod_date: float, valuation_date: float, rate: float, g: float = DEFAULT_ESCALATION,
             capacity_eligible: bool = True, long_run_case: str = DEFAULT_LONG_RUN_CAPACITY, fom_case: str = "base",
             life: int = OPERATING_LIFE_YEARS, b=None) -> pd.DataFrame:
    """Nominal $/kW cash flows for each operating year and their PV at the valuation date (nominal rate)."""
    b = bra_table() if b is None else b
    lr = long_run_capacity_real(zone, long_run_case, g, b)
    k = baseline["per_kw_2025usd"]
    fom = fixed_om_2025(fom_case)
    rows = []
    for yr in range(1, life + 1):
        start, end = cod_date + yr - 1, cod_date + yr
        esc = escalation_factor((start + end) / 2, g)
        cap = capacity_for_period(zone, start, end, capacity_eligible, lr, g, b)
        t = end - valuation_date
        df = (1 + rate) ** (-t)
        row = {"operating_year": yr, "period_start": start, "period_end": end, "t_years_from_valuation": t,
               "escalation_factor": esc,
               "energy_revenue": k["energy_revenue"] * esc, "fuel_expense": k["fuel_expense"] * esc,
               "vom_expense": k["vom_expense"] * esc, "energy_margin": k["energy_margin"] * esc,
               "capacity_cleared": cap["cleared"], "capacity_long_run": cap["long_run"],
               "fixed_om": fom * esc}
        row["capacity_revenue"] = row["capacity_cleared"] + row["capacity_long_run"]
        row["operating_cash_flow"] = row["energy_margin"] + row["capacity_revenue"] - row["fixed_om"]
        row["discount_factor"] = df
        row["pv"] = row["operating_cash_flow"] * df
        rows.append(row)
    s = pd.DataFrame(rows)
    s.attrs.update({"long_run_capacity_2025usd_per_kw_yr": lr, "fixed_om_2025usd": fom, "escalation": g,
                    "nominal_discount_rate": rate})
    return s


def pv_per_kw(baseline: dict, zone: str, cod_date: float, valuation_date: float, rate: float, **kw) -> float:
    return float(schedule(baseline, zone, cod_date, valuation_date, rate, **kw).pv.sum())

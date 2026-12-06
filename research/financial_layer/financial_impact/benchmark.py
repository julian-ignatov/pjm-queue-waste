"""Historical zonal day-ahead LMP benchmark for the prototype (read-only, via pjm_pricing.PriceStore).

Flat price scenario: hour-weighted mean of the validated zonal DA LMP over BENCHMARK_YEARS. It is not a
technology-captured price and not a forecast. PJM-RTO is never substituted; any year that is not fully
covered makes the benchmark unavailable. PJM Data Miner-derived: local research mode only.
"""

from __future__ import annotations

BENCHMARK_YEARS = tuple(range(2019, 2026))
NO_LOCAL_PRICES = "PJM price data isn't on this machine. Use your own price."


def local_prices_available(data_dir=None) -> bool:
    """True if the local validated PJM price copy (data/raw/pjm_lmp, git-ignored) is on this machine."""
    from pathlib import Path

    from pjm_pricing import prices
    return Path(data_dir or prices.DEFAULT_DATA).is_dir()


def zonal_benchmark(pricing_pnode_id, store=None, years=BENCHMARK_YEARS) -> dict:
    from pjm_pricing.prices import CoverageError, PricingZoneError, PriceStore  # local, read-only
    store = store or PriceStore()
    basis = {"basis": "historical_zonal_da", "years": [years[0], years[-1]],
             "source": "PJM Data Miner 2 da_hrl_lmps, validated zonal aggregate (local research copy)",
             "definition": f"hour-weighted mean of hourly day-ahead LMP, {years[0]}-{years[-1]}",
             "label": "historical flat-price benchmark; not a captured price, not a forecast, not a contract price"}
    try:
        z = store.zone(pricing_pnode_id)
        a = store.annual(pricing_pnode_id)
    except PricingZoneError as e:
        return {**basis, "status": "unavailable", "reason": str(e)}
    a = a[a.year.isin(years)]
    missing = sorted(set(years) - set(a.year))
    incomplete = sorted(a.loc[a.coverage_status != "complete", "year"].tolist())
    if missing or incomplete:
        return {**basis, "status": "unavailable", "zone": z.canonical_zone_id,
                "reason": f"Validated {z.canonical_zone_id} prices do not fully cover {years[0]}-{years[-1]} "
                          f"(missing {missing or 'none'}, incomplete {incomplete or 'none'}). PJM-RTO is not substituted."}
    hours = float(a.observed_hours.sum())
    value = float((a.avg_lmp * a.observed_hours).sum() / hours)
    return {**basis, "status": "available", "value": value, "zone": z.canonical_zone_id,
            "pricing_pnode_id": int(z.name), "pnode_name": z.pjm_pnode_name, "hours": int(hours)}


def user_price(value) -> dict:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return {"basis": "user_entered", "status": "unavailable", "reason": "Enter an illustrative price ($/MWh)."}
    if not (-1000 <= v <= 1000):
        return {"basis": "user_entered", "status": "unavailable", "reason": "Illustrative price must be between -1,000 and 1,000 $/MWh."}
    return {"basis": "user_entered", "status": "available", "value": v,
            "label": "user-entered illustrative price (hypothetical); not PJM data"}

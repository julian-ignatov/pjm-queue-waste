"""Read-only access to validated PJM day-ahead zonal prices, keyed by `pricing_pnode_id`.

* Reads only local validated files produced by lmp_ingest (data/raw/pjm_lmp/validated, derived/). It never
  calls the PJM API, so it is safe to use from the Comparison/Simulation runtime.
* Accepts only the 21 transmission-zone pricing nodes in pricing_zones_v1. PJM-RTO (pnode 1) is never
  substituted for a missing zone; it is reachable only through `system_benchmark_*` and is labelled as such.
* Requests outside a zone's validated coverage raise CoverageError instead of returning partial data
  silently; `coverage()` reports what exists.

Every statistic here is a market price statistic, not a plant's realized revenue.
"""

from __future__ import annotations

import glob
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DEFAULT_DATA = REPO / "data" / "raw" / "pjm_lmp"
ZONES_CSV = HERE / "reference" / "pricing_zones_v1.csv"
SYSTEM_RTO = 1
HOURLY_COLS = ["ts_utc", "datetime_beginning_ept", "ept_date", "year", "month", "pnode_id", "pnode_name",
               "system_energy_price_da", "congestion_price_da", "marginal_loss_price_da", "total_lmp_da",
               "version_nbr"]


class PricingZoneError(LookupError):
    """pricing_pnode_id is missing or not one of the 21 validated transmission-zone pricing nodes."""


class CoverageError(LookupError):
    """Requested period lies (partly) outside the zone's validated price coverage."""


@dataclass(frozen=True)
class Provenance:
    pricing_pnode_id: int
    canonical_zone_id: str
    pjm_pnode_name: str
    price_coverage_start: str
    price_coverage_end: str
    lookup_version: str
    source: str
    feed: str = "PJM Data Miner 2 da_hrl_lmps (validated by lmp_ingest)"
    basis: str = "day-ahead hourly LMP; market statistic, not plant realized revenue"


class PriceStore:
    def __init__(self, data_dir: Path | str = DEFAULT_DATA, zones_csv: Path | str = ZONES_CSV):
        self.data = Path(data_dir)
        self.zones = pd.read_csv(zones_csv, dtype={"pricing_pnode_id": "int64"}, keep_default_na=False)
        self._by_id = self.zones.set_index("pricing_pnode_id")

    # ------------------------------------------------------------------ identity
    def zone(self, pricing_pnode_id) -> pd.Series:
        if pricing_pnode_id is None or str(pricing_pnode_id).strip() == "":
            raise PricingZoneError("No pricing zone selected: financial analysis needs a confirmed pricing_pnode_id.")
        try:
            pid = int(pricing_pnode_id)
        except (TypeError, ValueError):
            raise PricingZoneError(f"pricing_pnode_id {pricing_pnode_id!r} is not an integer pnode ID") from None
        if pid not in self._by_id.index:
            hint = " (PJM-RTO is a system aggregate, not a transmission zone)" if pid == SYSTEM_RTO else ""
            raise PricingZoneError(f"pnode {pid} is not one of the 21 validated transmission-zone pricing nodes{hint}")
        return self._by_id.loc[pid]

    def provenance(self, pricing_pnode_id) -> Provenance:
        z = self.zone(pricing_pnode_id)
        return Provenance(int(z.name), z.canonical_zone_id, z.pjm_pnode_name, z.price_coverage_start,
                          z.price_coverage_end, z.lookup_version, z.source)

    def coverage(self, pricing_pnode_id) -> dict:
        z = self.zone(pricing_pnode_id)
        return {"pricing_pnode_id": int(z.name), "start": z.price_coverage_start, "end": z.price_coverage_end,
                "first_price_day": z.first_price_day, "validated_hours": int(z.validated_hours_in_window),
                "limitations": z.known_limitations}

    def _check_years(self, z: pd.Series, y0: int, y1: int, month: int | None = None) -> None:
        start, end = z.price_coverage_start, z.price_coverage_end
        lo = f"{y0:04d}-{month or 1:02d}-01"
        hi = f"{y1:04d}-{month or 12:02d}-28"
        # A period with no overlap raises. A partly covered period (e.g. EKPC 2013) is returned with its
        # `coverage_status` (complete_since_location_began / incomplete) so the caller sees the restriction.
        if hi[:7] < start[:7] or lo[:7] > end[:7]:
            raise CoverageError(f"{z.canonical_zone_id} validated prices cover {start}..{end}; requested {lo[:7]}..{hi[:7]}")

    # ------------------------------------------------------------------ hourly
    def hourly(self, pricing_pnode_id, start: str, end: str) -> pd.DataFrame:
        """Validated hourly rows for Eastern operating days start..end (YYYY-MM-DD, inclusive), UTC-keyed."""
        z = self.zone(pricing_pnode_id)
        if start < z.price_coverage_start or end > z.price_coverage_end:
            raise CoverageError(f"{z.canonical_zone_id} validated prices cover {z.price_coverage_start}.."
                                f"{z.price_coverage_end}; requested {start}..{end}")
        return self._hourly(int(z.name), start, end).copy()

    def _hourly(self, pid: int, start: str, end: str) -> pd.DataFrame:
        months = pd.period_range(start[:7], end[:7], freq="M")
        files = [self.data / "validated" / "da_hrl_lmps" / f"year={p.year:04d}" / f"month={p.month:02d}" /
                 f"pnode_{pid}.parquet" for p in months]
        missing = [str(f) for f in files if not f.exists()]
        if missing:
            raise CoverageError(f"validated partitions missing for pnode {pid}: {missing[:3]}")
        d = pd.concat((pd.read_parquet(f, columns=HOURLY_COLS) for f in files), ignore_index=True)
        d = d[(d.ept_date.astype(str) >= start) & (d.ept_date.astype(str) <= end)]
        return d.sort_values("ts_utc").reset_index(drop=True)

    # ------------------------------------------------------------------ monthly / annual
    @lru_cache(maxsize=2)
    def _panel(self, level: str) -> pd.DataFrame:
        f = sorted(glob.glob(str(self.data / "derived" / f"lmp_da_zone_{level}_*.parquet")))
        if not f:
            raise FileNotFoundError(f"no derived {level} panel; run `py -m lmp_ingest annual`")
        return pd.read_parquet(f[-1])

    def annual(self, pricing_pnode_id, year: int | None = None) -> pd.DataFrame:
        z = self.zone(pricing_pnode_id)
        p = self._panel("year")
        p = p[p.pnode_id == int(z.name)]
        if year is not None:
            self._check_years(z, year, year)
            p = p[p.year == year]
        return p.reset_index(drop=True)

    def monthly(self, pricing_pnode_id, year: int | None = None, month: int | None = None) -> pd.DataFrame:
        z = self.zone(pricing_pnode_id)
        p = self._panel("month")
        p = p[p.pnode_id == int(z.name)]
        if year is not None:
            self._check_years(z, year, year, month)
            p = p[p.year == year]
            if month is not None:
                p = p[p.month == month]
        return p.reset_index(drop=True)

    def annual_all_zones(self) -> pd.DataFrame:
        p = self._panel("year")
        return p[p.pnode_id.isin(self._by_id.index)].reset_index(drop=True)

    # ------------------------------------------------------------------ explicit system benchmark
    def system_benchmark_annual(self) -> pd.DataFrame:
        """PJM-RTO annual statistics, explicitly labelled. Never a stand-in for a zone."""
        p = self._panel("year")
        return p[p.pnode_id == SYSTEM_RTO].assign(role="system_benchmark_not_a_zone").reset_index(drop=True)

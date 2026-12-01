"""Paths and fixed settings for the CC dispatch validation pilot."""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
FIN = HERE.parent
REPO = FIN.parents[1]
CAMPD = REPO / "data" / "raw" / "campd"                 # git-ignored
FACILITY_DIR = CAMPD / "source" / "facility"
HOURLY_DIR = CAMPD / "hourly_filtered"                  # pilot-facility rows only, per state-year
OUT = FIN / "outputs" / "gas_dispatch"                  # git-ignored
CC_SAMPLE = FIN / "outputs" / "gas_cc_estimation_sample_v1.parquet"
PILOT_CSV = HERE / "reference" / "pilot_plants_v1.csv"

BULK = "https://api.epa.gov/easey/bulk-files"
YEARS = range(2019, 2026)
TRAIN_YEARS = range(2019, 2023)
TEST_YEARS = range(2023, 2026)
UA = "research-client/1.0 (public data download)"

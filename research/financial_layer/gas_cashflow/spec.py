"""Frozen dispatch spec and documented assumptions (read-only)."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIN = HERE.parent
SPEC_PATH = HERE / "reference" / "dispatch_spec_v1.json"
ASSUMPTIONS_PATH = HERE / "reference" / "assumptions_v1.json"
OUT = FIN / "outputs" / "gas_cashflow"           # git-ignored
BRA_CSV = FIN / "reference" / "pjm_bra_prices.csv"
YEARS = range(2013, 2026)


@lru_cache(maxsize=1)
def spec() -> dict:
    s = json.loads(SPEC_PATH.read_text())
    s["availability"] = {int(k): float(v) for k, v in s["availability_by_month"].items()}
    return s


@lru_cache(maxsize=1)
def assumptions() -> dict:
    return json.loads(ASSUMPTIONS_PATH.read_text())


def spec_fingerprint() -> str:
    return hashlib.sha256(SPEC_PATH.read_bytes()).hexdigest()[:16]

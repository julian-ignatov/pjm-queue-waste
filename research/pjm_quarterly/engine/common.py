"""Shared paths, quarter helpers and canonical serialization for the pjm_beta engine. Research only."""

import hashlib
import json
import math
import sys
from pathlib import Path

import pandas as pd

ENGINE_DIR = Path(__file__).resolve().parent
RESEARCH_DIR = ENGINE_DIR.parent                     # research/pjm_quarterly
ROOT = RESEARCH_DIR.parents[1]
MODEL_DIR = ROOT / "model"
OUT = RESEARCH_DIR / "outputs" / "engine"            # artifacts, snapshots, exports: committed; test results/logs: git-ignored
ARTIFACTS = OUT / "artifacts"
SNAPSHOTS = OUT / "data"
EXPORTS = OUT / "exports"

if str(MODEL_DIR) not in sys.path:                   # reuse production pjmq code unchanged
    sys.path.insert(0, str(MODEL_DIR))


def q(x):
    """Quarter Period from 'YYYYQn', a date string, a Timestamp or a Period; None stays None."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or x is pd.NaT:
        return None
    if isinstance(x, pd.Period):
        return x.asfreq("Q")
    s = str(x).strip()
    if s in ("", "NaT", "nan", "None"):
        return None
    if "Q" in s and len(s) == 6:
        return pd.Period(s, freq="Q")
    return pd.Timestamp(s).to_period("Q")


def qstr(p):
    return None if p is None else str(p)


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        return round(o, 6)
    if hasattr(o, "item"):                       # numpy scalar
        return _clean(o.item())
    if isinstance(o, pd.Period):
        return str(o)
    return o


def dumps(obj):
    """Canonical JSON: sorted keys, fixed float rounding, no NaN. Byte-stable for identical inputs."""
    return json.dumps(_clean(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

"""Paths and tunables. Everything is overridable by environment variable.

Data layout (all under data/raw/pjm_lmp/, which is git-ignored by the repo's `data/raw/` rule):

    raw/<feed>/<pull_id>/pages.parquet                        rows exactly as received
    staging/<feed>/<pull_id>.parquet                          typed + deterministic dedup, pre-validation
    validated/<feed>/year=YYYY/month=MM/pnode_<id>.parquet    only data that passed validation
    validated/<feed>/_superseded/...                          prior validated files replaced by accepted revisions
    quarantine/<feed>/<pull_id>/                              staging copy + diagnostics of a failed validation
    manifests/<feed>/<pull_id>.json                           one manifest per pull (pass or fail)
    debug/<feed>/<pull_id>/page_XXXX.json                     optional raw response dumps (no headers, no key)
    discovery/                                                archive-probe reports (metadata only)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PKG = Path(__file__).resolve().parent
REPO_ROOT = PKG.parents[2]
API_BASE = "https://api.pjm.com/api/v1"
FEED_DA = "da_hrl_lmps"


def _f(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass
class Settings:
    api_base: str = API_BASE
    env_file: Path = field(default_factory=lambda: Path(os.environ.get("PJM_ENV_FILE", REPO_ROOT / ".env")))
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("PJM_LMP_DIR", REPO_ROOT / "data" / "raw" / "pjm_lmp")))
    # Throttle: minimum spacing between ANY two requests (retries included). PJM limits
    # non-member API accounts to 6 requests/minute (members: 600/min). 10.5 s keeps a
    # non-member key under the cap in theory, but a live run on 2026-11-26 still drew one 429 at 10.5 s
    # spacing, so the default is 12.5 s (4.8/min). Members may lower PJM_MIN_INTERVAL_S.
    min_interval_s: float = field(default_factory=lambda: _f("PJM_MIN_INTERVAL_S", 12.5))
    connect_timeout_s: float = field(default_factory=lambda: _f("PJM_CONNECT_TIMEOUT_S", 15))
    read_timeout_s: float = field(default_factory=lambda: _f("PJM_READ_TIMEOUT_S", 120))
    max_retries: int = field(default_factory=lambda: int(_f("PJM_MAX_RETRIES", 5)))
    backoff_base_s: float = field(default_factory=lambda: _f("PJM_BACKOFF_BASE_S", 5))
    backoff_max_s: float = field(default_factory=lambda: _f("PJM_BACKOFF_MAX_S", 120))
    row_count: int = field(default_factory=lambda: int(_f("PJM_ROW_COUNT", 50000)))
    max_pages: int = field(default_factory=lambda: int(_f("PJM_MAX_PAGES", 500)))
    debug_dump: bool = field(default_factory=lambda: os.environ.get("PJM_DEBUG_DUMP", "0") == "1")
    # LMP identity tolerance in $/MWh for |total - (system + congestion + loss)|. PJM publishes each
    # component rounded to 6 decimals, so honest rounding leaves at most ~2e-6; 0.01 is a deliberately
    # loose ceiling that still catches any real component error (one cent per MWh).
    identity_tol: float = field(default_factory=lambda: _f("PJM_IDENTITY_TOL", 0.01))

    def path(self, *parts) -> Path:
        return Path(self.data_dir).joinpath(*parts)

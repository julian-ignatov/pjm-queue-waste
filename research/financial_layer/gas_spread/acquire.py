"""Download the public gas-price source files into data/raw/gas_prices/source/ (git-ignored) with a manifest.

Only EIA-hosted files are fetched. Electricity prices are never downloaded here (they come from lmp_ingest).
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone

from .config import SOURCE, source_files

UA = "research-client/1.0 (public data download)"


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(force: bool = False) -> dict:
    SOURCE.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in source_files():
        dest = SOURCE / item["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        status = "kept"
        if force or not dest.exists():
            req = urllib.request.Request(item["url"], headers={"User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    dest.write_bytes(r.read())
                status = "downloaded"
            except Exception as e:  # recorded, never silently replaced by another source
                rows.append({**item, "status": f"failed: {e}"})
                continue
            time.sleep(0.5)
        rows.append({**item, "status": status, "bytes": dest.stat().st_size, "sha256": sha256(dest),
                     "file_mtime_utc": datetime.fromtimestamp(dest.stat().st_mtime, timezone.utc).isoformat()})
    manifest = {"created_utc": datetime.now(timezone.utc).isoformat(), "files": rows}
    (SOURCE / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest

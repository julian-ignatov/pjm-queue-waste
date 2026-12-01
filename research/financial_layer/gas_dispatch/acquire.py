"""Stream CAMPD state-year hourly bulk files (public EPA data, no API key) and keep only pilot-facility rows.

The full state files (~10 GB for 7 states x 7 years) are never stored: each is read as a stream and only rows
whose Facility ID is a pilot plant are written to data/raw/campd/hourly_filtered/<state>_<year>.csv.gz
(git-ignored), with a manifest of bytes streamed, rows seen, rows kept and the source file's lastUpdated stamp.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .config import BULK, HOURLY_DIR, UA, YEARS
from .select import load


def _url(state: str, year: int) -> str:
    return f"{BULK}/emissions/hourly/state/emissions-hourly-{year}-{state.lower()}.csv"


def fetch_state_year(state: str, year: int, facility_ids: set[int], force: bool = False) -> dict:
    HOURLY_DIR.mkdir(parents=True, exist_ok=True)
    dest = HOURLY_DIR / f"{state}_{year}.csv.gz"
    meta = HOURLY_DIR / f"{state}_{year}.json"
    if dest.exists() and meta.exists() and not force:
        return json.loads(meta.read_text()) | {"status": "kept"}
    req = urllib.request.Request(_url(state, year), headers={"User-Agent": UA})
    h = hashlib.sha256()
    seen = kept = 0
    ids = {str(i) for i in facility_ids}
    with urllib.request.urlopen(req, timeout=120) as r:
        class Tee(io.RawIOBase):
            def readable(self):
                return True

            def readinto(self, b):
                chunk = r.read(len(b))
                h.update(chunk)
                b[:len(chunk)] = chunk
                return len(chunk)
        text = io.TextIOWrapper(io.BufferedReader(Tee(), 1 << 20), encoding="utf-8", newline="")
        rd = csv.reader(text)
        header = next(rd)
        col = header.index("Facility ID")
        tmp = dest.with_suffix(".tmp")
        with gzip.open(tmp, "wt", newline="", encoding="utf-8") as out:
            w = csv.writer(out)
            w.writerow(header)
            for row in rd:
                seen += 1
                if row[col] in ids:
                    w.writerow(row)
                    kept += 1
        tmp.replace(dest)
    m = {"state": state, "year": year, "url": _url(state, year), "source_sha256": h.hexdigest(),
         "rows_seen": seen, "rows_kept": kept, "facility_ids": sorted(facility_ids),
         "retrieved_utc": datetime.now(timezone.utc).isoformat()}
    meta.write_text(json.dumps(m, indent=1))
    return m | {"status": "downloaded"}


def fetch_all(years=YEARS, states=None, workers: int = 4) -> list[dict]:
    p = load()
    by_state = p.groupby("state").plant_id.apply(lambda s: set(int(x) for x in s)).to_dict()
    jobs = [(s, y) for s in (states or sorted(by_state)) for y in years]
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda j: _safe(j[0], j[1], by_state[j[0]]), jobs))
    (HOURLY_DIR / "manifest.json").write_text(json.dumps(res, indent=1))
    return res


def _safe(state, year, ids):
    try:
        m = fetch_state_year(state, year, ids)
        print(state, year, m["status"], m.get("rows_kept"), file=sys.stderr, flush=True)
        return m
    except Exception as e:  # recorded; no substitute source
        print(state, year, "FAILED", e, file=sys.stderr, flush=True)
        return {"state": state, "year": year, "status": f"failed: {e}"}

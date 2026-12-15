"""data/MANIFEST.csv: every tracked data file with its SHA-256, size, source, URL, retrieval date, licence and notes.

    .venv/bin/python scripts/data_manifest.py           # (re)write data/MANIFEST.csv from the tracked files
    .venv/bin/python scripts/data_manifest.py --check   # exit 1 if a tracked data file no longer matches the manifest

Raw inputs are marked FROZEN SNAPSHOT where the live source changes over time: re-downloading them will not
reproduce our numbers, so the committed copy is the input of record.
"""
import argparse
import csv
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "MANIFEST.csv"
COLS = ["path", "sha256", "bytes", "source", "url", "retrieved", "license", "notes"]
DATA_EXT = (".csv", ".json", ".jsonl", ".xlsx", ".parquet", ".pkl", ".xz", ".sha256")
SCOPE = ("data/", "out/dp/", "research/pjm_quarterly/outputs/", "web/data/")
SKIP = ("data/MANIFEST.csv",)

LBNL_LIC = "CC BY 4.0 (Lawrence Berkeley National Laboratory and GridTracker; attribute as in the site footer)"
PJM_LIC = ("pjm.com Terms of Use; redistribution of the export not confirmed. Committed for reproducibility in a "
           "private repository; review before making the repository public")
DERIVED_LBNL = "derived from LBNL Queued Up (CC BY 4.0)"
DERIVED_LBNL_PJM = "derived from LBNL Queued Up (CC BY 4.0) and the PJM queue exports (pjm.com Terms of Use)"

# (path prefix or exact path, source, url, retrieved, license, notes); first match wins
RULES = [
    ("data/raw/lbnl/LBNL_Ix_Queue_Data_File_thru2025.xlsx", "LBNL Queued Up: 2026 Edition (data through 2025)",
     "https://emp.lbl.gov/queues", "2026-08-28 (file date of the copy used)", LBNL_LIC,
     "Raw input of the whole pipeline (model/run.py, research/pjm_quarterly/00_build_cache.py)."),
    ("data/raw/lbnl/editions/", "LBNL Queued Up, earlier editions (data through 2020, 2021, 2022, 2023, 2024)",
     "https://emp.lbl.gov/queues", "2026-11-19 (file date of the copy used)", LBNL_LIC,
     "Read by out/dp/ticket13a.py (TC2 queue-date fix) and out/inventory/ticket11_inventory.py."),
    ("data/pjm_live/PlanningQueues_1.xlsx", "PJM Serial Service Request Status, Excel export",
     "https://www.pjm.com/planning/service-requests", "2026-11-27", PJM_LIC,
     "FROZEN SNAPSHOT: the live PJM queue changes daily; re-downloading will not reproduce our numbers. Read by "
     "17_pjm_live_extend.py and out/dp/ticket13c/13d/13f."),
    ("data/pjm_live/CycleProjects-All.xlsx", "PJM Cycle Service Request Status (TC1, TC2, C01), Excel export",
     "https://www.pjm.com/planning/service-requests", "2026-11-27", PJM_LIC,
     "FROZEN SNAPSHOT: the live PJM queue changes daily; re-downloading will not reproduce our numbers. Known status "
     "as of 2026Q3; read by 17_pjm_live_extend.py and out/dp/ticket13a-13h."),
    ("data/pjm_ia_patch.csv", "IA execution dates recovered by hand from FERC eLibrary filings (docket and accession "
     "number per row)", "https://elibrary.ferc.gov", "assembled by 2026-11-05", "Public FERC records",
     "FROZEN SNAPSHOT (hand repair): 1,228 PJM projects with blank LBNL IA dates; no script rebuilds it."),
    ("out/dp/ticket13d_gia_pdf_dates.csv", "Agreement dates read from the GIA/WMPA PDFs the PJM Cycle export links to "
     "(out/dp/ticket13d_gia_pdfs.py)", "PDF links in data/pjm_live/CycleProjects-All.xlsx", "2026-11 (Ticket 13d)",
     "Public FERC/PJM filings", "FROZEN SNAPSHOT: needs the PDFs online; reproduce.sh does not re-read them."),
    ("out/dp/dp_schedule.json", "Decision-point calendar of PJM's transition cycles, edited by hand (Tickets 13b-13d)",
     "", "", "Project-authored", "Hand input: the DP layer reads it; no script writes it."),
    ("research/pjm_quarterly/outputs/ticket7b_checks.json", "research/pjm_quarterly/22_ticket7b_checks.py", "", "",
     DERIVED_LBNL, "Committed input of engine.artifact --v2 (the script itself needs the v2 artifact: a cycle); "
     "reproduce.sh re-derives it after the v2 build and checks it is unchanged."),
    ("research/pjm_quarterly/outputs/cache.pkl", "research/pjm_quarterly/00_build_cache.py", "", "", DERIVED_LBNL,
     "Panel, projects and production fit."),
    ("research/pjm_quarterly/outputs/variants10.pkl.sha256", "SHA-256 of the decompressed variants10.pkl", "", "",
     DERIVED_LBNL, "Checked by scripts/setup.sh and scripts/compare_rebuild.py."),
    ("research/pjm_quarterly/outputs/variants10.pkl.xz", "research/pjm_quarterly/01_data_variants.py (xz -9)", "", "",
     DERIVED_LBNL, "179 MB pickle committed compressed; scripts/setup.sh restores the exact bytes."),
    ("research/pjm_quarterly/outputs/panel_ext2026q3", "research/pjm_quarterly/17_pjm_live_extend.py", "", "",
     DERIVED_LBNL_PJM, "Panel extended through 2026Q3 with the PJM exports."),
    ("research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v1/", "python -m engine.artifact", "", "", DERIVED_LBNL,
     "pjm_beta_v1 artifact; load_artifact(verify=True) checks every file against manifest.json."),
    ("research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/", "python -m engine.artifact --v2", "", "", DERIVED_LBNL,
     "pjm_beta_v2 artifact; load_artifact(verify=True) checks every file against manifest.json."),
    ("research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/", "python -m engine.v2dp (also built by "
     "out/dp/ticket13g.py and ticket13h.py)", "", "", DERIVED_LBNL_PJM,
     "pjm_beta_v2dp artifact served by the demo; its manifest SHA-256 seeds the Monte Carlo streams."),
    ("research/pjm_quarterly/outputs/engine/data/pjm_lbnl_thru2025_v1/", "python -m engine.artifact", "", "",
     DERIVED_LBNL, "Records snapshot for pjm_beta_v1 and pjm_beta_v2."),
    ("research/pjm_quarterly/outputs/engine/data/pjm_v2q_tc1patch_thru2025_v2/", "python -m engine.v2dp", "", "",
     DERIVED_LBNL_PJM, "Records snapshot for pjm_beta_v2dp."),
    ("research/pjm_quarterly/outputs/engine/exports/", "python -m engine.export", "", "", DERIVED_LBNL,
     "pjm_beta_v1 active-queue export; engine.tests compares against it."),
    ("research/pjm_quarterly/outputs/", "research/pjm_quarterly numbered scripts (see research/README.md)", "", "",
     DERIVED_LBNL, "Recorded research results."),
    ("out/dp/panel_pjm_v2q.parquet", "out/dp/ticket13a.py", "", "", DERIVED_LBNL_PJM, "v2q panel: training data of pjm_beta_v2dp."),
    ("out/dp/projects_pjm_v2q.pkl", "out/dp/ticket13a.py", "", "", DERIVED_LBNL_PJM, "v2q projects: records snapshot source."),
    ("out/dp/dp_table.csv", "out/dp/ticket13a.py", "", "", DERIVED_LBNL_PJM, ""),
    ("out/dp/loo_check.csv", "out/dp/ticket13a.py", "", "", DERIVED_LBNL_PJM, ""),
    ("out/dp/within_phase.csv", "out/dp/ticket13a.py", "", "", DERIVED_LBNL_PJM, ""),
    ("out/dp/date_fix.csv", "out/dp/ticket13a.py", "", "", DERIVED_LBNL_PJM, "TC2 queue-date fix."),
    ("out/dp/tc1_gia_lookup.csv", "out/dp/ticket13d.py", "", "", DERIVED_LBNL_PJM, "Audit trail of the TC1 agreement dates."),
    ("out/dp/dp_production.json", "out/dp/ticket13f.py", "", "", DERIVED_LBNL_PJM, "DP shares; copied into the v2dp artifact."),
    ("out/dp/population.json", "out/dp/ticket13f.py", "", "", DERIVED_LBNL_PJM, "Closed-queue rule; copied into the v2dp artifact."),
    ("out/dp/ticket13h_forecast_2025q4.csv", "out/dp/ticket13h.py", "", "", DERIVED_LBNL_PJM,
     "Published 13h forecast: the 29,440 project-quarter parity reference."),
    ("out/dp/ticket13", "out/dp/ticket13<letter>.py (by file name)", "", "", DERIVED_LBNL_PJM, ""),
    ("data/realized_waste.json", "model/run.py", "", "", DERIVED_LBNL, "Landing page."),
    ("data/drivers.json", "model/run.py", "", "", DERIVED_LBNL, ""),
    ("data/estimator_lookup.json", "model/run.py", "", "", DERIVED_LBNL, "Not read by the site."),
    ("data/forecast.json", "model/run.py", "", "", DERIVED_LBNL, "Not read by the site."),
    ("data/estimator_track.json", "research/export_estimator_track.py", "", "", DERIVED_LBNL, ""),
    ("web/data/queue_overview_v2dp.json", "research/export_queue_overview_v2dp.py", "", "", DERIVED_LBNL_PJM,
     "Queue screen (aggregates only)."),
]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rows():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    out = []
    for f in sorted(files):
        if not f.startswith(SCOPE) or not f.endswith(DATA_EXT) or f in SKIP:
            continue
        rule = next((r for r in RULES if f == r[0] or (not r[0].endswith((".xlsx", ".csv", ".json", ".pkl", ".parquet", ".xz", ".sha256"))
                                                       and f.startswith(r[0]))), None)
        if rule is None:
            rule = (f, "UNKNOWN", "", "", "", "no manifest rule")
        src = rule[1]
        if src.startswith("out/dp/ticket13<letter>"):
            src = "out/dp/" + Path(f).name.split("_")[0] + ".py"
        out.append({"path": f, "sha256": sha(ROOT / f), "bytes": (ROOT / f).stat().st_size, "source": src, "url": rule[2],
                    "retrieved": rule[3], "license": rule[4], "notes": rule[5]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        want = {r["path"]: r for r in csv.DictReader(open(OUT, newline=""))}
        bad = []
        for p, r in want.items():
            f = ROOT / p
            if not f.exists():
                bad.append(f"{p}: missing")
            elif sha(f) != r["sha256"]:
                bad.append(f"{p}: SHA-256 differs")
        unknown = [r["path"] for r in rows() if r["path"] not in want]
        bad += [f"{p}: tracked but not in data/MANIFEST.csv" for p in unknown]
        print("\n".join(bad) if bad else f"data/MANIFEST.csv: {len(want)} files, all match")
        sys.exit(1 if bad else 0)
    rs = rows()
    with open(OUT, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rs)
    unk = [r["path"] for r in rs if r["source"] == "UNKNOWN"]
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rs)} files, {sum(r['bytes'] for r in rs) / 1e6:.1f} MB" +
          (f"; NO RULE for {unk}" if unk else ""))


if __name__ == "__main__":
    main()

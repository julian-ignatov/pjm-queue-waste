"""Build the canonical PJM pricing-zone lookup (v1) and the queue-zone -> pricing-zone crosswalk.

Inputs (all validated, none invented):
  ../lmp_ingest/reference/pnode_lookup_v1.csv   official aggregate pnode IDs/names (PJM xlsx + live pnode feed)
  data/raw/pjm_lmp/validated/...                 validated hourly DA LMPs -> observed coverage window
  engine meta (queue zone labels)                 the 29 LBNL 'utility' labels the pjm_beta_v1 support check uses

Outputs:
  reference/pricing_zones_v1.csv            21 transmission zones (PJM-RTO and MID-ATL/APS excluded on purpose)
  reference/queue_zone_crosswalk_v1.csv     every queue label -> pricing zone or "confirm_required"
  web/src/app/compare/pricingZones.ts       generated, display-only copy for the /compare form (no prices)

Run from research/financial_layer:  py -m pjm_pricing.build_lookup
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
FIN = HERE.parent
REPO = FIN.parents[1]
PNODES = FIN / "lmp_ingest" / "reference" / "pnode_lookup_v1.csv"
VALIDATED = REPO / "data" / "raw" / "pjm_lmp" / "validated" / "da_hrl_lmps"
OUT_ZONES = HERE / "reference" / "pricing_zones_v1.csv"
OUT_XWALK = HERE / "reference" / "queue_zone_crosswalk_v1.csv"
OUT_TS = REPO / "web" / "src" / "app" / "compare" / "pricingZones.ts"
LOOKUP_VERSION = "pricing_zones_v1"
WINDOW = ("2013-01-01", "2025-12-31")

# Descriptive utility names for each PJM transmission zone (the TO operating companies listed in
# ../02_zone_assignment.py TO_MAP). The official PJM pnode name is kept separately and is the identifier.
UTILITY = {
    "AECO": "Atlantic City Electric", "AEP": "American Electric Power", "APS": "Allegheny Power (FirstEnergy)",
    "ATSI": "American Transmission Systems (FirstEnergy)", "BGE": "Baltimore Gas and Electric",
    "COMED": "Commonwealth Edison", "DAY": "Dayton Power and Light (AES Ohio)", "DEOK": "Duke Energy Ohio/Kentucky",
    "DOM": "Dominion Energy Virginia", "DPL": "Delmarva Power and Light", "DUQ": "Duquesne Light",
    "EKPC": "East Kentucky Power Cooperative", "JCPL": "Jersey Central Power and Light",
    "METED": "Metropolitan Edison (FirstEnergy)", "OVEC": "Ohio Valley Electric Corporation", "PECO": "PECO Energy",
    "PENELEC": "Pennsylvania Electric (FirstEnergy)", "PEPCO": "Potomac Electric Power",
    "PPL": "PPL Electric Utilities", "PSEG": "Public Service Electric and Gas", "RECO": "Rockland Electric",
}

# Queue labels (LBNL 'utility', as used by the pjm_beta_v1 support check) -> pricing zone.
# exact_alias: the label is the same transmission zone under LBNL's spelling (one-to-one, 21 labels).
QUEUE_ALIAS = {"AEC": "AECO", "AEP": "AEP", "APS": "APS", "ATSI": "ATSI", "BGE": "BGE", "ComEd": "COMED",
               "DEOK": "DEOK", "DL": "DUQ", "DPL": "DPL", "Dayton": "DAY", "Dominion": "DOM", "EKPC": "EKPC",
               "JCPL": "JCPL", "ME": "METED", "OVEC": "OVEC", "PECO": "PECO", "PENELEC": "PENELEC",
               "PEPCO": "PEPCO", "PPL": "PPL", "PSEG": "PSEG", "RECO": "RECO"}
# Labels that are not a PJM transmission-zone aggregate. Never mapped automatically; the developer confirms.
# `research_candidate` is the mapping ../02_zone_assignment.py LBNL_UTIL uses for county evidence (shown, not applied).
QUEUE_CONFIRM = {
    "Duke": ("DEOK", "LBNL label 'Duke' alongside a separate 'DEOK' label; which Duke entity is meant is not documented"),
    "UGI": ("PPL", "UGI Utilities is a transmission owner but not a PJM pricing zone"),
    "ODEC": (None, "Old Dominion Electric Cooperative is not a PJM pricing zone; members span more than one zone"),
    "SMECO": (None, "Southern Maryland Electric Cooperative is not a PJM pricing zone"),
    "AMPT": (None, "AMP Transmission is not a PJM pricing zone; facilities span more than one zone"),
    "Essential Power": (None, "Not a PJM pricing zone"),
    "ITCI": (None, "ITC Interconnection is not a PJM pricing zone"),
    "RE": (None, "Label not documented in the LBNL data; not mapped"),
}


def queue_labels() -> list[str]:
    """Queue zone labels offered by the engine (support thresholds); falls back to the documented list."""
    try:
        import sys
        sys.path.insert(0, str(REPO / "research" / "pjm_quarterly"))
        from engine.api import meta  # read-only: the same option list the /compare form shows
        return list(meta()["options"]["zones"])
    except Exception:
        th = None
    zones = sorted((th or {}).get("zones", {})) if th else []
    zones = [z for z in zones if ";" not in z and z.lower() != "unknown"]
    return zones or sorted(set(QUEUE_ALIAS) | set(QUEUE_CONFIRM))


def coverage(pnode_id: int) -> tuple[str | None, str | None, int]:
    files = sorted(glob.glob(str(VALIDATED / "year=*" / "month=*" / f"pnode_{pnode_id}.parquet")))
    if not files:
        return None, None, 0
    d = pd.concat((pd.read_parquet(f, columns=["ept_date"]) for f in files))
    d = d[(d.ept_date.astype(str) >= WINDOW[0]) & (d.ept_date.astype(str) <= WINDOW[1])]
    return str(d.ept_date.min()), str(d.ept_date.max()), int(len(d))


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    lk = pd.read_csv(PNODES, dtype=str, keep_default_na=False)
    z = lk[lk.location_class == "zonal_aggregate"].copy()
    if len(z) != 21:
        raise SystemExit(f"expected 21 zonal aggregates in {PNODES.name}, found {len(z)}")
    rows = []
    for r in z.itertuples():
        pid = int(r.pnode_id)
        c0, c1, n = coverage(pid)
        first_price = max(pd.to_datetime(r.effective_date, format="%m/%d/%Y").date().isoformat(),
                          r.da_first_price_date_observed or "0000")
        lim = []
        if first_price > WINDOW[0]:
            lim.append(f"no PJM day-ahead prices before {first_price} (zone did not exist)")
        if r.zone_code in ("OVEC",):
            lim.append("no EIA solar/wind plants assigned to this zone in the research panel")
        rows.append({
            "canonical_zone_id": r.zone_code, "display_name": f"{UTILITY[r.zone_code]} ({r.zone_code})",
            "utility_name": UTILITY[r.zone_code], "pricing_pnode_id": pid, "pjm_pnode_name": r.pnode_name,
            "pjm_pnode_type": r.pjm_pnode_type, "pjm_pnode_subtype": r.pjm_pnode_subtype,
            "price_coverage_start": c0, "price_coverage_end": c1, "validated_hours_in_window": n,
            "first_price_day": first_price, "price_window": f"{WINDOW[0]}..{WINDOW[1]}",
            "source": f"{PNODES.name} ({r.lookup_version}); {r.sources}", "lookup_version": LOOKUP_VERSION,
            "known_limitations": "; ".join(lim),
        })
    zones = pd.DataFrame(rows).sort_values("canonical_zone_id").reset_index(drop=True)

    xw = []
    for lab in queue_labels():
        if lab in QUEUE_ALIAS:
            zid = QUEUE_ALIAS[lab]
            pid = int(zones.loc[zones.canonical_zone_id == zid, "pricing_pnode_id"].iloc[0])
            xw.append({"queue_zone": lab, "mapping_status": "exact_alias", "canonical_zone_id": zid,
                       "pricing_pnode_id": pid, "research_candidate": zid,
                       "note": "same transmission zone; LBNL spelling differs" if lab != zid else "same label"})
        else:
            cand, note = QUEUE_CONFIRM.get(lab, (None, "label not reviewed; not mapped"))
            xw.append({"queue_zone": lab, "mapping_status": "confirm_required", "canonical_zone_id": "",
                       "pricing_pnode_id": "", "research_candidate": cand or "", "note": note})
    xwalk = pd.DataFrame(xw)
    xwalk["lookup_version"] = LOOKUP_VERSION
    return zones, xwalk


def export_ts(zones: pd.DataFrame, xwalk: pd.DataFrame) -> None:
    zs = [{"id": r.canonical_zone_id, "name": r.display_name, "utility": r.utility_name,
           "pnodeId": int(r.pricing_pnode_id), "pnodeName": r.pjm_pnode_name,
           "coverageStart": r.price_coverage_start, "coverageEnd": r.price_coverage_end,
           "limitations": r.known_limitations} for r in zones.itertuples()]
    xw = {r.queue_zone: ({"status": "exact_alias", "zoneId": r.canonical_zone_id} if r.mapping_status == "exact_alias"
                         else {"status": "confirm_required", "note": r.note}) for r in xwalk.itertuples()}
    body = (
        "// GENERATED by research/financial_layer/pjm_pricing/build_lookup.py -- do not edit by hand.\n"
        f"// {LOOKUP_VERSION}: the 21 PJM transmission-zone pricing nodes (validated aggregate pnode IDs) and the\n"
        "// queue-zone crosswalk. Financial metadata only: nothing here is sent to the forecasting engine.\n\n"
        f'export const PRICING_LOOKUP_VERSION = "{LOOKUP_VERSION}";\n\n'
        "export type PricingZone = { id: string; name: string; utility: string; pnodeId: number; pnodeName: string;\n"
        "  coverageStart: string; coverageEnd: string; limitations: string };\n"
        "export type QueueZoneMapping = { status: \"exact_alias\"; zoneId: string } | { status: \"confirm_required\"; note: string };\n\n"
        f"export const PRICING_ZONES: PricingZone[] = {json.dumps(zs, indent=2)};\n\n"
        f"export const QUEUE_ZONE_CROSSWALK: Record<string, QueueZoneMapping> = {json.dumps(xw, indent=2)};\n")
    OUT_TS.write_text(body, encoding="utf-8")


def main():
    zones, xwalk = build()
    OUT_ZONES.parent.mkdir(parents=True, exist_ok=True)
    zones.to_csv(OUT_ZONES, index=False)
    xwalk.to_csv(OUT_XWALK, index=False)
    export_ts(zones, xwalk)
    print(zones[["canonical_zone_id", "pricing_pnode_id", "pjm_pnode_name", "price_coverage_start",
                 "price_coverage_end", "validated_hours_in_window"]].to_string(index=False))
    print(xwalk[["queue_zone", "mapping_status", "canonical_zone_id"]].to_string(index=False))


if __name__ == "__main__":
    main()

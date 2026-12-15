"""Layer 3, step 2: assign each PJM solar/wind EIA plant to a PJM transmission zone (pricing zone).

Research only. Row-level output goes to outputs/ (git-ignored).

Priority (no invented zones):
  M1 direct field   EIA-860 'RTO/ISO LMP Node Designation' when it literally names a PJM zone.
                    Numeric pnode IDs / bus names need PJM's pnode list (Data Miner, API key) -> recorded
                    as unresolved, not used.
  M2 documented     EIA-860 'Transmission or Distribution System Owner' when it is a PJM transmission owner
     mapping        (PJM zones are TO service territories). Map below; each entry is a TO operating company.
  M3 county         County -> zone distribution from LBNL Queued Up PJM records (field `utility` = TO zone of the
                    POI). Single-zone county = >=95% of >=3 queue records in one zone. Used as fallback and as an
                    independent cross-check of M2.
  Manual lookup: none performed here (validation only, later).

Classes:
  auto_direct / auto_to / auto_county  assigned automatically
  ambiguous     no usable M1/M2 and county spans several zones (or has <3 queue records)
  review        conflicting evidence (M2 vs single-zone M3 disagree) or owner is a non-PJM TO
Inputs: outputs/panel_plant_tech_year.parquet, LBNL_XLSX (not in Git)
"""

import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
LBNL = Path(os.environ.get("LBNL_XLSX", HERE.parents[1] / "data" / "raw" / "lbnl" / "LBNL_Ix_Queue_Data_File_thru2025.xlsx"))

# PJM transmission zones keyed by TO operating-company name patterns (EIA spelling varies).
TO_MAP = [
    (r"atlantic city electric", "AECO"),
    (r"appalachian power|ohio power|indiana michigan power|kentucky power|kingsport power|wheeling power|"
     r"columbus southern|aep generating|^american electric power", "AEP"),
    (r"potomac edison|west penn power|monongahela power|allegheny power", "APS"),
    (r"ohio edison|cleveland electric|toledo edison|pennsylvania power co|american transmission systems", "ATSI"),
    (r"baltimore gas", "BGE"),
    (r"commonwealth edison", "COMED"),
    (r"dayton power|aes ohio", "DAY"),
    (r"duke energy ohio|duke energy kentucky", "DEOK"),
    (r"virginia electric", "DOM"),
    (r"delmarva", "DPL"),
    (r"duquesne light", "DUQ"),
    (r"east kentucky power", "EKPC"),
    (r"jersey central", "JCPL"),
    (r"metropolitan edison", "METED"),
    (r"peco energy", "PECO"),
    (r"pennsylvania electric", "PENELEC"),
    (r"potomac electric power", "PEPCO"),
    (r"ppl electric", "PPL"),
    (r"public service elec", "PSEG"),
    (r"rockland electric", "RECO"),
    (r"ohio valley electric", "OVEC"),
]
# Transmission owners outside PJM: an EIA owner here contradicts BA=PJM -> review.
NON_PJM_TO = r"ameren|duke energy carolinas|duke energy progress|aep texas|american transmission co\b|" \
             r"northern indiana|consumers energy|dte |tennessee valley|louisville gas|kentucky utilities"
ZONES = sorted({z for _, z in TO_MAP})
LBNL_UTIL = {"Dominion": "DOM", "AEP": "AEP", "APS": "APS", "ComEd": "COMED", "PENELEC": "PENELEC", "JCPL": "JCPL",
             "PPL": "PPL", "DPL": "DPL", "AEC": "AECO", "PSEG": "PSEG", "ATSI": "ATSI", "ME": "METED", "EKPC": "EKPC",
             "Dayton": "DAY", "PECO": "PECO", "PEPCO": "PEPCO", "BGE": "BGE", "DEOK": "DEOK", "DL": "DUQ",
             "OVEC": "OVEC", "RECO": "RECO", "Duke": "DEOK", "PSEG; PSEG": "PSEG", "UGI": "PPL"}
# Not mapped (not a TO zone or ambiguous): ODEC, SMECO, Essential Power, ITCI, AMPT, RE, Unknown.


def norm_county(s):
    s = str(s).lower().replace("&amp;", "&")
    s = re.sub(r"\b(county|parish)\b", "", s)
    s = re.sub(r"[^a-z ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def to_zone(name):
    n = str(name).lower().replace("&amp;", "&")
    for pat, z in TO_MAP:
        if re.search(pat, n):
            return z
    return None


def direct_zone(nodes):
    hits = set()
    for v in str(nodes).split("|"):
        t = re.sub(r"[^A-Z]", "", v.upper())
        for z in ZONES + ["COMED", "DOMINION", "DAYTON"]:
            if t == z or t == "PJM" + z:
                hits.add({"DOMINION": "DOM", "DAYTON": "DAY"}.get(z, z))
    return hits.pop() if len(hits) == 1 else None


def classify_node(v):
    v = str(v).strip()
    if not v:
        return "blank"
    if re.fullmatch(r"PJM", v.upper().strip()):
        return "ISO_name_only"
    if re.fullmatch(r"\d{4,}", v):
        return "pnode_id_numeric"
    if re.search(r"\d+\s*KV", v.upper()):
        return "bus_name" if not re.match(r"\d{5,}\s", v) else "pnode_id_plus_bus"
    if direct_zone(v):
        return "zone_name"
    if re.search(r"HUB|DAYTON|WESTERN|EASTERN|DOMINION|N ILLINOIS|NEW JERSEY|OHIO", v.upper()):
        return "hub_or_aggregate"
    return "other_text"


def main():
    p = pd.read_parquet(OUT / "panel_plant_tech_year.parquet")
    p["county_n"] = p.county.map(norm_county)
    # plant level: latest year attributes; collect all node strings and all owner names across years
    last = p.sort_values("year").groupby(["plant_id", "tech"]).tail(1).copy()
    owners = p.groupby("plant_id").tdso_name.agg(lambda s: sorted(set(map(str, s.dropna()))))
    nodes = p.groupby("plant_id").lmp_node_values.agg(lambda s: "|".join(sorted({x for v in s for x in str(v).split("|") if x})))
    last["owners_all_years"] = last.plant_id.map(owners)
    last["owner_changed"] = last.owners_all_years.map(len) > 1
    last["node_all_years"] = last.plant_id.map(nodes)

    # node field classes (generator-year level via panel rows with any node)
    node_rows = []
    for t, v in zip(p.tech, p.lmp_node_values):
        for x in (str(v).split("|") if v else [""]):
            node_rows.append((t, classify_node(x)))
    nc = pd.DataFrame(node_rows, columns=["tech", "node_class"])

    # M3 evidence from LBNL
    q = pd.read_excel(LBNL, sheet_name="03. Complete Queue Data", header=1)
    q = q[q.region.eq("PJM")].copy()
    q["zone"] = q.utility.map(LBNL_UTIL)
    q["county_n"] = q.county.map(norm_county)
    ev = q.dropna(subset=["zone"]).groupby(["state", "county_n", "zone"]).size().rename("n").reset_index()
    tot = ev.groupby(["state", "county_n"]).n.transform("sum")
    ev["share"] = ev.n / tot
    ev["tot"] = tot
    top = ev.sort_values("share", ascending=False).groupby(["state", "county_n"]).head(1)
    cmap = {(r.state, r.county_n): (r.zone, r.share, r.tot) for r in top.itertuples()}
    zones_in = ev.groupby(["state", "county_n"]).zone.agg(lambda s: "|".join(sorted(s)))

    res = []
    for r in last.itertuples():
        z1 = direct_zone(r.node_all_years)
        z2s = {to_zone(o) for o in r.owners_all_years} - {None}
        z2 = z2s.pop() if len(z2s) == 1 else None
        nonpjm = any(re.search(NON_PJM_TO, str(o).lower()) for o in r.owners_all_years)
        zc, sh, n = cmap.get((r.state, r.county_n), (None, np.nan, 0))
        single = zc is not None and sh >= 0.95 and n >= 3
        if z1:
            cls, zone, method = "auto_direct", z1, "M1_node_field_zone_name"
        elif z2 and (not single or zc == z2):
            cls, zone, method = "auto_to", z2, "M2_TO_owner" + ("+M3_agrees" if single else "")
        elif z2 and single and zc != z2:
            cls, zone, method = "review", None, f"conflict_TO={z2}_county={zc}"
        elif nonpjm:
            cls, zone, method = "review", (zc if single else None), "owner_is_non_PJM_TO"
        elif single:
            cls, zone, method = "auto_county", zc, "M3_county_single_zone"
        else:
            cls, zone, method = "ambiguous", None, f"county_zones={zones_in.get((r.state, r.county_n), 'none')}"
        res.append(dict(plant_id=r.plant_id, tech=r.tech, nameplate_mw=r.nameplate_mw, state=r.state,
                        county=r.county, tdso_latest=r.tdso_name, owner_changed=r.owner_changed,
                        zone_M1=z1, zone_M2=z2, zone_M3=zc if single else None, m3_share=sh, m3_n=n,
                        zone_class=cls, pjm_zone=zone, zone_method=method))
    z = pd.DataFrame(res)
    z.to_parquet(OUT / "zone_assignment.parquet", index=False)

    lines = []
    for t, g in z.groupby("tech"):
        lines.append(f"== {t}: plants={len(g)}, MW={g.nameplate_mw.sum():.0f}")
        vc = g.zone_class.value_counts()
        mw = g.groupby("zone_class").nameplate_mw.sum()
        for k in ["auto_direct", "auto_to", "auto_county", "ambiguous", "review"]:
            lines.append(f"   {k:12s} {vc.get(k,0):5d} plants ({vc.get(k,0)/len(g):6.1%})  MW share {mw.get(k,0)/g.nameplate_mw.sum():6.1%}")
        both = g.dropna(subset=["zone_M2", "zone_M3"])
        lines.append(f"   M2 vs M3 concordance where both exist: {(both.zone_M2==both.zone_M3).mean():.1%} (n={len(both)})")
        lines.append(f"   owner changed across years: {g.owner_changed.mean():.1%}")
        lines.append(f"   zones: {g.pjm_zone.value_counts().to_dict()}")
        lines.append(f"   review reasons: {g[g.zone_class=='review'].zone_method.str.replace(r'=.*','',regex=True).value_counts().to_dict()}")
        lines.append(f"   ambiguous examples: {g[g.zone_class=='ambiguous'].zone_method.value_counts().head(6).to_dict()}")
        lines.append(f"   node field classes (plant-tech-year x node values): {nc[nc.tech==t].node_class.value_counts(normalize=True).round(3).to_dict()}")
    txt = "\n".join(lines)
    print(txt)
    (OUT / "02_zone_summary.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()

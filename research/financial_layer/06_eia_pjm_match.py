"""Layer 3, step 6: EIA-860/923 plants x validated PJM zonal day-ahead prices (research panel, no regressions).

Research only. Row-level outputs go to outputs/ (git-ignored). PJM-derived columns are not for redistribution.

  py 06_eia_pjm_match.py gas923     read EIA-923 natural-gas generation rows (2013-2025) -> outputs/_raw_g923_gas.parquet
  py 06_eia_pjm_match.py build      zone assignment (solar, wind, gas) + matched panel + match-rate summary

Zone evidence (no zone is ever assigned from the state alone):
  M1  EIA-860 'RTO/ISO LMP Node Designation' literally names a PJM zone                -> high
  M2  EIA-860 transmission/distribution owner is a PJM transmission-owner operating company
      (02_zone_assignment.TO_MAP), consistent across all years the plant reports        -> high if M3 agrees, else medium
  M3  county where >= 95% of >= 3 PJM queue records sit in one zone (LBNL)              -> low_provisional when alone
  Conflicts, non-PJM owners and multi-zone counties stay unassigned (`review` / `ambiguous`).
Solar and wind reuse the existing assignment (outputs/zone_assignment.parquet, built by 02 with the full LBNL file).
Gas plants are new here: same M1/M2 rules; M3 uses the county x utility evidence in the pjm_beta_v1 records
snapshot (the LBNL workbook is not on this machine), with the same 95% / 3-record rule.

Matched panel = plant x technology x year rows whose zone confidence is high or medium (column groups:
plant_* characteristics, gen_* EIA-923 generation observations, price_* PJM market prices, match_* provenance).
Annual average LMP is a market statistic. Nothing here multiplies generation by price.
"""

from __future__ import annotations

import glob
import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
ROOT = HERE.parents[1]
EIA = ROOT / "data" / "raw" / "eia"
YEARS = range(2013, 2026)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
GAS_PM = {"CT", "CA", "CS", "GT", "ST", "IC"}
sys.path.insert(0, str(HERE))
from pjm_pricing.prices import PriceStore  # noqa: E402


def _load_02():
    spec = importlib.util.spec_from_file_location("zone02", HERE / "02_zone_assignment.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


Z02 = _load_02()


# ---------------------------------------------------------------------- EIA-923 gas
def _norm_cols(df):
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    return df


def read_923_gas(y: int) -> pd.DataFrame:
    f = glob.glob(str(EIA / "923" / f"f923_{y}" / "EIA923_Schedules_2_3_4_5*.xlsx"))[0]
    p1 = _norm_cols(pd.read_excel(f, sheet_name="Page 1 Generation and Fuel Data", header=5, dtype=str))
    ren = {c: "ng_" + re.match(r"Netgen[ _]?([A-Za-z]+)$", c).group(1)[:3].title()
           for c in p1.columns if re.match(r"Netgen[ _]?([A-Za-z]+)$", c)}
    p1 = p1.rename(columns=ren)
    pm = [c for c in p1.columns if c.startswith("Reported") and "Prime" in c][0]
    fu = [c for c in p1.columns if c.startswith("Reported") and "Fuel" in c][0]
    freq_col = [c for c in p1.columns if "Respondent" in c]
    ba_col = [c for c in p1.columns if c.startswith("Balancing")]
    p1 = p1[p1[pm].isin(GAS_PM) & p1[fu].eq("NG")].copy()
    out = pd.DataFrame({"plant_id": p1["Plant Id"].astype(int), "pm": p1[pm], "fuel": p1[fu],
                        "freq": p1[freq_col[0]] if freq_col else np.nan,
                        "ba_923": p1[ba_col[0]] if ba_col else np.nan})
    for m in MONTHS:
        out[m] = pd.to_numeric(p1["ng_" + m], errors="coerce").values
    out["year"] = y
    if not freq_col:  # 2013: frequency lives on the Page 6 plant frame (as in 01_build_eia_panel.read_923)
        pf = _norm_cols(pd.read_excel(f, sheet_name="Page 6 Plant Frame", header=4, dtype=str))
        fc = [c for c in pf.columns if "Frequency" in c][0]
        idc = [c for c in pf.columns if "Plant Id" in c][0]
        out["freq"] = out.plant_id.map(dict(zip(pf[idc].astype(int), pf[fc])))
    return out


def gas923():
    parts = []
    for y in YEARS:
        parts.append(read_923_gas(y))
        print(f"923 {y}: {len(parts[-1])} NG generation rows", flush=True)
    pd.concat(parts, ignore_index=True).to_parquet(OUT / "_raw_g923_gas.parquet", index=False)


# ---------------------------------------------------------------------- gas plant-year frame (EIA-860)
def gas_panel() -> pd.DataFrame:
    gen = pd.read_parquet(OUT / "_raw_gen.parquet")
    plant = pd.read_parquet(OUT / "_raw_plant.parquet")
    gen = gen[gen["Energy Source 1"].eq("NG") & gen["Prime Mover"].isin(GAS_PM)].copy()
    gen["plant_id"] = pd.to_numeric(gen["Plant Code"], errors="coerce").astype("Int64")
    gen["mw"] = pd.to_numeric(gen["Nameplate Capacity (MW)"], errors="coerce")
    plant["plant_id"] = pd.to_numeric(plant["Plant Code"], errors="coerce").astype("Int64")
    plant = plant.rename(columns={"Plant Name": "plant_name", "Utility Name": "operator_name", "State": "state",
                                  "County": "county", "Balancing Authority Code": "ba_code",
                                  "Transmission or Distribution System Owner": "tdso_name",
                                  "Transmission or Distribution System Owner ID": "tdso_id"})
    plant = plant[["plant_id", "year", "plant_name", "operator_name", "state", "county", "ba_code", "tdso_name", "tdso_id"]]
    agg = gen.groupby(["plant_id", "year"]).agg(
        nameplate_mw=("mw", "sum"), n_gens=("Generator ID", "nunique"),
        prime_movers=("Prime Mover", lambda s: "|".join(sorted(set(s)))),
        lmp_node_values=("RTO/ISO LMP Node Designation", lambda s: "|".join(sorted({str(x) for x in s.dropna() if str(x).strip()}))),
        op_year_min=("Operating Year", lambda s: pd.to_numeric(s, errors="coerce").min()),
    ).reset_index()
    g = agg.merge(plant, on=["plant_id", "year"], how="left")
    g = g[g.ba_code.eq("PJM")].copy()
    g["tech"] = "gas"
    g["partial_year"] = g.op_year_min.eq(g.year)
    g923 = pd.read_parquet(OUT / "_raw_g923_gas.parquet")
    m9 = g923.groupby(["plant_id", "year"]).agg(
        **{m: (m, "sum") for m in MONTHS}, freq=("freq", "first"), n_923_rows=("pm", "size")).reset_index()
    m9["net_gen_mwh"] = m9[MONTHS].sum(axis=1, min_count=1)
    m9["months_reported"] = m9[MONTHS].notna().sum(axis=1)
    g = g.merge(m9[["plant_id", "year", "net_gen_mwh", "months_reported", "freq", "n_923_rows"]],
                on=["plant_id", "year"], how="left")
    g["gen_status"] = np.where(g.n_923_rows.isna(), "no_923_row", "ok")
    return g


def records_county_evidence() -> tuple[dict, pd.Series]:
    """County -> (zone, share, n) from the pjm_beta_v1 records snapshot (PJM LBNL rows), using 02's LBNL_UTIL map."""
    sys.path.insert(0, str(ROOT / "research" / "pjm_quarterly"))
    from engine.artifact import load_records  # read-only
    q = load_records().copy()
    q["zone"] = q.utility.map(Z02.LBNL_UTIL)
    q["county_n"] = q.county.map(Z02.norm_county)
    ev = q.dropna(subset=["zone"]).groupby(["state", "county_n", "zone"]).size().rename("n").reset_index()
    tot = ev.groupby(["state", "county_n"]).n.transform("sum")
    ev["share"], ev["tot"] = ev.n / tot, tot
    top = ev.sort_values("share", ascending=False).groupby(["state", "county_n"]).head(1)
    cmap = {(r.state, r.county_n): (r.zone, r.share, r.tot) for r in top.itertuples()}
    zones_in = ev.groupby(["state", "county_n"]).zone.agg(lambda s: "|".join(sorted(s)))
    return cmap, zones_in


def assign_gas(g: pd.DataFrame) -> pd.DataFrame:
    cmap, zones_in = records_county_evidence()
    g = g.copy()
    g["county_n"] = g.county.map(Z02.norm_county)
    last = g.sort_values("year").groupby("plant_id").tail(1)
    owners = g.groupby("plant_id").tdso_name.agg(lambda s: sorted(set(map(str, s.dropna()))))
    nodes = g.groupby("plant_id").lmp_node_values.agg(lambda s: "|".join(sorted({x for v in s for x in str(v).split("|") if x})))
    res = []
    for r in last.itertuples():
        own = owners.get(r.plant_id, [])
        z1 = Z02.direct_zone(nodes.get(r.plant_id, ""))
        z2s = {Z02.to_zone(o) for o in own} - {None}
        z2 = z2s.pop() if len(z2s) == 1 else None
        nonpjm = any(re.search(Z02.NON_PJM_TO, str(o).lower()) for o in own)
        zc, sh, n = cmap.get((r.state, r.county_n), (None, np.nan, 0))
        single = zc is not None and sh >= 0.95 and n >= 3
        if z1:
            cls, zone, method = "auto_direct", z1, "M1_node_field_zone_name"
        elif z2 and (not single or zc == z2):
            cls, zone, method = "auto_to", z2, "M2_TO_owner" + ("+M3_agrees" if single else "")
        elif z2 and single and zc != z2:
            cls, zone, method = "review", None, f"conflict_TO={z2}_county={zc}"
        elif nonpjm:
            cls, zone, method = "review", None, "owner_is_non_PJM_TO"
        elif single:
            cls, zone, method = "auto_county", zc, "M3_county_single_zone"
        else:
            cls, zone, method = "ambiguous", None, f"county_zones={zones_in.get((r.state, r.county_n), 'none')}"
        res.append(dict(plant_id=int(r.plant_id), tech="gas", nameplate_mw=r.nameplate_mw, state=r.state,
                        county=r.county, tdso_latest=r.tdso_name, owner_changed=len(own) > 1, zone_M1=z1, zone_M2=z2,
                        zone_M3=zc if single else None, m3_share=sh, m3_n=n, zone_class=cls, pjm_zone=zone,
                        zone_method=method, m3_source="pjm_beta_v1_records_snapshot"))
    return pd.DataFrame(res)


def confidence(zone_class: str, method: str) -> str:
    if zone_class == "auto_direct":
        return "high"
    if zone_class == "auto_to":
        return "high" if "M3_agrees" in str(method) else "medium"
    if zone_class == "auto_county":
        return "low_provisional"
    return "unassigned"


# ---------------------------------------------------------------------- build
def build():
    store = PriceStore()
    zones = store.zones.set_index("canonical_zone_id")
    sw = pd.read_parquet(OUT / "panel_plant_tech_year.parquet")
    za = pd.read_parquet(OUT / "zone_assignment.parquet").assign(m3_source="LBNL_workbook_via_02")
    gas = gas_panel()
    za_gas = assign_gas(gas)
    assign = pd.concat([za, za_gas], ignore_index=True)
    assign["match_confidence"] = [confidence(c, m) for c, m in zip(assign.zone_class, assign.zone_method)]
    # 02 keeps a county-derived zone on some `review` rows (owner is a non-PJM TO). Unassigned means no zone:
    # move any such value to `zone_candidate_unconfirmed` so it can never reach a price join.
    un = assign.match_confidence.eq("unassigned")
    assign["zone_candidate_unconfirmed"] = assign.pjm_zone.where(un)
    assign.loc[un, "pjm_zone"] = None
    assign["pricing_pnode_id"] = assign.pjm_zone.map(zones["pricing_pnode_id"]).astype("Int64")
    bad = assign[assign.pjm_zone.notna() & assign.pricing_pnode_id.isna()]
    if len(bad):
        raise SystemExit(f"zones without a pricing node: {sorted(bad.pjm_zone.unique())}")
    assign.to_parquet(OUT / "eia_pjm_zone_assignment_v1.parquet", index=False)

    # plant-tech-year frame (solar/wind panel + new gas frame), common columns
    sw_cols = ["plant_id", "tech", "year", "plant_name", "operator_name", "state", "county", "ba_code", "tdso_name",
               "tdso_id", "nameplate_mw", "partial_year", "net_gen_mwh", "months_reported", "freq", "gen_status",
               "cf_realized", "cf_flag"]
    py = pd.concat([sw[sw_cols], gas.assign(cf_realized=np.nan, cf_flag=None)[[c for c in sw_cols]]], ignore_index=True)
    py = py.merge(assign[["plant_id", "tech", "pjm_zone", "pricing_pnode_id", "zone_class", "zone_method",
                          "match_confidence", "m3_source"]], on=["plant_id", "tech"], how="left")
    py["match_confidence"] = py.match_confidence.fillna("unassigned")

    # match-rate summary (plant-years and MW-weighted)
    lines = ["EIA x PJM zone match rates (plant x technology x year rows, 2013-2025)", ""]
    for t, d in py.groupby("tech"):
        n, mw = len(d), d.nameplate_mw.sum()
        lines.append(f"== {t}: plant-years={n} plants={d.plant_id.nunique()} MW-years={mw:,.0f}")
        for c in ["high", "medium", "low_provisional", "unassigned"]:
            s = d[d.match_confidence == c]
            lines.append(f"   {c:16s} {len(s):6d} plant-years ({len(s)/n:6.1%})  MW share {s.nameplate_mw.sum()/mw:6.1%}"
                         f"  plants={s.plant_id.nunique()}")
        ok = d.match_confidence.isin(["high", "medium"])
        lines.append(f"   DEFENSIBLE (high+medium): {ok.mean():.1%} of plant-years, {d.nameplate_mw[ok].sum()/mw:.1%} of MW-years")
        un = assign[(assign.tech == t) & (assign.match_confidence == "unassigned")]
        lines.append(f"   unassigned plants by reason: {un.zone_class.value_counts().to_dict()}")
        lines.append(f"   provisional (county-only) plants: {int((assign[(assign.tech == t)].match_confidence == 'low_provisional').sum())}")
    txt = "\n".join(lines)

    # matched panel: high/medium only
    m = py[py.match_confidence.isin(["high", "medium"])].copy()
    ann = store.annual_all_zones()[["pnode_id", "year", "avg_lmp", "median_lmp", "std_lmp", "negative_share",
                                    "observed_hours", "expected_hours", "coverage_status"]]
    m = m.merge(ann.rename(columns={"pnode_id": "pricing_pnode_id"}).astype({"pricing_pnode_id": "Int64"}),
                on=["pricing_pnode_id", "year"], how="left")
    m["gen_monthly_observed"] = m.freq.isin(["M", "AM"])
    panel = pd.DataFrame({
        "plant_id": m.plant_id, "tech": m.tech, "year": m.year,
        # plant characteristics (EIA-860)
        "plant_name": m.plant_name, "plant_operator": m.operator_name, "plant_state": m.state, "plant_county": m.county,
        "plant_ba_code": m.ba_code, "plant_tdso_name": m.tdso_name, "plant_capacity_mw": m.nameplate_mw,
        "plant_partial_year": m.partial_year,
        # generation observations (EIA-923)
        "gen_net_mwh": m.net_gen_mwh, "gen_months_reported": m.months_reported, "gen_respondent_freq": m.freq,
        "gen_monthly_observed": m.gen_monthly_observed, "gen_status": m.gen_status, "gen_cf_realized": m.cf_realized,
        # market prices (PJM DA zonal, validated)
        "price_zone": m.pjm_zone, "price_pnode_id": m.pricing_pnode_id, "price_avg_lmp": m.avg_lmp,
        "price_median_lmp": m.median_lmp, "price_std_lmp": m.std_lmp, "price_negative_share": m.negative_share,
        "price_observed_hours": m.observed_hours, "price_expected_hours": m.expected_hours,
        "price_coverage_status": m.coverage_status.fillna("no_price_data"),
        "price_basis": "PJM DA hourly LMP, simple Eastern-calendar-year mean of the zonal aggregate; not plant revenue",
        # match provenance
        "match_confidence": m.match_confidence, "match_zone_class": m.zone_class, "match_method": m.zone_method,
        "match_county_evidence_source": m.m3_source, "match_lookup_version": "pricing_zones_v1",
    }).sort_values(["tech", "plant_id", "year"]).reset_index(drop=True)
    panel.to_parquet(OUT / "eia_pjm_matched_panel_v1.parquet", index=False)

    lines = ["", f"Matched panel (high+medium): {len(panel)} plant-years, {panel.plant_id.nunique()} plants"]
    for t, d in panel.groupby("tech"):
        lines.append(f"   {t}: {len(d)} plant-years, {d.plant_id.nunique()} plants, zones={d.price_zone.nunique()}, "
                     f"gen ok={int(d.gen_status.eq('ok').sum())}, monthly observed={int(d.gen_monthly_observed.sum())}, "
                     f"price coverage={d.price_coverage_status.value_counts().to_dict()}")
    lines.append(f"   rows per zone: {panel.price_zone.value_counts().to_dict()}")
    txt += "\n".join(lines)
    print(txt)
    (OUT / "06_match_summary.txt").write_text(txt, encoding="utf-8")
    return panel, assign


if __name__ == "__main__":
    {"gas923": gas923, "build": build}[sys.argv[1] if len(sys.argv) > 1 else "build"]()

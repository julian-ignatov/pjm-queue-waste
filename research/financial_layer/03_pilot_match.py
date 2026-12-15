"""Layer 3, step 3: pilot LBNL <-> EIA matching (all operational PJM wind + 100 operational PJM solar).

Research only. Row-level match table -> outputs/ (git-ignored; contains LBNL project names).
Fields used: project/plant name, state, county, MW, technology, COD. No developer, no POI join.

Candidates: EIA-860 solar/wind generators in the same state (any balancing authority, so BA-label errors
surface), 2013-2025 files. Each queue record is compared with (a) the EIA plant total and (b) the subset of
generators whose operating year is within +/-1 of the queue COD (phases/expansions).

Classes (deterministic rules, no forced matches):
  exact          normalized names equal, same county, MW within 10% (plant or phase), COD within 1 yr, unique
  high_fuzzy     name similarity >= 0.80, same county, MW within 25%, COD within 2 yrs, unique, margin >= 0.10
  ambiguous      >1 candidate passes the fuzzy rule, or a strong name hit fails MW/COD/county,
                 or county+MW+COD fit with a weak name
  unmatched      no candidate passes any rule
"""

import os
import re
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
LBNL = Path(os.environ.get("LBNL_XLSX", HERE.parents[1] / "data" / "raw" / "lbnl" / "LBNL_Ix_Queue_Data_File_thru2025.xlsx"))
STOP = {"solar", "wind", "farm", "energy", "center", "centre", "project", "llc", "park", "power", "facility",
        "generating", "generation", "station", "plant", "pv", "the", "inc", "lp", "co", "of", "and", "renewable",
        "renewables", "windfarm", "windpower", "wf", "kv", "array", "site", "community", "garden", "system"}
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6"}


def norm_name(s):
    s = str(s).lower().replace("&amp;", "&")
    s = re.sub(r"\d+(\.\d+)?\s*kv", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    toks = [ROMAN.get(t, t) for t in s.split()]
    toks = [t for t in toks if t not in STOP and t != "phase"]
    return " ".join(toks)


def sim(a, b):
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    jacc = len(ta & tb) / len(ta | tb)
    seq = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    contain = 1.0 if (ta <= tb or tb <= ta) and min(len(ta), len(tb)) >= 1 else 0.0
    return max(jacc, seq, 0.9 * contain if len(ta & tb) else 0)


def norm_county(s):
    s = re.sub(r"\b(county|parish)\b", "", str(s).lower())
    return re.sub(r"[^a-z]", "", s)


def main():
    q = pd.read_excel(LBNL, sheet_name="03. Complete Queue Data", header=1)
    q = q[q.region.eq("PJM") & q.q_status.eq("operational")].copy()
    q["cod"] = pd.to_datetime(q.on_date, errors="coerce").dt.year
    wind = q[q.type_clean.eq("Wind")]
    solar_all = q[q.type_clean.isin(["Solar", "Solar+Battery"])]
    solar = solar_all.sample(100, random_state=20261120)
    pilot = pd.concat([wind.assign(tech="wind_onshore"), solar.assign(tech="solar")])

    g = pd.read_parquet(OUT / "eia_generators_all_ba.parquet")
    g = g[g.tech.isin(["solar", "wind_onshore"])]
    g = g.sort_values("year").groupby(["plant_id", "gen_id"]).tail(1)  # latest record of each generator
    g["county_n"] = g.county.map(norm_county)
    plants = g.groupby(["plant_id", "tech"]).agg(
        plant_name=("plant_name", "first"), state=("state", "first"), county_n=("county_n", "first"),
        ba=("ba_code", "first"), mw=("mw", "sum"), cod_min=("op_year", "min"), cod_max=("op_year", "max")).reset_index()
    plants["name_n"] = plants.plant_name.map(norm_name)

    rows = []
    for r in pilot.itertuples():
        nn = norm_name(r.project_name)
        cn = norm_county(r.county)
        cand = plants[(plants.state == r.state) & (plants.tech == r.tech)].copy()
        if cand.empty:
            rows.append(dict(q_id=r.q_id, tech=r.tech, cls="unmatched", reason="no EIA plant of tech in state"))
            continue
        cand["s"] = cand.name_n.map(lambda x: sim(nn, x))
        cand["exact_name"] = cand.name_n.eq(nn) & (nn != "")
        cand["county_ok"] = cand.county_n.eq(cn)
        # phase MW: generators at the plant coded within +/-1 yr of queue COD
        ph = g[g.plant_id.isin(cand.plant_id)]
        ph = ph[(ph.op_year - r.cod).abs() <= 1].groupby("plant_id").mw.sum()
        cand["mw_phase"] = cand.plant_id.map(ph).fillna(0)
        rel = lambda m: np.abs(m - r.mw_1) / r.mw_1
        cand["mw_err"] = np.minimum(rel(cand.mw), np.where(cand.mw_phase > 0, rel(cand.mw_phase), 9))
        cand["cod_err"] = np.where((r.cod >= cand.cod_min) & (r.cod <= cand.cod_max), 0,
                                   np.minimum((cand.cod_min - r.cod).abs(), (cand.cod_max - r.cod).abs()))
        exact = cand[cand.exact_name & cand.county_ok & (cand.mw_err <= 0.10) & (cand.cod_err <= 1)]
        fuzzy = cand[(cand.s >= 0.80) & cand.county_ok & (cand.mw_err <= 0.25) & (cand.cod_err <= 2)]
        strong_name = cand[cand.s >= 0.80]
        attr_fit = cand[cand.county_ok & (cand.mw_err <= 0.15) & (cand.cod_err <= 1)]
        best = cand.sort_values("s", ascending=False)
        second = best.s.iloc[1] if len(best) > 1 else 0
        if len(exact) == 1:
            cls, hit, reason = "exact", exact.iloc[0], "normalized name + county + MW<=10% + COD<=1y"
        elif len(fuzzy) == 1 and (fuzzy.s.iloc[0] - (best[best.plant_id != fuzzy.plant_id.iloc[0]].s.max() if len(best) > 1 else 0)) >= 0.10:
            cls, hit, reason = "high_fuzzy", fuzzy.iloc[0], "name sim>=0.80 + county + MW<=25% + COD<=2y, unique"
        elif len(fuzzy) > 1 or len(exact) > 1:
            cls, hit, reason = "ambiguous", None, f"{max(len(fuzzy), len(exact))} candidates pass fuzzy rule"
        elif len(strong_name) >= 1:
            h = strong_name.sort_values("s", ascending=False).iloc[0]
            why = [w for w, bad in [("county", not h.county_ok), ("MW", h.mw_err > 0.25), ("COD", h.cod_err > 2)] if bad]
            cls, hit, reason = "ambiguous", None, "name hit but " + "/".join(why) + " off"
        elif len(fuzzy) == 0 and len(attr_fit) >= 1:
            cls, hit, reason = "ambiguous", None, f"weak name; {len(attr_fit)} county+MW+COD fits"
        else:
            cls, hit, reason = "unmatched", None, "no candidate passes any rule" + (" (no project name)" if not nn else "")
        rows.append(dict(q_id=r.q_id, tech=r.tech, project_name=r.project_name, state=r.state, county=r.county,
                         mw_q=r.mw_1, cod_q=r.cod, cls=cls, reason=reason,
                         eia_plant_id=None if hit is None else int(hit.plant_id),
                         eia_name=None if hit is None else hit.plant_name, eia_ba=None if hit is None else hit.ba,
                         name_sim=None if hit is None else round(hit.s, 3),
                         best_sim=round(best.s.iloc[0], 3), second_sim=round(second, 3),
                         best_plant=int(best.plant_id.iloc[0]), best_mw=best.mw.iloc[0],
                         best_mw_err=best.mw_err.iloc[0], best_cod_err=best.cod_err.iloc[0],
                         best_county_ok=bool(best.county_ok.iloc[0]), best_name=best.plant_name.iloc[0],
                         best_ba=best.ba.iloc[0], n_cand_state=len(cand)))
    m = pd.DataFrame(rows)
    m["cls_v1"] = m.cls
    # ---- pass 2 (group-aware, still deterministic). Queue records are often phases / MW slices of one EIA
    # plant, and plants spanning counties carry a different county than the POI. Promote only when the name
    # hit is strong AND unique (best >= 0.90, margin >= 0.10) AND COD is consistent (<= 1 yr), and either:
    #   (a) all pilot queue records whose unique best hit is that plant sum to plant MW within 25%, or
    #   (b) county differs but MW within 10% (multi-county plant / POI in neighbouring county).
    strong = (m.best_sim >= 0.90) & ((m.best_sim - m.second_sim) >= 0.10) & (m.best_cod_err <= 1)
    pool = m[strong & m.cls.isin(["exact", "high_fuzzy", "ambiguous"])]
    grp_mw = pool.groupby("best_plant").mw_q.sum()
    grp_n = pool.groupby("best_plant").size()
    for i in m.index[strong & m.cls.eq("ambiguous")]:
        r = m.loc[i]
        gsum = grp_mw.get(r.best_plant, 0)
        if grp_n.get(r.best_plant, 0) > 1 and abs(gsum - r.best_mw) / r.best_mw <= 0.25:
            m.loc[i, ["cls", "reason"]] = ["high_fuzzy", "many-to-one: queue phases sum to plant MW"]
        elif (not r.best_county_ok) and r.best_mw_err <= 0.10:
            m.loc[i, ["cls", "reason"]] = ["high_fuzzy", "unique strong name; MW/COD fit; county differs"]
        else:
            continue
        m.loc[i, ["eia_plant_id", "eia_name", "eia_ba", "name_sim"]] = [r.best_plant, r.best_name, r.best_ba, r.best_sim]
    m.to_parquet(OUT / "pilot_match.parquet", index=False)
    lines = []
    for t, d in m.groupby("tech"):
        lines.append(f"== {t}: n={len(d)}   strict (v1) classes: {d.cls_v1.value_counts().to_dict()}")
        for c in ["exact", "high_fuzzy", "ambiguous", "unmatched"]:
            s = d[d.cls == c]
            lines.append(f"   {c:11s} {len(s):4d} ({len(s)/len(d):6.1%})  reasons: {s.reason.str.replace(r'^\d+ ', 'N ', regex=True).value_counts().head(4).to_dict()}")
        mt = d[d.cls.isin(["exact", "high_fuzzy"])]
        lines.append(f"   matched EIA plant BA: {mt.eia_ba.value_counts(dropna=False).to_dict()}; "
                     f"distinct EIA plants among matches: {mt.eia_plant_id.nunique()} for {len(mt)} queue records")
        lines.append(f"   COD of unmatched: {d[d.cls=='unmatched'].cod_q.describe()[['min','50%','max']].to_dict()}")
        lines.append(f"   MW of unmatched: {d[d.cls=='unmatched'].mw_q.describe()[['min','50%','max']].round(1).to_dict()}")
    txt = "\n".join(lines)
    print(txt)
    (OUT / "03_match_summary.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()

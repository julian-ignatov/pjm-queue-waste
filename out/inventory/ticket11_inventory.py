"""Ticket 11: inventory of PJM exports + LBNL editions for decision-point and delay features.

Read-only. Inputs (none are modified):
  data/pjm_live/PlanningQueues_1.xlsx      Serial Service Request Status, Nov 2026
  data/pjm_live/CycleProjects-All.xlsx     Cycle Service Request Status (TC1, TC2, C01), Nov 2026
  model/out/panel_pjm.parquet              current model panel (pjmq.build_panel, LBNL thru 2025)
  $EDITIONS_DIR/*.xlsx                     LBNL past editions (same files as research/delay_from_editions.py)
  $LBNL_XLSX                               current LBNL workbook
Output: out/inventory/ticket11_report.md

Run with the pinned env: model/.venv/bin/python out/inventory/ticket11_inventory.py
"""
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "model"))
from pjmq.lbnl import load_lbnl  # noqa: E402

LIVE = ROOT / "data" / "pjm_live"
SERIAL = LIVE / "PlanningQueues_1.xlsx"
CYCLE = LIVE / "CycleProjects-All.xlsx"
PANEL = ROOT / "model" / "out" / "panel_pjm.parquet"
OUT = ROOT / "out" / "inventory" / "ticket11_report.md"
ED = Path(os.environ.get("EDITIONS_DIR", str(ROOT.parent / "amplytico" / "data" / "raw" / "lbnl" / "editions")))
LBNL = os.environ.get("LBNL_XLSX", str(ROOT.parent / "amplytico" / "data" / "raw" / "lbnl" / "LBNL_Ix_Queue_Data_File_thru2025.xlsx"))
EDITIONS = {  # same as research/delay_from_editions.py: data-through year -> (file, sheet, header, prop col)
    2020: ("queues_2020_clean_data.xlsx", "active", 0, "proposed_on_date"),
    2021: ("queues_2021_clean_data.xlsx", "data", 0, "prop_date"),
    2022: ("queues_2022_clean_data_0.xlsx", "data", 0, "prop_date"),
    2023: ("queues_2023_clean_data_r1.xlsx", "data", 0, "prop_date"),
    2024: ("lbnl_ix_queue_data_file_thru2024_v2.xlsx", "03. Complete Queue Data", 1, "prop_date"),
}
GI = "Generation Interconnection"
PLACEHOLDER = {"", "nan", "none", "not specified", "n/a", "na", "tbd", "unknown"}
L = []
w = L.append


def md(df, index=True, floatfmt="{:.1f}"):
    d = (df.reset_index() if index else df.copy()).astype(object)
    cols = [str(c) for c in d.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in d.iterrows():
        cells = []
        for v in r:
            if isinstance(v, float):
                cells.append("" if np.isnan(v) else floatfmt.format(v))
            else:
                cells.append(str(v).replace("|", "/").replace("\n", " "))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def real(s):
    """Non-null and not a placeholder such as 'Not Specified'."""
    return s.notna() & ~s.astype(str).str.strip().str.lower().isin(PLACEHOLDER)


def dt(s):
    return pd.to_datetime(s, errors="coerce")


def norm_id(s):
    return s.astype(str).str.strip().str.upper()


def norm_name(s):
    return (s.astype(str).str.upper().str.replace(r"[^A-Z0-9]+", " ", regex=True)
            .str.replace(r"\bKV\b", "KV", regex=True).str.strip())


# ------------------------------------------------------------------------------------------------
# flags for step 1 (by column name; checked by eye against the example values)
FLAGS = {
    "Cycle": "cycle assignment", "Sliding Project": "cycle assignment (legacy queue slide)",
    "Project ID": "queue ID (Serial: ' - moved to TC1/TC2' suffix = cycle assignment)",
    "Stage": "phase / study status (last stage reached)", "Status": "phase / study status",
    "Phase 1 SIS Report": "decision-point results (Phase 1 study link)",
    "Phase 1 SIS Report Status": "decision-point results (Phase 1 study status)",
    "Phase 2 SIS Report": "decision-point results (Phase 2 study link)",
    "Phase 2 SIS Report Status": "decision-point results (Phase 2 study status)",
    "Phase 3 SIS Report": "decision-point results (Phase 3 study link)",
    "Phase 3 SIS Report Status": "decision-point results (Phase 3 study status)",
    "Final SIS Report": "decision-point results (final study link)",
    "Final SIS Report Status": "decision-point results (final study status)",
    "Feasibility Study": "study link", "Feasibility Study Status": "phase / study status",
    "System Impact Study": "study link", "System Impact Study Status": "phase / study status",
    "Facilities Study": "study link", "Facilities Study Status": "phase / study status",
    "Initial Study": "study link",
    "Withdrawal Date": "withdrawal date", "Withdrawn Date": "withdrawal date",
    "Withdrawn Remarks": "withdrawal reason",
    "Developer": "developer / owner name",
    "Transmission Owner": "transmission owner / zone", "County": "county", "State": "state",
    "Name": "POI / substation name", "Commercial Name": "project name (not POI)",
    "MFO": "MW (max facility output)", "MW Energy": "MW", "MW Capacity": "MW", "MW In Service": "MW (in service)",
    "LTF MW": "MW (transmission service)",
    "Fuel": "fuel / technology",
    "Projected In Service Date": "requested in-service date", "Requested In-Service Date": "requested in-service date",
    "Commercial Operation Milestone": "requested in-service date (COD milestone)",
    "Actual In Service Date": "actual in-service date", "Actual In-Service Date": "actual in-service date",
    "Interim/Interconnection Service/Generation Interconnection Agreement": "agreement link",
    "Interim/Interconnection Service/Generation Interconnection Agreement Status": "agreement status",
    "Wholesale Market Participation Agreement": "agreement link",
    "Construction Service Agreement": "agreement link", "Construction Service Agreement Status": "agreement status",
    "Upgrade Construction Service Agreement": "agreement link",
    "Upgrade Construction Service Agreement Status": "agreement status",
    "EPA/GIA/WMPA Report": "agreement link", "EPA/GIA/WMPA Report Status": "agreement status",
    "CSA/USCA Report": "agreement link", "CSA/USCA Report Status": "agreement status",
    "Submitted Date": "queue entry date", "Last Updated": "record update date",
}


def profile(df):
    rows = []
    for c in df.columns:
        s = df[c]
        ex = s.dropna().astype(str).str.slice(0, 40).drop_duplicates().head(3).tolist()
        rows.append({"column": c, "dtype": str(s.dtype), "% non-null": 100 * s.notna().mean(),
                     "examples": "; ".join(ex), "flag": FLAGS.get(c, "")})
    return pd.DataFrame(rows)


s_all = pd.read_excel(SERIAL, sheet_name="Data")
c_all = pd.read_excel(CYCLE, sheet_name="Data")

w("# Ticket 11: inventory of PJM exports and LBNL editions for decision-point and delay features")
w("")
w("Branch model-v2, pinned env (Python 3.9.6, pandas 2.3.3). Read-only: nothing in the model, panel or data was "
  "changed and nothing was committed. Script: `out/inventory/ticket11_inventory.py`.")
w("")
w(f"Inputs: `data/pjm_live/PlanningQueues_1.xlsx` (Serial, {len(s_all)} rows), "
  f"`data/pjm_live/CycleProjects-All.xlsx` (Cycle, {len(c_all)} rows), both PJM exports from Nov 2026; "
  "`model/out/panel_pjm.parquet` (current model panel, LBNL through 2025Q4); LBNL editions 2020-2024 and the "
  "current thru-2025 workbook.")
w("")

# ------------------------------------------------------------------------------------------------
w("## 1. PJM export columns")
w("")
w("All rows, every project type. `% non-null` counts placeholders such as 'Not Specified' as non-null; "
  "the Cycle 1 table in section 4 excludes them. Flags are by column meaning.")
w("")
for name, df in [("Serial (PlanningQueues_1.xlsx)", s_all), ("Cycle (CycleProjects-All.xlsx)", c_all)]:
    w(f"### {name}: {df.shape[0]} rows x {df.shape[1]} columns")
    w("")
    w(md(profile(df), index=False))
    w("")
w("Not present in either file: a POI name separate from `Name` (PJM's definitions sheet says `Name` is the "
  "PJM substation / terminals, i.e. the POI), decision-point *dates* or DP election results (only the stage "
  "and per-phase study status), MW change history (one MW value per field, no history), and a developer "
  "field in the Serial file. There is no Expedited flag in either file.")
w("")

# ------------------------------------------------------------------------------------------------
s = s_all[s_all["Project Type"] == GI].copy()
c = c_all[c_all["Project Type"] == GI].copy()
s["moved"] = s["Project ID"].str.extract(r"moved to (TC\d)", flags=re.I)[0]
s["q_id"] = norm_id(s["Project ID"].str.replace(r"\s*-\s*moved to.*$", "", regex=True))
c["q_id"] = norm_id(c["Project ID"])
c["submitted"] = dt(c["Submitted Date"])
c["wd"] = dt(c["Withdrawn Date"])
c["stage_u"] = c.Stage.str.upper().str.strip()
c["rri"] = (c.Cycle == "TC2") & (c.stage_u.str.startswith("RRI") | (c.submitted >= "2025-01-01"))

RANK = {"APPLICATION SUBMISSION": 0, "APPLICATION REVIEW": 0, "APPLICATION PHASE": 0, "RRI APPLICATION REVIEW": 0,
        "PHASE 1": 1, "DP1": 1.5, "DECISION POINT 1": 1.5, "PHASE 2": 2, "DP2": 2.5, "DECISION POINT 2": 2.5,
        "PHASE 3": 3, "DP3": 3.5, "DECISION POINT 3": 3.5, "FINAL AGREEMENT": 4}
c["rank"] = c.stage_u.map(RANK)
assert c["rank"].notna().all(), c.loc[c["rank"].isna(), "Stage"].unique()

w("## 2. Projects by cycle, and phase progression for TC1 / TC2")
w("")
w("Generation Interconnection only (Merchant / LTF transmission requests left out). TC1 / TC2 / C01 come from the "
  "Cycle file's `Cycle` column; Serial rows carry ' - moved to TC1/TC2' in the Project ID.")
w("")
cyc = pd.DataFrame({
    "Cycle file GI rows": c.Cycle.value_counts(),
    "of which withdrawn": c[c.Status == "Withdrawn"].Cycle.value_counts(),
    "Serial rows marked 'moved to'": s.moved.value_counts(),
}).reindex(["TC1", "TC2", "C01"]).fillna(0).astype(int)
cyc.loc["Serial only (legacy queue, not in a cycle)"] = [0, 0, 0]
leg = s[s.moved.isna()]
cyc.loc["Serial only (legacy queue, not in a cycle)", "Cycle file GI rows"] = len(leg)
cyc.loc["Serial only (legacy queue, not in a cycle)", "of which withdrawn"] = int((leg.Status == "Withdrawn").sum())
w(md(cyc))
w("")
n_rri = int(c.rri.sum())
w(f"- **RRI** (Reliability Resource Initiative): there is no RRI flag, but {n_rri} TC2 rows are RRI by stage "
  f"('RRI APPLICATION REVIEW', {int(c.stage_u.str.startswith('RRI').sum())}) or by a 2025 submitted date "
  f"(TC2's own entrants were submitted 2021). This is why TC2 has {cyc.loc['TC2', 'Cycle file GI rows']} Cycle "
  f"rows but only {int(s.moved.eq('TC2').sum())} Serial "
  "'moved to TC2' rows.")
w("- **Expedited**: no field identifies it. Projects that got an agreement without the later phases show up as "
  "TC2 'Final Agreement' with Phase 3 'Not Required'; this is indirect.")
w("- **C01** (Cycle 1) IDs use a new scheme (`C01-1012`), not the LBNL-style `AH1-563`.")
w("")

# stage table
for cy in ["TC1", "TC2"]:
    x = c[c.Cycle == cy]
    t = pd.crosstab(x.Stage, x.Status, margins=True, margins_name="total")
    t = t.loc[sorted(t.index[:-1], key=lambda k: RANK[k.upper()]) + ["total"]]
    w(f"**{cy}: last stage reached x status** (`Stage` is the stage at withdrawal for withdrawn rows)")
    w("")
    w(md(t))
    w("")

PUB = {"TC1": {1: 306, 2: 216, 3: 130}, "TC2": {1: 450, 2: 270}}
POSTED = {"Posted", "Revised"}
rows = []
for cy, pub in PUB.items():
    x = c[(c.Cycle == cy) & ~c.rri] if cy == "TC2" else c[c.Cycle == cy]
    xr = c[(c.Cycle == cy)]
    for k, p in pub.items():
        col = f"Phase {k} SIS Report Status"
        # A: by stage reached (entered phase k or later)
        a = int((xr["rank"] >= k).sum())
        # B: Phase k study posted (or a later phase study posted / later stage)
        later = [f"Phase {j} SIS Report Status" for j in range(k + 1, 4)] + ["Final SIS Report Status"]
        b = int((xr[col].isin(POSTED) | xr[later].isin(POSTED).any(axis=1) | (xr["rank"] > k + 0.5)).sum())
        b_only = int(xr[col].isin(POSTED).sum())
        b_norri = int((x[col].isin(POSTED) | x[later].isin(POSTED).any(axis=1) | (x["rank"] > k + 0.5)).sum())
        rows.append({"cycle": cy, "phase": k, "PJM published": p, "A: stage reached >= phase": a,
                     "B: phase study posted or later": b, "B': phase study posted (that field only)": b_only,
                     "B excl. RRI": b_norri if cy == "TC2" else np.nan})
ph = pd.DataFrame(rows)
w("**Reached each phase: our counts vs PJM's published counts**")
w("")
w("A uses the stage ladder Application < Phase 1 < DP1 < Phase 2 < DP2 < Phase 3 < DP3 < Final Agreement. "
  "B counts a project as having reached phase k if its Phase k study is Posted/Revised, a later study is posted, "
  "or its stage is past DP k.")
w("")
w(md(ph, index=False, floatfmt="{:.0f}"))
w("")

# withdrew between phases
rows = []
for cy in ["TC1", "TC2"]:
    x = c[(c.Cycle == cy) & (c.Status == "Withdrawn")]
    for lab, lo, hi in [("before Phase 1 (application)", 0, 0), ("during Phase 1", 1, 1), ("at DP1", 1.5, 1.5),
                        ("during Phase 2", 2, 2), ("at DP2", 2.5, 2.5), ("during Phase 3", 3, 3),
                        ("at DP3", 3.5, 3.5), ("after Final Agreement", 4, 4)]:
        rows.append({"cycle": cy, "withdrew": lab, "n": int(x["rank"].between(lo, hi).sum())})
    rows.append({"cycle": cy, "withdrew": "total withdrawn", "n": len(x)})
wd_tab = pd.DataFrame(rows).pivot(index="withdrew", columns="cycle", values="n")
wd_tab = wd_tab.loc[[r["withdrew"] for r in rows[: len(rows) // 2]]]
w("**Withdrawals by stage at withdrawal**")
w("")
w(md(wd_tab))
w("")

# gap reasons computed
tc1 = c[c.Cycle == "TC1"]
tc2 = c[c.Cycle == "TC2"]
tc1_p1_na = int(tc1["Phase 1 SIS Report Status"].isin(["Not Applicable", "Not Specified"]).sum())
w("**Possible reasons for the gaps**")
w("")
tc2_p1_pre = int(((tc2["rank"] == 1) & (tc2.Status == "Withdrawn")
                   & ~tc2["Phase 1 SIS Report Status"].isin(POSTED)).sum())
tc1_lag = int(((tc1["rank"] < 2) & (tc1["Phase 2 SIS Report Status"].isin(POSTED)
                                    | tc1["Phase 3 SIS Report Status"].isin(POSTED))).sum())
w("- *Best match: B' (the phase-study 'Posted' field).* TC2 Phase 2 matches exactly (270 vs 270) and TC2 Phase 1 "
  "is off by 2 (452 vs 450). TC1 Phase 3 is off by 2 (128 vs 130). The two TC1 gaps are larger: "
  "Phase 1 296 vs 306 and Phase 2 203 vs 216.")
w(f"- *Stage-based counts (A) are unreliable for TC2 Phase 1:* {tc2_p1_pre} TC2 rows withdrew at stage 'PHASE 1' "
  "without a Phase 1 study ever being posted (mostly the 2025-07-03 bulk withdrawal). They left at the start "
  "of Phase 1, before PJM counted the phase, so A over-counts (550).")
w(f"- *TC1 stage lags the studies:* {tc1_lag} TC1 rows are recorded at Phase 1/DP1 but have a Phase 2 or 3 study "
  "posted. TC1 seems to record a decision-point withdrawal as the phase before it (TC1 has only 9 DP-stage rows), "
  "so A under-counts TC1 Phase 2 (189). That under-count is the main reason to prefer B for TC1.")
w(f"- *TC1 Phase 1/2 still short under B'.* {tc1_p1_na} TC1 rows have Phase 1 study 'Not Applicable'/"
  "'Not Specified' and 9 have Phase 2 'Not Applicable'. These are probably projects that withdrew while their "
  "study was being issued or were folded into another request. PJM may count them, the export doesn't mark "
  "them as studied.")
w(f"- *RRI is included in PJM's TC2 counts.* Removing the {n_rri} RRI rows drops our TC2 Phase 1 to 403 and "
  "Phase 2 to 237, well below 450 / 270, so PJM's published TC2 figures include the RRI projects that were "
  "studied with TC2.")
w("- *Merchant transmission.* Excluded here (TC1 3 rows, TC2 1 row); PJM's counts may include them.")
w("- *Stage labels mix case and spelling* ('Decision Point 1' vs 'DP1', 'PHASE 1' vs 'Phase 1'), which suggests "
  "they were written at different times by different processes. They were normalised before ranking.")
w("")

# ------------------------------------------------------------------------------------------------
w("## 3. Withdrawal timing relative to decision points (TC1 / TC2)")
w("")
x = c[c.Cycle.isin(["TC1", "TC2"]) & (c.Status == "Withdrawn")].copy()
w(f"Withdrawn TC1/TC2 rows: {len(x)}; with a Withdrawn Date: {int(x.wd.notna().sum())} "
  f"({x.wd.notna().mean():.0%}). Dates range {x.wd.min():%Y-%m-%d} to {x.wd.max():%Y-%m-%d}.")
w("")
x["month"] = x.wd.dt.to_period("M")
months = pd.period_range("2024-01", "2026-11", freq="M")
h = pd.crosstab(x.month, x.Cycle).reindex(months, fill_value=0)
st_lab = x.stage_u.map(lambda k: "DP1" if RANK[k] == 1.5 else "DP2" if RANK[k] == 2.5 else "DP3" if RANK[k] == 3.5
                       else "Phase 1" if RANK[k] == 1 else "Phase 2" if RANK[k] == 2 else "Phase 3" if RANK[k] == 3
                       else "Application" if RANK[k] == 0 else "Final Agreement")
x["st_lab"] = st_lab
by_stage = x.groupby("month").st_lab.agg(lambda v: ", ".join(f"{k} {n}" for k, n in v.value_counts().items()))
h["stage at withdrawal"] = by_stage.reindex(months).fillna("")
DP = {pd.Period("2025-11", "M"): "TC2 DP1 (Nov 3 - Dec 2, 2025)", pd.Period("2025-12", "M"): "TC2 DP1 (ends Dec 2)",
      pd.Period("2026-06", "M"): "TC2 DP2 (starts Jun 8, 2026)", pd.Period("2026-07", "M"): "TC2 DP2 (30 days, to ~Jul 8)"}
h["DP window"] = [DP.get(m, "") for m in months]
tot = h.TC1 + h.TC2
h["bar"] = ["#" * int(np.ceil(v / 5)) for v in tot]
h.index = h.index.astype(str)
w("Withdrawals per month (bar: one # per 5 withdrawals, TC1 + TC2):")
w("")
w(md(h.rename_axis("month")))
w("")
out_rng = x[(x.wd < "2024-01-01") | (x.wd > "2026-11-30")]
w(f"Outside 2024-01..2026-11: {len(out_rng)} rows.")
w("")
dp1 = x[(x.Cycle == "TC2") & x.wd.between("2025-11-03", "2025-12-02")]
dp1_late = x[(x.Cycle == "TC2") & x.wd.between("2025-12-03", "2025-12-31")]
dp2 = x[(x.Cycle == "TC2") & x.wd.between("2026-06-08", "2026-07-08")]
tc2wd = x[x.Cycle == "TC2"]
w("TC2 withdrawals inside the DP windows:")
w("")
win = pd.DataFrame([
    {"window": "TC2 DP1, 2025-11-03..2025-12-02", "withdrawals": len(dp1),
     "share of TC2 withdrawals": 100 * len(dp1) / len(tc2wd),
     "stage recorded": ", ".join(f"{k} {n}" for k, n in dp1.st_lab.value_counts().items())},
    {"window": "TC2, 2025-12-03..2025-12-31 (just after DP1)", "withdrawals": len(dp1_late),
     "share of TC2 withdrawals": 100 * len(dp1_late) / len(tc2wd),
     "stage recorded": ", ".join(f"{k} {n}" for k, n in dp1_late.st_lab.value_counts().items())},
    {"window": "TC2 DP2, 2026-06-08..2026-07-08", "withdrawals": len(dp2),
     "share of TC2 withdrawals": 100 * len(dp2) / len(tc2wd),
     "stage recorded": ", ".join(f"{k} {n}" for k, n in dp2.st_lab.value_counts().items())},
])
w(md(win, index=False))
w("")
top_days = x.groupby([x.Cycle, x.wd.dt.date]).size().sort_values(ascending=False).head(10).rename("n").reset_index()
top_days.columns = ["cycle", "withdrawn date", "n"]
w("Largest single-day withdrawal counts (bulk-dated withdrawals):")
w("")
w(md(top_days, index=False))
w("")
w("**Reading.**")
w("")
w(f"- *TC2 DP1 lines up.* {len(dp1) + len(dp1_late)} of the 172 'Decision Point 1' withdrawals are dated "
  "Nov-Dec 2025: 72 on Dec 2 (the window close), 14 on Dec 1 and 16 on Dec 3. The stage label (DP1) and the date "
  "agree.")
w(f"- *TC2 DP2 does not line up by date.* 0 withdrawals are dated in the Jun 8 - Jul 8, 2026 window. All 75 "
  "'Decision Point 2' withdrawals carry one date, 2026-09-30, about 12 weeks after the window closed. That looks "
  "like a processing / effective date, not the date the developer chose to leave, so **DP2 timing has to come from "
  "the Stage field, not the Withdrawn Date**.")
w("- *TC2 before DP1:* the 2025-05-02 bulk (40, application stage, 'Queue Not Required', mostly RRI applications "
  "not selected) and 2025-07-03 (46, stage Phase 1, no study posted) are application screens, not DPs.")
w("- *TC1:* bulk dates 2024-06-21/24 (94, Phase 1), 2025-01-22 (80, mostly Phase 2) and 2025-11-03 (39, Phase 3). "
  "These look like TC1's DP1/DP2/DP3 deadlines, but the ticket gives no TC1 windows, so this wasn't checked. "
  "As section 2 shows, TC1's Stage field records them as the phase before the DP.")
w("- *Bottom line:* withdrawal can be placed relative to decision points by **Stage** for TC2, and by bulk date "
  "(plus inferred windows) for TC1. The Withdrawn Date alone is not reliable for DP timing.")
w("")

# ------------------------------------------------------------------------------------------------
w("## 4. Cycle 1 (C01)")
w("")
c01 = c[c.Cycle == "C01"]
c01_all = c_all[c_all.Cycle == "C01"]
w(f"C01 rows in the Cycle file: {len(c01_all)} (Generation Interconnection {len(c01)}, the rest transmission). "
  f"Status: {', '.join(f'{k} {v}' for k, v in c01.Status.value_counts().items())}. "
  f"Stage: {', '.join(f'{k} {v}' for k, v in c01.Stage.value_counts().items())}. "
  f"Submitted dates: {c01.submitted.min():%Y-%m-%d} to {c01.submitted.max():%Y-%m-%d}. "
  "None are in the Serial file.")
w("")
rows = []
for lab, col in [("technology (Fuel)", "Fuel"), ("MW (MFO)", "MFO"), ("MW Energy", "MW Energy"),
                 ("MW Capacity", "MW Capacity"), ("zone / TO (Transmission Owner)", "Transmission Owner"),
                 ("county", "County"), ("state", "State"), ("POI (Name)", "Name"), ("developer", "Developer"),
                 ("requested in-service date", "Requested In-Service Date")]:
    v = c01[col]
    rows.append({"field": lab, "% non-null": 100 * v.notna().mean(), "% real (excl. 'Not Specified' etc.)":
                 100 * real(v).mean(), "% real, active C01 only": 100 * real(v[c01.Status == "Active"]).mean()})
w(md(pd.DataFrame(rows), index=False))
w("")
w("C01 technology mix (active): " + ", ".join(f"{k} {v}" for k, v in
                                               c01[c01.Status == "Active"].Fuel.value_counts().head(8).items()))
w("")

# ------------------------------------------------------------------------------------------------
w("## 5. Join to the current model panel by queue ID")
w("")
panel = pd.read_parquet(PANEL)
last = panel.sort_values("cal_q").groupby("project_key").tail(1).copy()
last["q_id"] = norm_id(last.q_id)
pids = set(last.q_id)
lb = load_lbnl(LBNL)
lb = lb[lb.region == "PJM"]
lb_ids = set(norm_id(lb.q_id))
rows, miss = [], {}
for cy in ["TC1", "TC2", "C01"]:
    x = c[c.Cycle == cy]
    m = x.q_id.isin(pids)
    rows.append({"cycle": cy, "GI rows": len(x), "matched to panel": int(m.sum()), "% matched": 100 * m.mean(),
                 "not in panel but in LBNL file (dropped by panel build)": int((~m & x.q_id.isin(lb_ids)).sum()),
                 "% matched excl. RRI": 100 * x[~x.rri].q_id.isin(pids).mean() if cy == "TC2" else np.nan})
    miss[cy] = x[~m]
w(f"Panel: {len(last)} projects (`model/out/panel_pjm.parquet`; IDs upper-cased and stripped on both sides).")
w("")
w(md(pd.DataFrame(rows), index=False))
w("")
for cy, mm in miss.items():
    ids = mm.q_id.head(10).tolist()
    extra = ""
    if cy == "TC2":
        extra = f" ({int(mm.rri.sum())} of the {len(mm)} unmatched are RRI rows submitted in 2025, after LBNL's cut-off)"
    w(f"- {cy}: {len(mm)} not matched{extra}. First 10: {', '.join(ids) if ids else 'none'}")
w("")
c01m = c[(c.Cycle == "C01") & c.q_id.isin(pids)].q_id.tolist()
w(f"- The one C01 match ({', '.join(c01m)}) is in the LBNL thru-2025 file (entered 2025-05-30, exits by 2025Q2). "
  "Every other C01 project entered after LBNL's cut-off, so C01 can't be joined to the panel at all.")
lbc_cl = lb.cluster.value_counts()
w(f"- LBNL itself has a `cluster` column (PJM: TC1 {lbc_cl.get('TC1', 0)}, TC2 {lbc_cl.get('TC2', 0)}, "
  f"C01 {lbc_cl.get('C01', 0)}) that `pjmq.build_panel` does not carry into the panel. A cycle flag can come from "
  "LBNL directly, and the PJM export is needed only for stage and DP detail.")
w("")

# ------------------------------------------------------------------------------------------------
w("## 6. LBNL editions (for a 'COD pushed back' feature)")
w("")
act = last[(last.cal_q.astype(str) == "2025Q4") & (last.outcome_label == "stay")]
act_ids = set(act.q_id)
erows, seen, seen_prop, PROPS = [], {}, {}, {}
for yr, (f, sheet, hdr, pcol) in EDITIONS.items():
    d = pd.read_excel(ED / f, sheet_name=sheet, header=hdr)
    reg = d["region"].astype(str) if "region" in d else d["entity"].astype(str)
    d = d[reg.str.strip() == "PJM"].copy()
    d["q_id"] = norm_id(d.q_id)
    prop = pd.to_datetime(d[pcol], errors="coerce") if not pd.api.types.is_numeric_dtype(d[pcol]) else \
        pd.to_datetime("1899-12-30") + pd.to_timedelta(pd.to_numeric(d[pcol], errors="coerce"), unit="D")
    seen[yr] = set(d.q_id)
    seen_prop[yr] = set(d.q_id[prop.notna()])
    PROPS[yr] = pd.Series(prop.to_numpy(), index=d.q_id).dropna().groupby(level=0).first()
    erows.append({"edition (data through)": yr, "file": f, "sheet": sheet, "proposed-COD field": pcol,
                  "PJM rows": len(d), "statuses": "active only" if sheet == "active" else "all",
                  "% PJM rows with proposed COD": 100 * prop.notna().mean(),
                  "active panel projects present": len(act_ids & seen[yr])})
lbc = lb.copy()
lbc["q_id"] = norm_id(lbc.q_id)
cur_prop = set(lbc.q_id[lbc["prop_date"].notna()])
erows.append({"edition (data through)": 2025, "file": Path(LBNL).name, "sheet": "current (panel source)",
              "proposed-COD field": "prop_date", "PJM rows": len(lbc), "statuses": "all",
              "% PJM rows with proposed COD": 100 * lbc.prop_date.notna().mean(),
              "active panel projects present": len(act_ids & set(lbc.q_id))})
w(md(pd.DataFrame(erows), index=False))
w("")
n_past = pd.Series({q: sum(q in seen_prop[y] for y in EDITIONS) for q in act_ids})
n_all = n_past + pd.Series({q: int(q in cur_prop) for q in act_ids})
cnt = pd.DataFrame({
    "editions with a proposed COD": range(0, 7),
    "active projects, past editions 2020-24 only": [int((n_past == k).sum()) for k in range(0, 7)],
    "active projects, incl. current 2025 file": [int((n_all == k).sum()) for k in range(0, 7)],
})
w(f"Currently active panel projects (last row 2025Q4, still waiting): {len(act_ids)}.")
w("")
w(md(cnt, index=False))
w("")
ge2_past = (n_past >= 2).mean()
ge2_all = (n_all >= 2).mean()
act_q = act.set_index("q_id").q_year
w(f"- In **at least 2 editions with a proposed COD**: {ge2_all:.1%} counting the current file, "
  f"{ge2_past:.1%} using past editions only.")
yr_tab = pd.DataFrame({"active": act_q.groupby(act_q).size(),
                       "in >= 2 editions (incl. current)": act_q[n_all.reindex(act_q.index) >= 2].groupby(
                           act_q[n_all.reindex(act_q.index) >= 2]).size()}).fillna(0).astype(int)
yr_tab["%"] = 100 * yr_tab.iloc[:, 1] / yr_tab.active
yr_tab.index = yr_tab.index.astype(int)
PROPS[2025] = pd.Series(pd.to_datetime(lbc.prop_date, errors="coerce").to_numpy(), index=lbc.q_id
                        ).dropna().groupby(level=0).first()
W = pd.DataFrame(PROPS).reindex(sorted(act_ids))
W = W[W.notna().sum(axis=1) >= 2]
first_p = W.bfill(axis=1).iloc[:, 0]
last_p = W.ffill(axis=1).iloc[:, -1]
moved = (last_p - first_p).dt.days
w(f"- Of those {len(W)}, the proposed COD moved later between the first and the latest edition for "
  f"{(moved > 0).mean():.1%} (later by > 1 year: {(moved > 365).mean():.1%}; median move when later "
  f"{moved[moved > 0].median() / 365.25:.1f} years), and moved earlier for {(moved < 0).mean():.1%}. "
  "Edition-to-edition, 8-17% move later each year.")
stale = (last_p < "2025-12-31") & (moved <= 0)
w(f"- **Stale dates:** {stale.mean():.1%} of them never moved and their latest proposed COD has already passed "
  "(e.g. still showing 2022-06-30 in the 2025 file). PJM/LBNL often don't update the date. A pushback feature "
  "needs two parts, 'moved later' and 'stated date already passed', because 'not moved' does not mean on time.")
w("- Coverage by panel entry year. The panel's q_year is LBNL's q_date, and LBNL re-dates TC2 projects "
  "(AG2/AH1 IDs submitted 2021) to 2025. That's why many '2025' entrants still appear in earlier editions:")
w("")
w(md(yr_tab.rename_axis("q_year")))
w("")
w("Caveats: the 2020 file holds active projects only (no withdrawn/operational rows), so a project that was "
  "already withdrawn by 2020 can't appear; this doesn't matter for currently active projects. "
  "`research/outputs/delay_cost.txt` showed the current file's `prop_date` is overwritten for operational "
  "projects; for still-active projects it is the current stated date, which is what a pushback feature compares "
  "against.")
w("")

# ------------------------------------------------------------------------------------------------
w("## 7. Local saturation feasibility (panel)")
w("")
rows = []
for lab, col in [("county", "county"), ("TO / utility", "utility"), ("POI name", "poi_name"), ("state", "us_state")]:
    rows.append({"field": lab, "panel column": col, "% non-null, all projects": 100 * real(last[col]).mean(),
                 "% non-null, active 2025Q4": 100 * real(act[col]).mean()})
w(md(pd.DataFrame(rows), index=False))
w("")
a = act.copy()
a["poi_n"] = norm_name(a.poi_name).where(real(a.poi_name))
a["county_n"] = (a.us_state.astype(str) + "|" + a.county.astype(str).str.upper().str.strip()).where(real(a.county))
a["to_n"] = a.utility.where(real(a.utility))
rows = []
for lab, col in [("POI (normalised name)", "poi_n"), ("county (state + county)", "county_n"), ("TO / utility", "to_n")]:
    vc = a[col].dropna().value_counts()
    rows.append({"level": lab, "distinct among active": len(vc), "with 2+ active projects": int((vc >= 2).sum()),
                 "active projects sharing with another": int(vc[vc >= 2].sum()),
                 "% of active sharing": 100 * vc[vc >= 2].sum() / len(a),
                 "median active per unit": float(vc.median()), "max": int(vc.max())})
w(md(pd.DataFrame(rows), index=False, floatfmt="{:.1f}"))
w("")
raw_poi = a.poi_name[real(a.poi_name)]
w(f"POI names are free text. Raw distinct names among active: {raw_poi.nunique()}; after normalising (upper case, "
  f"punctuation and spacing collapsed): {a.poi_n.nunique()}. Some names are line taps "
  "('X - Y 138 kV') rather than substations, so the same physical POI can still appear under two spellings.")
w("")
w("Top POIs by active projects: " + ", ".join(f"{k} ({v})" for k, v in a.poi_n.value_counts().head(8).items()))
w("")

dev_lb_all = real(lb.developer).mean()
dev_lb_act = real(lb.developer[lb.q_status == "active"]).mean()
dev_cy = real(c[c.Cycle.isin(["TC1", "TC2", "C01"])].Developer).mean()
w(f"Developer name: Cycle file `Developer` {dev_cy:.0%} filled (TC1/TC2/C01; {c.Developer.nunique()} distinct, "
  f"mostly project-level LLCs such as 'Rainbow Trout Solar LLC', not parent companies). Serial file: no "
  f"developer column. LBNL `developer` (not in the panel): {dev_lb_all:.1%} of PJM rows, {dev_lb_act:.1%} of "
  "active ones.")
w("")

# ------------------------------------------------------------------------------------------------
b = ph.set_index(["cycle", "phase"])["B': phase study posted (that field only)"]
w("## 8. Verdict")
w("")
w(f"- **Decision-point model for TC1/TC2: PARTIAL.** The stage at withdrawal and the per-phase study status "
  f"reproduce PJM's phase counts (TC2 {b[('TC2', 1)]}/{b[('TC2', 2)]} vs 450/270; TC1 within 2-13), and TC2 "
  "DP1 withdrawals line up with the window. But there are only two cycles: about 676 withdrawals over a handful of "
  "DP events, no DP election dates, and TC2 DP2 dates set to 2026-09-30. TC1 records DP exits as the phase "
  "before. It supports a DP-transition table (share surviving each DP), not a fitted hazard by DP.")
w(f"- **Cycle 1 forecastable: NO** (not with the current model). 816 C01 projects, inputs are complete (tech, MW, "
  "TO, county ~100%), but 815 of 816 are absent from the panel and none has passed a decision point yet. At most "
  "a scenario using TC2's DP survival rates.")
w(f"- **COD-pushback history: YES.** {ge2_all:.1%} of the 1,256 active panel projects have a proposed COD in "
  f"2+ LBNL editions ({ge2_past:.1%} from past editions alone); {(moved > 0).mean():.0%} have been pushed back "
  f"at least once and {stale.mean():.0%} carry a stale, already-passed date. Build it as 'moved later' plus "
  "'stated date passed'. For operational projects, read dates from past editions only, because the current "
  "file overwrites them.")
w("- **Best local-saturation level: POI.** It's 99.8% filled for active projects and specific: 1,018 POIs, 155 "
  "with 2+ active projects (31% of active projects share one). County is the fallback: 90% of active projects share "
  "one, too coarse to separate. TO has only 23 values, effectively a zone fixed effect.")
w(f"- **Developer name: YES for TC1/TC2/C01** (Cycle file, {dev_cy:.0%}, project-level LLC names), **NO for the "
  f"legacy Serial queue** (no column; LBNL has it for {dev_lb_all:.0%} of PJM rows).")

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))

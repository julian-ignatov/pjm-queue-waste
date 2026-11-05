"""Build the PJM request-quarter panel.

One row per project per calendar quarter while at risk, state measured at quarter start,
outcome = what happens during the quarter (0 stay, 1 withdraw, 2 IA, 3 COD).

Rules
  - Rows run from the q_date quarter to the exit quarter, or to 2025Q4 (censoring).
    An exit dated after 2025Q4 is not observed, so that project is censored.
  - stage at quarter start is 'studies' or 'ia'. age_state resets to 1 in the
    first quarter after the IA; age_total counts quarters since entry.
  - IA in the same quarter as a withdrawal or COD: the exit is recorded and the IA
    is not. IA in 2025Q4 for a censored project: recorded as outcome 2.
  - An IA before the entry quarter or after the exit quarter is set to missing
    and the project is kept (it then never enters the IA state).
  - Timing checks are done on quarters, the panel's resolution.
  - mw_ahead / n_ahead: same region, strictly earlier q_date, and still at risk at
    the start of the quarter (entered by that quarter, not exited before it).
    Exits during the quarter are not known at its start, so they still count.
  - IA dates: 'lbnl' uses LBNL ia_date as is; 'repaired' also fills blanks from
    data/pjm_ia_patch.csv (FERC eLibrary, 'day' precision, WMPAs included, window
    estimates already excluded).
  - Only quarter-start information goes into the panel. Final status, exit dates
    and future IA dates stay in the project table.
"""

import numpy as np
import pandas as pd

from pjmq import paths
from pjmq.common import queue_era
from pjmq.qid_map import agreement_status


END_Q = pd.Period("2025Q4", freq="Q")

OUTCOMES = {0: "stay", 1: "withdraw", 2: "ia", 3: "cod"}

DROP_REASONS = ["no_q_date", "withdrawn_no_wd_date", "operational_no_on_date",
                "exit_before_entry"]

MODES = {"lbnl": "LBNL IA", "repaired": "repaired IA"}

TRAIT_COLS = ["q_id", "region", "entity", "utility", "state", "county", "poi_name",
              "service", "type_clean", "q_date", "q_year"]

def add_project_key(df):
    """region|entity|q_id, unique across the whole file.

    q_id repeats across regions and even within one (NYISO, Southeast list some
    projects twice), so the remaining repeats get a '#2', '#3', ... suffix.
    """
    base = df["region"].astype(str) + "|" + df["entity"].astype(str) + "|" + df["q_id"].astype(str)
    n = base.groupby(base).cumcount()
    out = df.copy()
    out["project_key"] = base.where(n == 0, base + "#" + (n + 1).astype(str))
    assert out["project_key"].is_unique
    return out


def attach_ia(pjm, mode, patch_path=paths.PJM_IA_PATCH):
    """Set ia_date_used / ia_source. 'repaired' fills only where LBNL is blank."""
    out = pjm.copy()
    out["ia_date_used"] = out["ia_date"]
    out["ia_source"] = np.where(out["ia_date"].notna(), "lbnl", None)
    if mode == "repaired":
        patch = pd.read_csv(patch_path, parse_dates=["ia_date_filled"])
        assert (patch["ia_date_precision"] == "day").all()
        patch = patch[["q_id", "entity", "ia_date_filled"]]
        out = out.merge(patch, on=["q_id", "entity"], how="left", validate="one_to_one")
        fill = out["ia_date_used"].isna() & out["ia_date_filled"].notna()
        out.loc[fill, "ia_date_used"] = out.loc[fill, "ia_date_filled"]
        out.loc[fill, "ia_source"] = "ferc_elibrary"
        out = out.drop(columns="ia_date_filled")
    return out


def classify(pjm):
    """Final event, entry/exit/IA quarters and drop reason for each project."""
    p = pjm.copy()
    p["entry_q"] = p["q_date"].dt.to_period("Q")
    st = p["q_status"]
    p["exit_date"] = np.where(st == "withdrawn", p["wd_date"],
                              np.where(st == "operational", p["on_date"], pd.NaT))
    p["exit_date"] = pd.to_datetime(p["exit_date"])
    p["exit_q"] = p["exit_date"].dt.to_period("Q")
    p["ia_q"] = p["ia_date_used"].dt.to_period("Q")

    # Exits after the data end are not observed: censor at END_Q.
    p["exit_after_end"] = p["exit_q"].notna() & (p["exit_q"] > END_Q)
    observed = p["exit_q"].notna() & ~p["exit_after_end"]
    p["final_event"] = np.where(observed & (st == "withdrawn"), "withdrawn",
                                np.where(observed & (st == "operational"), "cod", "censored"))
    p["end_q"] = p["exit_q"].where(observed, END_Q)

    # An IA after the data end is future information for a censored project.
    p["ia_after_end"] = p["ia_q"].notna() & (p["ia_q"] > END_Q) & (p["final_event"] == "censored")
    p.loc[p["ia_after_end"], "ia_q"] = pd.NaT

    reason = pd.Series(pd.NA, index=p.index, dtype="object")
    checks = [
        ("no_q_date", p["q_date"].isna()),
        ("withdrawn_no_wd_date", (st == "withdrawn") & p["wd_date"].isna()),
        ("operational_no_on_date", (st == "operational") & p["on_date"].isna()),
        ("exit_before_entry", observed & (p["exit_q"] < p["entry_q"])),
    ]
    for name, mask in checks:
        reason = reason.mask(reason.isna() & mask.fillna(False), name)
    p["drop_reason"] = reason

    # An IA before entry or after the exit quarter is set to missing; the project stays.
    p["ia_source_raw"] = p["ia_source"]
    p["ia_outside_window"] = (p["drop_reason"].isna() & p["ia_q"].notna()
                              & ((p["ia_q"] < p["entry_q"])
                                 | (observed & (p["ia_q"] > p["exit_q"]))).fillna(False))
    p.loc[p["ia_outside_window"], ["ia_q", "ia_source"]] = [pd.NaT, None]

    # IA that enters the panel as outcome 2: not in an exit quarter.
    p["ia_same_q_as_exit"] = (p["drop_reason"].isna() & p["ia_q"].notna()
                              & (p["final_event"] != "censored") & (p["ia_q"] == p["end_q"]))
    p["ia_q_panel"] = p["ia_q"].where(p["drop_reason"].isna() & ~p["ia_same_q_as_exit"])
    return p


def expand(projects):
    """One row per project-quarter, from entry_q to end_q."""
    p = projects[projects["drop_reason"].isna()].reset_index(drop=True)
    entry = p["entry_q"].map(lambda q: q.ordinal).to_numpy()
    end = p["end_q"].map(lambda q: q.ordinal).to_numpy()
    ia = p["ia_q_panel"].map(lambda q: q.ordinal if pd.notna(q) else np.nan).to_numpy(float)
    n = end - entry + 1
    idx = np.repeat(np.arange(len(p)), n)
    offset = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)

    rows = p.loc[idx, TRAIT_COLS + ["project_key", "mw_1", "ia_source",
                                    "final_event"]].reset_index(drop=True)
    q_ord = entry[idx] + offset
    ia_ord = ia[idx]
    in_ia = ~np.isnan(ia_ord) & (q_ord > ia_ord)
    last = offset == n[idx] - 1

    rows["cal_q"] = pd.PeriodIndex.from_ordinals(q_ord, freq="Q")
    rows["stage"] = np.where(in_ia, "ia", "studies")
    rows["age_total"] = offset + 1
    rows["age_state"] = np.where(in_ia, q_ord - ia_ord, offset + 1).astype(int)
    outcome = np.zeros(len(rows), dtype=int)
    outcome[q_ord == ia_ord] = 2
    fe = rows["final_event"].to_numpy()
    outcome[last & (fe == "withdrawn")] = 1
    outcome[last & (fe == "cod")] = 3
    rows["outcome"] = outcome
    # The IA's source is known once the IA has happened (and is the y for outcome 2).
    rows["ia_source"] = rows["ia_source"].where(in_ia | (outcome == 2))
    return rows.drop(columns="final_event").rename(columns={"mw_1": "mw", "state": "us_state"})


def add_queue_pressure(panel):
    """MW and count of same-region projects with earlier q_date at risk this quarter."""
    keys = ["region", "cal_q", "q_date"]
    g = panel.groupby(keys, sort=True).agg(mw_d=("mw", "sum"), n_d=("mw", "size"))
    grp = g.groupby(level=["region", "cal_q"])
    g["mw_ahead"] = grp["mw_d"].cumsum() - g["mw_d"]   # strictly earlier q_date
    g["n_ahead"] = grp["n_d"].cumsum() - g["n_d"]
    out = panel.merge(g[["mw_ahead", "n_ahead"]].reset_index(), on=keys, how="left",
                      validate="many_to_one")
    out["n_ahead"] = out["n_ahead"].astype(int)
    return out


def region_rows(lbnl, region="PJM"):
    reg = lbnl[lbnl["region"] == region].copy()
    reg["q_id"] = reg["q_id"].astype(str)
    return reg


def build_panel(lbnl, mode, region="PJM", patch_path=paths.PJM_IA_PATCH):
    """Return (panel, projects) for one IA-date mode."""
    return panel_from_ia(attach_ia(region_rows(lbnl, region), mode, patch_path))


def panel_from_ia(reg):
    """(panel, projects) from region rows that already carry ia_date_used / ia_source.

    build_panel's modes set these via attach_ia.
    """
    projects = classify(reg)
    panel = add_queue_pressure(expand(projects))
    panel["cal_year"] = panel["cal_q"].dt.year
    panel["quarter"] = panel["cal_q"].dt.quarter
    panel["outcome_label"] = panel["outcome"].map(OUTCOMES)
    panel = panel.sort_values(["project_key", "cal_q"]).reset_index(drop=True)
    cols = ["project_key", "q_id", "cal_q", "cal_year", "quarter", "stage", "age_state",
            "age_total", "outcome", "outcome_label", "mw", "mw_ahead", "n_ahead",
            "type_clean", "service", "region", "entity", "utility", "us_state", "county",
            "poi_name", "q_date", "q_year", "ia_source"]
    return panel[cols], projects


def audit(panel, projects):
    """Panel counts as a dict of Series/DataFrames."""
    kept = projects[projects["drop_reason"].isna()]
    drops = projects["drop_reason"].value_counts().reindex(DROP_REASONS, fill_value=0)
    a = {}
    a["projects"] = pd.concat([
        pd.Series({"PJM rows in LBNL": len(projects)}),
        drops.rename(lambda r: f"dropped: {r}"),
        pd.Series({"dropped: total": int(drops.sum()), "kept": len(kept)}),
    ])
    fe = kept["final_event"].value_counts().reindex(["withdrawn", "cod", "censored"], fill_value=0)
    ia_src = panel.loc[panel["outcome"] == 2, "ia_source"].value_counts()
    a["final"] = pd.concat([
        fe.rename(lambda r: f"final: {r}"),
        pd.Series({
            "  censored: active/suspended": int((kept["final_event"].eq("censored")
                                                 & ~kept["exit_after_end"]).sum()),
            "  censored: exit dated after 2025Q4": int(kept["exit_after_end"].sum()),
            "IA moves in panel (outcome 2)": int((panel["outcome"] == 2).sum()),
            "  from LBNL ia_date": int(ia_src.get("lbnl", 0)),
            "  from FERC eLibrary": int(ia_src.get("ferc_elibrary", 0)),
            "IA not recorded: same quarter as exit": int(kept["ia_same_q_as_exit"].sum()),
            "IA ignored: dated after 2025Q4": int(kept["ia_after_end"].sum()),
            "IA in 2025Q4 kept as outcome 2": int(((panel["outcome"] == 2)
                                                   & (panel["cal_q"] == END_Q)).sum()),
        }),
    ])
    out_win = kept[kept["ia_outside_window"]]
    a["ia_out_window"] = out_win["ia_source_raw"].value_counts().reindex(
        ["lbnl", "ferc_elibrary"], fill_value=0).rename(lambda s: f"IA set to missing, from {s}")
    rpp = panel.groupby("project_key").size()
    a["rows"] = pd.Series({"panel rows": len(panel), "projects": rpp.size,
                           "rows/project mean": round(rpp.mean(), 2),
                           "p25": rpp.quantile(.25), "median": rpp.median(),
                           "p75": rpp.quantile(.75), "max": rpp.max(), "min": rpp.min()})
    a["by_stage"] = pd.crosstab(panel["stage"], panel["outcome_label"], margins=True,
                                margins_name="total")
    a["by_year"] = pd.crosstab(panel["cal_year"], panel["outcome_label"], margins=True,
                               margins_name="total")
    return a


def agreement_group(ia_phase_raw):
    """WMPA vs ISA from LBNL's raw agreement status ('unknown' when none is listed)."""
    a = agreement_status(ia_phase_raw)
    if a == "Wholesale Market Participation Agreement":
        return "WMPA"
    if a in ("Document Posted", "Interim Study"):
        return "ISA"
    if a == "Withdrawn":
        return "ISA (raw status Withdrawn)"
    return "unknown"


def coverage(panel, projects):
    """Exit routes: did each COD / withdrawal leave from the IA state or from studies?

    In PJM every COD should have an ISA or WMPA first, so studies -> COD means
    the IA date is missing (or fell in the exit quarter).
    """
    kept = projects[projects["drop_reason"].isna()].set_index("project_key")
    last = panel.groupby("project_key").tail(1).set_index("project_key")
    ex = last[last["outcome"].isin([1, 3])].copy()
    ex["route"] = ex["stage"].map({"ia": "from IA", "studies": "from studies"})
    ex["event"] = ex["outcome"].map({1: "withdraw", 3: "cod"})
    routes = ex.groupby(["event", "route"]).size()
    routes.index = [f"{e} {r}" for e, r in routes.index]
    for e in ["cod", "withdraw"]:
        n = ex["event"].eq(e).sum()
        routes[f"{e}: share from IA"] = round(ex.loc[ex["event"] == e, "route"]
                                              .eq("from IA").mean(), 3) if n else 0
    s2c = ex[(ex["event"] == "cod") & (ex["route"] == "from studies")]
    k = kept.loc[s2c.index]
    era = k["q_id"].map(queue_era).map({"old": "old (A-T)", "new": "newer (U+)"})
    by_era = era.value_counts().rename(lambda v: f"studies->COD, {v}")
    by_agr = k["IA_phase_raw"].map(agreement_group).value_counts().rename(
        lambda v: f"studies->COD, {v}")
    same_q = pd.Series({"studies->COD, IA in COD quarter": int(k["ia_same_q_as_exit"].sum()),
                        "studies->COD, IA outside window": int(k["ia_outside_window"].sum())})
    return {"routes": routes, "s2c_era": by_era, "s2c_agreement": by_agr, "s2c_ia": same_q}


def sanity_checks(panel, projects):
    kept = projects[projects["drop_reason"].isna()].set_index("project_key")
    last = panel.groupby("project_key").tail(1).set_index("project_key")
    fe = kept.loc[last.index, "final_event"]
    expect = fe.map({"withdrawn": 1, "cod": 3})
    cens = fe == "censored"
    exit_rows = panel["outcome"].isin([1, 3])
    after_exit = exit_rows.groupby(panel["project_key"]).cumsum().shift(fill_value=0)
    after_exit = after_exit.where(panel["project_key"].eq(panel["project_key"].shift()), 0)
    stage_ok = (panel.groupby("project_key")["stage"]
                .apply(lambda s: not ((s.shift() == "ia") & (s == "studies")).any()))
    ia_once = panel[panel["outcome"] == 2].groupby("project_key").size().le(1).all()
    gaps = panel.groupby("project_key")["cal_q"].apply(
        lambda s: (np.diff([q.ordinal for q in s]) == 1).all())
    checks = {
        "no duplicate project-quarters": not panel.duplicated(["project_key", "cal_q"]).any(),
        "every kept project has rows": set(kept.index) == set(last.index),
        "last row = withdraw for withdrawn": (last.loc[fe == "withdrawn", "outcome"] == 1).all(),
        "last row = COD for cod": (last.loc[fe == "cod", "outcome"] == 3).all(),
        "censored end in 2025Q4 with outcome 0/2": (
            (last.loc[cens, "cal_q"] == END_Q).all()
            and last.loc[cens, "outcome"].isin([0, 2]).all()),
        "exit outcome only on last row": (exit_rows.sum() == (~expect.isna()).sum()
                                          and (last.loc[~cens, "outcome"] == expect[~cens]).all()),
        "no rows after exit": (after_exit == 0).all(),
        "no rows after exit quarter": (panel["cal_q"] <= panel["project_key"].map(
            kept["end_q"])).all(),
        "quarters consecutive": gaps.all(),
        "at most one IA per project": ia_once,
        "never ia -> studies": stage_ok.all(),
        "age_state = 1 first quarter after IA": (
            panel.loc[(panel["stage"] == "ia")
                      & (panel.groupby("project_key")["stage"].shift() == "studies"),
                      "age_state"] == 1).all(),
        "no outcome 2 from stage 'ia'": not ((panel["stage"] == "ia")
                                                    & (panel["outcome"] == 2)).any(),
    }
    return pd.Series(checks)

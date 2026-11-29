"""Support / out-of-distribution classification against the PJM training data.

Levels (most to least restrictive): OUT_OF_SUPPORT > HISTORICAL_ANALOG_ONLY > UNPROCESSED_COHORT
> LIMITED_SUPPORT > IN_SUPPORT. Thresholds are frozen in the artifact (support_thresholds.json).
"""

import numpy as np
import pandas as pd

from pjmq.features import tech_group as _tech_group

ORDER = ["IN_SUPPORT", "LIMITED_SUPPORT", "UNPROCESSED_COHORT", "HISTORICAL_ANALOG_ONLY", "OUT_OF_SUPPORT"]
SIZE_EDGES = [-1, 50, 150, 1e12]
SIZE_LABELS = ["<=50 MW", "50-150 MW", ">150 MW"]
STAGE_AGE_LIMITED, STAGE_AGE_OUT = 28, 40
CELL_MIN_PROJECTS, CELL_MIN_IA, ZONE_MIN_IA = 50, 15, 15
UNPROCESSED_FROM = 2021


def tech_group(raw):
    return _tech_group(pd.Series([raw])).iloc[0]


def size_band(mw):
    return str(pd.cut([mw], SIZE_EDGES, labels=SIZE_LABELS)[0])


def build_thresholds(first):
    """first: one row per kept PJM project (base/observed panel first row) with tech, svc, mw, got_ia, utility, us_state, type_clean."""
    t = {"stage_age": {"limited_above": STAGE_AGE_LIMITED, "out_above": STAGE_AGE_OUT},
         "cell_min_projects": CELL_MIN_PROJECTS, "cell_min_ia": CELL_MIN_IA, "zone_min_ia": ZONE_MIN_IA,
         "unprocessed_entry_year": UNPROCESSED_FROM, "size_bands": SIZE_LABELS}
    t["mw_pct"] = {g: {k: float(v) for k, v in zip(["min", "p1", "p5", "p50", "p95", "p99", "max"],
                                                   d.mw.quantile([0, .01, .05, .5, .95, .99, 1]).to_numpy())} | {"n": int(len(d))}
                   for g, d in first.groupby("tech")}
    t["raw_types"] = {str(k): int(v) for k, v in first.type_clean.value_counts().sort_index().items()}
    cells = first.assign(band=pd.cut(first.mw, SIZE_EDGES, labels=SIZE_LABELS).astype(str)).groupby(["tech", "svc", "band"])
    t["cells"] = {f"{a}|{b}|{c}": {"n": int(len(d)), "ia": int(d.got_ia.sum())} for (a, b, c), d in cells}
    t["zones"] = {str(z): {"n": int(len(d)), "ia": int(d.got_ia.sum())} for z, d in first.groupby("utility")}
    t["states"] = {str(s): int(n) for s, n in first.us_state.value_counts().sort_index().items()}
    return t


def _chk(level, reason=None, **detail):
    return {"level": level, "reason": reason, **detail}


def check_support(p, st, th):
    """p: ProjectProfile; st: derive_state output; th: thresholds. Returns the support block."""
    checks = {}
    g = tech_group(p.technology)
    # technology
    if p.technology not in th["raw_types"] and g == "Other":
        checks["technology"] = _chk("OUT_OF_SUPPORT", f"Technology '{p.technology}' does not appear in PJM history", tech_group=g)
    elif g == "Other":
        checks["technology"] = _chk("LIMITED_SUPPORT", f"'{p.technology}' falls in the heterogeneous 'Other' group", tech_group=g)
    else:
        checks["technology"] = _chk("IN_SUPPORT", tech_group=g)
    # MW within technology group
    m = th["mw_pct"].get(g)
    if m is None:
        checks["mw"] = _chk("OUT_OF_SUPPORT", f"No PJM history for technology group {g}")
    else:
        pct = None
        if p.mw < m["p1"] or p.mw > m["p99"]:
            checks["mw"] = _chk("OUT_OF_SUPPORT", f"{p.mw:g} MW is outside the 1st-99th percentile of PJM {g} projects "
                                                  f"({m['p1']:g}-{m['p99']:g} MW)", p1=m["p1"], p99=m["p99"])
        elif p.mw < m["p5"] or p.mw > m["p95"]:
            checks["mw"] = _chk("LIMITED_SUPPORT", f"{p.mw:g} MW is outside the 5th-95th percentile of PJM {g} projects "
                                                   f"({m['p5']:g}-{m['p95']:g} MW)", p5=m["p5"], p95=m["p95"])
        else:
            checks["mw"] = _chk("IN_SUPPORT", p5=m["p5"], p95=m["p95"])
    # service
    if p.service_type == "unknown":
        checks["service"] = _chk("LIMITED_SUPPORT", "Service type unknown; scored as NRIS (no training rows for unknown)")
    else:
        checks["service"] = _chk("IN_SUPPORT")
    # combination cell
    svc = p.service_type if p.service_type != "unknown" else "NRIS"
    cell = th["cells"].get(f"{g}|{svc}|{size_band(p.mw)}", {"n": 0, "ia": 0})
    if cell["n"] == 0:
        checks["combination"] = _chk("OUT_OF_SUPPORT", f"No PJM projects with {g} x {svc} x {size_band(p.mw)}", **cell)
    elif cell["n"] < th["cell_min_projects"] or cell["ia"] < th["cell_min_ia"]:
        checks["combination"] = _chk("LIMITED_SUPPORT", f"Sparse history for {g} x {svc} x {size_band(p.mw)} "
                                                        f"({cell['n']} projects, {cell['ia']} IA events)", **cell)
    else:
        checks["combination"] = _chk("IN_SUPPORT", **cell)
    # location (never a model input)
    if p.state and p.state not in th["states"]:
        checks["location"] = _chk("OUT_OF_SUPPORT", f"State '{p.state}' is outside the PJM footprint in the data")
    elif p.zone and p.zone not in th["zones"]:
        checks["location"] = _chk("OUT_OF_SUPPORT", f"Zone '{p.zone}' is not a PJM transmission owner in the data")
    elif p.zone and th["zones"][p.zone]["ia"] < th["zone_min_ia"]:
        z = th["zones"][p.zone]
        checks["location"] = _chk("LIMITED_SUPPORT", f"Zone {p.zone} has sparse history ({z['ia']} IA events)", sparse_zone=True, **z)
    else:
        checks["location"] = _chk("IN_SUPPORT", note="Location is not a model input; it never changes the forecast")
    # stage age
    a = st.get("stage_age_quarters")
    if a is None:
        checks["stage_age"] = _chk("IN_SUPPORT", note="not applicable")
    elif a > th["stage_age"]["out_above"]:
        checks["stage_age"] = _chk("OUT_OF_SUPPORT", f"{a} quarters in stage exceeds the supported range (>{th['stage_age']['out_above']})")
    elif a > th["stage_age"]["limited_above"]:
        checks["stage_age"] = _chk("LIMITED_SUPPORT", f"{a} quarters in stage is rare historically (>{th['stage_age']['limited_above']})")
    else:
        checks["stage_age"] = _chk("IN_SUPPORT")
    # cohort / mode
    if p.current_stage == "pre_queue":
        checks["cohort"] = _chk("HISTORICAL_ANALOG_ONLY", "Pre-queue project: PJM's reformed process has no training analog")
    elif st["entry_year"] >= th["unprocessed_entry_year"]:
        checks["cohort"] = _chk("UNPROCESSED_COHORT", f"Entered {st['entry_year']}: 2021+ entrants have almost no resolved "
                                                      "outcomes (12 IAs among 1,905 entrants through 2025Q4)")
    else:
        checks["cohort"] = _chk("IN_SUPPORT")
    level = max((c["level"] for c in checks.values()), key=ORDER.index)
    reasons = [c["reason"] for c in checks.values() if c["reason"] and c["level"] != "IN_SUPPORT"]
    return {"level": level, "reasons": reasons, "checks": checks,
            "limited_reason_count": sum(c["level"] == "LIMITED_SUPPORT" for c in checks.values())}

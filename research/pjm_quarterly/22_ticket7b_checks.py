"""Ticket 7b checks on the production v2 (V1s) fit: validated-horizon evidence and the 2021+ cohort gate.

1. Withdraw before IA: pooled pred/obs with wave-quarter withdrawals censored, recent-origin view (4, 8 quarters);
   14-origin view as the fallback (4, 8, 12, 20).
2. COD: pooled pred/obs in the 14-origin view, all active (4, 8, 12, 20) and IA holders (4, 8, 12).
3. 2021+ entrants in studies (recent-origin view): A and B at 1y and 2y, with and without wave censoring, next to the
   all-projects (in studies) ratios.
4. How many of the active 2025Q4 records the cohort gate marks UNPROCESSED_COHORT under pjm_beta_v2.

Output: outputs/ticket7b_checks.json (read by engine.artifact --v2) and outputs/ticket7b_checks.txt
"""
import importlib
import json
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401

SC = importlib.import_module("07_waste_scorecard")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
T18 = importlib.import_module("18_waste_scorecard_ticket6c")
T20 = importlib.import_module("20_ticket7_port_check")
from pjmq import model_v2 as M2  # noqa: E402

T0 = time.time()
LO, HI = SC.PASS_LO, SC.PASS_HI


def cell(store, name, mask_fn, hs, grp_of, nowave=False):
    """Pooled-origin pred/obs for output `name` over rows selected by mask_fn(d); optional wave censoring (B only)."""
    d = pd.concat(store["d"], ignore_index=True)
    inc = np.vstack(store["inc"][name])
    m = mask_fn(d).to_numpy()
    d, cum = d[m].reset_index(drop=True), np.cumsum(inc[m], axis=1)
    T, E, k = SC.event_coding(d, name)
    if nowave:
        o = np.array([pd.Period(x, freq="Q").ordinal for x in d.origin])
        g = grp_of.reindex(d.project_key).fillna("other").to_numpy()
        in_wave = np.array([(gg, oo + tt) in T3.WAVE_SET for gg, oo, tt in zip(g, o, T)])
        E = np.where((E == k) & in_wave, 0, E)
    out = {}
    for h in hs:
        keep = (d.H >= h).to_numpy()
        if keep.sum() == 0:
            continue
        obs = SC.aj_cif(T[keep], E[keep], k, h)[h - 1]
        pred = float(cum[keep, h - 1].mean())
        ev = int(((E[keep] == k) & (T[keep] <= h)).sum())
        r = pred / obs if obs > 0 else np.nan
        out[h] = dict(n=int(keep.sum()), events=ev, pred=pred, obs=float(obs), ratio=float(r),
                      passes=bool(ev >= SC.MIN_EVENTS and LO <= r <= HI))
    return out


def longest(cells, hs):
    """Longest horizon h such that every horizon up to h passes."""
    best = 0
    for h in hs:
        if h in cells and cells[h]["passes"]:
            best = h
        else:
            break
    return best


def gate_count():
    from engine import api
    from engine.artifact import MODEL_VERSION_V2, load_artifact, load_records
    from engine.forecast import _plan
    from engine.profile import from_lbnl_record
    A = load_artifact(MODEL_VERSION_V2)
    rec = load_records(A["manifest"]["data_version"])
    act = rec[rec.final_event == "censored"]
    O = pd.Period(A["manifest"]["data_asof"], freq="Q")
    rows = []
    for r in act.to_dict("records"):
        p = from_lbnl_record(r, A["manifest"]["data_asof"])
        pl = _plan(p, A, O)
        ch = pl["sup"]["checks"]
        others = [c["level"] for k, c in ch.items() if k != "cohort"]
        rows.append(dict(stage=p.current_stage, ia_status=p.ia_status, level=pl["sup"]["level"], cohort=ch["cohort"]["level"],
                         tech=r["type_clean"], other_worst=max(others, key=lambda x: ["IN_SUPPORT", "LIMITED_SUPPORT", "UNPROCESSED_COHORT",
                                                                                     "HISTORICAL_ANALOG_ONLY", "OUT_OF_SUPPORT"].index(x))))
    G = pd.DataFrame(rows)
    del api
    return G


def main():
    P0, pr = SC.load_panel()
    P = M2.prepare_panel(P0)
    grp_of = pd.Series(M2.tc_group(P.drop_duplicates("project_key").q_id.to_numpy()),
                       index=P.drop_duplicates("project_key").project_key)
    stores = {}
    for view in ("recent", "14-origin"):
        origins = T18.VIEWS[view][0]
        print(f"== {view} ({time.time() - T0:.0f}s)", flush=True)
        per_env = SC.collect(P, pr, origins, env_names=("long-run",), train_start=T18.TRAIN_START,
                             fit_fn=T20.prod_fit, sim_fn=T20.prod_sim)
        stores[view] = per_env["long-run"]
    studies = lambda d: d.stage == "studies"  # noqa: E731
    new = lambda d: (d.stage == "studies") & (d.q_year >= 2021)  # noqa: E731
    everyone = lambda d: d.stage.notna()  # noqa: E731
    holders = lambda d: d.stage == "ia"  # noqa: E731

    res = {
        "B_recent_nowave": cell(stores["recent"], "B_wd_preIA", studies, [4, 8], grp_of, nowave=True),
        "B_recent_plain": cell(stores["recent"], "B_wd_preIA", studies, [4, 8], grp_of),
        "B_14_nowave": cell(stores["14-origin"], "B_wd_preIA", studies, [4, 8, 12, 20], grp_of, nowave=True),
        "B_14_plain": cell(stores["14-origin"], "B_wd_preIA", studies, [4, 8, 12, 20], grp_of),
        "D_all_14": cell(stores["14-origin"], "D_COD_all", everyone, [4, 8, 12, 20], grp_of),
        "D_holders_14": cell(stores["14-origin"], "D_COD_holders", holders, [4, 8, 12], grp_of),
        "A_recent_all": cell(stores["recent"], "A_IA", studies, [4, 8], grp_of),
        "A_recent_2021": cell(stores["recent"], "A_IA", new, [4, 8], grp_of),
        "B_recent_2021_plain": cell(stores["recent"], "B_wd_preIA", new, [4, 8], grp_of),
        "B_recent_2021_nowave": cell(stores["recent"], "B_wd_preIA", new, [4, 8], grp_of, nowave=True),
    }
    # horizons
    hb_r = longest(res["B_recent_nowave"], [4, 8])
    if hb_r:
        hb, src = hb_r, ("recent", res["B_recent_nowave"][hb_r])
    else:
        hb = longest(res["B_14_nowave"], [4, 8, 12, 20])
        src = ("14-origin", res["B_14_nowave"].get(hb))
    hd_all = longest(res["D_all_14"], [4, 8, 12, 20])
    hd_hold = longest(res["D_holders_14"], [4, 8, 12])
    hor = {
        "ia": {"validated_horizon_quarters": 12, "source": "Ticket 6 verdict: A validated to 3 years (kept)"},
        "withdraw_pre_ia": {"validated_horizon_quarters": hb or None, "source_view": src[0],
                            "rule": "pooled pred/obs within 0.80-1.25 (>= 30 events) at every horizon up to this one, wave-quarter "
                                    "withdrawals censored; recent-origin view, else 14-origin",
                            "ratio_at_horizon": src[1]["ratio"] if src[1] else None, "events_at_horizon": src[1]["events"] if src[1] else None},
        "cod": {"validated_horizon_quarters": min(hd_all, hd_hold) or None,
                "validated_horizon_quarters_all_active": hd_all or None, "validated_horizon_quarters_ia_holders": hd_hold or None,
                "source_view": "14-origin", "rule": "pooled pred/obs within 0.80-1.25 (>= 30 events) at every horizon up to this one",
                "ratio_at_horizon_all_active": res["D_all_14"][hd_all]["ratio"] if hd_all else None,
                "ratio_at_horizon_ia_holders": res["D_holders_14"][hd_hold]["ratio"] if hd_hold else None},
        "withdraw_post_ia": {"validated_horizon_quarters": 12, "source": "observed 2021+ signer rates cover 3 years after signing"},
    }
    # gate decision: each 2021+ A/B cell (>= 30 events) passes, or its ratio relative to all projects is within 0.80-1.25
    gate_rows, ok = [], True
    for out, key_new, key_all in [("A_IA", "A_recent_2021", "A_recent_all"), ("B_wd_preIA", "B_recent_2021_plain", "B_recent_plain"),
                                  ("B_wd_preIA (waves censored)", "B_recent_2021_nowave", "B_recent_nowave")]:
        for h in (4, 8):
            a, b = res[key_new].get(h), res[key_all].get(h)
            if a is None:
                continue
            rel = a["ratio"] / b["ratio"] if b else np.nan
            judged = a["events"] >= SC.MIN_EVENTS
            cell_ok = (not judged) or a["passes"] or (LO <= rel <= HI)
            if judged and out != "B_wd_preIA":       # plain B is shown for context; the waves-censored B is judged
                ok &= cell_ok
            gate_rows.append(dict(output=out, horizon=f"{h // 4}y", events=a["events"], n=a["n"], ratio_2021=a["ratio"],
                                  ratio_all=b["ratio"] if b else None, relative=rel, passes_band=a["passes"],
                                  within_band_of_all=bool(LO <= rel <= HI), judged=judged))
    G = gate_count()
    hidden = G[G.cohort == "UNPROCESSED_COHORT"]
    summary = {"horizons": hor, "evidence": res, "gate_rows": gate_rows, "gate_remove_for_v2": bool(ok),
               "gate_counts": {"active_records": int(len(G)), "marked_unprocessed": int(len(hidden)),
                               "by_stage": hidden.groupby(["stage", "ia_status"]).size().rename("n").reset_index().to_dict("records"),
                               "level_without_gate": hidden.other_worst.value_counts().to_dict(),
                               "by_tech": hidden.tech.value_counts().to_dict()}}
    (OUT / "ticket7b_checks.json").write_text(json.dumps(summary, indent=1, default=float) + "\n")

    L = []
    w = L.append
    fmt = lambda c: " | ".join(f"{h}q {x['ratio']:.2f} ({x['events']} ev){' pass' if x['passes'] else ''}" for h, x in c.items())  # noqa: E731
    w("TICKET 7b CHECKS (production v2 = Ticket 6d V1s fit, long-run, base_observed panel)")
    w("")
    w("Validated-horizon evidence (pooled pred/obs; pass = 0.80-1.25 with >= 30 events)")
    for k in ["B_recent_nowave", "B_recent_plain", "B_14_nowave", "B_14_plain", "D_all_14", "D_holders_14"]:
        w(f"  {k:<18} {fmt(res[k])}")
    w("")
    w("Chosen horizons:")
    for k, v in hor.items():
        w(f"  {k:<17} {v['validated_horizon_quarters']}  {json.dumps({kk: vv for kk, vv in v.items() if kk != 'validated_horizon_quarters'}, default=float)}")
    w("")
    w("2021+ entrants in studies, recent-origin view (all = every project in studies at the same origins)")
    w(pd.DataFrame(gate_rows).round(3).to_string(index=False))
    w(f"Gate decision for v2: {'remove (2021+ cells pass or sit within 0.80-1.25 of the all-project ratio)' if ok else 'keep, as a warning (2021+ cells fall outside the band)'}")
    w("")
    w(f"Cohort gate on the {len(G)} active 2025Q4 records: {len(hidden)} marked UNPROCESSED_COHORT")
    w(hidden.groupby(["stage", "ia_status"]).size().to_string())
    w("Support level they would have without the cohort check: " + json.dumps(hidden.other_worst.value_counts().to_dict()))
    w(f"Runtime {time.time() - T0:.0f}s")
    txt = "\n".join(L)
    (OUT / "ticket7b_checks.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()

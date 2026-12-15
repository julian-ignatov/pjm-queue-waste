"""Reference checks for the v2dp demo (Ticket 29). Compares this checkout's numbers with docs/reference_outputs.json.

    .venv/bin/python scripts/check_reference.py            # check; exit 1 on any difference
    .venv/bin/python scripts/check_reference.py --write    # create docs/reference_outputs.json (refuses to overwrite)

Everything is computed in process on the code paths the site uses (no web server needed):
  1. population    active 2025Q4 records -> served / closed queue / not supported (exact counts), as the Queue screen
                   (research/export_queue_overview_v2dp.py)
  2. headline      expected number of projects per outcome at 4 / 8 / 12 quarters, summed over the served projects
                   (abs tolerance 1e-9)
  3. dp            DP shares as loaded from the artifact (exact), and the TC2 DP2 out-of-sample check from Ticket 13c
                   (out/dp/ticket13c_events_2025q4.csv: v2dp predicted vs observed withdrawals at 2026Q3)
  4. parity        engine per-project outcomes vs out/dp/ticket13h_forecast_2025q4.csv (read with
                   float_precision="round_trip"): 29,440 project-quarters, max abs diff must be 0.0
  5. cost          the Cost screen for AG2-411 and AC2-186: engine simulate with the site's default settings (fixed seed,
                   path count, horizon, scenario), then financial_impact.handle() with the request the site builds
                   (web/src/app/compare/financialModel.ts buildFinancialRequest). Full-precision outputs must match
                   exactly; the rounded values must also match what the Ticket 27/28 screen showed.
The reference file is never edited to make a check pass: differences are reported.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("PJM_ENGINE_MODEL", "pjm_beta_v2dp")
ROOT = Path(__file__).resolve().parents[1]
RQ = ROOT / "research" / "pjm_quarterly"
sys.path.insert(0, str(RQ))
sys.path.insert(0, str(ROOT / "research" / "financial_layer"))
os.chdir(RQ)                      # the engine resolves some paths relative to research/pjm_quarterly

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from engine import api  # noqa: E402
from engine.artifact import MODEL_VERSION_V2DP, load_artifact, load_records  # noqa: E402
from engine.forecast import OUTCOME_KEYS, _forecast_many  # noqa: E402
from engine.profile import from_lbnl_record  # noqa: E402
from financial_impact.__main__ import handle as financial_handle  # noqa: E402

REF = ROOT / "docs" / "reference_outputs.json"
PARITY_CSV = ROOT / "out" / "dp" / "ticket13h_forecast_2025q4.csv"
EVENTS_13C = ROOT / "out" / "dp" / "ticket13c_events_2025q4.csv"
HORIZONS = (4, 8, 12)
GEN = "2026-12-15T00:00:00Z"      # fixed generated_at (provenance only; no number depends on it)

COST_PROJECTS = ("AG2-411", "AC2-186")
COST_INPUTS = {"reference_cod_quarter": "2027Q2", "price_basis": "user_entered", "user_price_per_mwh": "40",
               "capacity_factor_pct": "22", "operating_margin_pct": "60", "discount_rate_pct": "8"}
# What the Cost screen showed in Tickets 27 and 28 (out/audit/ticket27_screens/cost_two_projects_40.png), rounded as shown
SCREEN = {
    "AG2-411": {"cod": "2030 Q3", "pct": 19, "annual_cash_flow": "$2.91M", "value_at_target": "$28.25M",
                "expected_loss": "$6.45M", "per_quarter": "$538k"},
    "AC2-186": {"cod": "2028 Q1", "pct": 72, "annual_cash_flow": "$463k", "value_at_target": "$4.48M",
                "expected_loss": "$378k", "per_quarter": "$85k"},
}
# The Queue screen in Tickets 27/28 (out/audit/ticket28 click-through), expected counts rounded to whole projects
SCREEN_QUEUE = {4: {"withdraw_pre_ia": 80, "withdraw_post_ia": 66, "cod": 66, "still_waiting": 523},
                8: {"withdraw_pre_ia": 125, "withdraw_post_ia": 114, "cod": 108, "still_waiting": 389},
                12: {"withdraw_pre_ia": 125, "withdraw_post_ia": 156, "cod": 147, "still_waiting": 308}}


def fmt_usd(x):
    """web/src/app/compare/financialModel.ts fmtUSD (JS toFixed: round half away from zero on the decimal string)."""
    s = "−" if x < 0 else ""
    v = abs(x)
    if v >= 1e9:
        return f"{s}${v / 1e9:.2f}B"
    if v >= 1e6:
        return f"{s}${v / 1e6:.2f}M"
    if v >= 1e3:
        return f"{s}${v / 1e3:.0f}k"
    return f"{s}${v:.0f}"


def qlabel(q):
    return f"{q[:4]} Q{q[-1]}"


# --- computations -------------------------------------------------------------------------------------------------

def forecast_records():
    A = load_artifact(MODEL_VERSION_V2DP)
    man = A["manifest"]
    rec = load_records(man["data_version"])
    act = rec[rec.final_event == "censored"]
    profiles = [from_lbnl_record(r, man["data_asof"]) for r in act.to_dict("records")]
    return A, _forecast_many(profiles, MODEL_VERSION_V2DP, man["data_asof"], None, GEN)


def population(recs):
    served, closed, unsupported, other = [], [], [], []
    for r in recs:
        o = r.get("outcomes") or {}
        if o.get("population_flag") == "closed_queue":
            closed.append(r)
        elif o.get("available"):
            served.append(r)
        elif r["support"]["level"] == "OUT_OF_SUPPORT":
            unsupported.append(r)
        else:
            other.append(r)
    counts = {"active": len(recs), "served": len(served), "closed_queue": len(closed), "not_supported": len(unsupported),
              "other": len(other)}
    return counts, served


def headline(served):
    return {str(h): {k: float(sum(r["outcomes"]["quarters"][h - 1][k] for r in served)) for k in OUTCOME_KEYS}
            for h in HORIZONS}


def dp_block(A):
    prod = A["dp"]["production"]
    out = {"dp_share": {k: {"rate": v["rate"], "withdrawn": v["withdrawn"], "n": v["n"]} for k, v in prod["dp_share"].items()},
           "rri_share": {k: prod["rri_share"][k] for k in ("rate", "withdrawn", "n")},
           "ia_floor_before_final_dp": prod["ia_floor_before_final_dp"]["rate"]}
    E = pd.read_csv(EVENTS_13C, float_precision="round_trip")
    e = E[(E.event == "TC2 DP2") & (E.group == "TC2 non-RRI")].iloc[0]
    out["tc2_dp2_out_of_sample_13c"] = {"observed_withdrawals": int(e.observed_wd_dated), "n_exposed": int(e.n_exposed_obs),
                                        "predicted_v2dp": float(e["pred_wd_pre v2dp_A"]),
                                        "source": "out/dp/ticket13c_events_2025q4.csv (TC2 DP2, TC2 non-RRI, v2dp_A)"}
    return out


def parity(recs):
    rows = []
    for r in recs:
        o = r.get("outcomes")
        if not o or not o.get("quarters"):
            continue
        for k, qq in enumerate(o["quarters"], 1):
            rows.append({"queue_id": r["project"]["label"], "quarter_index": k, **{c: qq[c] for c in OUTCOME_KEYS}})
    E = pd.DataFrame(rows)
    P = pd.read_csv(PARITY_CSV, float_precision="round_trip")
    M = P.merge(E, on=["queue_id", "quarter_index"], how="outer", suffixes=("_pub", "_eng"), indicator=True)
    b = M[M._merge == "both"]
    return {"engine_project_quarters": int(len(E)), "published_project_quarters": int(len(P)), "matched": int(len(b)),
            "max_abs_diff": {c: float(np.abs(b[c + "_pub"] - b[c + "_eng"]).max()) for c in OUTCOME_KEYS}}


def cost_cases():
    meta = api.handle({"action": "meta"})["result"]
    sm = meta["simulation"]
    items = {p["queue_id"]: p for p in meta["existing_projects"]["items"]}
    settings = {"scenario": sm["default_scenario"], "seed": sm["default_seed"], "n_paths": sm["default_paths"],
                "horizon_quarters": sm["max_horizon_quarters"]}
    profiles = [{"label": q, "source": "existing", "project_id": items[q]["project_id"]} for q in COST_PROJECTS]
    res = api.handle({"action": "simulate", "profiles": profiles, **settings})
    if not res.get("ok"):
        raise RuntimeError(f"simulate failed: {res}")
    res = res["result"]
    if res["validation"]["status"] != "passed":
        raise RuntimeError(f"simulation validation: {res['validation']}")
    out = {"simulation_settings": settings, "model_version": res["model_version"],
           "manifest_sha256": res["projects"][0]["provenance"]["manifest_sha256"], "inputs": COST_INPUTS, "projects": {}}
    for q in COST_PROJECTS:
        sp = next(p for p in res["projects"] if p["label"] == q)
        t = sp["operation_timing"]
        it = items[q]
        req = {"project": {"label": q, "technology": it["technology"], "mw": it["mw"],
                           "pricing_pnode_id": None, "pricing_zone_id": None},
               "assumptions": {k: COST_INPUTS[k] for k in ("capacity_factor_pct", "operating_margin_pct", "discount_rate_pct",
                                                           "reference_cod_quarter", "price_basis", "user_price_per_mwh")},
               "simulation": {"simulation_id": res["simulation_id"], "scenario_id": res["scenario"]["scenario_id"],
                              "forecast_origin": res["forecast_origin"], "horizon_quarters": res["horizon_quarters"],
                              "quarter_axis": sp.get("quarter_axis"),
                              "operation_band": (sp.get("operation") or [{}])[-1].get("band"),
                              "operation_timing": {"shown": True, "histogram": [{"quarter": h["quarter"], "count": h["count"]}
                                                                                 for h in t["histogram"]]}
                              if t.get("shown") else {"shown": False, "reason": t.get("reason")}}}
        f = financial_handle(req)
        if not f.get("ok"):
            raise RuntimeError(f"financial calculation failed for {q}: {f}")
        r = f["result"]
        pv = r["pv_loss"]
        out["projects"][q] = {
            "project": {"technology": it["technology"], "mw": it["mw"]},
            "stream_identity": sp["provenance"]["stream_identity"],
            "cod_p10": t["p10"], "cod_p50": t["p50"], "cod_p90": t["p90"],
            "paths_reaching_cod": t["event_count"], "n_paths": res["n_paths"],
            "share_reaching_cod": t["event_count"] / res["n_paths"],
            "annual_mwh": r["generation"]["annual_mwh"],
            "annual_gross_revenue": r["revenue"]["annual_gross_revenue"],
            "annual_operating_cash_flow": r["revenue"]["annual_operating_cash_flow"],
            "value_at_target_cod": pv["pv_reference"],
            "expected_loss_if_built": pv["mean"],
            "loss_per_quarter_of_delay": pv["loss_per_quarter_of_delay"],
            "loss_p10": pv["p10"], "loss_p50": pv["p50"], "loss_p90": pv["p90"],
            "valuation_quarter": r["timing"]["valuation_quarter"]}
    return out


def compute():
    t0 = time.time()
    A, recs = forecast_records()
    counts, served = population(recs)
    cur = {"population": counts, "headline": headline(served), "dp": dp_block(A), "parity": parity(recs), "cost": cost_cases()}
    cur["_seconds"] = round(time.time() - t0, 1)
    return cur


# --- checks -------------------------------------------------------------------------------------------------------

def check(cur, ref):
    fails, lines = [], []

    def ok(name, cond, detail=""):
        lines.append(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))
        if not cond:
            fails.append(name)

    pc, pr = cur["population"], ref["population"]
    ok("population counts exact", pc == pr, json.dumps(pc) + ("" if pc == pr else f" vs reference {json.dumps(pr)}"))
    worst = max(abs(cur["headline"][h][k] - ref["headline"][h][k]) for h in ref["headline"] for k in OUTCOME_KEYS)
    ok("headline 4/8/12q, five outcomes, abs diff <= 1e-9", worst <= 1e-9, f"max abs diff {worst:.3g}")
    scr = all(round(cur["headline"][str(h)][k]) == v for h, row in SCREEN_QUEUE.items() for k, v in row.items())
    ok("headline matches the Queue screen (rounded)", scr,
       "; ".join(f"{h}q " + "/".join(str(round(cur['headline'][str(h)][k])) for k in SCREEN_QUEUE[h]) for h in HORIZONS))
    ok("DP shares as loaded (exact)", cur["dp"]["dp_share"] == ref["dp"]["dp_share"] and cur["dp"]["rri_share"] == ref["dp"]["rri_share"]
       and cur["dp"]["ia_floor_before_final_dp"] == ref["dp"]["ia_floor_before_final_dp"],
       ", ".join(f"{k} {v['rate']:.4f}" for k, v in cur["dp"]["dp_share"].items()) + f", RRI {cur['dp']['rri_share']['rate']:.3f}")
    t, tr = cur["dp"]["tc2_dp2_out_of_sample_13c"], ref["dp"]["tc2_dp2_out_of_sample_13c"]
    ok("TC2 DP2 out of sample: 74.3 predicted vs 68 observed", t == tr and round(t["predicted_v2dp"], 1) == 74.3
       and t["observed_withdrawals"] == 68, f"predicted {t['predicted_v2dp']!r}, observed {t['observed_withdrawals']}")
    p = cur["parity"]
    ok("parity vs ticket13h_forecast_2025q4.csv: 29,440 project-quarters, max diff 0.0",
       p["matched"] == p["engine_project_quarters"] == p["published_project_quarters"] == 29440
       and max(p["max_abs_diff"].values()) == 0.0, f"matched {p['matched']:,}, max diff {max(p['max_abs_diff'].values())}")
    c, cr = cur["cost"], ref["cost"]
    ok("Cost: fixed seed, path count, horizon, scenario", c["simulation_settings"] == cr["simulation_settings"],
       json.dumps(c["simulation_settings"]))
    ok("Cost: artifact manifest (seeds the Monte Carlo streams)", c["manifest_sha256"] == cr["manifest_sha256"], c["manifest_sha256"][:16])
    for q in COST_PROJECTS:
        a, b = c["projects"][q], cr["projects"][q]
        diff = {k: (a[k], b[k]) for k in b if a.get(k) != b[k]}
        ok(f"Cost {q}: full-precision outputs identical", not diff, "" if not diff else json.dumps(diff)[:400])
        s = SCREEN[q]
        shown = {"cod": qlabel(a["cod_p50"]), "pct": round(a["share_reaching_cod"] * 100),
                 "annual_cash_flow": fmt_usd(a["annual_operating_cash_flow"]), "value_at_target": fmt_usd(a["value_at_target_cod"]),
                 "expected_loss": fmt_usd(a["expected_loss_if_built"]), "per_quarter": fmt_usd(a["loss_per_quarter_of_delay"])}
        ok(f"Cost {q}: matches the Ticket 27/28 screen (rounded)", shown == s, json.dumps(shown, ensure_ascii=False))
    return fails, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="create docs/reference_outputs.json (refuses to overwrite)")
    a = ap.parse_args()
    cur = compute()
    if a.write:
        if REF.exists():
            sys.exit(f"{REF} exists; the reference is never rewritten to make a check pass. Delete it by hand to regenerate.")
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        ref = {"_about": "Reference outputs for scripts/check_reference.py (Ticket 29). Computed in process on the "
                         "committed pjm_beta_v2dp artifact; see the script docstring for what each block is.",
               "_generated_at_commit": commit, "_python": sys.version.split()[0], "_pandas": pd.__version__,
               "_numpy": np.__version__, **{k: v for k, v in cur.items() if not k.startswith("_")}}
        REF.write_text(json.dumps(ref, indent=1, sort_keys=False, ensure_ascii=False) + "\n")
        print(f"wrote {REF}")
    ref = json.loads(REF.read_text())
    fails, lines = check(cur, ref)
    print("\n".join(lines))
    print(f"{'ALL PASS' if not fails else f'{len(fails)} FAILED'} ({cur['_seconds']} s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

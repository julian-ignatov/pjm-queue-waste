"""Ticket 7 report: assembles outputs/ticket7_report.txt from the port check, warnings_v2.csv, the pjm_beta_v2 artifact,
the engine test results and the example API output (engine.v2_tests writes outputs/engine/v2_examples_outcomes.json).

Run after: 20_ticket7_port_check.py, py -m engine.artifact --v2, py -m engine.v2_tests (and the v1 suites).
"""
import hashlib
import json

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)
from pjmq import model_v2 as M2  # noqa: E402

ENG = OUT / "engine"
ART = ENG / "artifacts" / "pjm_beta_v2"


def runs_6d():
    c = pd.read_csv(OUT / "scorecard_ticket6d.csv", low_memory=False)
    r = c[c.breakdown == "runs table"].pivot_table(index=["view", "measure"], columns="run", values="mean_abs_log_ratio")
    return r


def compact_json(o, ind=0):
    """JSON with one line per quarter row / warning list, nested objects indented."""
    pad = " " * ind
    if isinstance(o, dict):
        flat = lambda v: not isinstance(v, dict) and not (isinstance(v, list) and any(isinstance(x, (dict, list)) for x in v))  # noqa: E731
        if all(flat(v) for v in o.values()) and len(json.dumps(o)) < 270:
            return json.dumps(o)
        items = [f'{pad} {json.dumps(k)}: {compact_json(v, ind + 1).lstrip()}' for k, v in o.items()]
        return "{\n" + ",\n".join(items) + f"\n{pad}}}"
    if isinstance(o, list):
        if all(not isinstance(v, (dict, list)) for v in o):
            return json.dumps(o)
        return "[\n" + ",\n".join(f"{pad} " + compact_json(v, ind + 1).lstrip() for v in o) + f"\n{pad}]"
    return json.dumps(o)


def examples():
    o = json.loads((ENG / "v2_examples_outcomes.json").read_text())
    out = {"model_version": o["model_version"], "forecast_origin": o["forecast_origin"], "scenario": o["scenario"],
           "n_paths": o["n_paths"], "horizon_quarters": o["horizon_quarters"], "seed": o["seed"],
           "validation": o["validation"]["status"], "projects": []}
    for p in o["projects"]:
        oc, sim = p["outcomes"], p["simulation"]
        qs = [{"q": r["quarter_index"], "quarter": r["quarter"], **{k: round(r[k], 4) for k in M2_KEYS},
               "beyond_validated": r["beyond_validated"]} for r in oc["quarters"] if r["quarter_index"] in (1, 4, 8, 12, 13, 20, 40)]
        outs = {k: {**{kk: vv for kk, vv in v.items() if kk in ("basis", "validated_horizon_quarters", "note", "status")},
                    "warnings": [w["text"] for w in v["warnings"]]} for k, v in oc["outputs"].items()}
        sq = {f"q{r['quarter_index']}": {k: round(r[k], 4) for k in M2_KEYS} for r in sim["outcomes"]["quarters"] if r["quarter_index"] in (12, 40)}
        pt = sim["path_table"]
        out["projects"].append({
            "label": p["label"], "support": p["support"], "stage_at_origin": oc["stage_at_origin"],
            "analytical_basis": oc["analytical_basis"], "technology_group": oc["technology_group"],
            "quarters": qs, "outputs": outs,
            "simulation": {"status": sim["status"], "parity": sim["parity"]["status"], "simulated": sq,
                           "path_table": {"n_paths": pt["n_paths"], "distinct_rows": len(pt["rows"]),
                                          "first_rows": [{k: r[k] for k in ("exit_type", "exit_quarter", "ia_quarter", "count")}
                                                         for r in pt["rows"][:3]]}}})
    return out


M2_KEYS = ("ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting")


def realized_c():
    """Withdrawal-after-IA CIF for a new signer (IA age 1) under the v2 table, vs the observed rate it was built from."""
    import pickle
    fits = pickle.load(open(ART / "fits_base_observed.pkl", "rb"))
    ref = json.loads((ART / "ref_pos_v1.json").read_text())
    rows = []
    for t, ty, mw in [("Solar", "Solar", 100), ("Storage", "Battery", 100), ("Hybrid", "Solar+Battery", 150)]:
        prof = pd.DataFrame([dict(type_clean=ty, service="NRIS", q_year=2019, mw=mw, mw_ahead=ref["mw_ahead"], n_ahead=ref["n_ahead"],
                                  tc_group="other")])
        T = M2.transition_tables(fits, prof)[0]
        ch = M2.exact_chain(T, 1, 1, 12)
        got = np.cumsum(ch["wd_post"])[[3, 7, 11]]
        obs = M2.C_OBSERVED[t][1]
        rows.append(f"  {t:<8} observed {obs[0]:.3f} / {obs[1]:.3f} / {obs[2]:.3f}   in v2 paths (COD competing) "
                    f"{got[0]:.3f} / {got[1]:.3f} / {got[2]:.3f}   COD by 3y {np.cumsum(ch['cod_ia'])[11]:.3f}")
    return rows


def main():
    L = []
    w = L.append
    R = runs_6d()
    d = lambda v, m, k: R.loc[(v, m), k]  # noqa: E731
    man = json.loads((ART / "manifest.json").read_text())
    msha = hashlib.sha256((ART / "manifest.json").read_bytes()).hexdigest()
    port = (OUT / "ticket7_port_check.txt").read_text()
    W = pd.read_csv(OUT / "warnings_v2.csv")
    chz = json.loads((ART / "c_hazards.json").read_text())
    t1 = json.loads((ENG / "test_results.json").read_text())
    t2 = json.loads((ENG / "v2_test_results.json").read_text())

    w("TICKET 7 REPORT: final model into production (pjmq.model_v2) and pjm_beta_v2 in the engine")
    w("Branch model-v2 (local only, nothing pushed). Data as of 2025Q4. Report built by 21_ticket7_report.py.")
    w("")
    w("=" * 110)
    w("1. DECISION: V1s ADOPTED WITH A +0.01 TOLERANCE ON THE OTHER-TECHNOLOGY GUARD RAIL")
    w("=" * 110)
    w("Ticket 6d kept V0 because V1s (storage x entry-2016+ in both stages) failed the strict 'not worse' guard rails.")
    w("Ticket 7 adopts V1s with a +0.01 tolerance on the other-technology guard rail. The costs and gain (Ticket 6d runs table):")
    for v, m in [("recent", "storage"), ("leave-last-year-out", "storage"), ("14-origin", "solar+wind+gas"),
                 ("leave-last-year-out", "solar+wind+gas"), ("recent", "solar+wind+gas"), ("leave-last-year-out", "hybrid"),
                 ("14-origin", "hybrid"), ("recent", "hybrid")]:
        w(f"  {v:<20} {m:<16} V0 {d(v, m, 'V0'):.4f} -> V1s {d(v, m, 'V1s'):.4f}  ({d(v, m, 'V1s') - d(v, m, 'V0'):+.4f})")
    w("  pooled (all outputs) changes: " + ", ".join(f"{v} {d(v, 'pooled (all outputs)', 'V1s') - d(v, 'pooled (all outputs)', 'V0'):+.4f}"
                                                     for v in ("recent", "14-origin", "leave-last-year-out")))
    cost = {(v, m): d(v, m, "V1s") - d(v, m, "V0") for v in ("recent", "14-origin", "leave-last-year-out")
            for m in ("solar+wind+gas", "hybrid") if pd.notna(d(v, m, "V0"))}
    worst = max(cost, key=cost.get)
    w(f"  Largest other-tech cost: {worst[1]} {worst[0]} {cost[worst]:+.4f}; every other-tech cost is within +0.01: "
      f"{all(c <= 0.01 + 1e-9 for c in cost.values())}.")
    w("  Recorded in the artifact manifest as adoption_note.")
    w("")
    w("=" * 110)
    w("2. MERGE NOTES")
    w("=" * 110)
    w("- Branch model-v2 created from estimator-rebuild (7bd6a86).")
    w("- 312e62e: research work committed: 07_waste_scorecard.py (refactored), 12-19 scorecard scripts, 17_pjm_live_extend.py,")
    w("  research/README.md and the non-ignored outputs (scorecard_*.txt/.csv/.png, pjm_live_extend.txt). Raw PJM exports")
    w("  (data/pjm_live/*.xlsx) and parquet panels are git-ignored and stay uncommitted. Left untracked (not in the ticket's")
    w("  list): research/delay_cost.py, delay_cost_inputs.json, delay_from_editions.py, research/outputs/delay_*.txt.")
    w("- a416706: merged origin/pjm-beta-engine-compare-financial (8c905d9). data/README.md and research/README.md auto-merged.")
    w("- Conflict web/src/app/estimator/page.tsx: kept your deletion of the 'Not part of the validated beta' block. His one-line")
    w("  edit added navigation information ('Use My Projects and Compare Projects for validated outputs; the Waste Estimator")
    w("  (Developer Tools) values COD timing from the validated simulation'), which is still true and points to pages his branch")
    w("  adds, so that sentence survives, appended to your track note. The block's claims about withdrawal/5-year skill do not.")
    w("- Environment: Python 3.13 is not installed here, so the engine ran in model/.venv (Python 3.9.6, pandas 2.3.3, numpy")
    w("  2.0.2, statsmodels 0.14.6, scipy 1.13.1), not his pin (3.13.7 / pandas 3.0.5 / numpy 2.3.4 / statsmodels 0.15.0).")
    w("  pjm_beta_v1 was rebuilt locally (outputs/engine/ is git-ignored); its tests pass, including test C, which reproduces")
    w("  the recorded beta-generator numbers exactly. Source pickle hashes match his manifest convention (recorded in both manifests).")
    w("- Merge check (v1, before and after my engine edits): " + ", ".join(f"{k.split()[0]} {'PASS' if v['pass'] else 'FAIL'}"
                                                                             for k, v in t1.items()) + " (engine.tests);")
    w("  engine.fast_tests R1-R6 PASS (fast path == reference bit for bit, 1,259-record active queue); engine.sim_tests T, A-J")
    w("  PASS; web test:compare 7/7 PASS.")
    w("- Two changes to his code beyond the v2 additions (needed): (a) engine/service.py now closes the connection after each")
    w("  reply: the single-threaded HTTP/1.1 server blocked every request for ~4 s whenever Next's fetch pool held an idle")
    w("  keep-alive connection (meta took 4-8 s or timed out; now 0.05 s). (b) engine/sim_tests.py test I now asks for")
    w("  model_version pjm_beta_v1 explicitly, because the API default is now v2 and v2 is meant to output withdrawal.")
    w("")
    w("=" * 110)
    w("3. PORT CHECK: production pjmq.model_v2 vs Ticket 6d V1s")
    w("=" * 110)
    w("Code: model/pjmq/model_v2.py (new; no v1 file changed). MODEL_VERSIONS = {pjm_beta_v1: unchanged pjmq.final_model /")
    w("pjmq.simulate, pjm_beta_v2: pjmq.model_v2}. v2 = prepare_panel (tc1, tc2, 7 wave dummies, sto_2016), fit (ridge lambda 3,")
    w("2005Q1-2025Q4, extras dropped when constant in the training rows), transition_tables (stage x age x [stay, withdraw, IA,")
    w("COD], waves 0, observed post-IA withdrawal applied), exact_chain, cumulative_outcomes.")
    w("Note: v2 follows the research fit exactly, so the 2021+ cohort is NOT merged into 2016-20 as in v1 (v1 kept 2021+ out of")
    w("the fit by collapse). 2021+ entrants in studies are still marked UNPROCESSED_COHORT by his support check; since Ticket 7b")
    w("this warns instead of blocking in v2 (forecast shown, LOW confidence, cohort warning); v1 still blocks.")
    w("")
    w(port.split("\n", 2)[2].split("4. WARNING TABLE")[0].rstrip())
    w("   Production predictions use the full design row (extras set per profile) instead of Ticket 6c's zero-extras eta +")
    w("   offset; the two are algebraically equal and differ only in floating-point rounding (relative 5e-5 at most).")
    w("")
    w("=" * 110)
    w("4. WARNING TABLE (V1s, production fit) -> outputs/warnings_v2.csv")
    w("=" * 110)
    w(W[["tech", "output", "horizon", "direction", "views", "ratios", "events"]].to_string(index=False))
    w("Under V1s the storage COD-holders (2y, 3y) and COD-signers (3y) cells no longer fail (18 -> 15 cells); storage IA is now")
    w("under-predicted only mildly in the recent view (0.64x, 0.72x vs 0.32x, 0.37x under V0). The API attaches these per output")
    w("(D_COD_holders only to IA holders, D_COD_signers only to projects in studies, D_COD_all to everyone).")
    w("")
    w("=" * 110)
    w("5. ARTIFACT pjm_beta_v2 (research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2, git-ignored)")
    w("=" * 110)
    w(f"  built with: py -m engine.artifact --v2 (artifact.build_artifact_v2, same conventions as v1)   manifest sha256 {msha}")
    for k in ["model_version", "central_variant", "variants", "sensitivity_variants_note", "scenarios", "horizon_max_quarters",
              "training_start", "training_end", "data_version", "data_asof", "data_snapshot_hash", "ia_data_method",
              "cohort_method", "adoption_note", "dependencies", "pinned_versions", "dependency_note", "code_commit", "built_at"]:
        w(f"  {k:<26} {json.dumps(man[k]) if not isinstance(man[k], str) else man[k]}")
    w(f"  {'validated_horizons':<26} " + json.dumps({k: v["validated_horizon_quarters"] for k, v in man["validated_horizons"]["by_output"].items()})
      + " (source and ratios per output in the manifest; Ticket 7b)")
    w(f"  {'source_data_hashes':<26} " + ", ".join(f"{k} {v[:16]}..." for k, v in man["source_data_hashes"].items()))
    w(f"  files ({len(man['files'])}, SHA-256 each, verified on load): 6 fits, 12 peer tables, environment_shifts (default = 0),")
    w("    ref_pos_v1, support_thresholds, deadline_registry, config (horizon 40, output basis), c_hazards, warnings")
    w("  code_files: SHA-256 of every engine/*.py and model/pjmq/*.py (model_v2.py included).")
    w("  pjm_beta_v1: unchanged build path and files; its three scenarios are offered for v1 only. Requests choose with")
    w("  model_version; the API/service default is pjm_beta_v2 (PJM_ENGINE_MODEL=pjm_beta_v1 switches the site back).")
    w("")
    w("Simulation (engine/simulate.py, same Philox seeding, uniform rule and parity gate as v1):")
    w("  - scenario pjm.v2.default only (v1 scenarios rejected for v2 and vice versa); horizon 1-40 quarters (v1 stays 12).")
    w("  - one-quarter tables = pjmq.model_v2.transition_tables on the central base_observed fit; the deterministic exact chain and")
    w("    the Monte Carlo paths read the same table. Post-IA: withdraw = observed hazard by quarters since signing; COD = model")
    w("    hazard (historical pace, unchanged); stay = 1 - withdraw - COD. Withdrawal is absorbing, so a path that withdraws after")
    w("    IA can never reach COD (checked per run as a state invariant; v2_tests V6).")
    w("  - parity gate (4 MC SE) now also covers withdraw before IA, withdraw after IA and still waiting at 4/8/12/20/40 quarters,")
    w("    plus IA and COD at 20/40; timing DKW checks unchanged. Any failure withholds the whole run.")
    w("")
    w("=" * 110)
    w("6. OBSERVED POST-IA WITHDRAWAL HAZARDS USED (output C)")
    w("=" * 110)
    w(f"Source: {chz['source']}; 2021+ signers, AJ cumulative withdrawal within 1/2/3 years of signing; rule: {chz['rule']};")
    w(f"technologies with < {chz['min_signers']} signers use the all-signers row.")
    w(f"  {'tech':<11}{'signers':>8}  {'row used':<9} {'cum 1y/2y/3y':<22} quarterly hazard yr1 / yr2 / yr3 (yr3 held after)")
    for t, h in chz["by_tech"].items():
        c, z = h["cumulative"], h["quarterly_hazard"]
        w(f"  {t:<11}{h['signers']:>8}  {h['source_row']:<9} {c[0]:.3f} / {c[1]:.3f} / {c[2]:.3f}    "
          f"{z[0]:.5f} / {z[1]:.5f} / {z[2]:.5f}")
    w("The hazards reproduce the cumulative rates exactly when nothing competes (v2_tests V3, max error 3e-16). Inside the")
    w("simulation COD competes, so a new signer's withdrawal-after-IA share comes out slightly below the observed rate:")
    L.extend(realized_c())
    w("")
    w("=" * 110)
    w("7. API OUTPUT EXAMPLE (engine action 'outcomes' / POST /outcomes / site POST /api/compare/outcomes), 4 example projects")
    w("=" * 110)
    w("Request: {profiles: [AF1-030, AC1-034, AB2-036, AE2-156 as existing records], n_paths 10000, horizon_quarters 40, seed 12345}.")
    w("Excerpt: 7 of 40 quarter rows; path table shows the first 3 of its distinct rows (full output written by engine.v2_tests to")
    w("outputs/engine/v2_examples_outcomes.json, git-ignored). Per project the full response also carries confidence, the")
    w("IA-date sensitivity band per output at 4/8/12/20/40 quarters, definitions, and the parity detail.")
    w("Values are cumulative probabilities from the origin 2025Q4 (quarter 1 = 2026Q1); withdraw_pre + withdraw_post + COD +")
    w("still_waiting = 1 in every quarter. 'beyond_validated' lists outputs past their validated horizon in that quarter.")
    w(compact_json(examples()))
    w("")
    w("=" * 110)
    w("8. STEP 4: SITE RUN AND UI SPOTS FOR THE TEAMMATE")
    w("=" * 110)
    w("Default artifact: engine.api MODEL_VERSION = pjm_beta_v2 (env PJM_ENGINE_MODEL overrides); the service loads both")
    w("artifacts. Run end to end in the browser with the 4 examples (engine service + next dev):")
    w("  - Compare Projects: comparison ran on pjm_beta_v2 (AF1-030 IA 3y 39%, AE2-156 25%; AC1-034 and AB2-036 'IA signed',")
    w("    operation band 15-30%); simulation ran with scenario Default, 10,000 paths, 40 quarters: 'reconciles'.")
    w("  - Waste Estimator: reused the Compare simulation (pjm_beta_v2, 40 quarters) for all four; cost of delay calculated for")
    w("    AF1-030 with an own price ($35/MWh; zonal prices need his local LMP extract, absent here). AE2-156 shows 'Financial")
    w("    scenarios cover solar and wind only (Battery is out of scope)'. PV and delay-loss values stay suppressed by his G9")
    w("    guardrail (unchanged).")
    w("UI spots that still assume IA-only output or v1 scenario names (no UI was changed):")
    spots = [
        "compare/Results.tsx:16,287-291 + format.ts:35-39 + types.ts:14: 'Scenario robustness' rows are hard-coded to long_run /"
        " recent_processing / baseline_2015_19; under v2 all three rows render as dashes (v2 has one environment, 'default').",
        "compare/SimulationPanel.tsx:28-33: fallback meta (used before /meta loads) hard-codes the three @v1 scenarios and a 12-quarter"
        " maximum.",
        "compare/SimulationPanel.tsx:352-360: columns 'Reach IA within {H}q' and 'Operation within {H}q' show the last 1-3-year value"
        " (p_ia 3y, 3y operation band), so at H = 40 they are mislabeled.",
        "waste-estimator/WasteEstimatorApp.tsx:245: '... band within {H}q' uses the 3-year operation band; at 40 quarters it"
        " under-states COD (e.g. AC1-034 shows 15-30% while the 40-quarter COD probability is 0.44).",
        "compare/FinancialImpactPanel.tsx:332: copy says 'Simulation V1 follows paths for 12 quarters'.",
        "compare/demoProjects.ts:3-4: demo assumptions written for 12 quarters.",
        "compare/CompareOverview.tsx:66-70,118,159,193; Results.tsx:80,263,281,312; projects/ProjectForecast.tsx:40,49;"
        " projects/example/page.tsx:45,70: IA and operation shown only at 1/2/3 years; no withdrawal before/after IA, COD"
        " probability, still-waiting, basis, warnings or beyond-validated flags anywhere (all available in /api/compare/outcomes"
        " and in the simulate response as outcomes + path_table).",
        "Representative paths (SimulationPanel) mark only IA and operation; withdrawal exits are not drawn.",
        "Waste Estimator financial layer covers solar and wind only, so storage/hybrid warnings never reach the page.",
        "engine flat_row (forecast.py) still emits scenario_long_run / scenario_recent / scenario_2015_19 columns; they are null for"
        " v2.",
    ]
    for s in spots:
        w(f"  - {s}")
    w("")
    w("=" * 110)
    w("9. TESTS")
    w("=" * 110)
    w("v1 (his suites, after merge and after the v2 changes): engine.tests A-H PASS; engine.fast_tests R1-R6 PASS;")
    w("  engine.sim_tests T, A-J PASS (test I pinned to v1). web test:compare 7/7 PASS.")
    w("v2 (engine/v2_tests.py, new):")
    for k, v in t2.items():
        w(f"  [{'PASS' if v['pass'] else 'FAIL'}] {k}")
    w("")
    w("=" * 110)
    w("10. CAVEATS")
    w("=" * 110)
    w("- Validated horizons (Ticket 7b): IA 12 quarters, withdrawal before IA 4, COD 12, withdrawal after IA 12 (observed over")
    w("  3 years since signing, year-3 hazard held after that). Still-waiting is the remainder and has no horizon of its own.")
    w("  Quarters past each horizon list that output in beyond_validated; the basis field is unchanged.")
    w("- The output-C rates come from Ticket 6's extended panel (P2, which uses PJM live exports for 2026Q1-Q3 exits); only the")
    w("  12 published rates enter the artifact, no PJM records.")
    w("- 2021+ entrants in studies (740 of the 1,259 active 2025Q4 records): v2 shows the forecast with a cohort warning instead")
    w("  of the scenario outlook (Ticket 7b); the model under-predicted their withdrawal before IA in recent validation.")
    w("- Results confirmed in this machine's environment only (Python 3.9.6 stack). The v2 manifest pins that stack")
    w("  (pinned_versions); his engine/requirements.txt (3.13.7) still describes the v1 environment.")
    txt = "\n".join(L)
    (OUT / "ticket7_report.txt").write_text(txt + "\n")
    print(txt[:3000])


if __name__ == "__main__":
    main()

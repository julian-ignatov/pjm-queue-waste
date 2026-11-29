"""Ticket 7b report: validated horizons, the 2021+ cohort gate, the v2 manifest pins, test results.

Reads outputs/ticket7b_checks.json (22_ticket7b_checks.py), the pjm_beta_v2 and pjm_beta_v1 manifests,
outputs/engine/v2_test_results.json and the v1 suite logs (outputs/engine/v1_*_7b_log.txt).
Output: outputs/ticket7b_report.txt
"""
import hashlib
import json
import re

from _paths import OUT

ENG = OUT / "engine"
ART = ENG / "artifacts"


def suite_summary(log):
    t = (ENG / log).read_text()
    passed = len(re.findall(r"^\[PASS\]", t, re.M)) + len(re.findall(r"^PASS\b", t, re.M))
    failed = len(re.findall(r"^\[FAIL\]", t, re.M)) + len(re.findall(r"^FAIL\b", t, re.M))
    code = re.search(r"exit (\d+)\s*$", t.strip())
    return passed, failed, int(code.group(1)) if code else None


def main():
    c = json.loads((OUT / "ticket7b_checks.json").read_text())
    man = json.loads((ART / "pjm_beta_v2" / "manifest.json").read_text())
    msha = hashlib.sha256((ART / "pjm_beta_v2" / "manifest.json").read_bytes()).hexdigest()
    man1 = json.loads((ART / "pjm_beta_v1" / "manifest.json").read_text())
    t2 = json.loads((ENG / "v2_test_results.json").read_text())
    ev, hz, gc = c["evidence"], c["horizons"], c["gate_counts"]
    L = []
    w = L.append
    fmt = lambda cells: " | ".join(f"{h}q {x['ratio']:.2f} ({x['events']} ev){' PASS' if x['passes'] else ''}"  # noqa: E731
                                   for h, x in cells.items())
    bar = "=" * 110

    w("TICKET 7b REPORT: v2 horizon flags, 2021+ cohort gate, v2 manifest versions")
    w(f"Branch model-v2, local commits only. pjm_beta_v2 rebuilt: manifest sha256 {msha}, code_commit {man['code_commit'][:7]}.")
    w("")
    w(bar)
    w("1. VALIDATED-HORIZON FLAGS")
    w(bar)
    w("Evidence: production v2 fit (Ticket 6d V1s), long-run, base_observed panel, pooled origins; pass = pred/obs within")
    w("0.80-1.25 with >= 30 events. Chosen horizon = longest horizon such that it and every shorter checked horizon pass.")
    w("")
    w("Withdraw before IA (B), projects in studies:")
    w(f"  recent-origin, waves censored   {fmt(ev['B_recent_nowave'])}")
    w(f"  recent-origin, plain (context)  {fmt(ev['B_recent_plain'])}")
    w(f"  14-origin, waves censored       {fmt(ev['B_14_nowave'])}")
    w(f"  14-origin, plain (context)      {fmt(ev['B_14_plain'])}")
    b = hz["withdraw_pre_ia"]
    w(f"  -> {b['validated_horizon_quarters']} quarters, source {b['source_view']} view (ratio {b['ratio_at_horizon']:.3f}, "
      f"{b['events_at_horizon']} events). The recent view passes at 4q and fails at 8q (0.77), so the 14-origin fallback")
    w("     is not used (it would give 0 anyway: 1.27 at 4q with waves censored).")
    w("COD (D), 14-origin view (historical pace is the default):")
    w(f"  all active  {fmt(ev['D_all_14'])}")
    w(f"  IA holders  {fmt(ev['D_holders_14'])}")
    d = hz["cod"]
    w(f"  -> {d['validated_horizon_quarters']} quarters = the shorter of all active ({d['validated_horizon_quarters_all_active']}q, ratio "
      f"{d['ratio_at_horizon_all_active']:.2f}) and IA holders ({d['validated_horizon_quarters_ia_holders']}q, ratio "
      f"{d['ratio_at_horizon_ia_holders']:.2f}; 12q is the longest holder horizon")
    w("     checked). One horizon per output keeps the flag the same for every project; the per-group values are in the manifest.")
    w("IA: 12 quarters (kept). Withdraw after IA: 12 quarters (observed 2021+ signer rates cover 3 years after signing).")
    w("Still waiting: not checked on its own (it is 1 - withdrawals - COD), so it takes the shortest horizon of its parts:")
    w("  4 quarters, flagged from q5 (without a horizon it would be flagged in every quarter).")
    w("")
    w("Applied: config.output_basis.<output>.validated_horizon_quarters, so per-quarter beyond_validated and")
    w("first_quarter_beyond_validated now read:")
    w("  " + ", ".join(f"{k} {v['validated_horizon_quarters']}q (flag from q{v['validated_horizon_quarters'] + 1})"
                     for k, v in man["validated_horizons"]["by_output"].items()))
    w("Basis strings unchanged. Manifest field validated_horizons holds horizon, view, rule, ratio and events per output.")
    w("")
    w(bar)
    w("2. 2021+ COHORT GATE")
    w(bar)
    w("2021+ entrants in studies vs all projects in studies, recent-origin view (origins 2022Q4, 2023Q2, 2023Q4, 2024Q2):")
    w(f"  {'output':<30}{'horizon':>8}{'events':>8}{'n':>7}{'2021+':>8}{'all':>8}{'2021+/all':>11}  judged")
    for r in c["gate_rows"]:
        r21 = "-" if r["ratio_2021"] != r["ratio_2021"] else f"{r['ratio_2021']:.3f}"
        rel = "-" if r["relative"] != r["relative"] else f"{r['relative']:.2f}"
        judged = ("yes" if r["judged"] and "censored" in r["output"] else "context" if r["judged"] else "no (< 30 events)")
        w(f"  {r['output']:<30}{r['horizon']:>8}{r['events']:>8}{r['n']:>7}{r21:>8}{r['ratio_all']:>8.3f}{rel:>11}  {judged}")
    w("  A (IA): 0 IA events among 2021+ entrants at either horizon, so it cannot be judged.")
    w("  B (withdraw before IA, waves censored, the same measure as the horizon rule): 0.62 at 1y and 0.46 at 2y, outside")
    w("  0.80-1.25, and 0.64x / 0.60x of the all-project ratio, also outside the band. Plain B tells the same story (0.70x / 0.65x).")
    w(f"Decision: KEEP the gate for v2, as a warning instead of a block (gate_remove_for_v2 = {c['gate_remove_for_v2']}). v1 unchanged.")
    w("  v2 now: support.level stays UNPROCESSED_COHORT and the unprocessed_cohort flag and LOW confidence stay, but")
    w("  forecast.basis and outcomes.analytical_basis are 'forecast', the IA probabilities and timing are shown, simulation mode")
    w("  is forecast_paths, and the warning text is set in forecast.cohort_warning, outcomes.cohort_warning, support.copy and")
    w("  the IA and withdraw-before-IA warning lists (config.unprocessed_cohort_policy = 'warn'; v1's config has no policy -> block).")
    w("  Warning text: " + json.loads((ART / "pjm_beta_v2" / "config.json").read_text())["unprocessed_cohort_warning"])
    w("")
    w(f"Projects affected: {gc['marked_unprocessed']} of the {gc['active_records']} active 2025Q4 records are UNPROCESSED_COHORT "
      "(all in studies, IA not signed).")
    w("  Support level they get from the other checks: " + ", ".join(f"{k} {v}" for k, v in gc["level_without_gate"].items())
      + f". Under v2 the {gc['level_without_gate'].get('IN_SUPPORT', 0) + gc['level_without_gate'].get('LIMITED_SUPPORT', 0)} in or limited support now get a forecast with the warning; the {gc['level_without_gate'].get('OUT_OF_SUPPORT', 0)} OUT_OF_SUPPORT stay unforecast")
    w("  (support level is the most restrictive check, so their cohort mark sat on top of another block).")
    w("  By technology: " + ", ".join(f"{k} {v}" for k, v in gc["by_tech"].items()))
    w("")
    w(bar)
    w("3. MANIFEST PYTHON VERSION")
    w(bar)
    w("Python 3.13 is not installed on this machine (no python3.13, uv or pyenv), so v2 was not rebuilt under the 3.13 pins.")
    w("The v2 manifest now records the environment it was built and tested in as its pins:")
    w(f"  pinned_versions  {json.dumps(man['pinned_versions'])}")
    w(f"  dependencies     {json.dumps(man['dependencies'])} (the build environment; the build warns if they differ)")
    w(f"  dependency_note  {man['dependency_note']}")
    w(f"pjm_beta_v1 manifest untouched (last built in Ticket 7, not rebuilt here): dependencies {json.dumps(man1['dependencies'])}, built_at {man1['built_at']}.")
    w("")
    w(bar)
    w("4. TESTS (after the rebuild)")
    w(bar)
    for k, v in t2.items():
        w(f"  [{'PASS' if v['pass'] else 'FAIL'}] {k}")
    v8 = next(v for k, v in t2.items() if k.startswith("V8"))["detail"]
    w(f"  V8 first flagged quarter (solar in studies): {json.dumps(v8['first_flagged_quarter'])}")
    w(f"  V8 2021+ case {v8['cohort_example']['project']}: v2 basis {v8['cohort_example']['v2_basis']}, confidence "
      f"{v8['cohort_example']['v2_confidence']}, P(IA within 3y) {v8['cohort_example']['v2_p_ia_3y']:.3f}; v1 basis {v8['cohort_example']['v1_basis']}")
    for name, log in [("engine.tests A-H", "v1_tests_7b_log.txt"), ("engine.fast_tests R1-R6", "v1_fast_7b_log.txt"),
                      ("engine.sim_tests T, A-J", "v1_sim_7b_log.txt")]:
        p, f, code = suite_summary(log)
        w(f"  v1 {name:<24} pass {p}, fail {f}, exit code {code}  (outputs/engine/{log})")
    w("")
    w("Files: engine/artifact.py (v2 horizons, policy, pins, validated_horizons), engine/forecast.py (warn-not-block for v2),")
    w("engine/v2_tests.py (V1, V8), 22_ticket7b_checks.py (evidence), 23_ticket7b_report.py (this report),")
    w("21_ticket7_report.py (sections 3, 5, 7 and 10 regenerated).")
    txt = "\n".join(L)
    (OUT / "ticket7b_report.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()

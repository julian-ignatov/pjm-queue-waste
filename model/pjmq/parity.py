"""Parity check: the rebuilt pipeline must match the midpoint deck before anything is exported."""

import pandas as pd

TOLERANCE = 0.01   # relative
GATE_TOLERANCE = 0.10


def ia_coverage(projects):
    """Share of projects that should have an IA date (operating or IA executed) that have one."""
    should = projects[(projects["q_status"] == "operational")
                      | (projects["IA_phase_clean"] == "IA Executed")]
    return should["ia_date_used"].notna().mean(), len(should), int(should["ia_date_used"].notna().sum())


def parity_table(panel, projects, pred_ia, actual_ia):
    kept = projects[projects["drop_reason"].isna()]
    cov, _, _ = ia_coverage(projects)
    rows = [
        ("PJM projects", 7522, len(kept), "{:,.0f}"),
        ("Project-quarters", 94442, len(panel), "{:,.0f}"),
        ("IA dates recovered from FERC patch", 1228,
         int((projects["ia_source_raw"] == "ferc_elibrary").sum()), "{:,.0f}"),
        ("IA date coverage after repair", 0.56, cov, "{:.1%}"),
        ("Re-anchored IAs predicted / actual, 2022-24", 1.53, pred_ia / actual_ia, "{:.3f}x"),
    ]
    out = []
    for name, want, got, fmt in rows:
        diff = abs(got - want) / want
        out.append({"metric": name, "deck": fmt.format(want), "rebuilt": fmt.format(got),
                    "diff": f"{diff:.2%}", "result": "PASS" if diff < TOLERANCE else "FAIL"})
    return pd.DataFrame(out)


def backtest_gate(simulated, one_step):
    """Simulator vs one-step model on the same starting queue, IAs 2022-24."""
    diff = abs(simulated - one_step) / one_step
    return diff, diff <= GATE_TOLERANCE

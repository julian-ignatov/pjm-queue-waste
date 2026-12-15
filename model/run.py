"""Run the pipeline: build panel -> fit final model -> parity check -> export data/*.json.

Usage: python model/run.py [--xlsx <path to LBNL xlsx>] [--patch <path to IA patch csv>]
"""

import argparse
import pickle
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pjmq import export, export_sim, final_model, paths, simulate  # noqa: E402
from pjmq.build_panel import add_project_key, audit, build_panel, sanity_checks  # noqa: E402
from pjmq.common import Tee  # noqa: E402
from pjmq.lbnl import load_lbnl  # noqa: E402
from pjmq.parity import backtest_gate, ia_coverage, parity_table  # noqa: E402


def check_backtest(fits, panel, actual_ia):
    """Print the backtest and sanity check; True if the like-for-like gate passes."""
    table, n_start = simulate.backtest(fits, panel)
    table["pred_over_origin"] = table["pred"] / table["actual_origin"]
    table["pred_over_all"] = table["pred"] / table["actual_all"]
    print(f"\nBACKTEST: queue at start of {simulate.BACKTEST_ORIGIN} ({n_start:,} projects), "
          f"{simulate.BACKTEST_QUARTERS} quarters, re-anchored each year, no arrivals")
    print(table.round(2).to_string(index=False))

    simulated, one_step = simulate.like_for_like(fits, panel)
    diff, passed = backtest_gate(simulated, one_step)
    print(f"\nGATE, IAs 2022-24 on the same starting queue: simulator {simulated:.1f}, "
          f"one-step {one_step:.1f}, diff {diff:.1%}: {'PASS' if passed else 'FAIL'}")
    with_arrivals = simulate.arrivals_diagnostic(fits, panel)
    print(f"Context, all projects, against {actual_ia:.0f} actual: simulator alone "
          f"{simulated / actual_ia:.2f}x; with actual arrivals fed in (diagnostic only) "
          f"{with_arrivals:.1f} = {with_arrivals / actual_ia:.2f}x")

    sanity, n_signers = simulate.sanity_from_signing(fits, panel)
    print(f"\nSANITY: {n_signers:,} projects simulated from the quarter they signed")
    print(sanity.round(3).to_string(index=False))
    print("Reference, life table at 4.75 years after signing: deck 46% / 42% is the MI scenario 1 "
          "mean (45.5 / 41.6); FERC-dated panel 42.3 / 41.5")
    return passed


def main(args):
    pd.set_option("display.width", 170)
    print(f"Reading {Path(args.xlsx).name}")
    lbnl = add_project_key(load_lbnl(args.xlsx))

    print("Building the panel")
    panel, projects = build_panel(lbnl, final_model.IA_MODE, patch_path=args.patch)
    checks = sanity_checks(panel, projects)
    if not checks.all():
        print(checks[~checks].to_string())
        return 1
    print(audit(panel, projects)["projects"].to_string())
    _, n_should, n_dated = ia_coverage(projects)
    print(f"IA dates: {n_dated:,} of {n_should:,} projects that should have one")

    # Period columns don't survive parquet, and the fits expect cal_q as text.
    panel["cal_q"] = panel["cal_q"].astype(str)
    panel.to_parquet(paths.PANEL_PJM, index=False)
    panel = pd.read_parquet(paths.PANEL_PJM)

    print(f"\nFitting {final_model.NAME}")
    fits = final_model.fit_final(panel)
    for stage, fit in fits.items():
        print(f"  {stage}: {fit['n']:,} rows, {fit['iterations']} iterations; "
              f"{'; '.join(fit['log']) or 'no collapses'}")
    pred_ia, actual_ia = final_model.ia_ratio(fits, panel)
    print(f"  IAs 2022-24: predicted {pred_ia:.1f}, actual {actual_ia:.0f}")
    with open(paths.FINAL_FIT, "wb") as fh:
        pickle.dump(fits, fh)

    table = parity_table(panel, projects, pred_ia, actual_ia)
    print("\nPARITY\n" + table.to_string(index=False))
    if (table["result"] == "FAIL").any():
        print("\nParity FAILED: nothing exported.")
        return 1

    if not check_backtest(fits, panel, actual_ia):
        print("\nBacktest gate FAILED: nothing exported.")
        return 1

    realized, drivers = export.write_all(panel, projects, fits)
    export.print_summary(realized, drivers)
    estimator, forecast = export_sim.write_all(panel, projects, fits, drivers)
    export_sim.print_summary(estimator, forecast)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--xlsx", default=str(paths.LBNL_XLSX), help="path to the LBNL Queued Up xlsx (default: the committed copy)")
    ap.add_argument("--patch", default=str(paths.PJM_IA_PATCH), help="path to the FERC IA patch CSV")
    args = ap.parse_args()
    paths.OUT.mkdir(parents=True, exist_ok=True)
    with open(paths.RUN_REPORT, "w") as fh:
        sys.stdout = Tee(sys.__stdout__, fh)
        try:
            code = main(args)
        finally:
            sys.stdout = sys.__stdout__
    sys.exit(code)

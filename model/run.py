"""Run the pipeline: build panel -> fit final model -> parity check -> export data/*.json.

Usage: python model/run.py --xlsx <path to LBNL xlsx> [--patch <path to IA patch csv>]
"""

import argparse
import pickle
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pjmq import export, final_model, paths  # noqa: E402
from pjmq.build_panel import add_project_key, audit, build_panel, sanity_checks  # noqa: E402
from pjmq.common import Tee  # noqa: E402
from pjmq.lbnl import load_lbnl  # noqa: E402
from pjmq.parity import ia_coverage, parity_table  # noqa: E402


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

    realized, drivers = export.write_all(panel, projects, fits)
    export.print_summary(realized, drivers)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--xlsx", required=True, help="path to the LBNL Queued Up xlsx")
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

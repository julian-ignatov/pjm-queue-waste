"""Gas Phase 2 dispatch validation pilot. Run from research/financial_layer/ after `py -m gas_spread all`:

  py -m gas_dispatch freeze     select and freeze pilot plants (refuses if already frozen)
  py -m gas_dispatch fetch      stream CAMPD state-year hourly files, keep pilot-facility rows (public, no key)
  py -m gas_dispatch qa         CAMPD data-quality checks and EPA<->EIA comparison
  py -m gas_dispatch models     assemble plant-hours, run M0-M4 for the main case and three sensitivities
  py -m gas_dispatch report     report tables (bootstrap CIs, capacity comparison)
  py -m gas_dispatch all        qa, models, report (freeze/fetch are explicit steps)
"""

from __future__ import annotations

import json
import pickle
import sys


def models() -> dict:
    from . import model, select
    from .config import OUT
    p = select.load()
    hp = model.assemble(p)
    hp.to_parquet(OUT / "plant_hours_v1.parquet", index=False)
    out = {}
    for gas, mode in (("gas_delivered", "new_plant"), ("gas_delivered", "existing"),
                      ("gas_henry", "new_plant"), ("gas_filled", "new_plant")):
        r = model.run(hp, p, gas_col=gas, hr_mode=mode)
        pickle.dump(r, open(OUT / f"run_{mode}_{gas}.pkl", "wb"))
        out[f"{mode}_{gas}"] = {"min_run": r["params"]["L_best_min_run"], "start_cost": r["params"]["S_best_start_cost"],
                                "combined": r["params"]["LS_best"]}
    return out


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "all"
    from . import acquire, qa, report, select
    steps = {"freeze": lambda: {"plants": len(select.freeze()), "fingerprint": select.fingerprint()},
             "fetch": lambda: {"files": len(acquire.fetch_all())}, "qa": qa.run, "models": models,
             "report": report.build}
    order = ["qa", "models", "report"] if cmd == "all" else [cmd]
    for s in order:
        if s not in steps:
            print(__doc__)
            return 2
        print(s, json.dumps(steps[s](), default=str)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

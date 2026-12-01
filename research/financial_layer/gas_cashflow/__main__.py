"""Gas Phase 3 annual CC cash-flow model. Run from research/financial_layer/ (after `py -m gas_spread prices`):

  py -m gas_cashflow energy      frozen M1+M3 dispatch, 21 zones x 2013-2025 x gas bases -> outputs/gas_cashflow
  py -m gas_cashflow tables      support by zone, scenario table, capacity table
  py -m gas_cashflow example     worked example (600 MW CC, PPL zone) + sensitivities -> worked_example.json
  py -m gas_cashflow all         energy, tables, example
"""

from __future__ import annotations

import json
import sys


def example(zone: str = "PPL", mw: float = 600.0) -> dict:
    from . import cashflow as c
    from .spec import OUT
    e = c.load_energy()
    out = {"zone": zone, "mw": mw, "cases": {}, "sensitivity": {}}
    for cb in c.CAPACITY_BASES:
        for sc in c.SCENARIOS:
            out["cases"][f"{sc}|{cb}"] = c.estimate(e, zone, mw=mw, scenario=sc, capacity_basis=cb)
        s = c.sensitivity(e, zone, capacity_basis=cb)
        out["sensitivity"][cb] = {"base": s.attrs["base"], "rows": s.to_dict("records")}
    try:
        c.estimate(e, "DPL", mw=mw)
    except c.UnsupportedRegion as err:
        out["unsupported_example"] = {"zone": "DPL", "message": str(err)}
    (OUT / "worked_example.json").write_text(json.dumps(out, indent=1, default=float))
    return {"zone": zone, "mw": mw, "cases": len(out["cases"])}


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "all"
    from . import cashflow, energy
    steps = {"energy": lambda: {"rows": len(energy.build())}, "tables": cashflow.build, "example": example}
    order = ["energy", "tables", "example"] if cmd == "all" else [cmd]
    for s in order:
        if s not in steps:
            print(__doc__)
            return 2
        print(s, json.dumps(steps[s](), default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

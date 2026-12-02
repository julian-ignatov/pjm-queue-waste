"""Gas Phase 1 pipeline. Run from research/financial_layer/:

  py -m gas_spread download     fetch public EIA gas-price files -> data/raw/gas_prices/source (+ manifest)
  py -m gas_spread prices       parse -> data/raw/gas_prices/processed (hub daily, state monthly, EIA-923 receipts)
  py -m gas_spread spread       zone-year / zone-month spark spreads -> outputs/gas
  py -m gas_spread plants       plant-month opportunity vs observed EIA-923 generation -> outputs/gas
  py -m gas_spread summary      zone x period tables -> outputs/gas/summary_*.csv
  py -m gas_spread validate     checks -> outputs/gas/validation_v1.json
  py -m gas_spread all          everything after download, in order
"""

from __future__ import annotations

import json
import sys


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "all"
    from . import acquire, prices, spread, summary, validate
    steps = {
        "download": lambda: {"files": len(acquire.download()["files"])},
        "prices": prices.build,
        "spread": spread.build,
        "plants": spread.plant_validation,
        "summary": summary.build,
        "validate": lambda: {"overall": validate.run()["overall"]},
    }
    order = ["prices", "spread", "plants", "summary", "validate"] if cmd == "all" else [cmd]
    for s in order:
        if s not in steps:
            print(__doc__)
            return 2
        print(s, json.dumps(steps[s](), default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

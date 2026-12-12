"""stdin JSON -> stdout JSON bridge for the Next.js route (py -m financial_impact, cwd research/financial_layer).

Request: {"project": {...}, "assumptions": {...}, "simulation": {...}}
Response: {"ok": true, "result": {...}} or {"ok": false, "error": "..."}

Ticket 27: one behaviour everywhere (no research mode). The only price is the developer's own; any other price basis
(e.g. the removed PJM zonal price) is an error. Gas is always "unavailable": its valuation needs licensed PJM price
data. Nothing on this path imports pjm_pricing or the gas cash-flow code.
"""

import json
import sys

from .core import FinancialInputError, compute
from .price import OWN_PRICE_ONLY, user_price

GAS_UNAVAILABLE = ("Cost of delay isn't available for gas projects. The gas valuation needs licensed PJM price data, "
                   "which this version doesn't include.")


def handle(req: dict) -> dict:
    project, a, sim = req.get("project") or {}, req.get("assumptions") or {}, req.get("simulation") or {}
    if str(project.get("technology") or "") == "Gas":
        return {"ok": True, "result": {"status": "unavailable", "technology": "Gas", "reason": GAS_UNAVAILABLE}}
    if (a.get("price_basis") or "user_entered") != "user_entered":
        return {"ok": False, "error": OWN_PRICE_ONLY}
    price = user_price(a.get("user_price_per_mwh"))
    try:
        return {"ok": True, "result": compute(project, a, sim, price)}
    except FinancialInputError as e:
        return {"ok": False, "error": str(e)}


if __name__ == "__main__":
    try:
        out = handle(json.loads(sys.stdin.read() or "{}"))
    except Exception as e:  # never leak a traceback to the browser
        out = {"ok": False, "error": f"Financial calculation failed: {type(e).__name__}"}
    sys.stdout.write(json.dumps(out))

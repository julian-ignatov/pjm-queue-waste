"""stdin JSON -> stdout JSON bridge for the local Next.js route (py -m financial_impact, cwd research/financial_layer).

Request: {"project": {...}, "assumptions": {...}, "simulation": {...}, "research_mode": bool}
Response: {"ok": true, "result": {...}} or {"ok": false, "error": "..."}
"""

import json
import sys

from .benchmark import NO_LOCAL_PRICES, local_prices_available, user_price, zonal_benchmark
from .core import FinancialInputError, compute

# PJM Data Miner usage rights for displaying the derived zonal benchmark: confirmed by the project owner on 2026-11-27.
# Still a code constant (code review, not an env switch). The benchmark is served only in local research mode, because
# the validated price copy lives only on this machine (data/raw/pjm_lmp, git-ignored) and is never committed or deployed.
PJM_PRICE_DISPLAY_CONFIRMED = True


def handle(req: dict) -> dict:
    research = bool(req.get("research_mode"))
    project, a, sim = req.get("project") or {}, req.get("assumptions") or {}, req.get("simulation") or {}
    if str(project.get("technology") or "") == "Gas":
        # Combined-cycle gas: dispatch-based annual cash flows (gas_cashflow.adapter), local research mode only.
        # Solar and wind never reach this branch, so their results are unchanged.
        if not research:
            return {"ok": True, "result": {"status": "unavailable", "technology": "Gas",
                                           "reason": "Combined-cycle gas valuation uses the local validated PJM price copy "
                                                     "and is available only in local research mode."}}
        from gas_cashflow.adapter import compute_gas
        try:
            return {"ok": True, "result": compute_gas(project, a, sim, research)}
        except FinancialInputError as e:
            return {"ok": False, "error": str(e)}
    basis = a.get("price_basis") or "user_entered"
    if basis == "historical_zonal_da":
        # Validated zonal day-ahead average (pjm_pricing), local research mode only. Outside it (e.g. any hosted
        # deployment) the benchmark is unavailable and no PJM-derived value is returned.
        if not PJM_PRICE_DISPLAY_CONFIRMED:
            price = {"basis": basis, "status": "unavailable",
                     "reason": "Historical PJM price benchmarks are withheld until PJM Data Miner usage rights are confirmed. "
                               "Use a hypothetical price instead."}
        elif not research:
            price = {"basis": basis, "status": "unavailable",
                     "reason": "Historical PJM prices are available only in local research mode, where the validated price copy is stored. "
                               "Use your own price instead."}
        elif not local_prices_available():
            # Ticket 20: a machine without data/raw/pjm_lmp gets a clean message instead of FileNotFoundError
            price = {"basis": basis, "status": "unavailable", "reason": NO_LOCAL_PRICES}
        else:
            price = zonal_benchmark(project.get("pricing_pnode_id"))
    else:
        price = user_price(a.get("user_price_per_mwh"))
    try:
        return {"ok": True, "result": compute(project, a, sim, price, research)}
    except FinancialInputError as e:
        return {"ok": False, "error": str(e)}


if __name__ == "__main__":
    try:
        out = handle(json.loads(sys.stdin.read() or "{}"))
    except Exception as e:  # never leak a traceback to the browser
        out = {"ok": False, "error": f"Financial calculation failed: {type(e).__name__}"}
    sys.stdout.write(json.dumps(out))

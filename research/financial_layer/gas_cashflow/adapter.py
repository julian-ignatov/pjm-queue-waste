"""Thin backend adapter: gas CC annual cash flows -> the Waste Estimator's COD-delay valuation (NOT activated).

Same timing conventions and output shape as financial_impact.core.compute (valuation date = start of the quarter
after the forecast origin; COD at the start of its quarter; 25 annual cash flows at the end of each operating year;
PV_loss = PV(reference COD) - PV(simulated COD); paths without a COD in the horizon excluded). The only difference:
gas cash flows are a NOMINAL, non-level schedule (escalation + cleared vs long-run capacity), so each COD is valued
by rebuilding its schedule instead of using a level annuity.

Inputs reused from My Projects: technology, mw, pricing_pnode_id, service_type.
Developer inputs (minimal): price_scenario, capacity_eligibility ("capacity_rights" | "eris"), discount_rate_pct
(NOMINAL), reference_cod_quarter. Everything else is a documented model assumption.

Nothing here is wired into financial_impact/__main__.py, the Next.js route or the UI; gas stays disabled there.
"""

from __future__ import annotations

import math

import pandas as pd

from financial_impact.core import (FinancialInputError, OPERATING_LIFE_YEARS, next_quarter, quarter_index,
                                   weighted_quantile, years_between)

from .cashflow import SCENARIOS, support_table
from .spec import OUT, spec_fingerprint
from .valuation import (DEFAULT_ESCALATION, DEFAULT_LONG_RUN_CAPACITY, LONG_RUN_CAPACITY, fixed_om_2025,
                        quarter_to_date, real_baseline, schedule)

CALC_VERSION = "gas_cc_cashflow_adapter_v1"
MIN_PLAUSIBLE_CC_MW = 100.0


def _zone_from_pnode(pnode) -> str:
    from gas_spread.mapping import zone_map
    zm = zone_map()
    try:
        pid = int(pnode)
    except (TypeError, ValueError):
        raise FinancialInputError("A confirmed PJM pricing zone is required for gas cash flows.") from None
    hit = zm[zm.pricing_pnode_id == pid]
    if hit.empty:
        raise FinancialInputError("The pricing zone is not one of the 21 PJM transmission-zone pricing nodes.")
    return str(hit.canonical_zone_id.iloc[0])


def parse_inputs(project: dict, a: dict) -> dict:
    if str(project.get("technology") or "") != "Gas":
        raise FinancialInputError("The gas cash-flow adapter accepts technology 'Gas' only.")
    try:
        mw = float(project.get("mw"))
    except (TypeError, ValueError):
        raise FinancialInputError("Project MW is required.") from None
    if not math.isfinite(mw) or mw <= 0 or mw > 10_000:
        raise FinancialInputError("Project MW must be between 0 and 10,000.")
    scen = str(a.get("price_scenario") or "")
    if scen not in SCENARIOS:
        raise FinancialInputError(f"price_scenario must be one of {sorted(SCENARIOS)}.")
    elig = a.get("capacity_eligibility")
    if elig is None:   # default from the My Projects service type
        elig = "eris" if str(project.get("service_type") or "").upper() == "ERIS" else "capacity_rights"
    if elig not in ("capacity_rights", "eris"):
        raise FinancialInputError("capacity_eligibility must be 'capacity_rights' or 'eris'.")
    try:
        rate = float(a.get("discount_rate_pct")) / 100
    except (TypeError, ValueError):
        raise FinancialInputError("Nominal annual discount rate (%) is required.") from None
    if not math.isfinite(rate) or rate < 0 or rate > 0.5:
        raise FinancialInputError("Nominal annual discount rate (%) must be between 0 and 50.")
    ref = str(a.get("reference_cod_quarter") or "").strip()
    quarter_index(ref)
    return {"zone": _zone_from_pnode(project.get("pricing_pnode_id")), "mw": mw, "scenario": scen,
            "capacity_eligible": elig == "capacity_rights", "capacity_eligibility": elig, "rate": rate,
            "reference_cod": ref, "escalation": float(a.get("_escalation", DEFAULT_ESCALATION)),
            "long_run_capacity": str(a.get("_long_run_capacity", DEFAULT_LONG_RUN_CAPACITY)),
            "service_type_conflict": (str(project.get("service_type") or "").upper() == "ERIS" and elig == "capacity_rights")}


def load_energy() -> pd.DataFrame:
    p = OUT / "energy_zone_year_v1.parquet"
    if not p.exists():
        raise FileNotFoundError("gas energy table not built (run `py -m gas_cashflow energy` locally)")
    return pd.read_parquet(p)


def compute_gas(project: dict, assumptions: dict, simulation: dict, research_mode: bool, energy: pd.DataFrame | None = None) -> dict:
    if not research_mode:
        return {"status": "unavailable", "calc_version": CALC_VERSION,
                "reason": "Gas cash flows use the local validated PJM price copy and are available only in local research mode."}
    x = parse_inputs(project, assumptions)
    if x["long_run_capacity"] not in LONG_RUN_CAPACITY:
        raise FinancialInputError("unknown long-run capacity case")
    try:
        energy = load_energy() if energy is None else energy
    except FileNotFoundError as e:
        return {"status": "unavailable", "calc_version": CALC_VERSION, "reason": str(e)}
    sup = support_table(energy).set_index("zone")
    support = sup.loc[x["zone"], "support"] if x["zone"] in sup.index else "unsupported"
    base = real_baseline(energy, x["zone"], SCENARIOS[x["scenario"]]["years"])
    if support == "unsupported" or base["status"] != "calculated":
        return {"status": "unsupported_region", "calc_version": CALC_VERSION, "zone": x["zone"], "support": support,
                "reason": f"{x['zone']}: no published regional delivered gas price for scenario {x['scenario']}. "
                          "Henry Hub is not substituted."}
    origin = str(simulation.get("forecast_origin") or "")
    valuation_q = next_quarter(origin)
    if quarter_index(x["reference_cod"]) < quarter_index(valuation_q):
        raise FinancialInputError(f"Reference COD {x['reference_cod']} is before the valuation date (start of {valuation_q}).")
    v_date = quarter_to_date(valuation_q)
    kw = x["mw"] * 1000.0

    def pv(cod_q: str) -> float:
        s = schedule(base, x["zone"], quarter_to_date(cod_q), v_date, x["rate"], g=x["escalation"],
                     capacity_eligible=x["capacity_eligible"], long_run_case=x["long_run_capacity"])
        return float(s.pv.sum()) * kw

    ref_sched = schedule(base, x["zone"], quarter_to_date(x["reference_cod"]), v_date, x["rate"], g=x["escalation"],
                         capacity_eligible=x["capacity_eligible"], long_run_case=x["long_run_capacity"])
    first = ref_sched.iloc[0]
    k = base["per_kw_2025usd"]
    res = {
        "status": "ok", "calc_version": CALC_VERSION, "spec_fingerprint": spec_fingerprint(),
        "inputs": {"technology": "Gas", "assumed_configuration": "new combined cycle (CT/peaker and cogeneration not modeled)",
                   "mw": x["mw"], "zone": x["zone"], "support": support, "price_scenario": x["scenario"],
                   "scenario_label": SCENARIOS[x["scenario"]]["label"], "capacity_eligibility": x["capacity_eligibility"],
                   "nominal_discount_rate": x["rate"], "reference_cod": x["reference_cod"],
                   "escalation_assumption": x["escalation"], "long_run_capacity_case": x["long_run_capacity"],
                   "long_run_capacity_label": LONG_RUN_CAPACITY[x["long_run_capacity"]]["label"],
                   "operating_life_years": OPERATING_LIFE_YEARS},
        "warnings": [w for w in [
            "MW below 100 is unusual for a combined cycle; results assume a CC heat rate and dispatch." if x["mw"] < MIN_PLAUSIBLE_CC_MW else None,
            "Service type is ERIS but capacity rights were selected; capacity revenue requires Capacity Interconnection Rights."
            if x["service_type_conflict"] else None,
            "Limited gas-price support: only single-year scenarios are available for this zone." if support == "limited" else None,
        ] if w],
        "baseline_2025usd_per_kw_yr": {"energy_revenue": k["energy_revenue"], "fuel_expense": k["fuel_expense"],
                                       "vom_expense": k["vom_expense"], "energy_contribution_margin": k["energy_margin"],
                                       "fixed_om": fixed_om_2025(), "long_run_capacity": ref_sched.attrs["long_run_capacity_2025usd_per_kw_yr"]
                                       if x["capacity_eligible"] else 0.0,
                                       "scenario_years": base["years_used"], "capacity_factor": base["capacity_factor"]},
        "first_operating_year_nominal_usd": {c: float(first[c]) * kw for c in
                                             ("energy_revenue", "fuel_expense", "vom_expense", "energy_margin",
                                              "capacity_revenue", "fixed_om", "operating_cash_flow")},
        "schedule_reference_cod_per_kw": ref_sched.round(6).to_dict("records"),
        "timing": {"valuation_quarter": valuation_q, "forecast_origin": origin, "reference_cod": x["reference_cod"],
                   "years_to_reference_cod": years_between(valuation_q, x["reference_cod"]),
                   "convention": "COD at the start of its quarter; nominal cash flows at the end of each operating year, "
                                 "discounted at the nominal rate to the valuation date"},
        "excluded": ["RGGI CO2 cost", "property tax and insurance", "firm gas transport", "ancillary and real-time revenue",
                     "capacity-performance penalties", "financing, income tax, capital cost"],
        "start_friction_note": "The 320 $/MW-start friction shapes dispatch only; it is not a cash expense.",
    }
    pv_ref = pv(x["reference_cod"])
    timing = simulation.get("operation_timing") or {}
    if not timing.get("shown"):
        res["pv_loss"] = {"status": "unavailable", "reason": "Simulated operation timing is not shown for this project."}
        res["pv_reference"] = pv_ref
        return res
    rows, vals, wts = [], [], []
    for h in timing.get("histogram") or []:
        c = int(h.get("count", 0))
        if c <= 0:
            continue
        p = pv(h["quarter"])
        rows.append({"cod_quarter": h["quarter"], "delay_years": years_between(x["reference_cod"], h["quarter"]),
                     "pv_at_valuation": p, "pv_loss": pv_ref - p, "_c": c})
        vals.append(pv_ref - p)
        wts.append(c)
    n = sum(wts)
    if n == 0:
        res["pv_loss"] = {"status": "no_cod_paths"}
        return res
    for r in rows:
        r["conditional_share"] = r.pop("_c") / n
    res["pv_reference"] = pv_ref
    res["pv_loss"] = {"status": "calculated", "conditioning": "paths reaching operation within the horizon",
                      "mean": sum(v * w for v, w in zip(vals, wts)) / n, "p10": weighted_quantile(vals, wts, 0.10),
                      "p50": weighted_quantile(vals, wts, 0.50), "p90": weighted_quantile(vals, wts, 0.90),
                      "loss_per_quarter_of_delay": pv_ref - pv(next_quarter(x["reference_cod"])),
                      "by_quarter": rows, "label": "conditional on reaching operation within the horizon; research only"}
    return res

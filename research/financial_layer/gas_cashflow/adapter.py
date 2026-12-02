"""Backend adapter: gas CC annual cash flows -> the Waste Estimator's COD-delay valuation (local research mode only).

Same timing conventions and output shape as financial_impact.core.compute (valuation date = start of the quarter
after the forecast origin; COD at the start of its quarter; 25 annual cash flows at the end of each operating year;
PV_loss = PV(reference COD) - PV(simulated COD); paths without a COD in the horizon excluded). The only difference:
gas cash flows are a NOMINAL, non-level schedule (escalation + cleared vs long-run capacity), so each COD is valued
by rebuilding its schedule instead of using a level annuity.

Inputs reused from My Projects: technology, mw, pricing_pnode_id, service_type.
Developer inputs: gas_configuration (must be "combined_cycle"; anything else is refused, never valued as a CC),
price_scenario, long_run_capacity, capacity_eligibility ("capacity_rights" | "eris"; default from service type),
discount_rate_pct (NOMINAL), reference_cod_quarter; advanced: escalation_pct (default 2.5).

Called from financial_impact/__main__.py for technology "Gas" only; solar and wind keep their existing path.
"""

from __future__ import annotations

import copy
import math
from functools import lru_cache

import pandas as pd

from financial_impact.core import (FinancialInputError, OPERATING_LIFE_YEARS, next_quarter, quarter_index,
                                   weighted_quantile, years_between)

from .capacity import bra_table, delivery_year_price
from .cashflow import SCENARIOS, support_table
from .spec import OUT, spec, spec_fingerprint
from .valuation import (DEFAULT_ESCALATION, DEFAULT_LONG_RUN_CAPACITY, LAST_CLEARED_DY_START, LONG_RUN_CAPACITY,
                        fixed_om_2025, quarter_to_date, real_baseline, schedule)

CALC_VERSION = "gas_cc_cashflow_adapter_v2"
MIN_PLAUSIBLE_CC_MW = 100.0
LR_LABEL = {"lr_cp_history": "historical 2018/19-2024/25 average (hypothetical)",
            "lr_forward_cleared_level": "recent cleared level persists (hypothetical)",
            "lr_none": "none after 2028/29 (hypothetical)"}
GAS_CONFIGURATIONS = {"combined_cycle": "Combined cycle (CC)", "simple_cycle": "Simple-cycle combustion turbine / peaker",
                      "other": "Other (cogeneration, engines, repowering)"}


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
    conf = str(a.get("gas_configuration") or "")
    if conf != "combined_cycle":
        what = GAS_CONFIGURATIONS.get(conf)
        raise FinancialInputError(
            "Only combined-cycle gas plants can be valued. " + (f"{what} is not modeled." if what else
                                                                 "Confirm the plant type (combined cycle) first."))
    try:
        mw = float(project.get("mw"))
    except (TypeError, ValueError):
        raise FinancialInputError("Project MW is required.") from None
    if not math.isfinite(mw) or mw <= 0 or mw > 10_000:
        raise FinancialInputError("Project MW must be between 0 and 10,000.")
    scen = str(a.get("price_scenario") or "")
    if scen not in SCENARIOS:
        raise FinancialInputError(f"Choose a historical price scenario ({', '.join(SCENARIOS)}).")
    lr = str(a.get("long_run_capacity") or a.get("_long_run_capacity") or DEFAULT_LONG_RUN_CAPACITY)
    if lr not in LONG_RUN_CAPACITY:
        raise FinancialInputError(f"Long-run capacity scenario must be one of {', '.join(LONG_RUN_CAPACITY)}.")
    service = str(project.get("service_type") or "").upper()
    elig = a.get("capacity_eligibility") or None
    elig_source = "developer"
    if elig is None:   # default from the My Projects service type
        if service not in ("NRIS", "ERIS"):
            raise FinancialInputError("The service type is unknown; choose capacity eligibility (capacity rights or ERIS).")
        elig, elig_source = ("eris" if service == "ERIS" else "capacity_rights"), "service_type"
    if elig not in ("capacity_rights", "eris"):
        raise FinancialInputError("Capacity eligibility must be 'capacity_rights' or 'eris'.")
    try:
        rate = float(a.get("discount_rate_pct")) / 100
    except (TypeError, ValueError):
        raise FinancialInputError("Nominal annual discount rate (%) is required.") from None
    if not math.isfinite(rate) or rate < 0 or rate > 0.5:
        raise FinancialInputError("Nominal annual discount rate (%) must be between 0 and 50.")
    if a.get("escalation_pct") not in (None, ""):
        try:
            g = float(a.get("escalation_pct")) / 100
        except (TypeError, ValueError):
            raise FinancialInputError("Escalation (%) must be a number.") from None
    else:
        g = float(a.get("_escalation", DEFAULT_ESCALATION))
    if not math.isfinite(g) or g < 0 or g > 0.10:
        raise FinancialInputError("Escalation (%) must be between 0 and 10.")
    ref = str(a.get("reference_cod_quarter") or "").strip().upper()
    quarter_index(ref)
    return {"zone": _zone_from_pnode(project.get("pricing_pnode_id")), "mw": mw, "scenario": scen,
            "capacity_eligible": elig == "capacity_rights", "capacity_eligibility": elig,
            "capacity_eligibility_source": elig_source, "rate": rate, "reference_cod": ref, "escalation": g,
            "long_run_capacity": lr, "service_type_conflict": service == "ERIS" and elig == "capacity_rights"}


@lru_cache(maxsize=1)
def _energy_cached(mtime: float) -> pd.DataFrame:
    return pd.read_parquet(OUT / "energy_zone_year_v1.parquet")


def load_energy() -> pd.DataFrame:
    p = OUT / "energy_zone_year_v1.parquet"
    if not p.exists():
        raise FileNotFoundError("The gas energy table is not built on this machine (run `py -m gas_cashflow energy`).")
    return _energy_cached(p.stat().st_mtime)


def _cleared_capacity(zone: str, b) -> list[dict]:
    from .capacity import accreditation, dy_label
    out = []
    for y0 in range(2025, LAST_CLEARED_DY_START + 1):
        p = delivery_year_price(zone, dy_label(y0), b)
        acc = accreditation(dy_label(y0), "delivery_year")
        out.append({"delivery_year": dy_label(y0), "price_usd_per_mw_day": p["price"], "lda": p["lda"], "elcc": acc,
                    "usd_per_kw_yr_nameplate": p["price"] * 365 / 1000 * acc, "status": "cleared auction (observed)"})
    return out


def _valuation(base: dict, x: dict, v_date: float, b, histogram: list[dict], kw: float, last_axis_q: str | None,
               capacity_eligible: bool | None = None, long_run: str | None = None) -> dict:
    """PV at the reference COD and the conditional PV-loss distribution for one set of assumptions."""
    elig = x["capacity_eligible"] if capacity_eligible is None else capacity_eligible
    lr = long_run or x["long_run_capacity"]
    cache: dict[str, float] = {}

    def pv(q: str) -> float:
        if q not in cache:
            s = schedule(base, x["zone"], quarter_to_date(q), v_date, x["rate"], g=x["escalation"],
                         capacity_eligible=elig, long_run_case=lr, b=b)
            cache[q] = float(s.pv.sum()) * kw
        return cache[q]

    ref = pv(x["reference_cod"])
    rows, vals, wts = [], [], []
    for h in histogram:
        c = int(h.get("count", 0))
        if c <= 0:
            continue
        p = pv(h["quarter"])
        rows.append({"cod_quarter": h["quarter"], "delay_years": years_between(x["reference_cod"], h["quarter"]),
                     "npv_at_cod": p, "pv_loss": ref - p, "_c": c})
        vals.append(ref - p)
        wts.append(c)
    n = sum(wts)
    out = {"pv_reference": ref, "n": n}
    if n:
        for r in rows:
            r["conditional_share"] = r.pop("_c") / n
        out.update({"mean": sum(v * w for v, w in zip(vals, wts)) / n, "p10": weighted_quantile(vals, wts, 0.10),
                    "p50": weighted_quantile(vals, wts, 0.50), "p90": weighted_quantile(vals, wts, 0.90),
                    "min": min(vals), "max": max(vals), "by_quarter": rows,
                    "loss_per_quarter_of_delay": ref - pv(next_quarter(x["reference_cod"]))})
        if last_axis_q:
            after = next_quarter(last_axis_q)
            out["censored_lower_bound"] = {"earliest_possible_cod": after, "pv_loss_if_cod_at_earliest": ref - pv(after),
                                           "note": "Paths without operation within the horizon would have a COD no earlier "
                                                   "than this quarter; a bound, not an estimate."}
    return out


def compute_gas(project: dict, assumptions: dict, simulation: dict, research_mode: bool, energy: pd.DataFrame | None = None,
                with_sensitivities: bool = True) -> dict:
    if not research_mode:
        return {"status": "unavailable", "calc_version": CALC_VERSION,
                "reason": "Gas cash flows use the local validated PJM price copy and are available only in local research mode."}
    x = parse_inputs(project, assumptions)
    try:
        energy = load_energy() if energy is None else energy
    except FileNotFoundError as e:
        return {"status": "unavailable", "calc_version": CALC_VERSION, "reason": str(e)}
    sup = support_table(energy).set_index("zone")
    support = sup.loc[x["zone"], "support"] if x["zone"] in sup.index else "unsupported"
    base = real_baseline(energy, x["zone"], SCENARIOS[x["scenario"]]["years"])
    if support == "unsupported" or base["status"] != "calculated":
        hint = " Only single-year scenarios (2022 or 2024 prices) are available for this zone." if support == "limited" else ""
        return {"status": "unsupported_region", "calc_version": CALC_VERSION, "zone": x["zone"], "support": support,
                "reason": f"{x['zone']}: no published regional delivered gas price for the {x['scenario']} scenario.{hint} "
                          "Henry Hub is not substituted."}
    origin = str(simulation.get("forecast_origin") or "")
    valuation_q = next_quarter(origin)
    if quarter_index(x["reference_cod"]) < quarter_index(valuation_q):
        raise FinancialInputError(f"Reference COD {x['reference_cod']} is before the valuation date (start of {valuation_q}). "
                                  f"Use {valuation_q} or later.")
    v_date = quarter_to_date(valuation_q)
    kw = x["mw"] * 1000.0
    b = bra_table()
    ref_sched = schedule(base, x["zone"], quarter_to_date(x["reference_cod"]), v_date, x["rate"], g=x["escalation"],
                         capacity_eligible=x["capacity_eligible"], long_run_case=x["long_run_capacity"], b=b)
    first = ref_sched.iloc[0]
    k = base["per_kw_2025usd"]
    lr_real = ref_sched.attrs["long_run_capacity_2025usd_per_kw_yr"] if x["capacity_eligible"] else 0.0
    q = spec()["validation_out_of_sample"]["energy_margin_residual_pred_minus_obs_quantiles"]
    res = {
        "status": "ok", "technology": "Gas", "calc_version": CALC_VERSION, "spec_fingerprint": spec_fingerprint(),
        "inputs": {"technology": "Gas", "gas_configuration": "combined_cycle",
                   "assumed_configuration": "new combined cycle (simple-cycle, cogeneration and repowering not modeled)",
                   "mw": x["mw"], "zone": x["zone"], "support": support, "price_scenario": x["scenario"],
                   "scenario_label": SCENARIOS[x["scenario"]]["label"], "scenario_years": base["years_used"],
                   "capacity_eligibility": x["capacity_eligibility"], "capacity_eligibility_source": x["capacity_eligibility_source"],
                   "discount_rate": x["rate"], "discount_rate_basis": "nominal", "reference_cod": x["reference_cod"],
                   "escalation": x["escalation"], "long_run_capacity": x["long_run_capacity"],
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
                                       "long_run_capacity": lr_real, "fixed_om": fixed_om_2025(),
                                       "operating_cash_flow_long_run": k["energy_margin"] + lr_real - fixed_om_2025(),
                                       "capacity_factor": base["capacity_factor"], "mwh_per_mw": base["mwh_per_mw"]},
        "first_operating_year_nominal_usd": {c: float(first[c]) * kw for c in
                                             ("energy_revenue", "fuel_expense", "vom_expense", "energy_margin",
                                              "capacity_cleared", "capacity_long_run", "capacity_revenue", "fixed_om",
                                              "operating_cash_flow")},
        "first_operating_year_mwh": base["mwh_per_mw"] * x["mw"],
        "schedule_reference_cod_usd": [{**{c: (float(r[c]) * kw if c not in ("operating_year", "period_start", "period_end",
                                                                                "t_years_from_valuation", "escalation_factor",
                                                                                "discount_factor") else float(r[c]))
                                           for c in ref_sched.columns}} for _, r in ref_sched.iterrows()],
        "capacity": {"eligible": x["capacity_eligible"], "cleared_delivery_years": _cleared_capacity(x["zone"], b),
                     "long_run_case": x["long_run_capacity"], "long_run_label": LONG_RUN_CAPACITY[x["long_run_capacity"]]["label"],
                     "long_run_2025usd_per_kw_yr": lr_real, "long_run_starts": "June 2029 (after the 2028/29 delivery year)"},
        "dispatch": {"capacity_factor": base["capacity_factor"], "start_friction_note":
                     "The 320 $/MW-start friction shapes when the plant runs; it is not a cash expense.",
                     "energy_margin_residual_p10_p90_per_kw": [q["p10"], q["p90"]],
                     "validation": "out-of-sample: 61 plant-years, CF MAE 0.092, energy-margin MAE $8.3/kW-yr"},
        "timing": {"valuation_quarter": valuation_q, "valuation_date": f"end of {origin} (start of {valuation_q})",
                   "forecast_origin": origin, "reference_cod": x["reference_cod"],
                   "years_to_reference_cod": years_between(valuation_q, x["reference_cod"]),
                   "operating_life_years": OPERATING_LIFE_YEARS,
                   "convention": "COD at the start of its quarter; nominal cash flows at the end of each operating year, "
                                 "discounted at the nominal rate to the valuation date"},
        "excluded": ["RGGI CO2 cost", "property tax and insurance", "firm gas transport", "ancillary and real-time revenue",
                     "capacity-performance penalties", "construction cost, financing and income tax"],
        "censoring": {"horizon_quarters": simulation.get("horizon_quarters"), "operation_band": simulation.get("operation_band")},
    }
    timing = simulation.get("operation_timing") or {}
    hist = timing.get("histogram") or [] if timing.get("shown") else []
    last_q = ((simulation.get("quarter_axis") or {}).get("labels") or [None])[-1]
    main = _valuation(base, x, v_date, b, hist, kw, last_q)
    res["pv_reference"] = main["pv_reference"]
    if not timing.get("shown"):
        res["pv_loss"] = {"status": "unavailable", "pv_reference": main["pv_reference"],
                          "reason": f"Simulated operation timing is not shown for this project ({timing.get('reason') or 'not available'}), "
                                    "so there is no COD distribution to value."}
        return res
    if not main["n"]:
        res["pv_loss"] = {"status": "no_cod_paths", "pv_reference": main["pv_reference"],
                          "reason": "No simulated path reaches operation within the horizon."}
        return res
    res["pv_loss"] = {"status": "calculated", "conditioning": "paths reaching operation within the horizon",
                      **{k2: v for k2, v in main.items() if k2 != "n"},
                      "label": "operating cash-flow PV, conditional on reaching operation within the horizon; research only"}
    if with_sensitivities:
        sens = []

        def add(label, group, **kw2):
            v = _valuation(kw2.pop("base", base), x, v_date, b, hist, kw, None, **kw2)
            sens.append({"case": label, "group": group, "pv_reference": v["pv_reference"], "mean_loss": v.get("mean"),
                         "pv_change": v["pv_reference"] - main["pv_reference"]})
        for label, shift in (("Dispatch: model over-predicts energy margin (P90 residual)", -q["p90"]),
                             ("Dispatch: model under-predicts energy margin (P10 residual)", -q["p10"])):
            b2 = copy.deepcopy(base)
            b2["per_kw_2025usd"]["energy_margin"] += shift
            add(label, "dispatch", base=b2)
        if x["capacity_eligible"]:
            for case in LONG_RUN_CAPACITY:
                if case != x["long_run_capacity"]:
                    add(f"Long-run capacity: {LR_LABEL[case]}", "capacity", long_run=case)
            add("Energy only (ERIS): no capacity revenue", "capacity", capacity_eligible=False)
        else:
            add("With capacity rights (long-run case as selected)", "capacity", capacity_eligible=True)
        res["sensitivities"] = sens
    return res

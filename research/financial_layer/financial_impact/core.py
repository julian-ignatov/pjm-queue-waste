"""Preliminary Financial Impact calculation (research prototype; no forecasting or simulation logic).

Inputs: developer assumptions (capacity factor, operating margin, discount rate, reference COD), a price
assumption ($/MWh), and the Simulation V1 operation-timing histogram the engine already returns (counts of
paths per COD quarter). Nothing here calls or changes the forecasting engine or the simulation.

Conventions (all stated in the output):
  * annual MWh = MW x 8,760 x capacity factor (flat; no degradation, no leap-year adjustment);
  * annual gross market revenue = annual MWh x price; operating cash flow = revenue x operating margin;
  * operating life fixed at 25 years; COD at the START of its quarter; each operating year's cash flow is
    received at the end of that year (t_COD + 1, ..., t_COD + 25 years);
  * valuation date = end of the simulation's forecast-origin quarter (= start of the first simulated quarter;
    the engine's quarter axis starts at origin + 1), the same for reference and simulated streams; t = (COD quarter index - valuation quarter index) / 4 years (fractional years);
  * PV_loss = PV(reference COD) - PV(simulated COD), same generation and price, only timing differs.
    Negative when the simulated COD is earlier than the reference;
  * paths with no COD within the horizon are excluded from the conditional dollar distribution; the share of
    such paths is NOT shown numerically (guardrail: operation probabilities are shown as coarse bands only).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

OPERATING_LIFE_YEARS = 25
HOURS_PER_YEAR = 8760
FINANCIAL_TECHNOLOGIES = {"Solar", "Wind"}
DISABLED_TECHNOLOGIES = {"Gas": "Natural-gas financial mode is disabled pending a validated dispatch model "
                                "(revenue depends on dispatch, heat rate and fuel price, not on a flat capacity factor)."}
QUARTER_RE = re.compile(r"^(\d{4})Q([1-4])$")
CALC_VERSION = "financial_impact_prototype_v1"


class FinancialInputError(ValueError):
    pass


def quarter_index(q: str) -> int:
    m = QUARTER_RE.match(str(q or "").strip())
    if not m:
        raise FinancialInputError(f"Quarter must look like 2028Q1, got {q!r}.")
    return int(m.group(1)) * 4 + int(m.group(2)) - 1


def next_quarter(q: str) -> str:
    i = quarter_index(q) + 1
    return f"{i // 4}Q{i % 4 + 1}"


def years_between(q_from: str, q_to: str) -> float:
    """Fractional years from the start of q_from to the start of q_to (negative if q_to is earlier)."""
    return (quarter_index(q_to) - quarter_index(q_from)) / 4.0


def annual_mwh(mw: float, capacity_factor: float) -> float:
    return mw * HOURS_PER_YEAR * capacity_factor


def annuity_factor(rate: float, life: int = OPERATING_LIFE_YEARS) -> float:
    """PV at COD of 1 per year received at the end of each of `life` years."""
    if rate == 0:
        return float(life)
    return (1 - (1 + rate) ** -life) / rate


def pv_at_valuation(cash_flow: float, rate: float, t_cod_years: float, life: int = OPERATING_LIFE_YEARS) -> float:
    """PV at the valuation date of a level annual stream starting at COD (t_cod_years after valuation)."""
    return cash_flow * annuity_factor(rate, life) * (1 + rate) ** (-t_cod_years)


def pv_loss(cash_flow: float, rate: float, t_ref: float, t_sim: float, life: int = OPERATING_LIFE_YEARS) -> float:
    return pv_at_valuation(cash_flow, rate, t_ref, life) - pv_at_valuation(cash_flow, rate, t_sim, life)


@dataclass
class Assumptions:
    technology: str
    mw: float
    capacity_factor: float        # fraction
    operating_margin: float       # fraction (may be negative)
    discount_rate: float          # fraction
    reference_cod: str            # YYYYQn

    @classmethod
    def from_request(cls, project: dict, a: dict) -> "Assumptions":
        def num(d, k, lo, hi, label):
            try:
                v = float(d.get(k))
            except (TypeError, ValueError):
                raise FinancialInputError(f"{label} is required.") from None
            if not math.isfinite(v) or v < lo or v > hi:
                raise FinancialInputError(f"{label} must be between {lo:g} and {hi:g}.")
            return v
        mw = num(project, "mw", 0.0, 10_000, "Project MW")
        if mw <= 0:
            raise FinancialInputError("Project MW must be positive.")
        cf = num(a, "capacity_factor_pct", 0.0, 100.0, "Capacity factor (%)")
        if cf <= 0:
            raise FinancialInputError("Capacity factor (%) must be above 0.")
        margin = num(a, "operating_margin_pct", -100.0, 100.0, "Operating margin (%)")
        rate = num(a, "discount_rate_pct", 0.0, 50.0, "Annual discount rate (%)")
        ref = str(a.get("reference_cod_quarter") or "").strip()
        quarter_index(ref)
        return cls(str(project.get("technology") or ""), mw, cf / 100, margin / 100, rate / 100, ref)


def technology_status(tech: str) -> dict:
    if tech in FINANCIAL_TECHNOLOGIES:
        return {"enabled": True}
    if tech in DISABLED_TECHNOLOGIES:
        return {"enabled": False, "reason": DISABLED_TECHNOLOGIES[tech]}
    return {"enabled": False, "reason": f"Financial scenarios cover solar and wind only in this prototype ({tech or 'unknown'} is out of scope)."}


def weighted_quantile(values: list[float], weights: list[int], q: float) -> float:
    """Lower weighted quantile of a discrete distribution (value whose cumulative weight first reaches q)."""
    pairs = sorted(zip(values, weights))
    total = sum(w for _, w in pairs)
    acc = 0
    for v, w in pairs:
        acc += w
        if acc >= q * total - 1e-12:
            return v
    return pairs[-1][0]


def loss_distribution(cash_flow: float, rate: float, valuation_q: str, reference_q: str,
                      histogram: list[dict], horizon_quarters: int, last_axis_quarter: str | None) -> dict:
    """Conditional PV-loss distribution over paths that reach COD within the horizon."""
    t_ref = years_between(valuation_q, reference_q)
    rows, vals, wts = [], [], []
    for h in histogram:
        c = int(h.get("count", 0))
        if c <= 0:
            continue
        t_sim = years_between(valuation_q, h["quarter"])
        loss = pv_loss(cash_flow, rate, t_ref, t_sim)
        rows.append({"cod_quarter": h["quarter"], "paths": c, "delay_years": t_sim - t_ref,
                     "npv_at_cod": pv_at_valuation(cash_flow, rate, t_sim), "pv_loss": loss})
        vals.append(loss)
        wts.append(c)
    n_cod = sum(wts)
    if n_cod == 0:
        return {"status": "no_cod_paths", "reason": f"No simulated path reaches operation within {horizon_quarters} quarters."}
    for r in rows:
        r["conditional_share"] = r["paths"] / n_cod
        del r["paths"]                      # absolute path counts would reveal a numeric P(operation)
    mean = sum(v * w for v, w in zip(vals, wts)) / n_cod
    out = {
        "status": "calculated",
        "conditioning": f"paths reaching operation within {horizon_quarters} quarters",
        "mean": mean, "p10": weighted_quantile(vals, wts, 0.10), "p50": weighted_quantile(vals, wts, 0.50),
        "p90": weighted_quantile(vals, wts, 0.90), "min": min(vals), "max": max(vals),
        "conditional_share_earlier_than_reference": sum(r["conditional_share"] for r in rows if r["delay_years"] < 0),
        "conditional_share_same_quarter": sum(r["conditional_share"] for r in rows if r["delay_years"] == 0),
        "by_quarter": rows,
    }
    if last_axis_quarter:
        # Censored paths have COD after the horizon end, i.e. no earlier than the quarter after the last axis quarter.
        after = quarter_index(last_axis_quarter) + 1
        after_q = f"{after // 4}Q{after % 4 + 1}"
        out["censored_lower_bound"] = {
            "earliest_possible_cod": after_q,
            "pv_loss_if_cod_at_earliest": pv_loss(cash_flow, rate, t_ref, years_between(valuation_q, after_q)),
            "note": "Paths without operation within the horizon would have a COD no earlier than this quarter. If that is "
                    "after the reference COD, their loss is at least this amount (with a positive cash flow); it is a bound, not an estimate.",
        }
    return out


def compute(project: dict, assumptions: dict, simulation: dict, price: dict, research_mode: bool) -> dict:
    """Full Financial Impact result. `price` = {"status": "available", "value": $/MWh, ...} or unavailable."""
    tech = technology_status(str(project.get("technology") or ""))
    if not tech["enabled"]:
        return {"status": "disabled", "reason": tech["reason"], "calc_version": CALC_VERSION}
    a = Assumptions.from_request(project, assumptions)
    origin = str(simulation.get("forecast_origin") or "")
    valuation_q = next_quarter(origin)          # end of the forecast-origin quarter = start of the first simulated quarter
    if quarter_index(a.reference_cod) < quarter_index(valuation_q):
        raise FinancialInputError(f"Reference COD {a.reference_cod} is before the valuation date (start of {valuation_q}). "
                                  f"Use {valuation_q} or later.")

    mwh = annual_mwh(a.mw, a.capacity_factor)
    res = {
        "status": "ok", "calc_version": CALC_VERSION,
        "inputs": {"technology": a.technology, "mw": a.mw, "capacity_factor": a.capacity_factor,
                   "operating_margin": a.operating_margin, "discount_rate": a.discount_rate,
                   "reference_cod": a.reference_cod, "operating_life_years": OPERATING_LIFE_YEARS},
        "generation": {"annual_mwh": mwh, "formula": "MW x 8,760 h x capacity factor (developer-entered)",
                       "label": "calculated from developer inputs"},
        "timing": {"valuation_quarter": valuation_q, "valuation_date": f"end of {origin} (start of {valuation_q})", "forecast_origin": origin,
                   "reference_cod": a.reference_cod, "years_to_reference_cod": years_between(valuation_q, a.reference_cod),
                   "operating_life_years": OPERATING_LIFE_YEARS,
                   "convention": "COD at the start of its quarter; annual cash flows at the end of each operating year; "
                                 "both streams discounted to the same valuation date"},
        "price": price,
    }
    if price.get("status") != "available":
        res["revenue"] = {"status": "unavailable", "reason": price.get("reason", "No price assumption available.")}
        res["pv_loss"] = {"status": "unavailable", "reason": "Needs a price assumption."}
        return res

    revenue = mwh * float(price["value"])
    cash = revenue * a.operating_margin
    sign_note = None
    if revenue <= 0:
        sign_note = "The price assumption is zero or negative, so modeled revenue is not positive. It is shown as calculated, not forced positive."
    elif cash < 0:
        sign_note = "The operating margin is negative, so the operating cash flow is negative; a delay then reduces the PV of losses."
    res["revenue"] = {"status": "calculated", "annual_gross_revenue": revenue, "annual_operating_cash_flow": cash,
                      "label": "illustrative modeled market revenue, not actual or contractual revenue",
                      "sign_note": sign_note}

    timing = simulation.get("operation_timing") or {}
    axis = simulation.get("quarter_axis") or {}
    last_q = (axis.get("labels") or [None])[-1]
    band = simulation.get("operation_band")
    if not research_mode:
        res["pv_loss"] = {"status": "blocked",
                          "reason": "Delay and value outputs are suppressed by guardrail G9 until it is reviewed. The calculation "
                                    "runs locally but is not shown. Enable local research mode only after approval."}
    elif not timing.get("shown"):
        res["pv_loss"] = {"status": "unavailable",
                          "reason": f"Simulated operation timing is not shown for this project ({timing.get('reason', 'not available')}), "
                                    "so there is no COD distribution to value."}
    else:
        d = loss_distribution(cash, a.discount_rate, valuation_q, a.reference_cod, timing.get("histogram") or [],
                              int(simulation.get("horizon_quarters") or 0), last_q)
        d["pv_reference"] = pv_at_valuation(cash, a.discount_rate, years_between(valuation_q, a.reference_cod))
        # cost of one more quarter of delay from the reference COD (same formula, display aid)
        d["loss_per_quarter_of_delay"] = pv_loss(cash, a.discount_rate, 0.0, 0.25) * (1 + a.discount_rate) ** (
            -years_between(valuation_q, a.reference_cod))
        d["label"] = "conditional on reaching operation within the horizon; preliminary, research only"
        res["pv_loss"] = d
    res["censoring"] = {
        "horizon_quarters": simulation.get("horizon_quarters"),
        "operation_band": band,
        # Text only: the horizon is the run's own (12 quarters for pjm_beta_v1, up to 40 for v2 / v2dp); at 12 the note
        # is unchanged. Censored paths (withdrawn or unresolved) are never valued.
        "note": f"Simulation V1 follows each path for at most {int(simulation.get('horizon_quarters') or 12)} quarters. Paths that "
                "do not reach operation in that window are censored: no completion date is invented and they are excluded from "
                "the dollar distribution. Their share is shown only as the coarse operation band.",
    }
    return res

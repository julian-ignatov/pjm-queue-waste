"""Phase 3.5 worked example (600 MW CC, PPL zone) with valuation sensitivities -> outputs/gas_cashflow/valuation_example.json."""

from __future__ import annotations

import copy
import json

import pandas as pd

from .adapter import compute_gas, load_energy
from .spec import OUT, spec

PROJECT = {"technology": "Gas", "mw": 600, "pricing_pnode_id": 51299, "service_type": "NRIS"}      # PPL
BASE_INPUTS = {"gas_configuration": "combined_cycle", "price_scenario": "average_2019_2025", "discount_rate_pct": 8,
               "reference_cod_quarter": "2029Q1"}
SIM = {"forecast_origin": "2025Q4", "horizon_quarters": 12,
       "operation_timing": {"shown": True, "histogram": [{"quarter": "2028Q3", "count": 10},
                                                         {"quarter": "2029Q1", "count": 20},
                                                         {"quarter": "2030Q2", "count": 30}]}}


def _summary(r: dict) -> dict:
    return {"pv_reference_musd": r["pv_reference"] / 1e6, "pv_loss_mean_musd": r["pv_loss"]["mean"] / 1e6,
            "loss_per_quarter_musd": r["pv_loss"]["loss_per_quarter_of_delay"] / 1e6,
            "first_year_ocf_musd": r["first_operating_year_nominal_usd"]["operating_cash_flow"] / 1e6}


def run() -> dict:
    e = load_energy()
    base = compute_gas(PROJECT, BASE_INPUTS, SIM, True, e)
    out = {"base": base, "sensitivity": {}}
    cases = {
        "escalation 0%": {"_escalation": 0.0}, "escalation 4%": {"_escalation": 0.04},
        "nominal rate 6%": {"discount_rate_pct": 6}, "nominal rate 10%": {"discount_rate_pct": 10},
        "long-run capacity: forward cleared level": {"_long_run_capacity": "lr_forward_cleared_level"},
        "long-run capacity: none after 2028/29": {"_long_run_capacity": "lr_none"},
        "ERIS (energy only)": {"capacity_eligibility": "eris"},
        "scenario low_2020": {"price_scenario": "low_2020"}, "scenario recent_2024": {"price_scenario": "recent_2024"},
        "scenario high_2022": {"price_scenario": "high_2022"},
    }
    for name, kw in cases.items():
        out["sensitivity"][name] = _summary(compute_gas(PROJECT, BASE_INPUTS | kw, SIM, True, e))
    # dispatch-model uncertainty: shift the 2025$ energy margin by the out-of-sample residual quantiles
    q = spec()["validation_out_of_sample"]["energy_margin_residual_pred_minus_obs_quantiles"]
    import gas_cashflow.adapter as ad
    orig = ad.real_baseline
    for label, shift in (("dispatch: model over-predicts (P90 residual)", -q["p90"]),
                         ("dispatch: model under-predicts (P10 residual)", -q["p10"])):
        def shifted(*a, _s=shift, **k):
            b = copy.deepcopy(orig(*a, **k))
            if b.get("status") == "calculated":
                b["per_kw_2025usd"]["energy_margin"] += _s
            return b
        ad.real_baseline = shifted
        try:
            out["sensitivity"][label] = _summary(compute_gas(PROJECT, BASE_INPUTS, SIM, True, e))
        finally:
            ad.real_baseline = orig
    out["base_summary"] = _summary(base)
    (OUT / "valuation_example.json").write_text(json.dumps(out, indent=1, default=float))
    return out


def table(out: dict) -> pd.DataFrame:
    b = out["base_summary"]
    rows = [{"case": "BASE", **b}] + [{"case": k, **v} for k, v in out["sensitivity"].items()]
    d = pd.DataFrame(rows)
    d["pv_change_musd"] = d.pv_reference_musd - b["pv_reference_musd"]
    return d

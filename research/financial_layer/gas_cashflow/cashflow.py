"""Annual operating cash flow per kW of nameplate, scenarios, support rules, uncertainty and project scaling.

  operating cash flow = energy contribution margin + capacity revenue - fixed O&M        ($/kW-yr)
  project cash flow   = operating cash flow x MW x 1,000                                  ($/yr)

Scenarios are replays of historical price years (zonal DA LMP + delivered gas + that year's capacity prices).
They are not forecasts. The capacity component can instead use already-cleared forward auctions (2025/26-2028/29).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .capacity import accreditation, bra_table, calendar_year_revenue, forward_cleared
from .spec import OUT, assumptions, spec, spec_fingerprint

SCENARIOS = {
    "low_2020": {"years": [2020], "label": "2020 prices (low gas and power prices)"},
    "recent_2024": {"years": [2024], "label": "2024 prices (recent, moderate)"},
    "high_2022": {"years": [2022], "label": "2022 prices (high gas and power prices)"},
    "average_2019_2025": {"years": list(range(2019, 2026)), "label": "average of 2019-2025 annual results"},
}
MIN_YEARS_FOR_AVERAGE = 5
CAPACITY_BASES = ("historical_same_year", "forward_cleared_2025_2029")
ZONES_WITHOUT_SAMPLE_CC = {"BGE", "DAY", "EKPC", "OVEC", "RECO"}


class UnsupportedRegion(LookupError):
    """The zone lacks published regional delivered gas prices for the requested scenario."""


def load_energy() -> pd.DataFrame:
    return pd.read_parquet(OUT / "energy_zone_year_v1.parquet")


# ------------------------------------------------------------------ geographic support
def support_table(energy: pd.DataFrame) -> pd.DataFrame:
    e = energy[(energy.gas_basis == "state_delivered") & (energy.heat_rate_case == "frozen_new_plant")]
    rows = []
    for z, g in e.groupby("zone"):
        cov = g.set_index("year").gas_covered
        recent = [y for y in range(2019, 2026) if cov.get(y, False)]
        named_ok = all(cov.get(y, False) for y in (2020, 2022, 2024))
        level = ("supported" if named_ok and len(recent) >= MIN_YEARS_FOR_AVERAGE
                 else "limited" if recent else "unsupported")
        rows.append({"zone": z, "support": level, "published_gas_years_2019_2025": len(recent),
                     "published_years": ",".join(map(str, recent)),
                     "missing_years_2013_2025": ",".join(str(y) for y in range(2013, 2026) if not cov.get(y, False)),
                     "gas_weights": "documented single state (no sample CC plant)" if z in ZONES_WITHOUT_SAMPLE_CC
                     else "sample CC capacity by state"})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ components
def energy_component(energy: pd.DataFrame, zone: str, years, gas_basis="state_delivered",
                     heat_rate_case="frozen_new_plant") -> dict:
    e = energy[(energy.zone == zone) & (energy.gas_basis == gas_basis) & (energy.heat_rate_case == heat_rate_case)
               & energy.year.isin(years)]
    ok = e[e.gas_covered]
    need = 1 if len(years) == 1 else MIN_YEARS_FOR_AVERAGE
    if len(ok) < need:
        return {"status": "unsupported", "years_used": ok.year.tolist()}
    cols = ["energy_revenue", "fuel_expense", "vom_expense", "energy_margin", "mwh_per_mw", "capacity_factor",
            "run_hours", "starts"]
    m = ok[cols].mean()
    out = {c: float(m[c]) / (1000.0 if c in cols[:4] else 1.0) for c in cols}     # $/MW-yr -> $/kW-yr
    out.update({"status": "calculated", "years_used": ok.year.tolist()})
    return out


def capacity_component(zone: str, years, basis: str, accred_case: str = "base", eris: bool = False, b=None) -> dict:
    b = bra_table() if b is None else b
    if basis == "historical_same_year":
        acc = accreditation(case=accred_case)
        vals = [calendar_year_revenue(zone, y, acc, eris, b) for y in years]
        v = [x["capacity_revenue"] for x in vals if not np.isnan(x["capacity_revenue"])]
        if len(v) < len(years):
            return {"capacity_revenue": np.nan, "status": "incomplete_auction_prices"}
        return {"capacity_revenue": float(np.mean(v)), "status": "observed_historical_auctions", "accreditation": acc}
    if basis == "forward_cleared_2025_2029":
        f = forward_cleared(zone, eris, b)
        if accred_case in ("low", "high"):
            f["capacity_revenue"] = f.capacity_revenue / f.elcc * accreditation(case=accred_case)
        return {"capacity_revenue": float(f.capacity_revenue.mean()), "status": "observed_forward_auctions_2025_2029",
                "accreditation": "delivery-year ELCC" if accred_case == "base" else accreditation(case=accred_case)}
    raise ValueError(f"unknown capacity basis {basis}")


def fixed_om(case: str = "base") -> float:
    f = assumptions()["fixed_om"]
    return f["base_usd_per_kw_yr"] if case == "base" else f["alternative_usd_per_kw_yr"]


# ------------------------------------------------------------------ estimate
def estimate(energy: pd.DataFrame, zone: str, mw: float = 1.0, scenario: str = "average_2019_2025",
             capacity_basis: str = "historical_same_year", eris: bool = False, gas_basis: str = "state_delivered",
             allow_modeled_gas: bool = False, heat_rate_case: str = "frozen_new_plant", accred_case: str = "base",
             fom_case: str = "base", vom_expense: float | None = None, b=None) -> dict:
    if gas_basis == "state_delivered_filled" and not allow_modeled_gas:
        raise UnsupportedRegion("modeled (city-gate ratio) gas requires allow_modeled_gas=True and is flagged")
    years = SCENARIOS[scenario]["years"]
    en = energy_component(energy, zone, years, gas_basis, heat_rate_case)
    if en["status"] != "calculated":
        raise UnsupportedRegion(f"{zone}: no published delivered gas price for scenario {scenario} "
                                f"(years with full coverage: {en['years_used']}). Henry Hub is not substituted.")
    if vom_expense is not None:
        en["vom_expense"] += (vom_expense - spec()["vom_usd_per_mwh"]) * en["mwh_per_mw"] / 1000
        en["energy_margin"] = en["energy_revenue"] - en["fuel_expense"] - en["vom_expense"]
    cap = capacity_component(zone, years, capacity_basis, accred_case, eris, b)
    fom = fixed_om(fom_case)
    ocf = en["energy_margin"] + (cap["capacity_revenue"] if not np.isnan(cap["capacity_revenue"]) else np.nan) - fom
    q = spec()["validation_out_of_sample"]["energy_margin_residual_pred_minus_obs_quantiles"]
    per_kw = {"energy_revenue": en["energy_revenue"], "fuel_expense": en["fuel_expense"], "vom_expense": en["vom_expense"],
              "energy_contribution_margin": en["energy_margin"], "capacity_revenue": cap["capacity_revenue"],
              "fixed_om": fom, "operating_cash_flow": ocf}
    return {
        "zone": zone, "mw": mw, "scenario": scenario, "scenario_label": SCENARIOS[scenario]["label"],
        "years_used": en["years_used"], "capacity_basis": capacity_basis, "capacity_status": cap["status"],
        "accreditation": cap.get("accreditation"), "gas_basis": gas_basis,
        "gas_flag": "MODELED gas price (city-gate ratio fill)" if gas_basis == "state_delivered_filled" else
                    ("national Henry Hub reference, not regional" if gas_basis == "henry_hub" else "published delivered"),
        "heat_rate_case": heat_rate_case, "eris_energy_only": eris,
        "dispatch": {k: en[k] for k in ("mwh_per_mw", "capacity_factor", "run_hours", "starts")},
        "per_kw_yr": per_kw,
        "project_usd_per_yr": {k: v * mw * 1000 for k, v in per_kw.items()},
        "dispatch_error_band_energy_margin_per_kw": [en["energy_margin"] - q["p90"], en["energy_margin"] - q["p10"]],
        "spec_fingerprint": spec_fingerprint(),
    }


# ------------------------------------------------------------------ tables
def scenario_table(energy: pd.DataFrame) -> pd.DataFrame:
    b = bra_table()
    rows = []
    for z in sorted(energy.zone.unique()):
        for sc in SCENARIOS:
            for cb in CAPACITY_BASES:
                try:
                    r = estimate(energy, z, scenario=sc, capacity_basis=cb, b=b)
                except UnsupportedRegion as e:
                    rows.append({"zone": z, "scenario": sc, "capacity_basis": cb, "status": "unsupported", "reason": str(e)})
                    continue
                rows.append({"zone": z, "scenario": sc, "capacity_basis": cb, "status": "calculated",
                             "years_used": len(r["years_used"]), **r["dispatch"], **r["per_kw_yr"],
                             "em_band_low": r["dispatch_error_band_energy_margin_per_kw"][0],
                             "em_band_high": r["dispatch_error_band_energy_margin_per_kw"][1]})
    return pd.DataFrame(rows)


def sensitivity(energy: pd.DataFrame, zone: str, scenario: str = "average_2019_2025",
                capacity_basis: str = "historical_same_year") -> pd.DataFrame:
    base = estimate(energy, zone, scenario=scenario, capacity_basis=capacity_basis)["per_kw_yr"]["operating_cash_flow"]
    cases = {
        "price scenario: low_2020": dict(scenario="low_2020"),
        "price scenario: high_2022": dict(scenario="high_2022"),
        "fuel basis: modeled-fill delivered": dict(gas_basis="state_delivered_filled", allow_modeled_gas=True),
        "fuel basis: Henry Hub (national)": dict(gas_basis="henry_hub"),
        "heat rate: 6.266 (S&L H-class full load)": dict(heat_rate_case="sl_h_class_full_load"),
        "heat rate: +0.5 MMBtu/MWh": dict(heat_rate_case="plus_0.5"),
        "accreditation: 74%": dict(accred_case="low"),
        "accreditation: 79%": dict(accred_case="high"),
        "fixed O&M: 15.51 (1x1 single shaft)": dict(fom_case="alt"),
        "variable O&M expense: 3.41": dict(vom_expense=3.41),
        "capacity: energy-only (ERIS)": dict(eris=True),
    }
    rows = []
    for name, kw in cases.items():
        args = dict(scenario=scenario, capacity_basis=capacity_basis) | kw
        try:
            v = estimate(energy, zone, **args)["per_kw_yr"]["operating_cash_flow"]
            rows.append({"case": name, "operating_cash_flow": v, "change_vs_base": v - base})
        except UnsupportedRegion as e:
            rows.append({"case": name, "operating_cash_flow": np.nan, "change_vs_base": np.nan, "note": str(e)})
    e = estimate(energy, zone, scenario=scenario, capacity_basis=capacity_basis)
    lo, hi = e["dispatch_error_band_energy_margin_per_kw"]
    rows.append({"case": "dispatch error: model over-predicts (P90 out-of-sample residual)", "operating_cash_flow": base - (e["per_kw_yr"]["energy_contribution_margin"] - lo),
                 "change_vs_base": lo - e["per_kw_yr"]["energy_contribution_margin"]})
    rows.append({"case": "dispatch error: model under-predicts (P10 out-of-sample residual)", "operating_cash_flow": base + (hi - e["per_kw_yr"]["energy_contribution_margin"]),
                 "change_vs_base": hi - e["per_kw_yr"]["energy_contribution_margin"]})
    d = pd.DataFrame(rows)
    d.attrs["base"] = base
    return d


def build() -> dict:
    energy = load_energy()
    sup = support_table(energy)
    sc = scenario_table(energy)
    sup.to_csv(OUT / "support_by_zone.csv", index=False)
    sc.to_csv(OUT / "scenarios_by_zone.csv", index=False)
    replay = energy[(energy.gas_basis == "state_delivered") & (energy.heat_rate_case == "frozen_new_plant")]
    replay.to_csv(OUT / "energy_replay_2013_2025.csv", index=False)
    cap = pd.concat([forward_cleared(z).assign(zone=z) for z in sorted(energy.zone.unique())])
    cap.to_csv(OUT / "capacity_forward_cleared.csv", index=False)
    return {"zones": len(sup), "supported": int((sup.support == "supported").sum()),
            "limited": int((sup.support == "limited").sum()), "unsupported": int((sup.support == "unsupported").sum()),
            "scenario_rows": len(sc)}

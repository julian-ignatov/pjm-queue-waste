"""Tables for the dispatch-validation report -> outputs/gas_dispatch/report_*.csv (git-ignored).

Reads the pickled model runs, adds a plant-cluster bootstrap for the out-of-sample error difference versus M0,
and computes the size of PJM capacity revenue relative to the observed energy margin for the pilot zones.
"""

from __future__ import annotations

import pickle

import numpy as np
import pandas as pd

from .config import FIN, OUT
from .select import load

OOS = ("test_plants_test_years", "train_plants_test_years", "test_plants_train_years")
CC_ELCC_2026_ON = 0.74          # PJM ELCC class rating, Gas Combined Cycle, 2026/27 and 2027/28 BRA (E5, E7)
LDA_CHAIN = {"PSEG": ["PSEG", "PS", "EMAAC", "MAAC"], "JCPL": ["EMAAC", "MAAC"], "AECO": ["EMAAC", "MAAC"],
             "PECO": ["EMAAC", "MAAC"], "DPL": ["EMAAC", "MAAC"], "PPL": ["PPL", "MAAC"], "METED": ["MAAC"],
             "PENELEC": ["MAAC"], "PEPCO": ["PEPCO", "SWMAAC", "MAAC"], "BGE": ["BGE", "SWMAAC", "MAAC"],
             "ATSI": ["ATSI"], "COMED": ["COMED"], "DEOK": ["DEOK"], "DAY": ["DAY"], "DOM": ["DOM"]}


def load_run(name: str) -> dict:
    return pickle.load(open(OUT / f"run_{name}.pkl", "rb"))


def summary_table(run: dict) -> pd.DataFrame:
    s = pd.DataFrame(run["summary"]).T
    s.index.names = ["variant", "set"]
    return s


def pooled_oos(run: dict, n_boot: int = 2000, seed: int = 20261130) -> pd.DataFrame:
    """All out-of-sample plant-years pooled; plant-cluster bootstrap CI for MAE(variant) - MAE(M0)."""
    py = run["plant_years"]
    py = py[py.set.isin(OOS) & py.full_coverage & py.eia_cf.notna()].copy()
    py["cf_err"] = py.pred_cf - py.eia_cf
    py["m_err"] = py.pred_margin_kw - py.obs_margin_kw
    base = py[py.variant == "M0_phase1"].set_index(["plant_id", "year"])
    rng = np.random.default_rng(seed)
    plants = base.index.get_level_values(0).unique().to_numpy()
    rows = []
    for v, g in py.groupby("variant"):
        g = g.set_index(["plant_id", "year"]).reindex(base.index)
        d_cf = g.cf_err.abs() - base.cf_err.abs()
        d_m = g.m_err.abs() - base.m_err.abs()
        bs_cf, bs_m = [], []
        for _ in range(n_boot):
            pick = rng.choice(plants, len(plants), replace=True)
            idx = np.concatenate([np.flatnonzero(base.index.get_level_values(0) == p) for p in pick])
            bs_cf.append(d_cf.iloc[idx].mean())
            bs_m.append(d_m.iloc[idx].mean())
        rows.append({"variant": v, "plant_years": int(g.cf_err.notna().sum()), "plants": len(plants),
                     "cf_mae": g.cf_err.abs().mean(), "cf_bias": g.cf_err.mean(),
                     "cf_mae_minus_m0": d_cf.mean(), "cf_ci90": tuple(np.quantile(bs_cf, [.05, .95]).round(3)),
                     "margin_mae": g.m_err.abs().mean(), "margin_bias": g.m_err.mean(),
                     "margin_mae_minus_m0": d_m.mean(), "margin_ci90": tuple(np.quantile(bs_m, [.05, .95]).round(1)),
                     "obs_margin_mean": g.obs_margin_kw.mean()})
    return pd.DataFrame(rows).set_index("variant")


def capacity_comparison(run: dict) -> pd.DataFrame:
    """Calendar-year capacity price ($/kW-yr per kW UCAP: 5/12 of DY y-1/y + 7/12 of DY y/y+1) for each pilot
    zone, next to the pilot plants' observed-dispatch energy margin in that year."""
    bra = pd.read_csv(FIN / "reference" / "pjm_bra_prices.csv")
    bra = bra[bra["product"].str.contains("Capacity Performance|Annual|single", regex=True)]

    def price(zone: str, dy: str) -> float:
        rows = bra[bra.delivery_year == dy]
        # most specific LDA in the zone's chain that the auction priced separately; otherwise the RTO price
        for lda in LDA_CHAIN.get(zone, []) + ["RTO"]:
            for r in rows.itertuples():
                toks = [t.strip() for t in str(r.lda_group).split(";")]
                if lda in toks or (lda == "RTO" and any(t.startswith("RTO") for t in toks)):
                    return float(r.price_usd_per_mw_day_ucap)
        return np.nan

    pilot = load()
    py = run["plant_years"]
    py = py[(py.variant == "M0_phase1") & py.full_coverage].merge(pilot[["plant_id", "zone"]], on="plant_id")
    out = []
    for r in py.itertuples():
        y = r.year
        a, b = f"{y - 1}/{str(y)[2:]}", f"{y}/{str(y + 1)[2:]}"
        cap = (5 * price(r.zone, a) + 7 * price(r.zone, b)) / 12 * 365 / 1000
        out.append({"plant_id": r.plant_id, "zone": r.zone, "year": y, "capacity_ucap_kw_yr": cap,
                    "obs_energy_margin_kw_yr": r.obs_margin_kw})
    d = pd.DataFrame(out)
    d["capacity_share_of_total_if_ucap"] = d.capacity_ucap_kw_yr / (d.capacity_ucap_kw_yr + d.obs_energy_margin_kw_yr)
    return d


def forward_capacity() -> pd.DataFrame:
    bra = pd.read_csv(FIN / "reference" / "pjm_bra_prices.csv")
    f = bra[bra.delivery_year.isin(["2025/26", "2026/27", "2027/28", "2028/29"])].copy()
    f["ucap_kw_yr"] = f.price_usd_per_mw_day_ucap * 365 / 1000
    f["cc_iccap_kw_yr_at_elcc_74pct"] = f.ucap_kw_yr * CC_ELCC_2026_ON
    return f[["delivery_year", "lda_group", "product", "price_usd_per_mw_day_ucap", "ucap_kw_yr",
              "cc_iccap_kw_yr_at_elcc_74pct"]]


def build() -> dict:
    main = load_run("new_plant_gas_delivered")
    t = {"report_main_by_set": summary_table(main), "report_main_pooled_oos": pooled_oos(main)}
    for name in ("existing_gas_delivered", "new_plant_gas_henry", "new_plant_gas_filled"):
        try:
            r = load_run(name)
        except FileNotFoundError:
            continue
        t[f"report_{name}_pooled_oos"] = pooled_oos(r, n_boot=500)
        t[f"report_{name}_by_set"] = summary_table(r)
    pyr = main["plant_years"]
    t["report_plant_years_main"] = pyr[pyr.variant.isin(["M0_phase1", "M1_seasonal_availability", "M1+M2+M3"])]\
        .pivot_table(index=["plant_id", "year", "set", "eia_cf", "obs_margin_kw"], columns="variant",
                     values=["pred_cf", "pred_margin_kw"]).round(3)
    t["report_capacity_vs_energy"] = capacity_comparison(main)
    t["report_forward_capacity"] = forward_capacity()
    for k, v in t.items():
        v.to_csv(OUT / f"{k}.csv")
    return {k: len(v) for k, v in t.items()}

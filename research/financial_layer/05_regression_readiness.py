"""Layer 3, step 5: regression-readiness diagnostics for solar and wind (no model is fitted for use).

Research only. The outcome's quantity side is log(generation per MW-yr), which the panel already has.
Revenue per MW = generation per MW x generation-weighted zonal price. Price is a zone x year quantity, so
the zone x year fixed-effect rows below show how much of the cross-section the price term would add or absorb.
OLS is used only to decompose variance (R^2 of fixed-effect sets). No coefficients are reported as results.
Output: outputs/05_readiness.txt (aggregates only).
"""

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"


def r2(y, X):
    X = np.column_stack([np.ones(len(y)), X]) if X is not None else np.ones((len(y), 1))
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    return 1 - e.var() / y.var(), X.shape[1]


def dummies(s):
    return pd.get_dummies(s.astype(str), drop_first=True).to_numpy(float)


def main():
    p = pd.read_parquet(OUT / "panel_plant_tech_year.parquet")
    z = pd.read_parquet(OUT / "zone_assignment.parquet")[["plant_id", "tech", "pjm_zone", "zone_class"]]
    p = p.merge(z, on=["plant_id", "tech"], how="left")
    L = []
    for tech, d0 in p.groupby("tech"):
        L.append(f"\n==================== {tech}")
        L.append(f"all plant-years {len(d0)}; gen_status {d0.gen_status.value_counts().to_dict()}")
        L.append(f"non-positive annual generation: {(d0.net_gen_mwh <= 0).sum()} rows; missing: {d0.net_gen_mwh.isna().sum()}")
        for min_mw in (1, 5):
            d = d0[(~d0.partial_year) & d0.gen_status.eq("ok") & d0.zone_class.fillna("").str.startswith("auto")
                   & (d0.nameplate_mw >= min_mw) & (d0.net_gen_mwh > 0)].copy()
            d["y"] = np.log(d.net_gen_mwh / d.nameplate_mw)
            d["vint"] = pd.cut(d.cod_year_wtd, [0, 2010, 2014, 2017, 2020, 2023, 2100],
                               labels=["<=2010", "11-14", "15-17", "18-20", "21-23", "24+"])
            med, mad = d.y.median(), (d.y - d.y.median()).abs().median() * 1.4826
            out = (d.y - med).abs() > 3 * mad
            L.append(f"\n-- sample: full-year, gen ok, auto zone, MW >= {min_mw}")
            L.append(f"   plant-years {len(d)}, plants {d.plant_id.nunique()}, years {d.year.min()}-{d.year.max()}, "
                     f"zones {d.pjm_zone.nunique()}")
            L.append(f"   plant-years per plant: median {d.groupby('plant_id').size().median():.0f}, "
                     f"plants with >=3 years {(d.groupby('plant_id').size() >= 3).sum()}")
            L.append(f"   CF quantiles (1,5,25,50,75,95,99%): {d.cf_realized.quantile([.01,.05,.25,.5,.75,.95,.99]).round(3).tolist()}")
            L.append(f"   log(gen/MW) sd {d.y.std():.3f}; robust outliers (>3 MAD) {out.sum()} ({out.mean():.1%}); "
                     f"skew {d.y.skew():.2f}")
            L.append(f"   rows by year: {d.groupby('year').size().to_dict()}")
            L.append(f"   rows by zone: {d.pjm_zone.value_counts().to_dict()}")
            L.append(f"   rows by vintage: {d.vint.value_counts().sort_index().to_dict()}")
            cells = d.groupby(["pjm_zone", "vint"], observed=True).plant_id.nunique()
            L.append(f"   zone x vintage cells with >=5 plants: {(cells >= 5).sum()} of {len(cells)} non-empty")
            L.append(f"   log MW sd {np.log(d.nameplate_mw).std():.2f}; within-zone share of log-MW variance "
                     f"{1 - r2(np.log(d.nameplate_mw.to_numpy()), dummies(d.pjm_zone))[0]:.2f}")
            L.append(f"   corr(age, year) {np.corrcoef(d.age, d.year)[0,1]:.2f}; corr(age, COD) {np.corrcoef(d.age, d.cod_year_wtd)[0,1]:.2f}")
            y = d.y.to_numpy()
            specs = {
                "year FE": dummies(d.year),
                "zone FE": dummies(d.pjm_zone),
                "zone + year FE": np.column_stack([dummies(d.pjm_zone), dummies(d.year)]),
                "zone x year FE": dummies(d.pjm_zone + "_" + d.year.astype(str)),
                "zone + year + vintage bins + log MW + age": np.column_stack(
                    [dummies(d.pjm_zone), dummies(d.year), dummies(d.vint), np.log(d.nameplate_mw), d.age]),
                "plant FE": dummies(d.plant_id),
                "plant FE + year FE": np.column_stack([dummies(d.plant_id), dummies(d.year)]),
            }
            for k, X in specs.items():
                r, k_ = r2(y, X)
                L.append(f"   R2 {k:45s} {r:6.3f}   (params {k_}, obs/param {len(y)/k_:.1f})")
    txt = "\n".join(L)
    print(txt)
    (OUT / "05_readiness.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()

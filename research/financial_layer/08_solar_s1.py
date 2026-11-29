"""Layer 3, step 8: Solar S0 / S1 / S1-C annual-generation models and frozen out-of-sample validation.

Research only. Predicts annual net generation per MW_AC (EIA-923 / EIA-860) for a previously unseen plant.
It is NOT a market-revenue model and coefficients are NOT causal. Inputs are the frozen outputs of
07_estimation_samples.py; sample filters and fold assignments are never changed here.

  py 08_solar_s1.py            fit all models on every frozen split, write outputs/ (git-ignored) + summary

Models (target y = log(annual MWh / MW_AC)):
  S0    zone_pooled FE + year FE
  S1    zone_pooled FE + vintage_bin FE + log MW + year FE
  S1C   zone_pooled FE + continuous COD year (centred on the training mean) + log MW + year FE

Training-fold-only rules (nothing below ever sees a test row):
  R1  robust screen: drop training rows with |y - median| > 3 * 1.4826 * MAD (median, MAD from training y).
      Coefficients are estimated on screened training rows. Test rows are never screened.
  R2  predictive distribution (smearing, intervals) is learned from the marginal residuals of ALL training rows,
      so the low tail that R1 removes from estimation is kept in the uncertainty.
  R3  future-year rule: the year effect is replaced by the equal-weight mean of the training year effects
      (each historical weather year equally likely); its dispersion enters the prediction interval.
      A "year-known" variant (test year's own training effect) is reported as a diagnostic only.
  R4  unseen categories: unseen zone_pooled -> plant-weighted mean of training zone effects; unseen vintage_bin
      -> latest training-supported bin (labelled extrapolation baseline, vintage holdout only).
  R5  back-transformation: mean prediction = exp(xb_marg) * smear, smear = weighted mean of exp(training marginal
      residual) (Duan); median prediction = exp(xb_marg). Weights 1/T_i (each training plant counts equally).
  R6  intervals for a NEW plant in a random year: xb_marg + weighted empirical quantiles of training marginal
      residuals (primary); Gaussian alternative xb_marg +/- z*sqrt(s2_plant + s2_within + s2_year).
"""

from __future__ import annotations

import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
SAMPLE = OUT / "solar_estimation_sample_v1.parquet"
FOLDS = OUT / "financial_validation_folds_v1.parquet"
MANIFEST = OUT / "financial_sample_manifest_v1.json"
MODEL_VERSION = "solar_s1_v1"
MAD_K = 3.0
MAD_SCALE = 1.4826
VINTAGE_ORDER = ["<=2014", "2015-17", "2018-20", "2021-23", "2024+"]
MODELS = ["S0", "S1", "S1C"]
LEVELS = (0.80, 0.90)
SIZE_BINS = ([0, 10, 20, 50, 100, np.inf], ["5-10", "10-20", "20-50", "50-100", ">=100"])
SCHEMES = ["plant_kfold5", "vintage_holdout_2020", "rolling_origin", "rolling_origin_newplant", "leave_one_zone_out"]


# ====================================================================== small utilities
def wquantile(x: np.ndarray, w: np.ndarray, q) -> np.ndarray:
    """Weighted quantile (interpolated on the weighted empirical CDF at midpoints)."""
    o = np.argsort(x)
    x, w = np.asarray(x)[o], np.asarray(w)[o]
    c = (np.cumsum(w) - 0.5 * w) / w.sum()
    return np.interp(q, c, x)


def plant_weights(plant_ids: pd.Series) -> np.ndarray:
    return (1.0 / plant_ids.map(plant_ids.value_counts())).to_numpy()


def mad_keep(y: np.ndarray) -> np.ndarray:
    med = np.median(y)
    mad = MAD_SCALE * np.median(np.abs(y - med))
    return np.abs(y - med) <= MAD_K * mad


def variance_components(resid: np.ndarray, plant: np.ndarray) -> dict:
    """One-way random-effects ANOVA (method of moments, unbalanced): between-plant vs within-plant variance."""
    df = pd.DataFrame({"r": resid, "p": plant})
    g = df.groupby("p").r
    n_i, m_i = g.size(), g.mean()
    N, k = len(df), len(n_i)
    ssw = ((df.r - df.p.map(m_i)) ** 2).sum()
    s2_w = ssw / (N - k)
    ssb = (n_i * (m_i - df.r.mean()) ** 2).sum()
    n0 = (N - (n_i ** 2).sum() / N) / (k - 1)
    s2_p = max((ssb / (k - 1) - s2_w) / n0, 0.0)
    return {"s2_plant": float(s2_p), "s2_within": float(s2_w), "icc_plant": float(s2_p / (s2_p + s2_w)),
            "n_rows": int(N), "n_plants": int(k)}


# ====================================================================== model
class FoldModel:
    """Fixed-effect OLS on log(MWh/MW) with training-only levels, screening, smearing and intervals."""

    def __init__(self, name: str):
        assert name in MODELS
        self.name = name

    # ---- design
    def _cols(self, d: pd.DataFrame, fit: bool) -> pd.DataFrame:
        X = pd.DataFrame(index=d.index)
        X["const"] = 1.0
        for v, levels in [("zone_pooled", self.zones), ("year", self.years)] + (
                [("vintage_bin", self.vints)] if self.name == "S1" else []):
            for lv in levels[1:]:
                X[f"{v}={lv}"] = (d[v] == lv).astype(float)
        if self.name in ("S1", "S1C"):
            X["log_mw"] = d.log_mw.astype(float)
        if self.name == "S1C":
            X["cod_year_c"] = d.cod_year_first.astype(float) - self.cod_mean
        return X

    def fit(self, train: pd.DataFrame):
        y_all = train.log_gen_per_mw.to_numpy()
        keep = mad_keep(y_all)
        tr = train[keep]
        self.n_train_rows, self.n_screened = int(len(train)), int((~keep).sum())
        self.zones = sorted(tr.zone_pooled.unique())
        self.years = sorted(tr.year.unique())
        self.vints = [v for v in VINTAGE_ORDER if v in set(tr.vintage_bin)]
        self.cod_mean = float(tr.cod_year_first.mean())
        X = self._cols(tr, True)
        beta, *_ = np.linalg.lstsq(X.to_numpy(), tr.log_gen_per_mw.to_numpy(), rcond=None)
        self.beta = pd.Series(beta, index=X.columns)
        b = self.beta
        self.zone_eff = {z: (b.get(f"zone_pooled={z}", 0.0)) for z in self.zones}
        self.year_eff = {y: (b.get(f"year={y}", 0.0)) for y in self.years}
        self.vint_eff = {v: (b.get(f"vintage_bin={v}", 0.0)) for v in self.vints}
        zp = tr.groupby("zone_pooled").plant_id.nunique()
        self.zone_marg = float(sum(self.zone_eff[z] * zp[z] for z in self.zones) / zp.sum())
        self.year_marg = float(np.mean(list(self.year_eff.values())))
        self.s2_year = float(np.var(list(self.year_eff.values()), ddof=1)) if len(self.years) > 1 else 0.0
        # predictive distribution from ALL training rows (R2)
        xb_m, _ = self._xb(train, year_known=False)
        xb_k, _ = self._xb(train, year_known=True)
        r_m = y_all - xb_m
        w = plant_weights(train.plant_id)
        self.smear = float(np.sum(w * np.exp(r_m)) / w.sum())
        self.q = {lv: tuple(wquantile(r_m, w, [(1 - lv) / 2, (1 + lv) / 2])) for lv in LEVELS}
        vc = variance_components(y_all - xb_k, train.plant_id.to_numpy())
        self.s2_plant, self.s2_within = vc["s2_plant"], vc["s2_within"]
        self.r2_in = 1 - np.sum((tr.log_gen_per_mw - self._xb(tr, True)[0]) ** 2) / \
            np.sum((tr.log_gen_per_mw - tr.log_gen_per_mw.mean()) ** 2)
        self.ybar_train = float(y_all.mean())
        self.gbar_train = float(np.exp(y_all).mean())
        return self

    def _xb(self, d: pd.DataFrame, year_known: bool):
        b = self.beta
        flags = pd.DataFrame(index=d.index)
        z = d.zone_pooled.map(self.zone_eff)
        flags["zone_unseen"] = z.isna()
        xb = b["const"] + z.fillna(self.zone_marg).to_numpy()
        if year_known:
            yr = d.year.map(self.year_eff)
            flags["year_unseen"] = yr.isna()
            xb = xb + yr.fillna(self.year_marg).to_numpy()
        else:
            xb = xb + self.year_marg
        if self.name == "S1":
            v = d.vintage_bin.where(d.vintage_bin.isin(self.vints), self.vints[-1])  # R4 latest supported bin
            flags["vintage_mapped"] = ~d.vintage_bin.isin(self.vints)
            xb = xb + v.map(self.vint_eff).to_numpy()
        if self.name in ("S1", "S1C"):
            xb = xb + b["log_mw"] * d.log_mw.to_numpy()
        if self.name == "S1C":
            xb = xb + b["cod_year_c"] * (d.cod_year_first.to_numpy() - self.cod_mean)
        return np.asarray(xb, float), flags

    def predict(self, d: pd.DataFrame) -> pd.DataFrame:
        xb, flags = self._xb(d, year_known=False)
        xbk, fk = self._xb(d, year_known=True)
        out = pd.DataFrame({"xb_marg": xb, "pred_median": np.exp(xb), "pred_mean": np.exp(xb) * self.smear,
                            "pred_mean_year_known": np.exp(xbk) * self.smear}, index=d.index)
        sd = np.sqrt(self.s2_plant + self.s2_within + self.s2_year)
        from scipy.stats import norm
        for lv in LEVELS:
            lo, hi = self.q[lv]
            k = int(lv * 100)
            out[f"pi{k}_lo"], out[f"pi{k}_hi"] = np.exp(xb + lo), np.exp(xb + hi)
            z = norm.ppf((1 + lv) / 2)
            out[f"gpi{k}_lo"], out[f"gpi{k}_hi"] = np.exp(xb - z * sd), np.exp(xb + z * sd)
        for c in flags:
            out[c] = flags[c].to_numpy()
        if "year_unseen" in fk:
            out["test_year_unseen_in_train"] = fk.year_unseen.to_numpy()
        return out


# ====================================================================== metrics
def metrics(d: pd.DataFrame, gbar_train: float, ybar_train: float) -> dict:
    g, p, hrs = d.gen_per_mw.to_numpy(), d.pred_mean.to_numpy(), d.hours_in_year.to_numpy()
    y, xb = np.log(g), d.xb_marg.to_numpy()
    e = p - g
    out = {"rows": int(len(d)), "plants": int(d.plant_id.nunique()),
           "mae_mwh_per_mw": float(np.mean(np.abs(e))), "rmse_mwh_per_mw": float(np.sqrt(np.mean(e ** 2))),
           "mae_cf_pts": float(np.mean(np.abs(e / hrs)) * 100), "rmse_cf_pts": float(np.sqrt(np.mean((e / hrs) ** 2)) * 100),
           "bias_pct": float(e.sum() / g.sum() * 100),
           "mape_pct": float(np.mean(np.abs(e) / g) * 100),
           "mae_median_pred_mwh_per_mw": float(np.mean(np.abs(d.pred_median - g))),
           "r2_oos_log_vs_train_mean": float(1 - np.sum((y - xb) ** 2) / np.sum((y - ybar_train) ** 2)),
           "r2_oos_level_vs_train_mean": float(1 - np.sum(e ** 2) / np.sum((g - gbar_train) ** 2))}
    for lv in LEVELS:
        k = int(lv * 100)
        for pre, lab in [("pi", "empirical"), ("gpi", "gaussian")]:
            inside = (g >= d[f"{pre}{k}_lo"]) & (g <= d[f"{pre}{k}_hi"])
            out[f"coverage{k}_{lab}"] = float(inside.mean())
            out[f"width{k}_{lab}_median_mwh_per_mw"] = float(np.median(d[f"{pre}{k}_hi"] - d[f"{pre}{k}_lo"]))
            out[f"width{k}_{lab}_median_cf_pts"] = float(np.median((d[f"{pre}{k}_hi"] - d[f"{pre}{k}_lo"]) / hrs) * 100)
            out[f"below{k}_{lab}"] = float((g < d[f"{pre}{k}_lo"]).mean())
    return out


# ====================================================================== run all splits
def run_splits(sample: pd.DataFrame, folds: pd.DataFrame):
    folds = folds[folds.tech == "solar"]
    preds, diag, fitted = [], [], {}
    for scheme in SCHEMES:
        fs = folds[folds.scheme == scheme]
        for split in sorted(fs.split_id.unique()):
            f = fs[fs.split_id == split]
            tr_keys = f[f.role == "train"][["plant_id", "year"]]
            te_keys = f[f.role == "test"][["plant_id", "year"]]
            if te_keys.empty:
                continue
            tr = sample.merge(tr_keys, on=["plant_id", "year"])
            te = sample.merge(te_keys, on=["plant_id", "year"])
            assert not set(tr.plant_id) & set(te.plant_id) or scheme == "rolling_origin"
            for m in MODELS:
                mod = FoldModel(m).fit(tr)
                p = mod.predict(te)
                p = pd.concat([te[["plant_id", "year", "zone_pooled", "vintage_bin", "plant_capacity_mw",
                                   "gen_per_mw", "hours_in_year", "cod_year_first"]].reset_index(drop=True),
                               p.reset_index(drop=True)], axis=1)
                p.insert(0, "split_id", split)
                p.insert(0, "scheme", scheme)
                p.insert(0, "model", m)
                preds.append(p)
                mt = metrics(p, mod.gbar_train, mod.ybar_train)
                mt.update({"model": m, "scheme": scheme, "split_id": split, "train_rows": mod.n_train_rows,
                           "train_screened_rows": mod.n_screened, "r2_in_sample_screened": float(mod.r2_in),
                           "smear": mod.smear, "s2_plant": mod.s2_plant, "s2_within": mod.s2_within,
                           "s2_year": mod.s2_year, "n_train_years": len(mod.years)})
                diag.append(mt)
                fitted[(m, scheme, split)] = {"beta": mod.beta.to_dict(), "smear": mod.smear, "q": mod.q,
                                              "s2": (mod.s2_plant, mod.s2_within, mod.s2_year)}
    return pd.concat(preds, ignore_index=True), pd.DataFrame(diag), fitted


# ====================================================================== full-sample fits (coefficients, clustered SEs)
def full_sample_fit(sample: pd.DataFrame, name: str):
    keep = mad_keep(sample.log_gen_per_mw.to_numpy())
    tr = sample[keep].copy()
    mod = FoldModel(name)
    mod.zones = sorted(tr.zone_pooled.unique())
    mod.years = sorted(tr.year.unique())
    mod.vints = [v for v in VINTAGE_ORDER if v in set(tr.vintage_bin)]
    mod.cod_mean = float(tr.cod_year_first.mean())
    X = mod._cols(tr, True)
    res = sm.OLS(tr.log_gen_per_mw.to_numpy(), X).fit(cov_type="cluster", cov_kwds={"groups": tr.plant_id.to_numpy()})
    resid_known = tr.log_gen_per_mw.to_numpy() - res.fittedvalues.to_numpy()
    vc = variance_components(resid_known, tr.plant_id.to_numpy())
    yr = [res.params.get(f"year={y}", 0.0) for y in mod.years]
    vc["s2_year_effects"] = float(np.var(yr, ddof=1))
    tab = pd.DataFrame({"coef": res.params, "se_cluster_plant": res.bse, "p_value": res.pvalues})
    return res, tab, vc, int((~keep).sum()), len(tr)


# ====================================================================== bias tables
def bias_tables(preds: pd.DataFrame) -> dict:
    p = preds[(preds.scheme == "plant_kfold5") & (preds.model == "S1")].copy()
    p["size_bin"] = pd.cut(p.plant_capacity_mw, SIZE_BINS[0], labels=SIZE_BINS[1], right=False).astype(str)
    out = {}
    for col in ["zone_pooled", "size_bin", "vintage_bin"]:
        rows = {}
        for k, g in p.groupby(col):
            e = g.pred_mean - g.gen_per_mw
            rows[k] = {"plants": int(g.plant_id.nunique()), "rows": int(len(g)),
                       "bias_pct": round(float(e.sum() / g.gen_per_mw.sum() * 100), 2),
                       "mape_pct": round(float((e.abs() / g.gen_per_mw).mean() * 100), 2),
                       "coverage80_empirical": round(float(((g.gen_per_mw >= g.pi80_lo) & (g.gen_per_mw <= g.pi80_hi)).mean()), 3),
                       "low_support": bool(g.plant_id.nunique() < 10)}
        out[col] = rows
    return out


def plant_mean_diagnostic(preds: pd.DataFrame, sample: pd.DataFrame) -> dict:
    """Error of a plant's multi-year mean output (what a lifetime cash flow depends on), k-fold S0 vs S1."""
    res = {}
    for m in MODELS:
        p = preds[(preds.scheme == "plant_kfold5") & (preds.model == m)]
        g = p.groupby("plant_id").agg(actual=("gen_per_mw", "mean"), pred=("pred_mean", "mean"), n=("year", "size"))
        g = g[g.n >= 3]
        e = (g.pred / g.actual - 1) * 100
        res[m] = {"plants_ge3_years": int(len(g)), "mape_pct": round(float(e.abs().mean()), 2),
                  "median_ape_pct": round(float(e.abs().median()), 2), "p90_ape_pct": round(float(e.abs().quantile(.9)), 2),
                  "bias_pct": round(float((g.pred.sum() / g.actual.sum() - 1) * 100), 2)}
    return res


def summarize(diag: pd.DataFrame, preds: pd.DataFrame) -> dict:
    out = {}
    for (sc, m), d in diag.groupby(["scheme", "model"]):
        p = preds[(preds.scheme == sc) & (preds.model == m)]
        g, e = p.gen_per_mw, p.pred_mean - p.gen_per_mw
        rec = {"splits": int(len(d)), "test_rows": int(len(p)), "test_plants": int(p.plant_id.nunique()),
               "mae_mwh_per_mw": float(e.abs().mean()), "rmse_mwh_per_mw": float(np.sqrt((e ** 2).mean())),
               "mae_cf_pts": float((e.abs() / p.hours_in_year).mean() * 100),
               "rmse_cf_pts": float(np.sqrt(((e / p.hours_in_year) ** 2).mean()) * 100),
               "bias_pct": float(e.sum() / g.sum() * 100), "mape_pct": float((e.abs() / g).mean() * 100),
               # split-row-weighted mean of each split's own out-of-sample R2 (train-mean benchmark)
               "r2_oos_log": float(np.average(d.r2_oos_log_vs_train_mean, weights=d.rows)),
               "r2_oos_level": float(np.average(d.r2_oos_level_vs_train_mean, weights=d.rows))}
        for lv in LEVELS:
            k = int(lv * 100)
            for pre, lab in [("pi", "empirical"), ("gpi", "gaussian")]:
                inside = (g >= p[f"{pre}{k}_lo"]) & (g <= p[f"{pre}{k}_hi"])
                rec[f"coverage{k}_{lab}"] = float(inside.mean())
                rec[f"below{k}_{lab}"] = float((g < p[f"{pre}{k}_lo"]).mean())
                rec[f"width{k}_{lab}_cf_pts"] = float(((p[f"{pre}{k}_hi"] - p[f"{pre}{k}_lo"]) / p.hours_in_year).median() * 100)
                rec[f"width{k}_{lab}_mwh_per_mw"] = float((p[f"{pre}{k}_hi"] - p[f"{pre}{k}_lo"]).median())
        if "vintage_mapped" in p:
            rec["rows_vintage_mapped"] = int(p.vintage_mapped.fillna(False).astype(bool).sum())
        if "zone_unseen" in p:
            rec["rows_zone_unseen"] = int(p.zone_unseen.astype(bool).sum())
        if sc == "plant_kfold5":
            ek = p.pred_mean_year_known - g
            rec["year_known_diag_mae_mwh_per_mw"] = float(ek.abs().mean())
        out[f"{sc}|{m}"] = rec
    return out


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(write: bool = True) -> dict:
    sample = pd.read_parquet(SAMPLE)
    folds = pd.read_parquet(FOLDS)
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert len(sample) == 2032 and sample.plant_id.nunique() == 333, "frozen solar sample changed"
    preds, diag, fitted = run_splits(sample, folds)
    full = {}
    for m in MODELS:
        res, tab, vc, n_scr, n_fit = full_sample_fit(sample, m)
        full[m] = {"res": res, "table": tab, "vc": vc, "screened": n_scr, "n_fit": n_fit,
                   "r2": float(res.rsquared), "r2_adj": float(res.rsquared_adj), "k": int(res.df_model + 1)}
    # unscreened variance decomposition of the target itself and of S0 residuals (persistent vs transitory)
    summ = {
        "model_version": MODEL_VERSION,
        "inputs": {"sample_sha256": _sha(SAMPLE), "folds_sha256": _sha(FOLDS),
                   "sample_content_sha256_manifest": man["outputs"]["solar_estimation_sample_v1.parquet"]["content_sha256"],
                   "code_sha256": _sha(Path(__file__))},
        "full_sample": {m: {"r2": v["r2"], "r2_adj": v["r2_adj"], "n_fit": v["n_fit"], "screened_rows": v["screened"],
                            "n_params": v["k"], "variance_components": v["vc"]} for m, v in full.items()},
        "raw_target_variance_components": variance_components(
            (sample.log_gen_per_mw - sample.groupby("year").log_gen_per_mw.transform("mean")).to_numpy(),
            sample.plant_id.to_numpy()),
        "by_scheme": summarize(diag, preds),
        "bias_kfold_S1": bias_tables(preds),
        "plant_mean_kfold": plant_mean_diagnostic(preds, sample),
    }
    coef = {m: v["table"].round(5).reset_index().rename(columns={"index": "term"}).to_dict("records") for m, v in full.items()}
    summ["coefficients"] = coef
    if write:
        preds.to_parquet(OUT / "solar_s1_predictions_v1.parquet", index=False)
        diag.to_parquet(OUT / "solar_s1_fold_diagnostics_v1.parquet", index=False)
        with open(OUT / "solar_s1_models_v1.pkl", "wb") as fh:
            pickle.dump({"full_sample": {m: {"params": v["res"].params, "cov_cluster": v["res"].cov_params(),
                                             "vc": v["vc"]} for m, v in full.items()},
                         "per_split": fitted}, fh)
        summ["outputs_sha256"] = {n: _sha(OUT / n) for n in ["solar_s1_predictions_v1.parquet",
                                                             "solar_s1_fold_diagnostics_v1.parquet"]}
        (OUT / "solar_s1_metrics_v1.json").write_text(json.dumps(summ, indent=1, default=float), encoding="utf-8")
    return {"preds": preds, "diag": diag, "summary": summ, "full": full}


if __name__ == "__main__":
    r = run()
    s = r["summary"]
    for m, v in s["full_sample"].items():
        print(f"{m}: R2={v['r2']:.3f} adjR2={v['r2_adj']:.3f} n={v['n_fit']} params={v['n_params']} vc={v['variance_components']}")
    for k, v in s["by_scheme"].items():
        print(f"{k:38s} rows={v['test_rows']:5d} R2oos_log={v['r2_oos_log']:.3f} MAE={v['mae_mwh_per_mw']:.1f} "
              f"MAEcf={v['mae_cf_pts']:.2f} bias={v['bias_pct']:+.2f}% cov80={v['coverage80_empirical']:.3f} "
              f"cov90={v['coverage90_empirical']:.3f} w80cf={v['width80_empirical_cf_pts']:.2f}")
    sys.exit(0)

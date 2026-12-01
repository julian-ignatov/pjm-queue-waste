"""Layer 3, step 4: estimated energy-market revenue prototype (zonal RT LMP) and annual-vs-monthly test.

Research only. NOT actual revenue. Do not publish outputs: PJM Data Miner terms bar non-member
republication; raw and row-level LMP files stay in data/raw/pjm_lmp/ (git-ignored) and outputs/ (git-ignored).

Needs PJM_API_KEY (free Data Miner 2 registration) in the environment. Non-member limit 6 calls/min is
respected (12 s between calls). Feed: rt_hrl_lmps filtered to pnode type ZONE. Whether the API serves
pre-2-year history from this feed or only via the historic archive is UNVERIFIED; the fetch logs the
date range actually returned.

  python 04_energy_revenue_prototype.py fetch 2019 2025   # zonal hourly RT LMP -> data/raw/pjm_lmp/
  python 04_energy_revenue_prototype.py build             # monthly/annual zone prices + revenue prototype

Definitions (kept as separate columns):
  lmp_annual_avg[z,y]   simple mean of hourly zonal RT LMP over the year
  lmp_month_avg[z,y,m]  simple mean of hourly zonal RT LMP in the month
  rev_monthly[p,y]      sum_m gen[p,y,m] * lmp_month_avg[z,y,m]   ("estimated energy-market revenue")
  rev_annual_approx     gen[p,y] * lmp_annual_avg[z,y]
  rev_per_mw_yr         rev_monthly / nameplate MW
"""

import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "outputs"
RAW = Path(os.environ.get("PJM_LMP_DIR", ROOT / "data" / "raw" / "pjm_lmp"))
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
API = "https://api.pjm.com/api/v1/rt_hrl_lmps"
FIELDS = "datetime_beginning_ept,pnode_id,pnode_name,type,zone,total_lmp_rt"


def fetch(y0, y1):
    import requests
    env = ROOT / ".env"  # git-ignored (.env*)
    if env.exists() and not os.environ.get("PJM_API_KEY"):
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("PJM_API_KEY="):
                os.environ["PJM_API_KEY"] = line.split("=", 1)[1].strip().strip('"')
    key = os.environ.get("PJM_API_KEY")
    if not key:
        sys.exit("PJM_API_KEY not set. Register (free) at PJM Data Miner 2 / API portal and put the key in .env.")
    RAW.mkdir(parents=True, exist_ok=True)
    for y in range(y0, y1 + 1):
        for mo in range(1, 13):
            f = RAW / f"rt_hrl_lmps_zone_{y}_{mo:02d}.csv"
            if f.exists():
                continue
            end = (pd.Timestamp(y, mo, 1) + pd.offsets.MonthEnd(0)).strftime("%m/%d/%Y")
            params = {"rowCount": 50000, "startRow": 1, "type": "ZONE", "fields": FIELDS,
                      "datetime_beginning_ept": f"{mo:02d}/01/{y} 00:00to{end} 23:59", "format": "csv"}
            r = requests.get(API, params=params, headers={"Ocp-Apim-Subscription-Key": key}, timeout=120)
            r.raise_for_status()
            f.write_text(r.text, encoding="utf-8")
            print(f"{y}-{mo:02d}: {len(r.text.splitlines())-1} rows")
            time.sleep(12)  # non-member limit: 6 calls / minute


def build():
    files = sorted(RAW.glob("rt_hrl_lmps_zone_*.csv"))
    if not files:
        sys.exit(f"No LMP files in {RAW}. Run the fetch step first.")
    lmp = pd.concat((pd.read_csv(f) for f in files), ignore_index=True)
    lmp["ts"] = pd.to_datetime(lmp.datetime_beginning_ept)
    lmp["zone"] = lmp.pnode_name.str.upper().str.strip()
    lmp["year"], lmp["m"] = lmp.ts.dt.year, lmp.ts.dt.month
    mon = lmp.groupby(["zone", "year", "m"]).total_lmp_rt.agg(["mean", "size"]).reset_index()
    ann = lmp.groupby(["zone", "year"]).total_lmp_rt.mean().rename("lmp_annual_avg").reset_index()
    mon.to_parquet(OUT / "lmp_zone_month.parquet", index=False)  # git-ignored; never commit

    p = pd.read_parquet(OUT / "panel_plant_tech_year.parquet")
    z = pd.read_parquet(OUT / "zone_assignment.parquet")[["plant_id", "tech", "pjm_zone", "zone_class"]]
    g = pd.read_parquet(OUT / "eia_gen923_monthly.parquet")
    p = p.merge(z, on=["plant_id", "tech"], how="left").merge(g[["plant_id", "tech", "year"] + MONTHS],
                                                             on=["plant_id", "tech", "year"], how="left")
    # validation subset: auto-assigned zone, full year, all 12 months reported, >= 5 MW
    v = p[p.zone_class.str.startswith("auto") & ~p.partial_year & p.gen_status.eq("ok") & (p.nameplate_mw >= 5)
          & p.year.isin(sorted(ann.year.unique()))].copy()
    joined_zones = set(v.pjm_zone) & set(mon.zone)
    print(f"zones in subset: {sorted(set(v.pjm_zone))}; matched to LMP zones: {sorted(joined_zones)}")
    pm = mon.pivot_table(index=["zone", "year"], columns="m", values="mean")
    pm.columns = MONTHS
    v = v.merge(pm.add_prefix("lmp_").reset_index().rename(columns={"zone": "pjm_zone"}), on=["pjm_zone", "year"], how="inner")
    v = v.merge(ann.rename(columns={"zone": "pjm_zone"}), on=["pjm_zone", "year"], how="left")
    gm = v[MONTHS].to_numpy()
    pr = v[["lmp_" + m for m in MONTHS]].to_numpy()
    v["est_energy_rev_monthly"] = np.nansum(gm * pr, axis=1)
    v["est_energy_rev_annual_approx"] = v.net_gen_mwh * v.lmp_annual_avg
    v["gen_weighted_price"] = v.est_energy_rev_monthly / v.net_gen_mwh
    v["est_energy_rev_per_mw_yr"] = v.est_energy_rev_monthly / v.nameplate_mw
    v["pct_err_annual_vs_monthly"] = v.est_energy_rev_annual_approx / v.est_energy_rev_monthly - 1
    cols = ["plant_id", "tech", "year", "pjm_zone", "nameplate_mw", "net_gen_mwh", "lmp_annual_avg",
            "gen_weighted_price", "est_energy_rev_monthly", "est_energy_rev_annual_approx",
            "est_energy_rev_per_mw_yr", "pct_err_annual_vs_monthly"]
    v[cols].to_parquet(OUT / "energy_revenue_prototype.parquet", index=False)  # git-ignored; never commit
    lines = []
    # Annual EIA-923 respondents ('A') have EIA-imputed monthly values; only M (all years) and AM (2023+)
    # carry reported months. The annual-vs-monthly test is reported on observed-monthly rows.
    v["monthly_observed"] = v.freq.isin(["M", "AM"])
    v = v[v.monthly_observed]
    for t, d in v.groupby("tech"):
        e = d.pct_err_annual_vs_monthly
        diff = d.est_energy_rev_annual_approx - d.est_energy_rev_monthly
        lines += [f"== {t}: plant-years={len(d)} plants={d.plant_id.nunique()} years={d.year.min()}-{d.year.max()}",
                  f"   rev/MW-yr quantiles: {d.est_energy_rev_per_mw_yr.quantile([.05,.25,.5,.75,.95]).round(0).tolist()}",
                  f"   capture ratio (gen-wtd / annual avg): median {(d.gen_weighted_price/d.lmp_annual_avg).median():.3f}",
                  f"   annual-minus-monthly $: mean {diff.mean():,.0f} median {diff.median():,.0f}",
                  f"   pct error: mean {e.mean():.2%} median {e.median():.2%} p5 {e.quantile(.05):.2%} p95 {e.quantile(.95):.2%} "
                  f"share |err|>5%: {(e.abs()>0.05).mean():.1%}",
                  f"   by year mean pct err: {d.groupby('year').pct_err_annual_vs_monthly.mean().round(3).to_dict()}"]
    txt = "\n".join(lines)
    print(txt)
    (OUT / "04_revenue_summary.txt").write_text(txt, encoding="utf-8")  # git-ignored (PJM-derived)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "fetch":
        fetch(int(sys.argv[2]), int(sys.argv[3]))
    else:
        build()

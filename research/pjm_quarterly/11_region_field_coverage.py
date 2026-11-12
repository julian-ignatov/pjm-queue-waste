"""Field-coverage audit across LBNL regions + queue-position drift check (PJM)."""
import sys, pickle, numpy as np, pandas as pd
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.lbnl import load_lbnl
pd.set_option("display.width", 250)
L = load_lbnl(lbnl_xlsx())
for c in ["q_date", "ia_date", "wd_date", "on_date", "prop_date"]: L[c] = pd.to_datetime(L[c], errors="coerce")
g = L.groupby("region")
A = pd.DataFrame({
    "n": g.size(),
    "q_date": g.q_date.apply(lambda s: s.notna().mean()),
    "ia_date | IA executed": L[L.IA_phase_clean == "IA Executed"].groupby("region").ia_date.apply(lambda s: s.notna().mean()),
    "ia_date | operational": L[L.q_status == "operational"].groupby("region").ia_date.apply(lambda s: s.notna().mean()),
    "wd_date | withdrawn": L[L.q_status == "withdrawn"].groupby("region").wd_date.apply(lambda s: s.notna().mean()),
    "on_date | operational": L[L.q_status == "operational"].groupby("region").on_date.apply(lambda s: s.notna().mean()),
    "service known": g.service.apply(lambda s: s.isin(["NRIS", "ERIS"]).mean() if s.notna().any() else 0),
    "cluster filled": g.cluster.apply(lambda s: s.notna().mean()),
    "poi_name": g.poi_name.apply(lambda s: s.notna().mean()),
    "IA_phase known": g.IA_phase_clean.apply(lambda s: (s.notna() & ~s.astype(str).str.contains("unknown", case=False)).mean()),
    "mw_2 | hybrid": L[L.type_clean.astype(str).str.contains(r"\+")].groupby("region").mw_2.apply(lambda s: pd.to_numeric(s, errors="coerce").notna().mean()),
})
print(A.round(2).to_string())
print("\nservice values by region (top):")
print(L.groupby("region").service.apply(lambda s: s.astype(str).value_counts().head(3).to_dict()).to_string())

# queue position drift in PJM: how 'ahead' changes over a project's life (simulator freezes it)
V = pickle.load(open(OUT / "variants10.pkl", "rb")); P = V[("redated", "observed")]["panel"]
S = P[P.stage == "studies"]
f = S.groupby("project_key").head(1).set_index("project_key")[["n_ahead", "mw_ahead", "q_year"]]
for lag in [4, 8, 12]:
    l = S[S.age_state == 1 + lag].set_index("project_key")[["n_ahead", "mw_ahead"]]
    j = f.join(l, rsuffix="_later", how="inner")
    r = (j.mw_ahead_later / j.mw_ahead.replace(0, np.nan))
    print(f"after {lag:2d} quarters in studies: median ratio of MW ahead later/at entry {r.median():.2f} (p25 {r.quantile(.25):.2f}, p75 {r.quantile(.75):.2f}), n={len(j)}")

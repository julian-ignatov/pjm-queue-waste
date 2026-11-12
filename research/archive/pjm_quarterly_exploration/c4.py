import sys,pickle,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
exec(open("c2_product.py").read().split("# ---------- representative")[0].split("V = pickle.load")[0])
R=pd.DataFrame(pickle.load(open('c2_res.pkl','rb'))).T; R.index.names=['project','env','wd','variant']
PL=["redated/observed","redated/lag","redated/mid","base/observed","base/lag","base/mid"]
cur='post-transition ex-deadline'
print("plausible band (observed/lag/mid x 2 legacy): processing delay to IA within 5y (q) and ratio P(IA 3y) current/baseline")
for name in R.index.get_level_values(0).unique():
    g=lambda e,w,c: pd.to_numeric(R.xs((name,e,w),level=['project','env','wd'])[c])
    d=(g(cur,'off','proc RMST to IA 5y')-g('baseline 2015-19','off','proc RMST to IA 5y'))
    r=g(cur,'on','P(IA) 3y')/g('baseline 2015-19','on','P(IA) 3y')
    print(f"{name:22s} delay {d['redated/lag']:.1f}q [{d[PL].min():.1f}-{d[PL].max():.1f}] bounds [{d.min():.1f}-{d.max():.1f}] | ratio {r['redated/lag']:.2f} [{r[PL].min():.2f}-{r[PL].max():.2f}] bounds [{r.min():.2f}-{r.max():.2f}]")
# queue-position freeze sensitivity (central variant)
V=pickle.load(open("variants10.pkl","rb")); v=V[("redated","lag")]
sh={e:env_shifts(v["fits"],v["panel"],e) for e in ["baseline 2015-19",cur]}
prof=dict(type_clean="Solar",service="NRIS",q_year=2020,mw=20.0,mw_ahead=106559.0,n_ahead=978,stage="studies",quarters_in_stage=17)
for f in [1.0,0.83,0.58]:
    p=dict(prof,mw_ahead=prof["mw_ahead"]*f,n_ahead=int(prof["n_ahead"]*f))
    for e in sh:
        s=simulate.simulate(pd.DataFrame([p]),40,fits=v["fits"],shifts=sh[e])
        print(f"position x{f:.2f} {e:28s} P(IA 3y) {s.p_ia.cumsum().iloc[11]:.3f} P(wd 3y) {s.p_withdraw.cumsum().iloc[11]:.3f}")

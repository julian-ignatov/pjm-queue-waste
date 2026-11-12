import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.build_panel import region_rows, attach_ia, panel_from_ia, sanity_checks
from pjmq import final_model, simulate
from pjmq.final_model import anchor_shift
from pjmq.features import make_X
from statsmodels.discrete.discrete_model import MNLogit
import statsmodels.api as sm
pd.set_option("display.width",220)
c=pickle.load(open("cache.pkl","rb"))
reg0=attach_ia(region_rows(c["pjm"]),"repaired")
reg0["q_date"]=pd.to_datetime(reg0.q_date)
for col in ["wd_date","on_date","ia_date_used"]: reg0[col]=pd.to_datetime(reg0[col])
pre=reg0.q_id.str.extract(r'^([A-Z]+\d?)-')[0]; num=pd.to_numeric(reg0.q_id.str.extract(r'-(\d+)')[0],errors="coerce")
leg=(reg0.q_date.dt.year==2025)&pre.isin(["AG2","AH1"])
print("legacy flagged:",leg.sum())
def redate(r):
    r=r.copy()
    for i in r.index[leg]:
        cand=r[(pre==pre[i])&~leg&r.q_date.dt.year.between(2019,2022)]
        j=(num[cand.index]-num[i]).abs().idxmin(); r.at[i,"q_date"]=cand.at[j,"q_date"]
    r.loc[leg,"q_year"]=r.loc[leg,"q_date"].dt.year
    return r
def impute_ia(r,how):
    r=r.copy(); ex=(r.IA_phase_clean=="IA Executed")&r.ia_date_used.isna()
    q=lambda d: d.dt.to_period("Q")
    exit_d=np.where(r.q_status=="withdrawn",r.wd_date,np.where(r.q_status=="operational",r.on_date,pd.NaT)); exit_d=pd.to_datetime(pd.Series(exit_d,index=r.index))
    dated=r[r.ia_date_used.notna()]
    if how=="lag":
        cod=dated[dated.q_status=="operational"]; lag_c=(cod.on_date-cod.ia_date_used).dt.days.groupby(cod.type_clean).median()
        wdn=dated[(dated.q_status=="withdrawn")&(dated.wd_date>dated.ia_date_used)]; lag_w=(wdn.wd_date-wdn.ia_date_used).dt.days.median()
        sig=(dated.ia_date_used-dated.q_date).dt.days.median()
        days=np.where(r.q_status=="operational",-r.type_clean.map(lag_c).fillna(lag_c.median()),np.where(r.q_status=="withdrawn",-lag_w,np.nan))
        est=np.where(np.isnan(days), r.q_date+pd.to_timedelta(sig,"D"), exit_d+pd.to_timedelta(np.nan_to_num(days),"D"))
        est=pd.to_datetime(pd.Series(est,index=r.index))
    else:  # midpoint between entry and exit (or 2025-12-31)
        end=exit_d.fillna(pd.Timestamp("2025-12-31")); est=r.q_date+(end-r.q_date)/2
    # keep strictly inside (entry quarter, exit quarter); otherwise leave missing
    est=est.where(q(est)>=q(r.q_date)); est=est.where(exit_d.isna()|(q(est)<q(exit_d)))
    est=est.where(q(est)<=pd.Period("2025Q4","Q"))
    fill=ex&est.notna(); r.loc[fill,"ia_date_used"]=est[fill]; r.loc[fill,"ia_source"]="imputed"
    print(f"  imputed IA ({how}):",int(fill.sum()),"of",int(ex.sum()))
    return r
V={"V0 baseline":reg0,"V1 legacy re-dated":redate(reg0),"V1b legacy dropped":reg0[~leg]}
V["V2 re-dated + IA imputed (lag)"]=impute_ia(V["V1 legacy re-dated"],"lag")
V["V3 re-dated + IA imputed (midpoint)"]=impute_ia(V["V1 legacy re-dated"],"mid")
out={}
for name,r in V.items():
    panel,projects=panel_from_ia(r); ok=sanity_checks(panel,projects).all()
    panel["cal_q"]=panel["cal_q"].astype(str)
    out[name]=(panel,projects); print(name,"rows",len(panel),"sanity",ok, panel.outcome_label.value_counts().to_dict())
pickle.dump(out,open("variants.pkl","wb"))

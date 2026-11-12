"""10 panel variants: legacy {baseline, redated} x IA {observed, lag, mid, early, late}. Retrospective only."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.build_panel import region_rows, attach_ia, panel_from_ia, sanity_checks
from pjmq import final_model
from pjmq.fitting import intercept_shift, linear_predictor
from pjmq.model import STAGES, outcome_index
c=pickle.load(open(OUT / "cache.pkl","rb"))
reg0=attach_ia(region_rows(c["pjm"]),"repaired")
reg0["q_date"]=pd.to_datetime(reg0.q_date)
for col in ["wd_date","on_date","ia_date_used"]: reg0[col]=pd.to_datetime(reg0[col])
pre=reg0.q_id.str.extract(r'^([A-Z]+\d?)-')[0]; num=pd.to_numeric(reg0.q_id.str.extract(r'-(\d+)')[0],errors="coerce")
leg=(reg0.q_date.dt.year==2025)&pre.isin(["AG2","AH1"])
def redate(r):
    r=r.copy()
    for i in r.index[leg]:
        cand=r[(pre==pre[i])&~leg&r.q_date.dt.year.between(2019,2022)]
        j=(num[cand.index]-num[i]).abs().idxmin(); r.at[i,"q_date"]=cand.at[j,"q_date"]
    r.loc[leg,"q_year"]=r.loc[leg,"q_date"].dt.year
    return r
def impute(r,how):
    if how=="observed": return r, 0
    r=r.copy(); ex=(r.IA_phase_clean=="IA Executed")&r.ia_date_used.isna()
    Q=lambda d: d.dt.to_period("Q")
    exit_d=pd.to_datetime(pd.Series(np.where(r.q_status=="withdrawn",r.wd_date,np.where(r.q_status=="operational",r.on_date,pd.NaT)),index=r.index))
    end=exit_d.fillna(pd.Timestamp("2025-12-31"))
    dated=r[r.ia_date_used.notna()]
    sig=(dated.ia_date_used-dated.q_date).dt.days
    if how=="lag":
        cod=dated[dated.q_status=="operational"]; lag_c=(cod.on_date-cod.ia_date_used).dt.days.groupby(cod.type_clean).median()
        wdn=dated[(dated.q_status=="withdrawn")&(dated.wd_date>dated.ia_date_used)]; lag_w=(wdn.wd_date-wdn.ia_date_used).dt.days.median()
        back=np.where(r.q_status=="operational",r.type_clean.map(lag_c).fillna(lag_c.median()),lag_w)
        est=pd.Series(np.where(exit_d.isna(), r.q_date+pd.to_timedelta(sig.median(),"D"), exit_d-pd.to_timedelta(back,"D")),index=r.index)
    elif how=="mid": est=r.q_date+(end-r.q_date)/2
    elif how=="early": est=r.q_date+pd.to_timedelta(sig.quantile(0.10),"D")      # 10th pct of observed entry->IA
    elif how=="late": est=end-pd.to_timedelta(92,"D")                             # one quarter before exit / data end
    est=pd.to_datetime(est)
    est=est.where(Q(est)>=Q(r.q_date)); est=est.where(exit_d.isna()|(Q(est)<Q(exit_d))); est=est.where(Q(est)<=pd.Period("2025Q4","Q"))
    if how=="early":  # if early bound is at/after exit, fall back to entry quarter
        alt=r.q_date.where(exit_d.isna()|(Q(r.q_date)<Q(exit_d))); est=est.fillna(alt.where(ex))
    if how=="late":
        alt=(exit_d-pd.to_timedelta(1,"D")).where(Q(exit_d-pd.to_timedelta(1,"D"))>=Q(r.q_date)); est=est.fillna(alt.where(ex))
    fill=ex&est.notna(); r.loc[fill,"ia_date_used"]=est[fill]; r.loc[fill,"ia_source"]="imputed"
    return r, int(fill.sum())
def quarterly_shifts(fit,P,stage):
    out={}
    for q,rows in P[P.stage==stage].groupby("cal_q"):
        if q<"2015Q1": continue
        d,cl=intercept_shift(linear_predictor(fit,rows),outcome_index(rows,stage).to_numpy()); out[q]=(d,cl)
    return out
V={}
for lname,base in [("base",reg0),("redated",redate(reg0))]:
    for how in ["observed","lag","mid","early","late"]:
        r,n=impute(base,how); P,pr=panel_from_ia(r); assert sanity_checks(P,pr).all()
        P["cal_q"]=P["cal_q"].astype(str)
        fits=final_model.fit_final(P)
        qs={st:quarterly_shifts(f,P,st) for st,f in fits.items()}
        V[(lname,how)]=dict(panel=P,projects=pr,fits=fits,qshifts=qs,n_imputed=n)
        print(lname,how,"imputed",n,"rows",len(P),"IA events",(P.outcome==2).sum(),flush=True)
pickle.dump(V,open(OUT / "variants10.pkl","wb"))

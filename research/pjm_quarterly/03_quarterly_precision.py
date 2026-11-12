import sys,pickle,time,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge
from pjmq import final_model
c=pickle.load(open(OUT / "cache.pkl","rb")); j=c["pjm"].copy()
V=pickle.load(open(OUT / "variants10.pkl","rb")); P=V[("base","observed")]["panel"]; pr=V[("base","observed")]["projects"]
t=time.time(); f=fit_stage_ridge(P,"studies",("2005Q1","2016Q4"),lam=final_model.LAM); print("fit secs",round(time.time()-t,1))
# date precision
for col in ["q_date","wd_date","on_date","ia_date"]:
    d=pd.to_datetime(j[col],errors="coerce").dropna()
    print(f"{col:8s} n={len(d):5d} day1 {(d.dt.day==1).mean():.2f} month-end {d.dt.is_month_end.mean():.2f} Dec31 {((d.dt.month==12)&(d.dt.day==31)).mean():.2f} Jan1 {((d.dt.month==1)&(d.dt.day==1)).mean():.2f}")
patch=pd.read_csv(HERE.parents[1] / "data" / "pjm_ia_patch.csv"); print("FERC patch rows",len(patch), patch.ia_date_precision.value_counts().to_dict())
# events per month vs quarter, 2011-2025
k=pr[pr.drop_reason.isna()]
ev={"withdraw":pd.to_datetime(k.exit_date[k.final_event=="withdrawn"]),"COD":pd.to_datetime(k.exit_date[k.final_event=="cod"]),"IA":k.ia_q_panel.dropna().map(lambda p:p.start_time)}
for n,s in ev.items():
    s=s[(s>="2011-01-01")&(s<"2026-01-01")]
    m=s.dt.to_period("M").value_counts().reindex(pd.period_range("2011-01","2025-12",freq="M"),fill_value=0)
    q=s.dt.to_period("Q").value_counts().reindex(pd.period_range("2011Q1","2025Q4",freq="Q"),fill_value=0)
    print(f"{n:8s} per month: median {m.median():.0f}, zero months {(m==0).mean():.2f} | per quarter: median {q.median():.0f}, zero quarters {(q==0).mean():.2f}")
# per-project transition frequency: median quarters between state changes
S=P.copy(); print("project-quarters",len(S),"transitions",(S.outcome>0).sum(),"=> one event per",round(len(S)/(S.outcome>0).sum(),1),"project-quarters")

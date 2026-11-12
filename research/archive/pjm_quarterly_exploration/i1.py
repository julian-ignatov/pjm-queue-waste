import pickle,pandas as pd,numpy as np
pd.set_option("display.width",200)
c=pickle.load(open("cache.pkl","rb")); j=c["pjm"].copy(); pr=c["projects"]
j["pre"]=j.q_id.astype(str).str.extract(r'^([A-Z]+\d?)-')[0]; j["num"]=pd.to_numeric(j.q_id.astype(str).str.extract(r'-(\d+)')[0],errors="coerce")
j["q_date"]=pd.to_datetime(j.q_date)
for p in ["AF1","AF2","AG1","AG2","AH1","AH2","AI1","AI2","AJ1"]:
    g=j[j.pre==p]
    if len(g): print(p,len(g),"q_date range by year:",g.q_date.dt.year.value_counts().sort_index().to_dict(),"cluster:",g.cluster.astype(str).value_counts().head(3).to_dict())
L=j[j.q_date.dt.year==2025]
print("legacy status:",L.q_status.value_counts().to_dict(),"phase:",L.IA_phase_clean.value_counts().to_dict(), "ia_date present:",L.ia_date.notna().sum(),"wd_date:",L.wd_date.notna().sum())
print("legacy q_date months:",L.q_date.dt.to_period("M").value_counts().to_dict())
# nearest neighbour gap check within AG2
g=j[(j.pre=="AG2")].sort_values("num"); print(g[["num","q_date"]].assign(y=g.q_date.dt.year).groupby(pd.cut(g.num,[0,50,100,200,400,700,1000])).y.agg(lambda s:s.value_counts().to_dict()))
g=j[(j.pre=="AH1")].sort_values("num"); print(g.assign(y=g.q_date.dt.year).groupby(pd.cut(g.num,[0,50,100,200,400,700,1000])).y.agg(lambda s:s.value_counts().to_dict()))
k=pr[pr.drop_reason.isna()]
cs=k[(k.final_event=="cod")&k.ia_q_panel.isna()]
print("COD without panel IA:",len(cs), "IA_phase:",cs.IA_phase_clean.value_counts().to_dict(),"entry yr:",cs.q_year.describe()[["min","50%","max"]].to_dict())
print(" of which ia_date existed but dropped (same q as exit / outside window):", cs.ia_same_q_as_exit.sum(), cs.ia_outside_window.sum())
ux=k[(k.IA_phase_clean=="IA Executed")&k.ia_q_panel.isna()]
print("IA Executed but no panel IA:",len(ux),"by final_event:",ux.final_event.value_counts().to_dict())
d=k[k.ia_q_panel.notna()&(k.final_event=="cod")]; lag=d.end_q.map(lambda p:p.ordinal)-d.ia_q_panel.map(lambda p:p.ordinal)
print("dated IA->COD lag quarters by tech median:", d.assign(l=lag).groupby("type_clean").l.median().to_dict(), "overall", lag.median())

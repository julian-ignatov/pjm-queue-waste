import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import final_model, simulate
from pjmq.final_model import anchor_shift
from pjmq.features import make_X
from statsmodels.discrete.discrete_model import MNLogit
import statsmodels.api as sm
pd.set_option("display.width",250); pd.set_option("display.max_columns",30)
V=pickle.load(open("variants.pkl","rb"))
KEYQ=["2021","2022Q3","2023Q1","2023Q3","2024Q1","2024Q4","2025Q1","2025Q4"]
fe_rows=[]; coh_rows=[]; anc_rows=[]; sim_rows=[]; misc=[]
for name,(P,pr) in V.items():
    S=P[(P.stage=="studies")&(P.cal_year>=2011)].copy()
    X=make_X(S); X=X.drop(columns=[c for c in X.columns if c.startswith("cohort")]+["svc_unknown","log1p_gw_ahead","count_ahead_100"]); X["entry_yr_c"]=(S.q_year-2015)/5
    X["pos_share"]=S.mw_ahead.values/P.groupby("cal_q").mw.sum().reindex(S.cal_q).values
    per=pd.Series(np.where(S.cal_year<2022,S.cal_year.astype(str),S.cal_q),index=S.index).replace({str(y):"ref" for y in range(2015,2020)})
    D=pd.get_dummies(per,dtype=float).drop(columns="ref")
    Xm=sm.add_constant(pd.concat([X,D],axis=1).astype(float))
    r=MNLogit(S.outcome.values,Xm).fit(method="newton",maxiter=200,disp=0,cov_type="cluster",cov_kwds={"groups":pd.factorize(S.project_key)[0]})
    row={"variant":name}
    for k in KEYQ:
        for i,o in [(0,"wd"),(1,"ia")]:
            b,s=r.params.loc[k,i],r.bse.loc[k,i]; row[f"{o}:{k}"]=f"{np.exp(b):.2f}"
    for v,i,o in [("pos_share",1,"ia"),("log_mw_100",1,"ia"),("tech_Storage",1,"ia"),("tech_Gas/fossil",0,"wd")]:
        row[f"{o}:{v}"]=f"{np.exp(r.params.loc[v,i]):.2f}"
    fe_rows.append(row)
    # cohort cumulative (studies stage)
    S2=P[P.stage=="studies"].copy(); S2["coh"]=pd.cut(S2.q_year,[2010,2013,2016,2019,2021,2023],labels=["2011-13","2014-16","2017-19","2020-21","2022-23"])
    for coh,g in S2.groupby("coh",observed=True):
        h=g.groupby("age_state").outcome.agg(n="size",wd=lambda s:(s==1).sum(),ia=lambda s:(s==2).sum(),cod=lambda s:(s==3).sum())
        surv=1; ci=cw=0; o={}
        for t in range(1,21):
            if t not in h.index or h.loc[t,"n"]<30: break
            x=h.loc[t]; ci+=surv*x.ia/x.n; cw+=surv*x.wd/x.n; surv*=1-(x.wd+x.ia+x.cod)/x.n
            if t in (12,20): o[t]=f"IA {ci:.2f} / wd {cw:.2f} / still {surv:.2f}"
        coh_rows.append({"variant":name,"cohort":coh,"n":g.project_key.nunique(),"@12q":o.get(12),"@20q":o.get(20)})
    # IA->COD within 8q by IA year
    I=P[P.stage=="ia"].copy(); I["iay"]=I.groupby("project_key").cal_year.transform("min")
    for lab,g in I.groupby(pd.cut(I.iay,[2010,2014,2018,2021,2025]),observed=True):
        h=g.groupby("age_state").outcome.agg(n="size",wd=lambda s:(s==1).sum(),cod=lambda s:(s==3).sum()); surv=1; cc=0
        for t in range(1,9):
            if t not in h.index: break
            x=h.loc[t]; cc+=surv*x.cod/x.n; surv*=1-(x.wd+x.cod)/x.n
        misc.append({"variant":name,"IA year":str(lab),"n":g.project_key.nunique(),"COD within 8q":round(cc,3)})
    # ridge refit, anchors, simulator
    fits=final_model.fit_final(P)
    for y in [2019,2021,2022,2023,2024,2025]:
        d,_=anchor_shift(fits["studies"],P,"studies",y,y); anc_rows.append({"variant":name,"year":y,"wd":round(d[0],2),"ia":round(d[1],2),"cod":round(d[2],2)})
    prof=pd.DataFrame([dict(type_clean="Solar",service="NRIS",q_year=2019,mw=100,mw_ahead=80000,n_ahead=600,stage="studies",quarters_in_stage=1)])
    for lab,sh in [("2015-19",{st:anchor_shift(f,P,st,2015,2019)[0] for st,f in fits.items()}),("today=2025",{st:anchor_shift(f,P,st,2025,2025)[0] for st,f in fits.items()})]:
        s=simulate.simulate(prof,40,fits=fits,shifts=sh); t=np.arange(1,41)
        sim_rows.append({"variant":name,"pace":lab,"P(IA)":round(s.p_ia.sum(),2),"E[q to IA|IA]":round((t*s.p_ia).sum()/s.p_ia.sum(),1),"P(COD)":round(s.p_cod.sum(),2),"P(wd)":round(s.p_withdraw.sum(),2),"E[q in queue]":round(s.p_waiting.sum(),1)})
    print("done",name,flush=True)
print("\n== period-FE odds ratios, studies stage (ref 2015-19)"); print(pd.DataFrame(fe_rows).set_index("variant").T.to_string())
print("\n== cohort cumulative, studies stage"); print(pd.DataFrame(coh_rows).to_string(index=False))
print("\n== IA->COD"); print(pd.DataFrame(misc).pivot(index="IA year",columns="variant",values="COD within 8q").to_string())
print("\n== ridge anchor shifts, studies"); print(pd.DataFrame(anc_rows).pivot(index="year",columns="variant",values=["wd","ia"]).to_string())
print("\n== simulator, new 100MW NRIS solar"); print(pd.DataFrame(sim_rows).to_string(index=False))

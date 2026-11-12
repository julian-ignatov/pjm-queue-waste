import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.features import make_X
from statsmodels.discrete.discrete_model import MNLogit
import statsmodels.api as sm
pd.set_option("display.width",200)
c=pickle.load(open("cache.pkl","rb")); P=c["panel"]; pr=c["projects"]
# F5 check
k=pr[pr.drop_reason.isna()]
r25=k[k.q_year==2025]; print("PJM kept projects q_year 2025:",len(r25), r25.q_id.astype(str).str.extract(r'^([A-Z]+\d?)')[0].value_counts().head(5).to_dict(), "cluster:",r25.get("cluster",pd.Series()).value_counts().head(3).to_dict())
print("panel rows from q_year 2025 projects:", (P.q_year==2025).sum(), " q_year 2024:",(k.q_year==2024).sum(), " 2023:",(k.q_year==2023).sum())
S=P[(P.stage=="studies")&(P.cal_year>=2011)&(P.q_year<2025)].copy()
X=make_X(S); X=X.drop(columns=[c for c in X.columns if c.startswith("cohort")]+["svc_unknown","log1p_gw_ahead","count_ahead_100"]); X["entry_yr_c"]=(S.q_year-2015)/5
# queue position: share of region at-risk MW that is ahead
tot=S.groupby("cal_q").mw.transform("sum"); S["pos_share"]=S.mw_ahead/P.groupby("cal_q").mw.sum().reindex(S.cal_q).values
X["pos_share"]=S.pos_share
y=S.outcome.values; g=pd.factorize(S.project_key)[0]
def fit(Xm):
    Xm=sm.add_constant(Xm.astype(float)); return MNLogit(y,Xm).fit(method="newton",maxiter=200,disp=0,cov_type="cluster",cov_kwds={"groups":g})
def show(r,names):
    pr_=r.params; se=r.bse
    print(pd.DataFrame({o:[f"{np.exp(pr_.loc[n,i]):.2f} [{np.exp(pr_.loc[n,i]-1.96*se.loc[n,i]):.2f},{np.exp(pr_.loc[n,i]+1.96*se.loc[n,i]):.2f}]" for n in names] for i,o in enumerate(["withdraw","ia","cod"])},index=names).to_string())
# period FE: years 2011-2021 (ref 2015-2019 pooled), quarters 2022Q1-2025Q4
per=np.where(S.cal_year<2022, S.cal_year.astype(str), S.cal_q)
per=pd.Series(per,index=S.index).replace({str(y):"ref_2015_19" for y in range(2015,2020)})
D=pd.get_dummies(per,dtype=float).drop(columns="ref_2015_19")
r=fit(pd.concat([X,D],axis=1)); print("### period FE (ref 2015-19), LL",round(r.llf,1))
show(r,[c for c in D.columns if c>="2020"])
show(r,["pos_share","log_mw_100","svc_ERIS","entry_yr_c","age_13-20","age_21+","tech_Storage","tech_Gas/fossil"])

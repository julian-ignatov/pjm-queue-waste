import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.features import make_X
from statsmodels.discrete.discrete_model import MNLogit
import statsmodels.api as sm
pd.set_option("display.width",200)
c=pickle.load(open("cache.pkl","rb")); P=c["panel"]
S=P[(P.stage=="studies")&(P.cal_year>=2008)].copy()
X=make_X(S); X=X.drop(columns=[c for c in X.columns if c.startswith("cohort")]+["svc_unknown"]); X["entry_yr_c"]=(S.q_year-2015)/5
y=S.outcome.map({0:0,1:1,2:2,3:3})
q=pd.PeriodIndex(S.cal_q,freq="Q")
S["regime"]=np.select([q<pd.Period("2020Q1","Q"),q<pd.Period("2023Q3","Q")],["R0_pre2020","R1_2020_23Q2"],"R2_transition")
# total regional queue GW at risk (time-series congestion)
tot=P.groupby("cal_q").mw.sum()/1000; S["log_tot_gw"]=np.log(S.cal_q.map(tot))
def fit(Xm,label):
    Xm=sm.add_constant(Xm.astype(float))
    r=MNLogit(y.values,Xm).fit(method="newton",maxiter=100,disp=0,cov_type="cluster",cov_kwds={"groups":pd.factorize(S.project_key)[0]})
    print(f"\n### {label}: LL {r.llf:.1f} AIC {r.aic:.1f}")
    return r
def show(r,names):
    pr=r.params; se=r.bse
    out=pd.DataFrame({f"{o}":[f"{np.exp(pr.loc[n,i]):.2f} ({pr.loc[n,i]/se.loc[n,i]:+.1f})" for n in names] for i,o in zip(range(pr.shape[1]),["withdraw","ia","cod"])},index=names)
    print(out.to_string())
base=X
r0=fit(base,"base (no time)")
yr=pd.get_dummies(S.cal_year,prefix="yr",drop_first=True,dtype=float)
r1=fit(pd.concat([base,yr],axis=1),"base + year FE")
show(r1,[c for c in yr.columns if int(c[3:])>=2018])
reg=pd.get_dummies(S.regime,drop_first=True,dtype=float)
r2=fit(pd.concat([base,reg],axis=1),"base + 3 regimes")
show(r2,list(reg.columns)+["log1p_gw_ahead","count_ahead_100","log_mw_100"])
r3=fit(pd.concat([base,reg,S[["log_tot_gw"]]],axis=1),"base + regimes + total queue GW")
show(r3,["log_tot_gw","log1p_gw_ahead"])
r4=fit(pd.concat([base,yr],axis=1).drop(columns=["log1p_gw_ahead","count_ahead_100"]),"year FE, no position vars")
print("LR position vars given year FE:", round(2*(r1.llf-r4.llf),1),"df",2*3)
# placebo: move transition date
for d in ["2022Q3","2023Q1","2023Q3","2024Q1","2024Q3"]:
    rr=np.where(q<pd.Period("2020Q1","Q"),"a",np.where(q<pd.Period(d,"Q"),"b","c"))
    Xd=pd.concat([base,pd.get_dummies(pd.Series(rr,index=S.index),drop_first=True,dtype=float)],axis=1)
    Xd=sm.add_constant(Xd.astype(float)); rp=MNLogit(y.values,Xd).fit(method="newton",maxiter=100,disp=0)
    print("break",d,"AIC",round(rp.aic,1))
# interactions with transition regime
S["post"]=(S.regime=="R2_transition").astype(float)
inter=pd.DataFrame({f"post_x_{k}":S.post*X[k] for k in ["tech_Storage","tech_Wind","tech_Hybrid","tech_Gas/fossil","log_mw_100","svc_ERIS","age_13-20","age_21+"]})
r5=fit(pd.concat([base,reg,inter],axis=1),"regimes + post x traits")
show(r5,list(inter.columns))

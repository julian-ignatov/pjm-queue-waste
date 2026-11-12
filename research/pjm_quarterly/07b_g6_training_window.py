import sys,pickle,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge, linear_predictor
from pjmq import final_model
V=pickle.load(open(OUT / "variants10.pkl","rb"))
prof=dict(type_clean="Solar",service="NRIS",q_year=2020,mw=20.0,mw_ahead=106559.0,n_ahead=978,age_state=17)
r0=pd.DataFrame([prof]); r1=pd.DataFrame([dict(prof,mw_ahead=prof["mw_ahead"]*0.58,n_ahead=int(978*0.58))])
P=V[("base","observed")]["panel"]
print("IA events per 100 studies rows by training era (observed):",P[P.stage=="studies"].assign(e=pd.cut(P.cal_year,[2004,2010,2015,2020])).groupby("e",observed=True).outcome.apply(lambda s:round((s==2).mean()*100,2)).to_dict())
for key in [("base","observed"),("base","lag")]:
    P=V[key]["panel"]
    for per in [("2005Q1","2020Q4"),("2011Q1","2020Q4"),("2013Q1","2020Q4")]:
        f=fit_stage_ridge(P,"studies",per,lam=final_model.LAM)
        o=np.exp(linear_predictor(f,r1)[0]-linear_predictor(f,r0)[0])
        print("/".join(key),per,"IA OR (ahead x0.58)",round(o[1],2),"withdraw OR",round(o[0],2))

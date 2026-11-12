import sys, pickle, numpy as np, pandas as pd
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.final_model import anchor_shift
pd.set_option("display.width",200); pd.set_option("display.max_rows",200)
c=pickle.load(open("cache.pkl","rb")); P=c["panel"]; pr=c["projects"]; fits=c["fits"]
P["y"]=P.cal_year
print("== hazard per 100 project-quarters by year, stage")
for st in ["studies","ia"]:
    t=P[P.stage==st].groupby("y").agg(n=("outcome","size"),wd=("outcome",lambda s:(s==1).mean()*100),ia=("outcome",lambda s:(s==2).mean()*100),cod=("outcome",lambda s:(s==3).mean()*100),med_age=("age_state","median"),gw_ahead=("mw_ahead",lambda s:s.median()/1000))
    print(st); print(t[t.index>=2008].round(2).to_string())
print("== quarterly withdrawals 2021-2025 by stage")
q=P[(P.cal_year>=2021)].groupby(["cal_q","stage"]).outcome.apply(lambda s:(s==1).sum()).unstack()
q["ia_signed_studies"]=P[(P.cal_year>=2021)&(P.stage=="studies")].groupby("cal_q").outcome.apply(lambda s:(s==2).sum())
q["cod"]=P[(P.cal_year>=2021)].groupby("cal_q").outcome.apply(lambda s:(s==3).sum())
q["at_risk"]=P[(P.cal_year>=2021)].groupby("cal_q").size()
print(q.to_string())
print("== year shifts (anchor on that year alone) vs trained intercept")
rows=[]
for st,f in fits.items():
    names={"studies":["withdraw","ia","cod"],"ia":["withdraw","cod"]}[st]
    for y in range(2006,2026):
        d,cl=anchor_shift(f,P,st,y,y)
        rows.append(dict(stage=st,year=y,**{n:round(v,2) for n,v in zip(names,d)},clip=cl))
print(pd.DataFrame(rows).to_string(index=False))

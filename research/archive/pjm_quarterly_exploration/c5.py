import sys,pickle,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
from pjmq.fitting import intercept_shift, linear_predictor
from pjmq.model import outcome_index
DL={"2024Q4","2025Q1"}
def rows(P,st,e):
    S=P[P.stage==st]
    return S[S.cal_year.between(2015,2019)] if e=="base" else S[(S.cal_q>="2023Q3")&~S.cal_q.isin(DL)]
def shifts(f,P,e): return {st:intercept_shift(linear_predictor(ff,r:=rows(P,st,e)),outcome_index(r,st).to_numpy())[0] for st,ff in f.items()}
V=pickle.load(open("variants10.pkl","rb"))
prof=dict(type_clean="Solar",service="NRIS",q_year=2020,mw=20.0,mw_ahead=106559.0,n_ahead=978,stage="studies",quarters_in_stage=17)
for key in [("redated","observed"),("redated","lag")]:
    v=V[key]; sh={e:shifts(v["fits"],v["panel"],e) for e in ["base","cur"]}
    for f in [1.0,0.83,0.58]:
        p=dict(prof,mw_ahead=prof["mw_ahead"]*f,n_ahead=int(prof["n_ahead"]*f))
        out=[]
        for e in sh:
            s=simulate.simulate(pd.DataFrame([p]),40,fits=v["fits"],shifts=sh[e])
            out.append(f"{e}: P(IA 3y) {s.p_ia.cumsum().iloc[11]:.3f} P(wd 3y) {s.p_withdraw.cumsum().iloc[11]:.3f}")
        print("/".join(key), f"position x{f:.2f} |", " | ".join(out))

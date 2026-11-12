import sys, pickle, numpy as np, pandas as pd
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
from pjmq.final_model import anchor_shift
c=pickle.load(open("cache.pkl","rb")); P=c["panel"]; fits=c["fits"]
def sh(y0,y1): return {st:anchor_shift(f,P,st,y0,y1)[0] for st,f in fits.items()}
regs={"2015-19":sh(2015,2019),"2020-21":sh(2020,2021),"2022-23":sh(2022,2023),"2024-25":sh(2024,2025)}
prof=pd.DataFrame([dict(type_clean=t,service="NRIS",q_year=2019,mw=100,mw_ahead=80000,n_ahead=600,stage="studies",quarters_in_stage=1) for t in ["Solar","Battery","Gas","Wind"]])
H=60; tq=np.arange(1,H+1)
print("Withdrawal suppressed (odds x1e-6): 'processing' time to IA and to COD")
for name,s in regs.items():
    sim=simulate.simulate(prof,H,fits=fits,shifts=s,withdraw_odds_mult=np.full(H,1e-6))
    out=[]
    for i,t in enumerate(prof.type_clean):
        g=sim.iloc[i*H:(i+1)*H]; cia=g.p_ia.cumsum(); ccod=g.p_cod.cumsum()
        med=lambda cc: int(tq[np.argmax(cc.values>=0.5)]) if cc.iloc[-1]>=0.5 else None
        out.append(f"{t}: P(IA by 20q)={cia.iloc[19]:.2f} medIA={med(cia)}q P(COD by 20q)={ccod.iloc[19]:.2f} RMST-to-COD(60q)={(1-ccod).sum():.1f}q")
    print(name," | ".join(out))

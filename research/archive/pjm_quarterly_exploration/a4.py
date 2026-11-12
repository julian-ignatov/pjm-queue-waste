import sys, pickle, numpy as np, pandas as pd
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
from pjmq.final_model import anchor_shift
pd.set_option("display.width",200)
c=pickle.load(open("cache.pkl","rb")); P=c["panel"]; pr=c["projects"]; fits=c["fits"]
# 1. Empirical cumulative incidence of first event out of studies, by entry cohort (Aalen-Johansen, discrete)
S=P[P.stage=="studies"].copy()
S["coh"]=pd.cut(S.q_year,[2010,2013,2016,2019,2021,2023],labels=["2011-13","2014-16","2017-19","2020-21","2022-23"])
rows=[]
for coh,g in S.groupby("coh",observed=True):
    h=g.groupby("age_state").outcome.agg(n="size",wd=lambda s:(s==1).sum(),ia=lambda s:(s==2).sum(),cod=lambda s:(s==3).sum())
    surv=1.0; cif={"wd":0,"ia":0,"cod":0}; out={}
    for t in range(1,41):
        if t not in h.index or h.loc[t,"n"]<30: break
        r=h.loc[t]
        for k in cif: cif[k]+=surv*r[k]/r.n
        surv*=1-(r.wd+r.ia+r.cod)/r.n
        if t in (8,12,20,28): out[t]=(round(cif["ia"],3),round(cif["wd"],3),round(cif["cod"],3),round(surv,3))
    rows.append((coh,g.project_key.nunique(),out))
print("== studies stage, cumulative (IA, withdraw, COD-without-IA, still in studies) by quarters since entry")
for coh,n,o in rows: print(coh,n,o)
# 2. Observed quarters from entry to IA among signers, by entry cohort; IA->COD by IA year
k=pr[pr.drop_reason.isna()&pr.ia_q_panel.notna()].copy()
k["q_to_ia"]=(k.ia_q_panel.map(lambda p:p.ordinal)-k.entry_q.map(lambda p:p.ordinal))
print("\n== quarters entry->IA among signers (right-censored cohorts look fast)")
print(k.groupby(pd.cut(k.q_year,[2005,2010,2013,2016,2019,2022])).q_to_ia.describe()[["count","25%","50%","75%"]].to_string())
I=P[P.stage=="ia"].copy(); I["iay"]=I.groupby("project_key").cal_year.transform("min")
print("\n== IA stage cumulative COD/withdraw by quarters since IA, by IA year")
for lab,g in I.groupby(pd.cut(I.iay,[2010,2014,2018,2021,2025]),observed=True):
    h=g.groupby("age_state").outcome.agg(n="size",wd=lambda s:(s==1).sum(),cod=lambda s:(s==3).sum())
    surv=1; cc=cw=0; o={}
    for t in range(1,41):
        if t not in h.index or h.loc[t,"n"]<30: break
        r=h.loc[t]; cc+=surv*r.cod/r.n; cw+=surv*r.wd/r.n; surv*=1-(r.wd+r.cod)/r.n
        if t in (4,8,12,20): o[t]=(round(cc,3),round(cw,3))
    print(lab,g.project_key.nunique(),o)
# 3. Simulator regime counterfactual: same profiles, different anchoring regimes
def shifts(y0,y1): return {st:anchor_shift(f,P,st,y0,y1)[0] for st,f in fits.items()}
regs={"trained (no anchor)":simulate.zero_shifts(),"2015-19":shifts(2015,2019),"2022-23":shifts(2022,2023),"2024-25":shifts(2024,2025)}
prof=pd.DataFrame([dict(type_clean=t,service="NRIS",q_year=2019,mw=mw,mw_ahead=80000,n_ahead=600,stage="studies",quarters_in_stage=1) for t in ["Solar","Battery","Gas","Wind"] for mw in [100]])
H=40; tq=np.arange(1,H+1)
print("\n== simulated new 100MW NRIS project (2016-20 cohort), 40q horizon")
for name,sh in regs.items():
    sim=simulate.simulate(prof,H,fits=fits,shifts=sh)
    for i,t in enumerate(prof.type_clean):
        s=sim.iloc[i*H:(i+1)*H]
        pia=s.p_ia.sum(); pcod=s.p_cod.sum(); pwd=s.p_withdraw.sum()
        print(f"{name:20s} {t:8s} P(IA)={pia:.2f} E[q to IA|IA]={(tq*s.p_ia).sum()/max(pia,1e-9):5.1f} P(COD)={pcod:.2f} E[q to COD|COD]={(tq*s.p_cod).sum()/max(pcod,1e-9):5.1f} P(wd)={pwd:.2f} E[q in queue,trunc]={s.p_waiting.sum():5.1f} P(waiting@40)={s.p_waiting.iloc[-1]:.2f}")
print("sim columns:",list(sim.columns))

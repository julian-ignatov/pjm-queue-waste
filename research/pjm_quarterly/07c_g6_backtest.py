import sys,pickle,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge, linear_predictor, intercept_shift
from pjmq.model import outcome_index, STAGES
from pjmq import final_model, simulate
V=pickle.load(open(OUT / "variants10.pkl","rb")); P0=V[("base","observed")]["panel"]
active=simulate.active_after(P0,"2025Q4"); prof=simulate.profiles_from_rows(active)
for per in [("2005Q1","2020Q4"),("2011Q1","2020Q4")]:
    fits={s:fit_stage_ridge(P0,s,per,lam=final_model.LAM) for s in STAGES}
    pred,act=final_model.ia_ratio(fits,P0)
    sh={st:intercept_shift(linear_predictor(f,r:=P0[(P0.stage==st)&(P0.cal_year==2025)]),outcome_index(r,st).to_numpy())[0] for st,f in fits.items()}
    g=simulate.simulate(prof,8,fits=fits,shifts=sh)[["p_ia","p_withdraw","p_cod"]].sum()
    print(per,f"one-step IAs 2022-24 pred {pred:.0f} vs actual {act:.0f} ({pred/act:.2f}x) | next 8q: IA {g.p_ia:.0f} wd {g.p_withdraw:.0f} COD {g.p_cod:.0f}")

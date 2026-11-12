"""Leakage-safe historical prediction snapshots for the quarterly engine.
For each origin O (Q4 of each year): fit the production ridge spec on rows with cal_q <= O only,
take projects active after O, simulate forward with the production simulator (unchanged), and
record predictions + realized outcomes. Scratch only."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq.fitting import fit_stage_ridge, intercept_shift, linear_predictor
from pjmq.model import STAGES, outcome_index
from pjmq.features import tech_group
from pjmq import final_model, simulate

V = pickle.load(open(OUT / "variants10.pkl", "rb"))
END = pd.Period("2025Q4", freq="Q")
ORIGINS = [pd.Period(f"{y}Q4", freq="Q") for y in range(2011, 2025)]
ABNORMAL = {"2024Q4", "2025Q1"}
HS = [4, 8, 12, 20]
RUNS = [(("base", "observed"), "2005Q1"), (("base", "observed"), "2011Q1"),
        (("base", "lag"), "2005Q1"), (("base", "mid"), "2005Q1"), (("redated", "observed"), "2005Q1")]


def shift_on(fits, P, rows_by_stage):
    out = {}
    for st, f in fits.items():
        r = rows_by_stage[st]
        y = outcome_index(r, st).to_numpy()
        # an outcome with zero events -> clipped shift; acceptable (it is a real zero)
        out[st] = intercept_shift(linear_predictor(f, r), y)[0]
    return out


def env_shifts(fits, P, O):
    q = P.cal_q
    envs = {}
    yr = O.year
    envs["A production anchor"] = shift_on(fits, P, {st: P[(P.stage == st) & (P.cal_year == yr)] for st in fits})
    lo = str(O - 7)
    envs["B recent, abnormal excluded"] = shift_on(fits, P, {st: P[(P.stage == st) & (q >= lo) & (q <= str(O)) & ~q.isin(ABNORMAL)] for st in fits})
    envs["Cz trained intercepts"] = {st: np.zeros(len(STAGES[st]["names"]) - 1) for st in fits}
    if O >= pd.Period("2019Q4", freq="Q"):
        envs["C baseline 2015-19"] = shift_on(fits, P, {st: P[(P.stage == st) & P.cal_year.between(2015, 2019)] for st in fits})
    return envs


def truth(active, pr, O):
    p = pr.set_index("project_key").loc[active.project_key]
    exit_q = p.end_q.where(p.final_event != "censored")
    ia_q = p.ia_q_panel
    o = O.ordinal
    t = pd.DataFrame(index=active.index)
    eq = exit_q.map(lambda x: x.ordinal if pd.notna(x) else np.nan).to_numpy(float)
    iq = ia_q.map(lambda x: x.ordinal if pd.notna(x) else np.nan).to_numpy(float)
    t["exit_rel"] = eq - o; t["ia_rel"] = iq - o
    t["final"] = p.final_event.to_numpy()
    return t


rows = []
for (vkey, tstart) in RUNS:
    v = V[vkey]; P = v["panel"]; pr = v["projects"]
    for O in ORIGINS:
        H = min(20, END.ordinal - O.ordinal)
        if H < 4: continue
        fits = {st: fit_stage_ridge(P, st, (tstart, str(O)), lam=final_model.LAM) for st in STAGES}
        act = simulate.active_after(P, str(O)).reset_index(drop=True)
        prof = simulate.profiles_from_rows(act)
        prof_neutral = prof.copy()
        prof_neutral["mw_ahead"] = prof.mw_ahead.median(); prof_neutral["n_ahead"] = int(prof.n_ahead.median())
        tr = truth(act, pr, O)
        envs = env_shifts(fits, P, O)
        for ename, sh in envs.items():
            for pos, pf in [("position as-is", prof), ("position neutral", prof_neutral)]:
                if pos == "position neutral" and ename not in ("B recent, abnormal excluded", "A production anchor"): continue
                sim = simulate.simulate(pf, H, fits=fits, shifts=sh)
                n = len(pf)
                W = {c: sim[c].to_numpy().reshape(n, H) for c in ["p_withdraw", "p_ia", "p_cod", "p_waiting", "p_withdraw_studies", "p_withdraw_ia"]}
                cum = {c: np.cumsum(W[c], axis=1) for c in W if c != "p_waiting"}
                rec = pd.DataFrame({"variant": "/".join(vkey), "train_start": tstart, "origin": str(O), "env": ename, "pos": pos,
                                    "H": H, "project_key": act.project_key, "stage": act.stage.to_numpy(),
                                    "age": act.age_state.to_numpy(), "tech": tech_group(act.type_clean).to_numpy(),
                                    "mw": act.mw.to_numpy()})
                for h in HS:
                    if h > H: continue
                    rec[f"pw{h}"] = cum["p_withdraw"][:, h - 1]; rec[f"pi{h}"] = cum["p_ia"][:, h - 1]; rec[f"pc{h}"] = cum["p_cod"][:, h - 1]
                    rec[f"pu{h}"] = W["p_waiting"][:, h - 1]
                    rec[f"pwbi{h}"] = cum["p_withdraw_studies"][:, h - 1]; rec[f"pwai{h}"] = cum["p_withdraw_ia"][:, h - 1]
                # conditional IA timing p10/p90 within available horizon
                ci = cum["p_ia"]; tot = ci[:, -1]
                for q, lab in [(0.1, "ia_p10"), (0.9, "ia_p90")]:
                    rec[lab] = np.where(tot > 1e-4, np.argmax(ci >= q * tot[:, None], axis=1) + 1, np.nan)
                cc = cum["p_cod"]; totc = cc[:, -1]
                for q, lab in [(0.1, "cod_p10"), (0.9, "cod_p90")]:
                    rec[lab] = np.where(totc > 1e-4, np.argmax(cc >= q * totc[:, None], axis=1) + 1, np.nan)
                rec = pd.concat([rec, tr.reset_index(drop=True)], axis=1)
                rows.append(rec)
        print(vkey, tstart, O, "active", len(act), flush=True)
D = pd.concat(rows, ignore_index=True)
D.to_pickle(OUT / "q1_snapshots.pkl")
print("rows", len(D))

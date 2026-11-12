"""Decompose cohort delay into queue-position and regime parts (withdrawal-off processing time)."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
from pjmq.final_model import anchor_shift
pd.set_option("display.width", 250)
V = pickle.load(open("variants10.pkl", "rb"))
H = 40; OFF = np.full(H, 1e-6)
P0 = V[("redated", "observed")]["panel"]


def pos(y0, y1):
    e = P0[(P0.age_total == 1) & (P0.type_clean == "Solar") & (P0.q_year.between(y0, y1))]
    return dict(mw=float(e.mw.median()), mw_ahead=float(e.mw_ahead.median()), n_ahead=int(e.n_ahead.median()))


POS = {"2015-19 position": pos(2015, 2019), "2020-21 position": pos(2020, 2021)}
print({k: {a: round(b) for a, b in v.items()} for k, v in POS.items()})
START = pd.Period("2021Q1")


def path(v, tail):
    out = {}
    for st in ["studies", "ia"]:
        out[st] = np.vstack([v["qshifts"][st][str(START + t)][0] if str(START + t) in v["qshifts"][st] else tail[st] for t in range(H)])
    return out


rows = []
for key, v in V.items():
    base = {st: anchor_shift(f, v["panel"], st, 2015, 2019)[0] for st, f in v["fits"].items()}
    regs = {"baseline regime": base, "actual path": path(v, base)}
    r = {"variant": "/".join(key)}
    for pn, p in POS.items():
        for rn, sh in regs.items():
            prof = dict(type_clean="Solar", service="NRIS", q_year=2020, stage="studies", quarters_in_stage=1, **p)
            for mult, tag in [(OFF, "off"), (None, "on")]:
                s = simulate.simulate(pd.DataFrame([prof]), H, fits=v["fits"], shifts=sh, withdraw_odds_mult=mult)
                r[(pn, rn, tag, "rmst_ia")] = s.p_in_studies.sum()
                r[(pn, rn, tag, "pia20")] = s.p_ia.cumsum().iloc[19]
                r[(pn, rn, tag, "rem")] = s.p_waiting.sum()
    rows.append(r)
D = pd.DataFrame(rows).set_index("variant")
out = pd.DataFrame(index=D.index)
A, B = "2015-19 position", "2020-21 position"
out["total dRMST_IA (off)"] = D[(B, "actual path", "off", "rmst_ia")] - D[(A, "baseline regime", "off", "rmst_ia")]
out["position part"] = D[(B, "baseline regime", "off", "rmst_ia")] - D[(A, "baseline regime", "off", "rmst_ia")]
out["regime part"] = D[(B, "actual path", "off", "rmst_ia")] - D[(B, "baseline regime", "off", "rmst_ia")]
out["total dP(IA by 20q) (off)"] = D[(B, "actual path", "off", "pia20")] - D[(A, "baseline regime", "off", "pia20")]
out["position part P"] = D[(B, "baseline regime", "off", "pia20")] - D[(A, "baseline regime", "off", "pia20")]
out["regime part P"] = D[(B, "actual path", "off", "pia20")] - D[(B, "baseline regime", "off", "pia20")]
out["baseline P(IA by 20q) off"] = D[(A, "baseline regime", "off", "pia20")]
out["d remaining q (wd on), total"] = D[(B, "actual path", "on", "rem")] - D[(A, "baseline regime", "on", "rem")]
print(out.round(2).to_string())
print(out.agg(["min", "median", "max"]).round(2).to_string())

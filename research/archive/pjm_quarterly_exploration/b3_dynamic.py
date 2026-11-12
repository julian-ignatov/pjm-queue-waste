"""Dynamic layer: scenarios, time-to-event and incremental delay using the production simulator (unchanged)."""
import sys, pickle, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
from _paths import OUT, HERE, lbnl_xlsx  # noqa: E402,F401  (adds model/ to sys.path)
from pjmq import simulate
from pjmq.final_model import anchor_shift
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
V = pickle.load(open("variants10.pkl", "rb"))
H = 40; T = np.arange(1, H + 1); KS = [4, 8, 12, 20]
OFF = np.full(H, 1e-6)
CENTRAL = ("redated", "lag")

P0 = V[("redated", "observed")]["panel"]
ent = P0[(P0.age_total == 1) & (P0.type_clean == "Solar") & (P0.q_year.between(2020, 2021))]
REP = dict(type_clean="Solar", service="NRIS", q_year=2020, mw=float(ent.mw.median()),
           mw_ahead=float(ent.mw_ahead.median()), n_ahead=int(ent.n_ahead.median()), stage="studies", quarters_in_stage=1)
print("Representative entrant (median of 2020-21 PJM solar entrants):", {k: (round(v) if isinstance(v, float) else v) for k, v in REP.items()},
      "| n entrants", len(ent))
START = pd.Period("2021Q1")


def sh_pooled(v, y0, y1): return {st: anchor_shift(f, v["panel"], st, y0, y1)[0] for st, f in v["fits"].items()}


def path(v, tail):
    out = {}
    for st in ["studies", "ia"]:
        rows = []
        for t in range(H):
            q = str(START + t)
            rows.append(v["qshifts"][st][q][0] if q in v["qshifts"][st] else tail[st])
        out[st] = np.vstack(rows)
    return out


def metrics(sim):
    m = {}
    for o, c in [("wd", "p_withdraw"), ("ia", "p_ia"), ("cod", "p_cod")]:
        cum = sim[c].cumsum().to_numpy()
        for k in KS: m[f"P({o}) by {k}q"] = cum[k - 1]
    m["P(unresolved @40q)"] = sim.p_waiting.iloc[-1]
    m["E[remaining q, capped 40]"] = sim.p_waiting.sum()
    pia, pcod = sim.p_ia.sum(), sim.p_cod.sum()
    m["E[q to IA | IA<=40]"] = (T * sim.p_ia).sum() / pia if pia > 1e-6 else np.nan
    m["E[q to COD | COD<=40]"] = (T * sim.p_cod).sum() / pcod if pcod > 1e-6 else np.nan
    # time not yet past IA (studies-stage mass) and not yet operating, capped at 40q
    m["RMST to IA (capped 40)"] = (sim.p_in_studies).sum()
    m["RMST to COD (capped 40)"] = (1 - sim.p_cod.cumsum()).sum()
    return m


def scenarios(v, prof):
    base = sh_pooled(v, 2015, 2019); cur = sh_pooled(v, 2025, 2025)
    sc = {"S1 current anchor (2025)": (cur, None), "S2 baseline 2015-19": (base, None),
          "S3a actual path, then baseline": (path(v, base), None), "S3b actual path, then 2025": (path(v, cur), None),
          "S1-off": (cur, OFF), "S2-off": (base, OFF), "S3a-off": (path(v, base), OFF)}
    res = {}
    for name, (sh, mult) in sc.items():
        sim = simulate.simulate(pd.DataFrame([prof]), H, fits=v["fits"], shifts=sh, withdraw_odds_mult=mult)
        res[name] = metrics(sim)
    return pd.DataFrame(res)


allres = {key: scenarios(v, REP) for key, v in V.items()}
cen = allres[CENTRAL]
lo = pd.concat(allres.values()).groupby(level=0).min(); hi = pd.concat(allres.values()).groupby(level=0).max()
obs = allres[("redated", "observed")]
fmt = lambda c, l, h: f"{c:.2f} ({l:.2f}-{h:.2f})"
print("\n== SCENARIOS for representative 2021Q1 solar entrant: central [redated, lag] (min-max over 10 variants)")
out = pd.DataFrame({s: [fmt(cen.loc[r, s], lo.loc[r, s], hi.loc[r, s]) for r in cen.index] for s in cen.columns}, index=cen.index)
print(out.to_string())

print("\n== INCREMENTAL DELAY (actual path S3a minus baseline S2), per variant")
rows = []
for key, d in allres.items():
    rows.append({"variant": "/".join(key),
                 "dRMST to IA, withdrawal-off (q)": d.loc["RMST to IA (capped 40)", "S3a-off"] - d.loc["RMST to IA (capped 40)", "S2-off"],
                 "dRMST to COD, withdrawal-off (q)": d.loc["RMST to COD (capped 40)", "S3a-off"] - d.loc["RMST to COD (capped 40)", "S2-off"],
                 "dP(IA by 12q), off": d.loc["P(ia) by 12q", "S3a-off"] - d.loc["P(ia) by 12q", "S2-off"],
                 "dP(IA by 20q), off": d.loc["P(ia) by 20q", "S3a-off"] - d.loc["P(ia) by 20q", "S2-off"],
                 "dP(COD by 20q), off": d.loc["P(cod) by 20q", "S3a-off"] - d.loc["P(cod) by 20q", "S2-off"],
                 "dP(IA by 20q), with wd": d.loc["P(ia) by 20q", "S3a actual path, then baseline"] - d.loc["P(ia) by 20q", "S2 baseline 2015-19"],
                 "dP(COD by 20q), with wd": d.loc["P(cod) by 20q", "S3a actual path, then baseline"] - d.loc["P(cod) by 20q", "S2 baseline 2015-19"],
                 "dE[q to IA|IA], with wd": d.loc["E[q to IA | IA<=40]", "S3a actual path, then baseline"] - d.loc["E[q to IA | IA<=40]", "S2 baseline 2015-19"],
                 "dRemaining q, with wd": d.loc["E[remaining q, capped 40]", "S3a actual path, then baseline"] - d.loc["E[remaining q, capped 40]", "S2 baseline 2015-19"]})
D = pd.DataFrame(rows).set_index("variant").round(2)
print(D.to_string())
print("range:", D.agg(["min", "max"]).round(2).to_string())

# technology contrast for delay (central + range)
print("\n== delay by technology (withdrawal-off dRMST to IA / to COD, quarters): central (range)")
for tech, mwq in [("Solar", None), ("Battery", None), ("Gas", None), ("Wind", None)]:
    e = P0[(P0.age_total == 1) & (P0.type_clean == tech) & (P0.q_year.between(2020, 2021))]
    if len(e) < 10: continue
    prof = dict(REP, type_clean=tech, mw=float(e.mw.median()), mw_ahead=float(e.mw_ahead.median()), n_ahead=int(e.n_ahead.median()))
    vals = []
    for key, v in V.items():
        base = sh_pooled(v, 2015, 2019)
        a = metrics(simulate.simulate(pd.DataFrame([prof]), H, fits=v["fits"], shifts=path(v, base), withdraw_odds_mult=OFF))
        b = metrics(simulate.simulate(pd.DataFrame([prof]), H, fits=v["fits"], shifts=base, withdraw_odds_mult=OFF))
        vals.append((key, a["RMST to IA (capped 40)"] - b["RMST to IA (capped 40)"], a["RMST to COD (capped 40)"] - b["RMST to COD (capped 40)"],
                     a["P(ia) by 20q"] - b["P(ia) by 20q"]))
    arr = pd.DataFrame(vals, columns=["k", "ia", "cod", "pia20"]).set_index("k")
    c = arr.loc[[CENTRAL]].iloc[0]
    print(f"{tech:8s} n={len(e):4d} mw={e.mw.median():5.0f} | to IA {c.ia:+.1f} ({arr.ia.min():+.1f} to {arr.ia.max():+.1f}) | to COD {c.cod:+.1f} ({arr.cod.min():+.1f} to {arr.cod.max():+.1f}) | dP(IA by 20q) {c.pia20:+.2f} ({arr.pia20.min():+.2f} to {arr.pia20.max():+.2f})")

# representative ACTIVE projects as of 2025Q4 (forward-looking)
print("\n== ACTIVE projects at 2025Q4 (forward): central (range)")
last = P0[P0.cal_q == "2025Q4"]
picks = {"Solar in studies": last[(last.type_clean == "Solar") & (last.stage == "studies")],
         "Gas in studies": last[(last.type_clean == "Gas") & (last.stage == "studies")],
         "Battery in studies": last[(last.type_clean == "Battery") & (last.stage == "studies")],
         "Any tech, IA signed": last[last.stage == "ia"]}
for name, g in picks.items():
    prof = dict(type_clean=g.type_clean.mode()[0], service="NRIS", q_year=int(min(g.q_year.median(), 2020)), mw=float(g.mw.median()),
                mw_ahead=float(g.mw_ahead.median()), n_ahead=int(g.n_ahead.median()), stage=g.stage.iloc[0], quarters_in_stage=int(g.age_state.median()))
    res = {}
    for key, v in V.items():
        for lab, sh in [("current", sh_pooled(v, 2025, 2025)), ("baseline", sh_pooled(v, 2015, 2019))]:
            sim = simulate.simulate(pd.DataFrame([prof]), H, fits=v["fits"], shifts=sh)
            m = metrics(sim); m["next-q stay"] = sim.p_waiting.iloc[0]; m["next-q wd"] = sim.p_withdraw.iloc[0]
            m["next-q IA"] = sim.p_ia.iloc[0]; m["next-q COD"] = sim.p_cod.iloc[0]
            res[(key, lab)] = m
    R = pd.DataFrame(res)
    keep = ["next-q stay", "next-q wd", "next-q IA", "next-q COD", "P(wd) by 8q", "P(wd) by 20q", "P(ia) by 8q", "P(ia) by 20q",
            "P(cod) by 8q", "P(cod) by 20q", "P(unresolved @40q)", "E[remaining q, capped 40]"]
    print(f"\n-- {name}: n={len(g)}, profile {prof}")
    for lab in ["current", "baseline"]:
        sub = R.loc[keep, [c for c in R.columns if c[1] == lab]]
        c = sub[(CENTRAL, lab)]
        print(f"   {lab:8s} " + " | ".join(f"{k} {c[k]:.2f} ({sub.loc[k].min():.2f}-{sub.loc[k].max():.2f})" for k in keep))
pickle.dump(dict(allres=allres, REP=REP), open("b3_res.pkl", "wb"))

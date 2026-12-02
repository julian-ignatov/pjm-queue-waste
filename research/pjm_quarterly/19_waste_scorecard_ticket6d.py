"""Ticket 6d: storage-only era term (quick test, then lock).

Baseline V0 = Ticket 6c V0 (final model spec in scorecard_ticket6c.txt).
V1s  storage x (entry 2016+), every outcome, in-studies and post-IA models (ridge-penalized extra column).
V1z  V1s + storage x log(MW), in-studies model only (storage era and size coincide).
No hybrid terms.

Views, measures and guard rails as Ticket 6c (18_waste_scorecard_ticket6c.py): recent-origin, 14-origin,
leave-last-year-out (origin 2024Q4). Main measure: mean |ln(pred/obs)| over storage cells (A, B, D outputs,
pooled origins) with >= 30 events; hybrid cells must not get worse; pooled + 0.02 at most; solar / wind / gas
not worse on average, in every view.

Outputs: outputs/scorecard_ticket6d.txt, .csv
"""
import importlib
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T3 = importlib.import_module("13_waste_scorecard_ticket3")
T5 = importlib.import_module("15_waste_scorecard_ticket5")
T18 = importlib.import_module("18_waste_scorecard_ticket6c")
from pjmq.features import tech_group  # noqa: E402
from pjmq.fitting import fit_stage_ridge  # noqa: E402
from pjmq.model import stage_rows  # noqa: E402
from pjmq.simulate import TOP_AGE  # noqa: E402

T0 = time.time()
TRAIN_START, LAM = T18.TRAIN_START, T18.LAM
VIEWS = T18.VIEWS
SPECS = {"V0": ([], []), "V1s": (["sto_2016"], ["sto_2016"]), "V1z": (["sto_2016", "sto_logmw"], ["sto_2016"])}
T18.NEW_COLS.append("sto_logmw")           # zero-filled per quarter in values6c; carried by the age-term hook


def prepare(P0):
    P = T18.prepare(P0)
    P["sto_logmw"] = ((tech_group(P.type_clean) == "Storage").to_numpy() * np.log(np.maximum(P.mw.fillna(1), 1)))
    return P


_base_terms = T18._age_terms


def _age_terms(fit, profiles):
    adj = _base_terms(fit, profiles)
    if "sto_logmw" in fit["extra"]:
        x = (tech_group(profiles.type_clean) == "Storage").to_numpy() * np.log(np.maximum(profiles.mw.fillna(1).to_numpy(), 1))
        adj += x[:, None, None] * (fit["params"].loc["sto_logmw"].to_numpy() / fit["scaler"]["sto_logmw"][1])[None, None, :]
    return adj


T18._age_terms = _age_terms                 # used by T18.sim6c


def make_fit(kind):
    add_s, add_i = SPECS[kind]

    def fit(P, O, train_start):
        per = (train_start, str(O))
        rs, ri = stage_rows(P, "studies", per), stage_rows(P, "ia", per)
        ex_s = [c for c in ["tc1", "tc2"] + T3.WAVE_COLS + add_s if rs[c].nunique() > 1]
        ex_i = [c for c in add_i if ri[c].nunique() > 1]
        fits = {"studies": fit_stage_ridge(P, "studies", per, lam=LAM, extra=ex_s),
                "ia": fit_stage_ridge(P, "ia", per, lam=LAM, extra=ex_i)}
        for st, f in fits.items():
            if not f.get("converged", True):
                raise RuntimeError(f"{kind} {st} fit did not converge at {O}")
        return fits
    return fit


def run(P, pr, kind):
    res = {}
    for view, (origins, outs, auc_hs) in VIEWS.items():
        print(f"== {kind} {view} ({time.time() - T0:.0f}s)", flush=True)
        per_env = SC.collect(P, pr, origins, env_names=("long-run",), train_start=TRAIN_START,
                             fit_fn=make_fit(kind), sim_fn=T18.sim6c)
        res[view] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)
    return res


def main():
    P0, pr = SC.load_panel()
    P = prepare(P0)
    # V0 through this script's fit == Ticket 6c V0 fit (same extras)
    f_a = make_fit("V0")(P, T18.O24, TRAIN_START)
    f_b = T18.make_fit("V0")(P, T18.O24, TRAIN_START)
    assert all(np.allclose(f_a[s]["params"].to_numpy(), f_b[s]["params"].to_numpy()) for s in f_a)
    print(f"checks passed ({time.time() - T0:.0f}s)", flush=True)

    RES = {k: run(P, pr, k) for k in SPECS}
    S = pd.DataFrame({k: T18.summary(r) for k, r in RES.items()})
    keep = ["storage", "hybrid", "hybrid+storage", "solar+wind+gas", "Solar", "Wind", "Gas/fossil", "pooled (all outputs)"]
    S = S[S.index.get_level_values(1).isin(keep)]
    base = S["V0"]
    rows = []
    for k in S.columns:
        worse = lambda m: [v for v in VIEWS if S.loc[(v, m), k] > base[(v, m)] + 1e-9]  # noqa: E731
        rows.append(dict(run=k, recent_storage=S.loc[("recent", "storage"), k],
                         llyo_storage=S.loc[("leave-last-year-out", "storage"), k],
                         llyo_ok=S.loc[("leave-last-year-out", "storage"), k] <= base[("leave-last-year-out", "storage")] + 1e-9,
                         hybrid_not_worse=not worse("hybrid"),
                         pooled_guard=all(S.loc[(v, "pooled (all outputs)"), k] - base[(v, "pooled (all outputs)")] <= 0.02 + 1e-12 for v in VIEWS),
                         other_tech_guard=not worse("solar+wind+gas"),
                         fails_in=", ".join(f"{m} worse in {v}" for m in ("hybrid", "solar+wind+gas") for v in worse(m))))
    G = pd.DataFrame(rows).set_index("run")
    G["qualifies"] = ((G.index != "V0") & G.llyo_ok & G.hybrid_not_worse & G.pooled_guard & G.other_tech_guard
                      & (G.recent_storage < G.loc["V0", "recent_storage"]))
    q = G[G.qualifies]
    chosen = q.recent_storage.idxmin() if len(q) else "V0"

    L = []
    w = L.append
    w("TICKET 6d SCORECARD: storage-only era term")
    w("Baseline V0 = Ticket 6c V0. V1s = storage x entry-2016+ (all outcomes, both stages). V1z = V1s + storage x log(MW)")
    w("(in-studies only). No hybrid terms. Measure: mean |ln(pred/obs)| over cells with >= 30 events (A, B, D outputs,")
    w("pooled origins); main measure = storage cells.")
    w("")
    w("=" * 100)
    w("RUNS: mean |log ratio| per view")
    w("=" * 100)
    w(S.round(3).to_string())
    w("")
    w(G.drop(columns="fails_in").round(3).to_string())
    for k in G.index:
        if G.loc[k, "fails_in"]:
            w(f"  {k}: {G.loc[k, 'fails_in']}")
    w("")
    w("=" * 100)
    w("DECISION")
    w("=" * 100)
    if chosen != "V0":
        w(f"Adopt {chosen}: recent storage {G.loc[chosen, 'recent_storage']:.3f} vs V0 {G.loc['V0', 'recent_storage']:.3f}; "
          f"leave-last-year-out {G.loc[chosen, 'llyo_storage']:.3f} vs {G.loc['V0', 'llyo_storage']:.3f}; hybrid not worse; "
          "guard rails pass.")
    else:
        w("No run qualifies. Keep V0.")
    w("")
    w("FINAL MODEL SPEC (Ticket 7)")
    add = {"V0": ("", ""), "V1s": (" + storage x entry-2016+ term", " + storage x entry-2016+ term"),
           "V1z": (" + storage x entry-2016+ and storage x log(MW) terms", " + storage x entry-2016+ term")}[chosen]
    w(f"  in-studies : production ridge MNL (lambda {LAM}) + TC1/TC2 group terms + per-group wave-quarter dummies (fit only,")
    w(f"               0 in forecasts){add[0]}; trained {TRAIN_START}-2025Q4.")
    w(f"  post-IA    : production ridge MNL (lambda {LAM}), no wave dummies, no recalibration{add[1]}; trained {TRAIN_START}-2025Q4.")
    w("  panel      : current panel P1 (LBNL through 2025Q4 + FERC IA repair) for both stages.")
    w("  IA dates   : base_observed.")
    w("  scenario   : long-run intercepts; historical post-IA COD pace.")
    w("  output C   : observed post-IA withdrawal rates for 2021+ signers by technology (Ticket 6 C-fallback table).")
    w("")

    # warning table
    fails = []
    for view, R in RES[chosen].items():
        R = R[0]
        g = R[(R.origin == "pooled") & (R.breakdown == "tech") & R.cell.isin(["Hybrid", "Storage"])
              & R.output.str.startswith(("A_", "B_", "D_"))]
        for x in g.itertuples():
            ratio = x.pred / x.obs if x.obs > 0 else np.nan
            if T5.status(x.events, ratio) == "fail":
                fails.append(dict(tech=x.cell, output=x.output, hq=x.horizon_q, horizon=x.horizon, view=view,
                                  ratio=ratio, events=int(x.events)))
    F = pd.DataFrame(fails)
    W = (F.assign(c=F.apply(lambda x: f"{x['view']} {x['ratio']:.2f} ({x['events']})", axis=1))
         .groupby(["tech", "output", "hq", "horizon"])
         .agg(direction=("ratio", lambda r: "over-predicted" if (r > 1).all() else ("under-predicted" if (r < 1).all() else "mixed")),
              failing_views=("c", "; ".join))
         .reset_index().sort_values(["tech", "output", "hq"]).drop(columns="hq"))
    w("=" * 100)
    w(f"WARNING TABLE ({chosen}): hybrid and storage cells that fail (judged, >= 30 events) in any view")
    w("=" * 100)
    w(W.to_string(index=False))
    w("Note: B (withdrawal before IA) also fails for every technology in the recent view (deadline waves); the")
    w("hybrid/storage-specific part of B is the 14-origin gap.")
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    (OUT / "scorecard_ticket6d.txt").write_text(txt + "\n")
    parts = [RES[k][v][5].assign(run=k, view=v, panel="P1", scenario="historical", ia_variant="base_observed")
             for k in RES for v in VIEWS]
    parts.append(S.stack().rename("mean_abs_log_ratio").reset_index()
                 .rename(columns={"level_0": "view", "level_1": "measure", "level_2": "run"}).assign(breakdown="runs table"))
    parts.append(W.assign(run=chosen, view="warning table", breakdown="tech"))
    C = pd.concat(parts, ignore_index=True)
    lead = ["run", "view", "panel", "scenario", "ia_variant"]
    C = C[lead + [c for c in C.columns if c not in lead]]
    C.to_csv(OUT / "scorecard_ticket6d.csv", index=False, float_format="%.5g")
    print(txt)


if __name__ == "__main__":
    main()

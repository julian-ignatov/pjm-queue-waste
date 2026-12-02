"""Ticket 7 port check: production pjmq.model_v2 vs the Ticket 6d V1s research fit and scorecard.

1. Design columns: model_v2.prepare_panel == 19_waste_scorecard_ticket6d.prepare for every v2 column.
2. Coefficients: model_v2.fit == Ticket 6d make_fit("V1s") at origins 2024Q4 and 2025Q4 (max |diff|).
3. Scorecard: the three Ticket 6d views rerun with the production fit and the production table + exact chain
   (model withdrawal after IA, as scored in Ticket 6d); every cell's prediction compared with
   outputs/scorecard_ticket6d.csv (run V1s), and the runs-table measures compared to rounding.
4. Warning table under V1s (hybrid and storage cells, >= 30 events, failing in any view) -> outputs/warnings_v2.csv.

Outputs: outputs/ticket7_port_check.txt, outputs/warnings_v2.csv
"""
import importlib
import time

import numpy as np
import pandas as pd

from _paths import OUT  # noqa: F401  (adds model/ to sys.path)

SC = importlib.import_module("07_waste_scorecard")
T5 = importlib.import_module("15_waste_scorecard_ticket5")
T18 = importlib.import_module("18_waste_scorecard_ticket6c")
T19 = importlib.import_module("19_waste_scorecard_ticket6d")
from pjmq import model_v2 as M2  # noqa: E402

T0 = time.time()
KEYS = ["view", "output", "horizon", "breakdown", "cell", "origin"]


def prod_fit(P, O, train_start):
    return M2.fit(P, (train_start, str(O)))


def prod_sim(profiles, rows, horizon, fits, shifts, start_ord):
    assert all(np.allclose(v, 0) for v in shifts.values()), "v2 is long-run only"
    return M2.sim_interface(fits, profiles.assign(q_id=rows.q_id.to_numpy()), horizon, apply_c=False)


def warning_table(res):
    fails = []
    for view, R in res.items():
        R = R[0]
        g = R[(R.origin == "pooled") & (R.breakdown == "tech") & R.cell.isin(["Hybrid", "Storage"])
              & R.output.str.startswith(("A_", "B_", "D_"))]
        for x in g.itertuples():
            ratio = x.pred / x.obs if x.obs > 0 else np.nan
            if T5.status(x.events, ratio) == "fail":
                fails.append(dict(tech=x.cell, output=x.output, horizon_q=int(x.horizon_q), horizon=x.horizon, view=view,
                                  ratio=ratio, events=int(x.events)))
    F = pd.DataFrame(fails)
    W = (F.groupby(["tech", "output", "horizon_q", "horizon"])
         .agg(direction=("ratio", lambda r: "over-predicted" if (r > 1).all() else ("under-predicted" if (r < 1).all() else "mixed")),
              views=("view", "; ".join),
              ratios=("ratio", lambda r: "; ".join(f"{v:.2f}" for v in r)),
              events=("events", lambda r: "; ".join(str(v) for v in r)),
              ratio_min=("ratio", "min"), ratio_max=("ratio", "max"))
         .reset_index().sort_values(["tech", "output", "horizon_q"]))
    return F, W


def main():
    L = []
    w = L.append
    P0, pr = SC.load_panel()
    Pr, Pp = T19.prepare(P0), M2.prepare_panel(P0)
    cols = ["tc1", "tc2"] + M2.WAVE_COLS + [M2.ERA_COL]
    same_cols = {c: bool(np.array_equal(Pr[c].to_numpy(float), Pp[c].to_numpy(float))) for c in cols}
    w("TICKET 7 PORT CHECK: production pjmq.model_v2 vs Ticket 6d V1s (research)")
    w("")
    w(f"1. Design columns identical: {all(same_cols.values())} ({len(cols)} columns)")

    w("2. Coefficients (max |production - research| over every parameter)")
    coef_rows = []
    for O in [pd.Period("2024Q4", freq="Q"), pd.Period("2025Q4", freq="Q")]:
        fr = T19.make_fit("V1s")(Pr, O, T18.TRAIN_START)
        fp = prod_fit(Pp, O, T18.TRAIN_START)
        for st in ("studies", "ia"):
            a, b = fp[st]["params"], fr[st]["params"]
            same_cols_fit = list(a.index) == list(b.index) and fp[st]["extra"] == fr[st]["extra"]
            d = float(np.abs(a.to_numpy() - b.to_numpy()).max()) if same_cols_fit else np.nan
            coef_rows.append(dict(origin=str(O), stage=st, n=fp[st]["n"], extra=",".join(fp[st]["extra"]),
                                  same_design=same_cols_fit, max_abs_diff=d,
                                  sto_2016=" / ".join(f"{v:+.4f}" for v in a.loc[M2.ERA_COL])))
    C = pd.DataFrame(coef_rows)
    w(C.to_string(index=False))
    w("   (sto_2016 = standardized coefficient per non-stay outcome: studies withdraw / ia / cod; ia withdraw / cod)")
    print(f"coefficients done ({time.time() - T0:.0f}s)", flush=True)

    res = {}
    for view, (origins, outs, auc_hs) in T18.VIEWS.items():
        print(f"== {view} ({time.time() - T0:.0f}s)", flush=True)
        per_env = SC.collect(Pp, pr, origins, env_names=("long-run",), train_start=T18.TRAIN_START, fit_fn=prod_fit, sim_fn=prod_sim)
        res[view] = SC.score(per_env, auc_hs=auc_hs, outputs=outs)

    old = pd.read_csv(OUT / "scorecard_ticket6d.csv", low_memory=False)
    o_cells = old[(old.run == "V1s") & (old.breakdown != "runs table") & (old.view != "warning table")]
    new_cells = pd.concat([res[v][5].assign(view=v) for v in res], ignore_index=True)
    m = o_cells.merge(new_cells, on=KEYS, suffixes=("_6d", "_v2"))
    dp = (m.pred_6d - m.pred_v2).abs()
    rel = dp / m.pred_6d.abs().where(m.pred_6d.abs() > 0)
    w("")
    w(f"3. Scorecard cells: {len(m)} of {len(o_cells)} Ticket 6d V1s cells matched; "
      f"max |pred diff| {dp.max():.2e}, max relative {rel.max():.2e}; events identical: {bool((m.events_6d == m.events_v2).all())}")
    S_new = T18.summary(res)
    o_runs = old[(old.run == "V1s") & (old.breakdown == "runs table")].set_index(["view", "measure"]).mean_abs_log_ratio
    cmp = pd.DataFrame({"ticket6d_V1s": o_runs, "production_v2": S_new}).dropna()
    cmp["diff"] = cmp.production_v2 - cmp.ticket6d_V1s
    w("   Runs-table measures (mean |log ratio|):")
    w(cmp.round(4).to_string())
    w(f"   max |diff| {cmp['diff'].abs().max():.2e}; identical to 3 decimals: "
      f"{bool((cmp.production_v2.round(3) == cmp.ticket6d_V1s.round(3)).all())}")

    F, W = warning_table(res)
    W.drop(columns="horizon_q").to_csv(OUT / "warnings_v2.csv", index=False, float_format="%.4g")
    w("")
    w("4. WARNING TABLE (V1s, production fit): hybrid and storage cells failing (>= 30 events) in any view")
    w(W.drop(columns=["horizon_q", "ratio_min", "ratio_max"]).to_string(index=False))
    w(f"   -> outputs/warnings_v2.csv ({len(W)} rows)")
    w("")
    w(f"Runtime {time.time() - T0:.0f}s.")
    txt = "\n".join(L)
    (OUT / "ticket7_port_check.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()

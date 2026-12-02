"""Ticket 13d: TC1 final-DP -> signed-agreement lag (data), plugged into v2dp-B.

1. TC1 projects that passed DP3 (export view, 13a's DP rules), with ID, name, tech, MW, POI, Cycle-export status.
2. Field check: every export field that could date the agreement, its fill rate for these projects, 5 examples;
   the Serial export; LBNL / the v2q panel; and the agreement PDFs the Cycle export links to (dates read by
   ticket13d_gia_pdfs.py into ticket13d_gia_pdf_dates.csv).
3. Execution date per survivor (PDF -> FERC effective date; amendment/cancellation/errata -> the original
   agreement's date; FERC patch as fallback). If most survivors could not be dated, write tc1_gia_lookup.csv and
   stop (3b); with --lookup <file>, filled dates in that file override. Then a Kaplan-Meier table of the lag from
   DP3 (2025Q4) to execution in quarters, withdrawals before signing censored, unsigned at the export censored.
4. dp_schedule.json: the measured lag replaces ia_lag_after_final_dp (13c's block moves to
   ia_lag_after_final_dp_13c; 13b's key is untouched). v2dp-B rerun: 2024Q4 scores (13c step 1 table) and a
   2025Q4 -> 2027Q4 sanity forecast for active TC2 projects under the old 1-2q guess, the 2-4q sensitivity and the
   measured lag. The measured lag does not force survivors to sign: after the measured quarters the pre-final-DP
   IA floor applies, so the unsigned share stays in studies.

Run from the repo root:  model/.venv/bin/python out/dp/ticket13d.py [--lookup out/dp/tc1_gia_lookup.csv]
(ticket13d_gia_pdf_dates.csv must exist; see ticket13d_gia_pdfs.py.)
"""
import argparse
import importlib.util
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
T0 = time.time()
ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "out" / "dp"


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, DIR / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C13 = _load("ticket13c", "ticket13c.py")          # brings 13b, the Ticket 12 harness, the scorecard and model_v2
A13 = _load("ticket13a", "ticket13a.py")
B13, T12, SC, M2, simulate = C13.B13, C13.T12, C13.SC, C13.M2, C13.simulate
tech_group = C13.tech_group

SCHED_PATH = DIR / "dp_schedule.json"
SCHED = json.loads(SCHED_PATH.read_text())
DP3_Q = pd.Period(SCHED["cycles"]["TC1"]["DP3"]["quarter"], freq="Q")
TC2_FINAL_Q = pd.Period(SCHED["cycles"]["TC2"]["DP3"]["quarter"], freq="Q")
O1, O2 = C13.O1, C13.O2
H_FC = 8                                            # 2026Q1 .. 2027Q4
LATE_CUT = pd.Timestamp("2026-03-31")               # an amendment/cancellation dated after this is not the original
CLOSED = C13.CLOSED_QUEUES
SIGNED_STATUS = ["EP", "UC", "UC-ISP", "IS", "Pending Termination"]
# Two linked filings state no date for the original agreement; values read from the filing text (see notes).
MANUAL = {
    "AF1-238": ("2026-01-07", "requested",
                "amended WMPA (TC1): PJM submitted the executed WMPA 2026-02-06 and requested effective 2026-01-07; "
                "FERC accepted it effective 2026-04-08 (ER26-1285-000). Requested date used."),
    "AF2-299": ("2026-04-21", "upper bound",
                "linked PDF is the WMPA cancellation (effective 2026-09-21); the WMPA was accepted by letter order in "
                "ER26-1458-000 issued 2026-04-21. Execution date not stated; order date used as an upper bound."),
}


# ================================================================================================================
# 1. survivors
# ================================================================================================================
def qord(d):
    """quarter ordinal of a datetime Series (NaN for NaT)"""
    return d.dt.to_period("Q").map(lambda p: p.ordinal if pd.notna(p) else np.nan).astype(float)


def survivors(prq):
    c = A13.load_cycle()
    x = c[c.Cycle == "TC1"].copy()
    x["dp_exit"], x["pos"] = A13.tc1_position(x)
    counts = dict(tc1_gi=len(x), exposed_dp3=int((x.pos >= 3).sum()), withdrew_dp3=int((x.dp_exit == 3).sum()))
    s = x[x.pos == 4].copy()
    counts["survivors"] = len(s)
    lb = prq.assign(q=A13.norm_id(prq.q_id)).drop_duplicates("q").set_index("q")
    s["poi"] = s.q_id.map(lb.poi_name).fillna(s.Name)
    s["name"] = s["Commercial Name"].fillna(s.q_id.map(lb.project_name)).fillna(s.Name)
    s["mw"] = pd.to_numeric(s["MW Energy"], errors="coerce").fillna(pd.to_numeric(s["MW Capacity"], errors="coerce"))
    s["in_lbnl_tc1"] = s.q_id.map(lb.cycle).eq("TC1")
    s["last_updated"] = pd.to_datetime(s["Last Updated"], errors="coerce")
    asof = pd.to_datetime(c["Last Updated"], errors="coerce").max()
    # 13b's view: TC1 cluster projects active at 2024Q4 in the v2q panel (LBNL truth through 2025Q4)
    return c, s.reset_index(drop=True), counts, asof


# ================================================================================================================
# 2. field check
# ================================================================================================================
def examples(v, k=5):
    u = v.dropna().astype(str).str.strip()
    u = u[u != ""].drop_duplicates().head(k)
    return " | ".join(e if len(e) < 70 else e[:67] + "..." for e in u)


def field_check(c, s, prq, G, patch):
    ids = set(s.q_id)
    rows = []
    pat = r"(?i)date|agreement|gia|wmpa|epa|csa|report|status|updated|stage|milestone|remarks|tsr"
    raw = pd.read_excel(A13.CYCLE_XLSX, sheet_name="Data", nrows=0).columns
    for col in [k for k in raw if pd.Series([k]).str.contains(pat).iloc[0]]:
        v = s[col]
        rows.append(dict(source="PJM Cycle export", field=col, fill=v.notna().mean(), n=int(v.notna().sum()),
                         examples=examples(v)))
    q = pd.read_excel(ROOT / "data" / "pjm_live" / "PlanningQueues_1.xlsx", sheet_name="Data")
    q["q_id"] = A13.norm_id(q["Project ID"])
    qs = q[q.q_id.isin(ids)]
    for col in ["Interim/Interconnection Service/Generation Interconnection Agreement",
                "Interim/Interconnection Service/Generation Interconnection Agreement Status",
                "Wholesale Market Participation Agreement", "Construction Service Agreement Status"]:
        rows.append(dict(source="PJM Serial export", field=col, fill=0.0 if qs.empty else qs[col].notna().mean(),
                         n=int(qs[col].notna().sum()), examples=f"{len(qs)} survivor rows in the Serial export"))
    lb = prq.assign(q=A13.norm_id(prq.q_id))
    lb = lb[lb.q.isin(ids)].drop_duplicates("q")
    for col, lab in (("IA_phase_clean", "LBNL IA_phase_clean"), ("ia_date", "LBNL ia_date"),
                     ("ia_date_used", "v2q panel ia_date_used (LBNL + FERC patch)")):
        v = lb[col]
        rows.append(dict(source="LBNL / v2q panel", field=lab, fill=v.notna().sum() / len(s), n=int(v.notna().sum()),
                         examples=examples(v.astype(str).where(v.notna()))))
    pm = patch[patch.q_id.isin(ids)]
    rows.append(dict(source="data/pjm_ia_patch.csv (FERC eLibrary)", field="ia_date_filled", fill=len(pm) / len(s),
                     n=len(pm), examples=examples(pm.ia_date_filled + " " + pm.ferc_docket)))
    g = G[G.q_id.isin(ids)]
    for col in ["doc_type", "ferc_docket", "effective_date", "original_effective_date", "filed_date",
                "tendered_date", "order_issued"]:
        v = g[col].replace("", np.nan)
        rows.append(dict(source="linked agreement PDF (FERC order / filing letter)", field=col,
                         fill=v.notna().sum() / len(s), n=int(v.notna().sum()), examples=examples(v)))
    return pd.DataFrame(rows), len(qs)


# ================================================================================================================
# 3. execution dates + Kaplan-Meier
# ================================================================================================================
def exec_dates(s, G, patch, lookup=None):
    g = G.set_index("q_id")
    p = patch.set_index("q_id")
    lk = lookup.set_index("q_id") if lookup is not None else None
    out = []
    for r in s.itertuples(index=False):
        q = r.q_id
        d = dict(q_id=q, executed_date=pd.NaT, date_basis="", doc_type="", ferc_docket="", source_url="", notes="",
                 unexecuted=False)
        pdate = pd.to_datetime(p.ia_date_filled.get(q), errors="coerce") if q in p.index else pd.NaT
        d["patch_date"] = pdate
        if q in g.index:
            gr = g.loc[q]
            d["doc_type"], d["ferc_docket"], d["source_url"] = gr.doc_type, gr.ferc_docket or "", gr.pdf_url
            eff = pd.to_datetime(gr.effective_date, errors="coerce")
            orig = pd.to_datetime(gr.original_effective_date, errors="coerce")
            d["unexecuted"] = gr.doc_type == "unexecuted GIA"
            if gr.doc_type == "E&P agreement":
                d["notes"] = f"linked PDF is an Engineering & Procurement agreement (effective {gr.effective_date}), not a GIA"
            elif gr.doc_type == "errata":
                d["executed_date"], d["date_basis"] = orig, "FERC errata: corrected effective date"
            elif gr.doc_type in ("amendment", "cancellation") and eff > LATE_CUT:
                if pd.notna(orig):
                    d["executed_date"], d["date_basis"] = orig, f"original agreement's effective date (linked PDF is a {gr.doc_type})"
                elif pd.notna(pdate):
                    d["executed_date"], d["date_basis"] = pdate, f"FERC patch (linked PDF is a {gr.doc_type}, original date not stated)"
                elif q in MANUAL:
                    d["executed_date"], d["date_basis"], d["notes"] = pd.Timestamp(MANUAL[q][0]), MANUAL[q][1], MANUAL[q][2]
                else:
                    d["notes"] = f"linked PDF is a later {gr.doc_type}; original date not stated: needs lookup"
            else:
                d["executed_date"], d["date_basis"] = eff, "FERC accepted effective date"
            if d["unexecuted"]:
                d["notes"] = "GIA filed unexecuted at the developer's request; in effect from the FERC date, not signed"
        else:
            d["notes"] = "no agreement linked (EPA/GIA/WMPA status: Not Started)"
        if lk is not None and q in lk.index and str(lk.executed_date.get(q, "")).strip() not in ("", "nan"):
            d["executed_date"], d["date_basis"] = pd.Timestamp(lk.executed_date[q]), "lookup file"
            d["notes"] = str(lk.notes.get(q, "")) if str(lk.notes.get(q, "")) != "nan" else ""
        out.append(d)
    E = pd.DataFrame(out)
    E["executed_date"] = pd.to_datetime(E.executed_date)
    E["patch_date"] = pd.to_datetime(E.patch_date)
    return s.merge(E, on="q_id", how="left")


def km(S, asof, count_unexecuted=True):
    """Lag in quarters after DP3 (k=0 = DP3's quarter). At risk at k: unsigned and not withdrawn before quarter k.
    Withdrawal before signing censors in its quarter (still at risk for that quarter); unsigned at the export
    censors at the export quarter. Signed before DP3's quarter: not at risk (already holding an agreement)."""
    sign = S.executed_date.where(~S.unexecuted | count_unexecuted)
    pre = (qord(sign) < DP3_Q.ordinal).to_numpy()
    L = S[~pre].copy()
    sign = sign[~pre]
    wd = L.wd.where(L.withdrawn)
    exit_d = pd.concat([sign, wd, pd.Series(asof, index=L.index)], axis=1).min(axis=1)
    ev = np.where(sign.notna() & (sign <= exit_d), "signed", np.where(wd.notna() & (wd <= exit_d), "withdrew", "censored"))
    k_exit = (qord(exit_d) - DP3_Q.ordinal).astype(int)
    kmax = asof.to_period("Q").ordinal - DP3_Q.ordinal
    rows, surv = [], 1.0
    for k in range(kmax + 1):
        at = int((k_exit >= k).sum())
        e = int(((k_exit == k) & (ev == "signed")).sum())
        w = int(((k_exit == k) & (ev == "withdrew")).sum())
        cen = int(((k_exit == k) & (ev == "censored")).sum())
        h = e / at if at else 0.0
        surv *= 1 - h
        rows.append(dict(k=k, quarter=str(DP3_Q + k), n_at_risk=at, signed=e, withdrew_unsigned=w,
                         censored_unsigned_at_export=cen, hazard=h, share_signed_by_k=1 - surv,
                         share_unsigned=surv, partial_quarter=(k == kmax and asof < (DP3_Q + k).end_time.normalize())))
    return pd.DataFrame(rows), int(pre.sum()), L.assign(event=ev, k_exit=k_exit.to_numpy())


def lag_block(K, label):
    w = np.diff(np.r_[0.0, K.share_signed_by_k.to_numpy()])
    return {"start_lag": 0, "weights": [float(x) for x in w], "after_window": "floor",
            "share_unsigned_at_last_k": float(K.share_unsigned.iloc[-1]),
            "n_at_risk": [int(x) for x in K.n_at_risk], "signed": [int(x) for x in K.signed],
            "last_k_partial": bool(K.partial_quarter.iloc[-1]), "basis": label}


# ================================================================================================================
# 4. v2dp-B with the measured lag
# ================================================================================================================
def mods_13d(cycle, rri, O, H, rates, variant, backtest, floor, lag):
    mods = C13.mods_13c(cycle, rri, O, H, rates, "A", backtest, floor, lag)      # DP withdrawal shares only
    if mods is None or variant != "B":
        return mods
    final_q = pd.Period([e for e in SCHED["cycles"][cycle].values() if e.get("final")][0]["quarter"], freq="Q")
    start, wts = lag["start_lag"], lag["weights"]
    after = lag.get("after_window", "model")
    cum = np.cumsum([0.0] + list(wts))
    for t in range(H):
        k = (O + t + 1).ordinal - final_q.ordinal
        i = k - start
        if k < start:
            mods[t]["floor"] = floor
        elif i < len(wts):
            mods[t]["ia"] = 1.0 if cum[i] >= 1 - 1e-12 else min(1.0, wts[i] / (1 - cum[i]))
        elif after == "floor":
            mods[t]["floor"] = floor
    return mods


def chain_13d(Tj, st0, age0, H, mods):
    """As 13c's chain_13c, except a quarter with both a DP share s and a signing hazard h (lag 0: signing in the
    final DP's own quarter) gives wd = s and IA = (1 - s) h among DP survivors, the rest split stay/COD as the model."""
    TOP = C13.TOP
    S, I = np.zeros(TOP), np.zeros(TOP)
    (S if st0 == 0 else I)[min(int(age0), TOP) - 1] = 1.0
    out = {k: np.zeros(H) for k in ("ia", "wd_pre", "wd_post", "cod", "in_studies", "holding_ia")}
    for t in range(H):
        R = Tj[0].copy()
        m = mods[t] if mods else None
        if m:
            if m["floor"] is not None:
                f = np.minimum(m["floor"], R[:, 0] + R[:, 2])
                R[:, 0] += R[:, 2] - f
                R[:, 2] = f
            if m["dp"] is not None and m["ia"] is not None:
                s, h = m["dp"], m["ia"]
                rest = R[:, 0] + R[:, 3]
                g = np.where(rest > 0, (1 - s) * (1 - h) / np.where(rest > 0, rest, 1), 0.0)
                R[:, 0] *= g
                R[:, 3] *= g
                R[:, 1], R[:, 2] = s, (1 - s) * h
            elif m["dp"] is not None:
                g = (1 - m["dp"]) / (1 - R[:, 1])
                R[:, [0, 2, 3]] *= g[:, None]
                R[:, 1] = m["dp"]
            elif m["ia"] is not None:
                g = (1 - m["ia"]) / (1 - R[:, 2])
                R[:, [0, 1, 3]] *= g[:, None]
                R[:, 2] = m["ia"]
        assert np.allclose(R.sum(1), 1) and (R >= -1e-12).all()
        ia = S @ R[:, 2]
        out["ia"][t], out["wd_pre"][t] = ia, S @ R[:, 1]
        out["cod"][t] = S @ R[:, 3] + I @ Tj[1][:, 3]
        out["wd_post"][t] = I @ Tj[1][:, 1]
        s_stay, i_stay = S * R[:, 0], I * Tj[1][:, 0]
        S = np.r_[0.0, s_stay[:-1]]; S[-1] += s_stay[-1]
        I = np.r_[0.0, i_stay[:-1]]; I[-1] += i_stay[-1]
        I[0] += ia
        out["in_studies"][t], out["holding_ia"][t] = S.sum(), I.sum()
    return out


def run_13d(T, prof, cyc, rri, O, H, rates, variant, backtest, floor, lag):
    st0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    n = len(prof)
    st, cia, pre = np.empty((n, H, 5)), np.empty((n, H)), np.empty((n, H))
    for j in range(n):
        mods = mods_13d(cyc[j], rri[j], O, H, rates, variant, backtest, floor, lag) if (variant and st0[j] == 0) else None
        c = chain_13d(T[j], st0[j], age0[j], H, mods)
        st[j] = np.c_[c["in_studies"], c["holding_ia"], np.cumsum(c["wd_pre"]), np.cumsum(c["wd_post"]), np.cumsum(c["cod"])]
        cia[j] = np.cumsum(c["ia"])
        pre[j] = c["wd_pre"]
    return st, cia, pre


M1 = C13.M1 + ["v2dp_B measured lag (13d)", "v2dp_B measured, unexecuted = unsigned (13d)"]


def backtest_2024(Pq, prq, P_ship, P_lag, r13b, r24, floor, lag_m, lag_u):
    """13c step-1 table plus the measured-lag rows. 13b/13c rows are recomputed from the moved schedule keys."""
    O = O1
    act, prof, Tq, cyc, rri = C13.setup(Pq, O)
    pri = prq.set_index("project_key")
    st_real, ia_by, ex, wave, first, code = T12.realized(act, pri, O)
    H = T12.HMAX
    p_q = prof.assign(q_id=act.q_id.to_numpy())
    st0 = (prof.stage == "ia").to_numpy().astype(int)
    age0 = prof.quarters_in_stage.to_numpy(int)
    fits_s = M2.fit(M2.prepare_panel(P_ship), (SC.TRAIN_START, str(O)))
    pred = {"pjm_beta_v1": T12.v1_states(P_lag, O, prof),
            "pjm_beta_v2": T12.chain_states(M2.transition_tables(fits_s, p_q, apply_c=True), st0, age0),
            "v2q": T12.chain_states(Tq, st0, age0),
            "trailing_8q": T12.trailing_states(Pq, O, prof)[:2]}
    for v in ("A", "B"):
        s, c, _, _ = B13.run_chains(Tq, prof, cyc, rri, O, H, r13b, v, True)
        pred[f"v2dp_{v} (13b)"] = (s, c)
    L = C13.LAGS
    for lab, v, lag in (("v2dp_A (13c)", "A", L["default"]), ("v2dp_B (13c)", "B", L["default"]),
                        ("v2dp_B lag 2-4q (13c)", "B", L["lag_sensitivity"])):
        s, c, _ = C13.run_13c(Tq, prof, cyc, rri, O, H, r24, v, True, floor, lag)
        pred[lab] = (s, c)
        if v == "B":                                     # 13d chain == 13c chain when the lag starts after the DP
            s2, c2, _ = run_13d(Tq, prof, cyc, rri, O, H, r24, v, True, floor, lag)
            assert np.allclose(s, s2) and np.allclose(c, c2), lab
    for lab, lag in (("v2dp_B measured lag (13d)", lag_m), ("v2dp_B measured, unexecuted = unsigned (13d)", lag_u)):
        s, c, _ = run_13d(Tq, prof, cyc, rri, O, H, r24, "B", True, floor, lag)
        pred[lab] = (s, c)
    rec = dict(origin=str(O), H=min(H, SC.END.ordinal - O.ordinal), project_key=act.project_key.to_numpy(),
               stage=act.stage.to_numpy(), tech=tech_group(act.type_clean).to_numpy(), mw=act.mw.to_numpy(float),
               q_year=act.q_year.to_numpy(), state=st_real, ia_by=ia_by, exit_rel=ex, wave=wave, first=first, code=code,
               pred=pred)
    T12.MODELS = M1
    T12.BASE = "trailing_8q"
    CAL, LL, _ = T12.score([rec], "present", T12.default_cost_table())
    rows = []
    g = CAL[(CAL.breakdown == "pooled") & (CAL.horizon_q == 4)]
    gl = LL[(LL.breakdown == "pooled") & (LL.horizon_q == 4)]
    for m in M1:
        r = {"model": m}
        for out in ["withdraw_pre_ia", "still_waiting", "ia", "cod", "withdraw_post_ia", "state (5-way)"]:
            ratio = None if out == "state (5-way)" else g[(g.outcome == out) & (g.model == m)].ratio.iloc[0]
            if m == "trailing_8q":
                r[out] = (f"{ratio:.2f} / base" if ratio is not None else "base")
            else:
                y = gl[(gl.outcome == out) & (gl.model == m)].iloc[0]
                r[out] = (f"{ratio:.2f} / " if ratio is not None else "") + f"{y.skill:+.1%}{'*' if y.significant else ''}"
        rows.append(r)
    # TC1 IAs in 2025Q4 (DP3's quarter): predicted vs the v2q panel's truth
    tc1 = cyc == "TC1"
    k = DP3_Q.ordinal - O.ordinal - 1
    ia_q = act.project_key.map(pri.ia_q)
    obs = int(((ia_q == DP3_Q) & tc1).sum())
    tc1_ia = {lab: float((pred[lab][1][tc1, k] - (pred[lab][1][tc1, k - 1] if k else 0)).sum())
              for lab in ("v2dp_B (13c)", "v2dp_B measured lag (13d)", "v2dp_B measured, unexecuted = unsigned (13d)")}
    return pd.DataFrame(rows), tc1_ia, obs, int(tc1.sum())


def forecast(Pq, r25, floor, lags):
    act, prof, T, cyc, rri = C13.setup(Pq, O2)
    pref = act.q_id.astype(str).str.extract(r"^([A-Z]+\d?)-")[0].fillna("")
    sel = (cyc == "TC2") & ~pref.isin(CLOSED).to_numpy() & (prof.stage == "studies").to_numpy()
    n_ia0 = int(((cyc == "TC2") & (prof.stage == "ia").to_numpy()).sum())
    idx = np.where(sel)[0]
    Ts, ps, cs, rs = [T[j] for j in idx], prof.iloc[idx].reset_index(drop=True), cyc[idx], rri[idx]
    mw = act.mw.to_numpy(float)[idx]
    rows, path = [], []
    for lab, v, lag in lags:
        st, cia, _ = run_13d(Ts, ps, cs, rs, O2, H_FC, r25, v, False, floor, lag)
        for t in range(H_FC):
            e = st[:, t]
            path.append(dict(lag=lab, quarter=str(O2 + t + 1), share_in_studies=e[:, 0].mean(),
                             share_ia_or_cod=(e[:, 1] + e[:, 4]).mean(), exp_withdrawals=float((e[:, 2] + e[:, 3]).sum())))
        if v == "B" and lag.get("after_window", "model") == "model":
            st2, cia2, _ = C13.run_13c(Ts, ps, cs, rs, O2, H_FC, r25, v, False, floor, lag)
            assert np.allclose(st, st2) and np.allclose(cia, cia2), lab
        for g, m in (("TC2 non-RRI", ~rs), ("TC2 RRI", rs), ("TC2 all", np.ones(len(rs), bool))):
            e = st[m, -1]
            rows.append(dict(lag=lab, group=g, n=int(m.sum()), mw=float(np.nansum(mw[m])),
                             share_in_studies=e[:, 0].mean(), share_holding_ia=e[:, 1].mean(), share_cod=e[:, 4].mean(),
                             share_signed_ever=cia[m, -1].mean(), share_withdrawn=(e[:, 2] + e[:, 3]).mean(),
                             exp_withdrawals=float((e[:, 2] + e[:, 3]).sum()),
                             exp_in_studies=float(e[:, 0].sum()), exp_ia_or_cod=float((e[:, 1] + e[:, 4]).sum())))
    return pd.DataFrame(rows), int(sel.sum()), n_ia0, pd.DataFrame(path)


# ================================================================================================================
# report helpers
# ================================================================================================================
def md(df, fmt="{:.3f}"):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False):
        cells = []
        for v in r:
            if isinstance(v, (float, np.floating)):
                cells.append("" if np.isnan(v) else fmt.format(v))
            elif v is None or v is pd.NaT:
                cells.append("")
            elif isinstance(v, pd.Timestamp):
                cells.append(v.date().isoformat())
            else:
                cells.append(str(v).replace("|", "/"))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def pct(x):
    return f"{x:.0%}"


def write_lookup(S, tender):
    L = S[["q_id", "name", "poi", "tech", "mw", "Status"]].rename(columns={"Status": "status"}).copy()
    L["executed_date"] = S.executed_date.dt.strftime("%Y-%m-%d").fillna("")
    L["tendered_date"] = np.where(S.executed_date >= tender, tender.strftime("%Y-%m-%d"), "")
    L["source_url"] = S.source_url.fillna("")
    L["notes"] = [("; ".join(x for x in (b, n) if x)) for b, n in zip(S.date_basis.fillna(""), S.notes.fillna(""))]
    L["ferc_docket"] = S.ferc_docket.fillna("")
    L["doc_type"] = S.doc_type.fillna("")
    L.to_csv(DIR / "tc1_gia_lookup.csv", index=False)
    return L


# ================================================================================================================
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--lookup", default=None, help="filled tc1_gia_lookup.csv; non-blank executed_date overrides")
    a = ap.parse_args(argv)

    Pq, prq, P_ship, P_lag = B13.load()
    prq["is_rri"] = prq.is_rri.fillna(False).astype(bool)
    C13.GROUP_OF = dict(zip(prq.project_key, B13.cycle_group(prq.cycle.to_numpy(), prq.is_rri.to_numpy())))
    B13.CYCLE_OF = C13.GROUP_OF
    c, s, counts, asof = survivors(prq)
    G = pd.read_csv(DIR / "ticket13d_gia_pdf_dates.csv", dtype=str).fillna("")
    patch = pd.read_csv(ROOT / "data" / "pjm_ia_patch.csv", dtype=str)
    patch["q_id"] = A13.norm_id(patch.q_id)
    F, n_serial = field_check(c, s, prq, G, patch)
    lookup = pd.read_csv(a.lookup, dtype=str) if a.lookup else None
    S = exec_dates(s, G, patch, lookup)
    tender = pd.Timestamp(G.tendered_date[G.tendered_date != ""].mode().iloc[0])
    print(f"survivors {counts} ({time.time() - T0:.0f}s)", flush=True)

    has_agr = S.doc_type.isin(["original", "amendment", "cancellation", "errata", "unexecuted GIA"])
    dated = S.executed_date.notna()
    need = S[has_agr & ~dated]
    L = write_lookup(S, tender)
    if dated.sum() < 0.5 * len(S) and lookup is None:                       # step 3b
        print(f"Dates missing for most survivors: wrote {DIR / 'tc1_gia_lookup.csv'}; "
              f"{len(need) + int((~has_agr & ~S.withdrawn).sum())} rows need lookup. Rerun with --lookup.")
        return

    # ---- 3a ----
    K, n_pre, Lr = km(S, asof, True)
    Ku, _, _ = km(S, asof, False)
    pre = S[(qord(S.executed_date) < DP3_Q.ordinal).to_numpy()]
    wd_before = Lr[Lr.event == "withdrew"]
    wd_after_sign = S[S.withdrawn & S.executed_date.notna() & (S.executed_date <= S.wd)]
    S["lag_q"] = qord(S.executed_date) - DP3_Q.ordinal
    S["days_from_tender"] = (S.executed_date - tender).dt.days
    post = S[S.executed_date >= tender]

    # ---- 4: schedule ----
    lag_m, lag_u = lag_block(K, "main: unexecuted GIAs count from their FERC effective date"), \
        lag_block(Ku, "sensitivity: unexecuted GIAs treated as unsigned")
    sched = json.loads(SCHED_PATH.read_text())
    if "ia_lag_after_final_dp_13c" not in sched:
        sched["ia_lag_after_final_dp_13c"] = sched["ia_lag_after_final_dp"]
        sched["ia_lag_after_final_dp_13c"]["_note"] = ("Ticket 13c's variant B lags (default 1-2q 50/50, sensitivity 2-4q), "
                                                       "kept so Ticket 13c reproduces (ticket13c.py reads this key).")
    sched["ia_lag_after_final_dp"] = {
        "_note": (f"Ticket 13d: measured from TC1. Share of final-DP survivors signing k quarters after the final DP "
                  f"(k=0 is the final DP's own quarter), Kaplan-Meier, withdrawals before signing and projects unsigned "
                  f"at the export ({asof.date()}) censored. weights[k] = increment of the signed share, so they sum to "
                  f"the share signed by the last k, not 1; after the last k the pre-final-DP IA floor applies "
                  f"(after_window = floor), so the unsigned share stays in studies. The last k is a partial quarter. "
                  f"Source: FERC effective dates in the agreement PDFs linked from the PJM Cycle export "
                  f"(out/dp/ticket13d_gia_pdf_dates.csv, tc1_gia_lookup.csv)."),
        "default": lag_m, "unexecuted_as_unsigned": lag_u}
    keys = list(sched.keys())
    order = [k for k in keys if k not in ("ia_lag_after_final_dp", "ia_lag_after_final_dp_13c")] + \
        ["ia_lag_after_final_dp", "ia_lag_after_final_dp_13c"]
    SCHED_PATH.write_text(json.dumps({k: sched[k] for k in order}, indent=1) + "\n")

    # ---- 4: reruns ----
    dp0 = B13.dp0_shares(prq)
    r13b = B13.leakfree_rates(dp0)
    r24, r25 = C13.rates_2024(dp0), C13.rates_2025(dp0)
    f24, f25 = C13.ia_floor(Pq, O1), C13.ia_floor(Pq, O2)
    T1, tc1_ia, tc1_obs, tc1_n = backtest_2024(Pq, prq, P_ship, P_lag, r13b, r24, f24[0], lag_m, lag_u)
    old = pd.read_csv(DIR / "ticket13c_backtest_2024q4.csv")
    same = T1[T1.model.isin(old.model)].reset_index(drop=True).astype(str).equals(old.astype(str))
    print(f"backtest 2024Q4 done, 13c rows reproduce: {same} ({time.time() - T0:.0f}s)", flush=True)
    LG = C13.LAGS
    lags = [("v2q (no DP layer)", None, LG["default"]), ("v2dp-A", "A", LG["default"]),
            ("v2dp-B old guess 1-2q", "B", LG["default"]), ("v2dp-B 2-4q (13c sensitivity)", "B", LG["lag_sensitivity"]),
            ("v2dp-B measured lag", "B", lag_m), ("v2dp-B measured, unexecuted = unsigned", "B", lag_u)]
    FC, n_fc, n_ia0, PATH = forecast(Pq, r25, f25[0], lags)
    print(f"forecast done ({time.time() - T0:.0f}s)", flush=True)

    # ---- save ----
    keep = ["q_id", "name", "tech", "mw", "poi", "Status", "Stage", "wd", "executed_date", "lag_q", "days_from_tender",
            "date_basis", "doc_type", "ferc_docket", "unexecuted", "patch_date", "in_lbnl_tc1", "notes", "source_url"]
    S[keep].rename(columns={"Status": "export_status", "Stage": "export_stage", "wd": "withdrawn_date"}).to_csv(
        DIR / "ticket13d_survivors.csv", index=False)
    F.to_csv(DIR / "ticket13d_field_check.csv", index=False, float_format="%.3f")
    pd.concat([K.assign(version="main"), Ku.assign(version="unexecuted = unsigned")]).to_csv(
        DIR / "ticket13d_lag_km.csv", index=False, float_format="%.4f")
    T1.to_csv(DIR / "ticket13d_backtest_2024q4.csv", index=False)
    FC.to_csv(DIR / "ticket13d_forecast_2027q4.csv", index=False, float_format="%.4f")
    PATH.to_csv(DIR / "ticket13d_forecast_path.csv", index=False, float_format="%.4f")

    # ---- report ----
    lines = []
    w = lines.append
    nsurv = len(S)
    n_signed = int(dated.sum())
    n_unexec = int((S.unexecuted & dated).sum())
    km_last = K.iloc[-1]
    by = {int(r.k): r for r in K.itertuples()}
    fco = FC[FC.group == "TC2 all"].set_index("lag")
    o, m_ = fco.loc["v2dp-B old guess 1-2q"], fco.loc["v2dp-B measured lag"]
    w("# Ticket 13d: TC1 final-DP -> signed agreement lag, plugged into v2dp-B")
    w("")
    w(f"Branch model-v2, pinned env. Run: `model/.venv/bin/python out/dp/ticket13d.py` ({time.time() - T0:.0f}s). "
      "No engine change; v2dp stays a research function. 13b/13c outputs untouched.")
    w("")
    w("## In plain words")
    w("")
    w(f"- {nsurv} TC1 projects got through the final decision point (DP3, 2025Q4). The PJM export has no "
      "agreement-date column, but the agreement PDF it links for each project opens with the FERC acceptance order, "
      f"which gives the agreement's effective date. That dates {n_signed} of the {nsurv} survivors "
      f"({n_signed / nsurv:.0%}); the rest have no agreement (they withdrew).")
    w(f"- PJM tendered the TC1 agreements on {tender.date()}. Most were signed within weeks: "
      f"{pct(by[0].share_signed_by_k)} of survivors signed in DP3's own quarter (late Dec 2025), "
      f"{pct(by[1].share_signed_by_k)} by 1 quarter after DP3 (2026Q1), {pct(by[min(4, len(by) - 1)].share_signed_by_k)} "
      f"by the last observed quarter. {pct(km_last.share_unsigned)} were still unsigned at the export ({asof.date()}).")
    w(f"- Old guess vs measured, share of final-DP survivors signed by k quarters after the final DP: k = 0: 0% vs "
      f"{pct(by[0].share_signed_by_k)}; k = 1: 50% vs {pct(by[1].share_signed_by_k)}; k = 2: 100% vs "
      f"{pct(by[2].share_signed_by_k)}; k = 3: 100% vs {pct(by[3].share_signed_by_k)}.")
    w(f"- 2027Q4 sanity forecast for TC2 (n = {n_fc} in studies at 2025Q4): the measured lag moves "
      f"the share still in studies from {o.share_in_studies:.1%} to {m_.share_in_studies:.1%}, the share holding an "
      f"agreement (or in service) from {o.share_holding_ia + o.share_cod:.1%} to {m_.share_holding_ia + m_.share_cod:.1%}, "
      f"and expected withdrawals from {o.exp_withdrawals:.0f} to {m_.exp_withdrawals:.0f}: essentially no change, "
      f"because both lags finish within 2 quarters and 2027Q4 is 3 quarters after TC2's final DP. The 13c 2-4q "
      f"sensitivity was the one too slow ({fco.loc['v2dp-B 2-4q (13c sensitivity)'].share_in_studies:.1%} still in studies). "
      f"Counting the {n_unexec} unexecuted GIAs as unsigned leaves "
      f"{fco.loc['v2dp-B measured, unexecuted = unsigned'].share_in_studies:.1%} in studies.")
    w("- TC1 gives at most about 4 quarters of follow-up after DP3 (2025Q4 to the export, the last quarter partial), "
      "so anything beyond k = 4 is not measured.")
    w("")
    w("## 1. TC1 projects that passed DP3")
    w("")
    w(f"Export view (PJM Cycle export, 13a's DP rules): {counts['tc1_gi']} TC1 GI requests, {counts['exposed_dp3']} "
      f"reached DP3, {counts['withdrew_dp3']} withdrew at DP3, **{nsurv} survivors**. 13b's 120 exposed / 35 withdrew "
      "(85 survivors) is the 2024Q4-backtest population: LBNL TC1 cluster projects active at 2024Q4, LBNL truth. "
      f"{int(S.in_lbnl_tc1.sum())} of the {nsurv} are in LBNL's TC1 cluster.")
    w("")
    w("Status in the Cycle export (through " + str(asof.date()) + "):")
    w("")
    w(md(S.Status.value_counts().rename_axis("status").reset_index(name="n")))
    w("")
    w("Full list (also `ticket13d_survivors.csv`; executed date = see section 3):")
    w("")
    tab = S[["q_id", "name", "tech", "mw", "poi", "Status", "executed_date", "lag_q", "date_basis"]].copy()
    tab["executed_date"] = tab.executed_date.dt.strftime("%Y-%m-%d").fillna("")
    tab["lag_q"] = tab.lag_q.map(lambda v: "" if pd.isna(v) else str(int(v)))
    w(md(tab.sort_values(["executed_date", "q_id"]), fmt="{:.0f}"))
    w("")
    w("## 2. Field check: what dates the agreement")
    w("")
    w(f"The Cycle export has no executed / tendered / status-change date for the agreement. 'EPA/GIA/WMPA Report' "
      f"is a link to a PDF and 'EPA/GIA/WMPA Report Status' is Posted / Not Started; 'Last Updated' is a record-edit "
      f"date that moves for any change (its quarters spread evenly over 2026), so it is not usable. The Serial export "
      f"has {n_serial} rows for these projects. LBNL itself dates none of the TC1 agreements.")
    w("")
    w("The linked PDFs: each opens with the FERC acceptance order or PJM's filing letter. The FERC effective date "
      "is the date requested by PJM, normally the date the last party signed. For some projects the link points to a "
      "later filing (an amendment, a cancellation or an errata notice); for those the script takes the original "
      "agreement's effective date stated in that filing, or the FERC patch date, and flags the row. Downloaded to "
      "scratch only (not in the repo); `ticket13d_gia_pdfs.py` reads them.")
    w("")
    w(md(F.assign(fill=F.fill.map(pct))[["source", "field", "fill", "n", "examples"]]))
    w("")
    # LBNL's 4 dated
    lb = prq.assign(q=A13.norm_id(prq.q_id))
    lb = lb[(lb.cycle == "TC1") & lb.ia_date_used.notna() & (lb.ia_q <= DP3_Q)]
    chk = lb[["q", "ia_date_used", "ia_source"]].rename(columns={"q": "q_id"}).merge(
        S[["q_id", "Status", "executed_date", "date_basis"]], on="q_id", how="left")
    chk["agree"] = chk.ia_date_used.dt.normalize() == chk.executed_date
    w(f"**The {len(chk)} TC1 IAs dated in the v2q panel (on or before 2025Q4).** They come from the FERC patch "
      "(data/pjm_ia_patch.csv), not from LBNL's own ia_date. Against the export and the PDFs:")
    w("")
    w(md(chk))
    w("")
    pc = S[S.patch_date.notna() & S.executed_date.notna()]
    w(f"Over all {len(pc)} survivors in the FERC patch, the date used here equals the patch date for "
      f"{int((pc.patch_date == pc.executed_date).sum())}.")
    w("")
    w("## 3. Lag from DP3 to signed agreement (step 3a)")
    w("")
    w(f"Dates usable for {n_signed} of {nsurv} survivors ({pct(n_signed / nsurv)}), so step 3a. "
      f"`tc1_gia_lookup.csv` is written anyway, pre-filled (executed date, source URL, basis/notes) as the audit "
      f"trail; {len(need)} rows still have an agreement but no date. Editing it and rerunning with "
      "`--lookup out/dp/tc1_gia_lookup.csv` overrides the dates.")
    w("")
    w(f"k = quarters after DP3's quarter ({DP3_Q}); k = 0 is DP3's own quarter. Signed before {DP3_Q}: {n_pre} "
      "(already holding an agreement, not at risk). Withdrawal before signing censors in its quarter. Unsigned at the "
      "export censors at the last quarter.")
    w("")
    show = K[["k", "quarter", "n_at_risk", "signed", "withdrew_unsigned", "censored_unsigned_at_export", "hazard",
              "share_signed_by_k", "share_unsigned", "partial_quarter"]]
    w(md(show))
    w("")
    w(f"Sensitivity, the {n_unexec} GIAs filed unexecuted at the developer's request counted as unsigned:")
    w("")
    w(md(Ku[["k", "quarter", "n_at_risk", "signed", "hazard", "share_signed_by_k", "share_unsigned"]]))
    w("")
    if len(post):
        w(f"Days from the TC1 tender ({tender.date()}) to the effective date, for the {len(post)} signed on or after it: "
          f"median {post.days_from_tender.median():.0f}, 25-75% {post.days_from_tender.quantile(.25):.0f}-"
          f"{post.days_from_tender.quantile(.75):.0f}, max {post.days_from_tender.max():.0f}.")
        w("")
    late = S[(S.lag_q >= 2)]
    w(f"**Signed at k >= 2 ({len(late)}):** " + "; ".join(
        f"{r.q_id} ({'unexecuted GIA' if r.unexecuted else r.date_basis}, {r.executed_date.date()})" for r in late.itertuples())
      + ". Every executed agreement with a stated date took effect by k = 1 (2026Q1).")
    w("")
    w("**Signed before DP3's quarter** (not in the at-risk set):")
    w("")
    w(md(pre[["q_id", "name", "Status", "executed_date", "date_basis", "notes"]]))
    w("")
    w("**Withdrew after DP3 before signing** (censored in the table above):")
    w("")
    wb = S[S.q_id.isin(wd_before.q_id)][["q_id", "name", "tech", "mw", "Status", "wd", "Withdrawn Remarks", "notes"]]
    w(md(wb, fmt="{:.0f}"))
    w("")
    w("**Signed, then withdrew or cancelled** (post-agreement exits, not part of the lag):")
    w("")
    w(md(wd_after_sign[["q_id", "name", "Status", "executed_date", "wd", "doc_type", "date_basis"]]))
    w("")
    un = S[~S.withdrawn & S.executed_date.isna()]
    w(f"**Unsigned and still active at the export:** {len(un)}" + (":" if len(un) else "."))
    if len(un):
        w("")
        w(md(un[["q_id", "name", "Status", "Stage", "doc_type", "notes"]]))
    w("")
    w("## 4. v2dp-B with the measured lag")
    w("")
    w("`dp_schedule.json`: `ia_lag_after_final_dp` now holds the measured distribution (`default` = main, "
      "`unexecuted_as_unsigned` = sensitivity); 13c's block moved to `ia_lag_after_final_dp_13c` (ticket13c.py reads "
      "it, one-line change) and 13b's `variant_B_ia_lag_weights` is unchanged. Weights (k = 0..):")
    w("")
    w(f"- main: {', '.join(f'{x:.3f}' for x in lag_m['weights'])} (sum {sum(lag_m['weights']):.3f}; "
      f"unsigned {lag_m['share_unsigned_at_last_k']:.3f})")
    w(f"- unexecuted = unsigned: {', '.join(f'{x:.3f}' for x in lag_u['weights'])} (sum {sum(lag_u['weights']):.3f})")
    w("")
    w("Not forcing signatures: after the last measured quarter the pre-final-DP IA floor applies "
      f"({f25[0]:.4f} per quarter at 2025Q4), so the unsigned share stays in studies (and keeps the model's "
      "withdrawal hazard). When k = 0 coincides with a DP quarter, the DP share applies first and signing applies "
      "to DP survivors (wd = s, IA = (1 - s) h).")
    w("")
    w("### 2024Q4 origin (13c step 1 table), 4-quarter horizon")
    w("")
    w(f"ratio / log-loss skill vs trailing-8q (* = 95% interval excludes 0). 13b and 13c rows recomputed from the "
      f"schedule: identical to `ticket13c_backtest_2024q4.csv`: **{'yes' if same else 'NO'}**. The 13d chain also "
      "reproduces 13c's chain exactly under 13c's lags (asserted).")
    w("")
    w(md(T1))
    w("")
    w(f"Only TC1 is affected at this origin (its DP3 is 2025Q4, the window's last quarter, k = 0). Predicted TC1 IAs in "
      f"2025Q4 among the {tc1_n} TC1 projects active at 2024Q4: old guess {tc1_ia['v2dp_B (13c)']:.1f}, measured "
      f"{tc1_ia['v2dp_B measured lag (13d)']:.1f}; the v2q panel records {tc1_obs}. The panel's truth undercounts "
      f"2025Q4 signings: it has only the FERC-patch dates, while the PDFs date {int((S.lag_q == 0).sum())} "
      "survivors in 2025Q4.")
    w("")
    w(f"### Sanity forecast: 2025Q4 -> 2027Q4, active TC2 projects (in studies at 2025Q4, AH2/AI1/AI2/AJ1 excluded)")
    w("")
    w(f"Rates as 13c's 2025Q4 backtest (leak-free at 2025-12-31); IA floor {f25[0]:.4f}. TC2's final DP (DP3) is "
      f"{TC2_FINAL_Q}, so 2027Q4 is k = {(pd.Period('2027Q4', freq='Q') - TC2_FINAL_Q).n} quarters after it. "
      f"{n_ia0} TC2 projects already held an IA at 2025Q4 and are not included.")
    w("")
    show = FC.copy()
    for col in ["share_in_studies", "share_holding_ia", "share_cod", "share_signed_ever", "share_withdrawn"]:
        show[col] = show[col].map(lambda v: f"{v:.1%}")
    for col in ["mw", "exp_withdrawals", "exp_in_studies", "exp_ia_or_cod"]:
        show[col] = show[col].map(lambda v: f"{v:.0f}")
    w(md(show))
    w("")
    nr = FC[FC.group == "TC2 non-RRI"].set_index("lag")
    w(f"**How much 2027Q4 moved (old 1-2q guess -> measured, all TC2):** still in studies "
      f"{o.share_in_studies:.1%} -> {m_.share_in_studies:.1%} ({(m_.share_in_studies - o.share_in_studies) * 100:+.1f} pp), "
      f"holding an agreement or in service {o.share_holding_ia + o.share_cod:.1%} -> {m_.share_holding_ia + m_.share_cod:.1%} "
      f"({(m_.share_holding_ia + m_.share_cod - o.share_holding_ia - o.share_cod) * 100:+.1f} pp), expected withdrawals "
      f"{o.exp_withdrawals:.1f} -> {m_.exp_withdrawals:.1f}.")
    w("")
    pv = PATH[PATH.quarter.str.startswith("2027") & PATH.lag.str.startswith("v2dp-B")]
    w("Quarter by quarter around TC2's final DP (all TC2 in the forecast; share in studies / share holding an "
      "agreement or in service):")
    w("")
    pw = pv.assign(cell=[f"{a:.1%} / {b:.1%}" for a, b in zip(pv.share_in_studies, pv.share_ia_or_cod)]) \
        .pivot(index="lag", columns="quarter", values="cell").reset_index()
    w(md(pw))
    w("")
    a_ = pv.set_index(["lag", "quarter"])
    dmax = max(((q, abs(a_.loc[("v2dp-B measured lag", q)].share_in_studies - a_.loc[("v2dp-B old guess 1-2q", q)].share_in_studies))
                for q in ("2027Q1", "2027Q2", "2027Q3", "2027Q4")), key=lambda x: x[1])
    w(f"The two lags differ only in the quarters right after the final DP: largest gap in the share still in studies "
      f"is {dmax[1] * 100:.0f} pp in {dmax[0]}. By 2027Q4 (k = 3) both have everyone who stays signed.")
    w("")
    w("## Notes")
    w("")
    w("- Follow-up: TC1's DP3 is 2025Q4 and the export is " + str(asof.date()) + ", so at most about 4 quarters "
      "after DP3 are observed and the last is partial. TC2 at 2027Q4 is 3 quarters after its final DP, inside that range.")
    w(f"- One cycle, one DP3: the lag comes from {int(K.n_at_risk.iloc[0])} projects whose agreements PJM tendered together. TC2's "
      "agreements may be tendered on a different timetable relative to its DP3.")
    w("- The FERC effective date is used as the execution date. For conforming agreements PJM requests the date of "
      "the last signature; for the few filed late or amended the stated original date is used.")
    w("- Agreement PDFs were downloaded from pjm.com to scratch only; `ticket13d_gia_pdf_dates.csv` keeps the "
      "extracted fields (docket, dates, first 300 characters) and the links.")
    (DIR / "ticket13d_report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1:])

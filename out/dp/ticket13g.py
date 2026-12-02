"""Ticket 13g: ship v2dp-B into the engine behind PJM_ENGINE_MODEL=pjm_beta_v2dp.

1. Patches (new files; the v2q panel and projects pickle are not overwritten):
   out/dp/ticket13g_tc1_ia_patch.csv   TC1 agreement effective dates (13d) as IA dates; applies_to_panel marks the
                                       ones that change the 2025Q4-origin panel
   out/dp/ticket13g_status_patch.csv   open-queue projects whose export status has no date (known status, no quarter)
   out/dp/ticket13g_project_status.csv per-project cycle group, RRI, population flag, known status at 2026Q3
   out/dp/ticket13g_dp_warnings.json   the three v2dp warning lines + next-DP exposure (read by the artifact build)
2. Builds the pjm_beta_v2dp snapshot + artifact (engine/v2dp.py), twice: pass 2 adds the next-DP exposure computed
   by the engine itself in pass 1 (the fit is identical in both passes).
3-5. Engine checks with the flag set, the 13f reproduction (before conditioning), the conditioned totals and three
   worked API examples.
6. out/dp/ticket13g_report.md (+ CSVs). Flag-unset suite results are read from --suite-logs (written by the runner).

Run from the repo root:  model/.venv/bin/python out/dp/ticket13g.py --suite-logs <dir with before_/after_ logs>
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

os.environ["PJM_ENGINE_MODEL"] = "pjm_beta_v2dp"          # before any engine import
T0 = time.time()
ROOT = Path(__file__).resolve().parents[2]
RQ = ROOT / "research" / "pjm_quarterly"
DIR = ROOT / "out" / "dp"
sys.path.insert(0, str(RQ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, DIR / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


F13 = _load("ticket13f", "ticket13f.py")
D13, C13 = F13.D13, F13.D13.C13
B13, M2, SC = C13.B13, C13.M2, C13.SC
os.chdir(RQ)                                               # 13a import may change cwd; engine paths are absolute anyway

from engine import api, artifact as AR, forecast as FC, v2dp  # noqa: E402
from engine import simulate as sim  # noqa: E402
from engine.profile import from_lbnl_record  # noqa: E402

MV = v2dp.MODEL_VERSION_V2DP
O = pd.Period("2025Q4", freq="Q")
H = 40
GEN = "2026-12-01T00:00:00Z"
ASOF = "2026Q3 (withdrawals from PJM export)"
UPTO = (pd.Period("2026Q3", freq="Q") - O).n             # 3 known quarters
GROUPS = ["TC1", "TC2 non-RRI", "TC2 RRI", "non-cycle"]
KEYS = ["ia", "withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"]
CLOSED = "queue closed (moved to Cycle 1)"
PATCHED = set()


def md(df, fmt="{:.2f}"):
    return D13.md(df, fmt)


# ================================================================================================================
# 1. patches
# ================================================================================================================
def ia_patch(Pq, act):
    sv = pd.read_csv(DIR / "ticket13d_survivors.csv", parse_dates=["executed_date"])
    pdf = pd.read_csv(DIR / "ticket13d_gia_pdf_dates.csv")
    sv = sv[sv.executed_date.notna()].copy()
    key = act.set_index("q_id").project_key
    st = act.set_index("q_id")
    last = Pq.groupby("project_key").tail(1).set_index("project_key")
    rows = []
    for r in sv.itertuples():
        iq = r.executed_date.to_period("Q")
        pk = key.get(r.q_id, f"PJM|PJM|{r.q_id}")
        in_act = r.q_id in st.index
        lr = last.loc[pk] if pk in last.index else None
        if iq > O:
            ok, why = False, "IA date after 2025Q4: future information for the 2025Q4 origin (kept for reference)"
        elif not in_act:
            ok, why = False, "not active after 2025Q4 in the v2q panel"
        elif st.loc[r.q_id, "stage"] != "studies":
            ok, why = False, "already holding an IA in the v2q panel"
        elif lr is None or str(lr.cal_q) != str(iq) or lr.outcome != 0:
            ok, why = False, f"IA quarter {iq} is not the project's last panel quarter in studies (not patched)"
        else:
            ok, why = True, "in studies at 2025Q4 in the v2q panel; agreement effective in 2025Q4 -> IA in 2025Q4"
        rows.append(dict(q_id=r.q_id, project_key=pk, executed_date=r.executed_date.date().isoformat(), ia_q=str(iq),
                         lag_q=r.lag_q, date_basis=r.date_basis, doc_type=r.doc_type, ferc_docket=r.ferc_docket,
                         in_pdf_table=r.q_id in set(pdf.q_id), applies_to_panel=ok, note=why,
                         source="ticket13d_gia_pdf_dates.csv via ticket13d_survivors.csv (13d date rules)"))
    P = pd.DataFrame(rows).sort_values(["applies_to_panel", "q_id"], ascending=[False, True])
    P.to_csv(DIR / "ticket13g_tc1_ia_patch.csv", index=False)
    return P


def status_table(act, truth, prq, prof):
    pop = pd.read_csv(DIR / "ticket13f_population.csv").set_index("project_key")
    pr = prq.set_index("project_key")
    pq = prof.assign(project_key=act.project_key.to_numpy()).set_index("project_key")
    t = truth.set_index("project_key")
    rows, spatch = [], []
    for r in act.itertuples():
        p, x = pop.loc[r.project_key], t.loc[r.project_key]
        flag = p.population_flag
        if flag == "closed_queue":
            kind, kq, txt = "closed", "", CLOSED
        elif x.withdrawn:
            kind, kq = "withdrawn", (x.exit_q if x.withdrawn_dated else "")
            txt = f"withdrawn {kq} (PJM export)" if kq else "withdrawn by 2026Q3 (PJM export, no date)"
        elif x.active:
            kind, kq, txt = "active", "", "active at 2026Q3 (PJM export)"
        elif x.cod:
            kind, kq = "in_service", x.exit_q
            txt = f"in service {kq} (PJM export)" if kq else "in service by 2026Q3 (PJM export, no date)"
        else:
            kind, kq, txt = "unknown", "", f"not resolved in the export ({x.export_status})"
        if kq:
            assert 1 <= (pd.Period(kq, freq="Q") - O).n <= UPTO, (r.q_id, kq)
        rows.append(dict(project_key=r.project_key, q_id=r.q_id, cycle=r.cycle, cycle_group=p.cycle_group,
                         rri=bool(r.is_rri) if pd.notna(r.is_rri) else False, population_flag=flag, reason=p.reason,
                         stage_2025Q4="IA held" if pq.loc[r.project_key, "stage"] == "ia" else "in studies", export_status_2026Q3=p.export_status_2026Q3,
                         export_raw_status=p.export_raw_status, known_kind=kind, known_quarter=kq, known_status_2026q3=txt,
                         mw_ahead=float(pq.loc[r.project_key, "mw_ahead"]), n_ahead=float(pq.loc[r.project_key, "n_ahead"]),
                         ia_executed_undated=bool(pr.loc[r.project_key, "IA_phase_clean"] == "IA Executed"
                                                  and pd.isna(pr.loc[r.project_key, "ia_q_panel"])
                                                  and r.q_id not in PATCHED)))
        if flag == "forecast" and str(p.export_status_2026Q3).startswith("unknown"):
            spatch.append(dict(q_id=r.q_id, project_key=r.project_key, cycle_group=p.cycle_group, stage_2025Q4=p.stage_2025Q4,
                               export_raw_status=p.export_raw_status, known_status_2026q3=txt, known_quarter="",
                               source="PJM export status, no date (13f 'unknown: censored at 2025Q4')"))
    S = pd.DataFrame(rows).sort_values("project_key")
    S.to_csv(DIR / "ticket13g_project_status.csv", index=False)
    SP = pd.DataFrame(spatch).sort_values("q_id")
    SP.to_csv(DIR / "ticket13g_status_patch.csv", index=False)
    return S, SP


def warnings_json(S, exposure, path=None):
    f = S[S.population_flag == "forecast"]
    tc1 = f[f.cycle_group == "TC1"]
    lag = json.loads((DIR / "dp_schedule.json").read_text())["ia_lag_after_final_dp"]["default"]
    oc = pd.read_csv(DIR / "ticket13f_origin_check.csv").set_index("group").loc["non-cycle"]
    txt13c = (DIR / "ticket13c_report.md").read_text()
    m = re.search(r"at 2024Q4 \(4q, in studies\) v2q predicts (\d+)% of observed withdrawals before IA \((\d+) vs (\d+)\)", txt13c)
    w = [
        {"code": "tc1_small_sample", "applies_to": ["TC1"],
         "text": f"TC1: small sample. {len(tc1)} TC1 projects are forecast from 2025Q4 "
                 f"({int((tc1.stage_2025Q4 == 'in studies').sum())} in studies, {int((tc1.stage_2025Q4 == 'IA held').sum())} "
                 f"holding an IA, after the Ticket 13g TC1 IA patch), so TC1 shares rest on few projects."},
        {"code": "noncycle_under_prediction", "applies_to": ["non-cycle"],
         "text": f"Non-cycle: withdrawals are under-predicted. Backtests: {m.group(1)}% of observed withdrawals before IA "
                 f"at origin 2024Q4 ({m.group(2)} vs {m.group(3)}, Ticket 13c) and {oc.v2dp_B_withdrawn / oc.export_withdrawn:.0%} "
                 f"of the export's withdrawals 2026Q1-Q3 ({oc.v2dp_B_withdrawn:.1f} vs {oc.export_withdrawn}, Ticket 13f). "
                 f"The DP layer does not change non-cycle projects."},
        {"code": "agreement_lag_one_cycle", "applies_to": ["TC1", "TC2 non-RRI", "TC2 RRI"],
         "text": f"Agreement lag measured on one cycle: the final-DP -> signed-agreement lag comes from TC1 only "
                 f"({lag['n_at_risk'][0]} final-DP survivors, Ticket 13d); TC2's lag may differ."},
    ]
    x = {"as_of": ASOF, "as_of_quarter": "2026Q3", "known_upto_quarters": UPTO, "closed_queue_status": CLOSED,
         "warnings": w, "next_dp_exposure": exposure,
         "_note": "Ticket 13g: written by out/dp/ticket13g.py; read by engine/v2dp.py build_artifact_v2dp()."}
    (path or DIR / "ticket13g_dp_warnings.json").write_text(json.dumps(x, indent=1) + "\n")
    return x


# ================================================================================================================
# engine helpers
# ================================================================================================================
def reload_engine():
    AR.load_artifact.cache_clear()
    api._records.cache_clear()
    api._existing_projects.cache_clear()
    return AR.load_artifact(MV)


def engine_profiles(A, keys):
    rec = AR.load_records(A["manifest"]["data_version"]).set_index("project_key", drop=False)
    return [from_lbnl_record(rec.loc[k].to_dict(), str(O)) for k in keys]


def engine_run(A, keys, condition):
    profiles = engine_profiles(A, keys)
    plans = [FC._plan(p, A, O) for p in profiles]
    runs = v2dp.simulate_many(A, plans, ("default",), H, condition=condition)
    return profiles, plans, runs


def cum_array(plans, runs, A):
    """(n, H, 5) cumulative [ia, wd_pre, wd_post, cod, still_waiting]; NaN for not-modelled plans."""
    v = A["manifest"]["central_variant"]
    out = np.full((len(plans), H, 5), np.nan)
    ins = np.full((len(plans), H), np.nan)
    for i, (pl, r) in enumerate(zip(plans, runs)):
        if pl["model_ok"]:
            c = r[(v, "default")]
            out[i] = np.c_[[c[k] for k in KEYS]].T
            ins[i] = c["in_studies"]
    return out, ins


def totals(C, grp, horizons=(4, 8, 12)):
    rows = []
    for g in GROUPS + ["all"]:
        m = np.ones(len(grp), bool) if g == "all" else grp == g
        for h in horizons:
            e = C[m, h - 1]
            rows.append(dict(group=g, n=int(m.sum()), horizon_q=h, quarter=str(O + h), ia=e[:, 0].sum(),
                             withdraw_pre_ia=e[:, 1].sum(), withdraw_post_ia=e[:, 2].sum(), cod=e[:, 3].sum(),
                             still_waiting=e[:, 4].sum()))
    return pd.DataFrame(rows)


def dp3(C, ins, grp, plans, A):
    q3 = pd.Period(A["dp"]["schedule"]["cycles"]["TC2"]["DP3"]["quarter"], freq="Q")
    t = (q3 - O).n - 1                                     # 0-based quarter index of 2027Q1
    rows = []
    for g in ("TC2 non-RRI", "TC2 RRI"):
        m = grp == g
        wd = (C[m, t, 1] - C[m, t - 1, 1]).sum()
        ex = ins[m, t - 1].sum()
        rows.append(dict(group=g, n_projects=int(m.sum()), quarter=str(q3), expected_exposed=ex,
                         expected_withdrawals=wd, share=wd / ex if ex else np.nan))
    return pd.DataFrame(rows)


def suite_summary(d, tag):
    out = []
    d = Path(d)
    for t in ("v2_tests", "tests", "fast_tests", "sim_tests"):
        f = d / f"{tag}_{t}.log"
        if not f.exists():
            out.append(dict(run=tag, suite=t, passed=None, failed=None, result="(log missing)"))
            continue
        s = f.read_text()
        out.append(dict(run=tag, suite=t, passed=len(re.findall(r"^\[PASS\]", s, re.M)), failed=len(re.findall(r"^\[FAIL\]", s, re.M)),
                        result=s.strip().split("\n")[-1][:40]))
    w = d / f"{tag}_web.log"
    if w.exists():
        s = w.read_text()
        tests = [int(x) for x in re.findall(r"^# tests (\d+)", s, re.M)]
        p = [int(x) for x in re.findall(r"^# pass (\d+)", s, re.M)]
        fl = [int(x) for x in re.findall(r"^# fail (\d+)", s, re.M)]
        out.append(dict(run=tag, suite="web npm run test:compare (" + ", ".join(f"{a}/{b}" for a, b in zip(p, tests)) + ")",
                        passed=sum(p), failed=sum(fl), result="ALL PASS" if not sum(fl) else "FAIL"))
    return pd.DataFrame(out)


# ================================================================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite-logs", default=None)
    a = ap.parse_args()
    R = {}

    # ---------------- 1. patches
    Pq, prq, _, _ = B13.load()
    act0, prof0, T0q, cyc0, rri0 = C13.setup(Pq, O)                 # 13f's production setup (unpatched)
    fits13f = M2.fit(M2.prepare_panel(Pq), (SC.TRAIN_START, str(O)))
    PT = ia_patch(Pq, act0)
    Pp, pt = v2dp.patched_panel()
    Pp2 = M2.prepare_panel(Pp)
    act1 = C13.simulate.active_after(Pp2, str(O)).reset_index(drop=True)
    prof1 = C13.simulate.profiles_from_rows(act1)
    assert (act1.project_key.to_numpy() == act0.project_key.to_numpy()).all()
    truth = C13.export_truth(act1)
    PATCHED.update(PT[PT.applies_to_panel].q_id)
    S, SP = status_table(act1, truth, prq, prof1)
    nine = PT[PT.applies_to_panel].q_id.tolist()
    j9 = act1.q_id.isin(nine).to_numpy()
    stage_b = np.where(prof0.stage == "ia", "IA held", "in studies")
    stage_a = np.where(prof1.stage == "ia", "IA held", "in studies")
    fm = (S.set_index("project_key").loc[act1.project_key, "population_flag"] == "forecast").to_numpy()
    grp_all = S.set_index("project_key").loc[act1.project_key, "cycle_group"].to_numpy()
    tc1 = fm & (grp_all == "TC1")
    TC1C = pd.DataFrame({"stage_2025Q4": ["in studies", "IA held"],
                         "before (13f)": [int(((stage_b == s) & tc1).sum()) for s in ("in studies", "IA held")],
                         "after (13g patch)": [int(((stage_a == s) & tc1).sum()) for s in ("in studies", "IA held")]})
    held9 = pd.DataFrame({"q_id": act1.q_id[j9].to_numpy(), "stage_2025Q4_before": stage_b[j9], "stage_2025Q4_after": stage_a[j9],
                          "quarters_in_stage_after": prof1.quarters_in_stage[j9].to_numpy(),
                          "ia_q": PT.set_index("q_id").loc[act1.q_id[j9], "ia_q"].to_numpy()})
    assert len(nine) == 9 and (held9.stage_2025Q4_after == "IA held").all() and (held9.ia_q == "2025Q4").all()
    assert ((stage_a != stage_b) == j9).all()
    print(f"1. patches: {len(nine)} TC1 IA dates applied; status rows {len(S)} ({time.time() - T0:.0f}s)", flush=True)
    warnings_json(S, {})

    # ---------------- 2. artifact (pass 1)
    m1 = v2dp.build_artifact_v2dp()
    A = reload_engine()
    fa = A["fits"]["base_observed"]
    def _cd(st, wave):
        d = (fa[st]["params"] - fits13f[st]["params"]).abs()
        m = d.index.astype(str).str.startswith("wave_")
        d = d[m] if wave else d[~m]
        return float(d.to_numpy().max()) if d.size else 0.0, (str(d.stack().idxmax()) if d.size and d.to_numpy().max() > 0 else "-")
    coef = {st: _cd(st, False)[0] for st in fa}
    coef_top = {st: _cd(st, False)[1] for st in fa}
    coef_wave = {st: _cd(st, True) for st in fa}
    same_index = all(list(fa[st]["params"].index) == list(fits13f[st]["params"].index) for st in fa)
    print(f"2. artifact pass 1 built; coef max abs diff vs 13f {coef} ({time.time() - T0:.0f}s)", flush=True)

    # ---------------- engine runs over the 2025Q4 population
    keys = act1.project_key.tolist()
    prof_e, plans_u, runs_u = engine_run(A, keys, condition=False)
    _, plans_c, runs_c = engine_run(A, keys, condition=True)
    Cu, Iu = cum_array(plans_u, runs_u, A)
    Cc, Ic = cum_array(plans_c, runs_c, A)
    okm = np.array([pl["model_ok"] for pl in plans_c])
    assert not (okm & ~fm).any(), "engine forecasts only the forecast population"
    oos = fm & ~okm                                  # forecast population, but outside the engine's support check
    OOS = pd.DataFrame([dict(q_id=act1.q_id[i], cycle_group=grp_all[i], technology=plans_c[i]["p"].technology,
                             mw=plans_c[i]["p"].mw, level=plans_c[i]["sup"]["level"], reasons="; ".join(plans_c[i]["sup"]["reasons"]))
                        for i in np.where(oos)[0]])
    OOS.to_csv(DIR / "ticket13g_out_of_support.csv", index=False)
    # the 17: same v2dp arithmetic (dp layer + known status) on ref_pos_v1 tables, so 750-project totals exist (not served)
    fidx = np.where(fm)[0]
    pf = prof1.iloc[fidx].reset_index(drop=True).assign(q_id=act1.q_id[fm].to_numpy())
    ref = A["ref_pos"]
    T_fill = M2.transition_tables(A["fits"]["base_observed"], pf, apply_c=True)       # actual 2025Q4 position (v2dp policy)
    Sx = S.set_index("project_key")
    rri_all = act1.is_rri.fillna(False).to_numpy(bool)

    def fill(C, I, condition):
        for jj in np.where(oos[fm])[0]:
            i = fidx[jj]
            d = Sx.loc[keys[i]]
            st0 = pf.stage[jj]
            plan = {"dp": {"cycle": act1.cycle[i], "rri": bool(rri_all[i]), "known_kind": d.known_kind,
                           "known_quarter": d.known_quarter if isinstance(d.known_quarter, str) else ""},
                    "origin": O, "covs": {"base_observed": {"stage": st0}}}
            Tt = v2dp.plan_tables(A, plan, T_fill[jj], H, condition)
            ch = v2dp.exact_chain_tv(Tt, 0 if st0 == "studies" else 1, int(pf.quarters_in_stage[jj]), H)
            c = M2.cumulative_outcomes(ch)
            C[i] = np.c_[[c[k] for k in KEYS]].T
            I[i] = ch["in_studies"]
    fill(Cu, Iu, False)
    fill(Cc, Ic, True)
    # state check: engine stage/age == 13g panel profiles
    st_e = np.array([pl["covs"]["base_observed"]["stage"] if pl["covs"] else "-" for pl in plans_u])
    age_e = np.array([pl["covs"]["base_observed"]["quarters_in_stage"] if pl["covs"] else -1 for pl in plans_u])
    state_ok = bool(((st_e == prof1.stage.to_numpy()) & (age_e == prof1.quarters_in_stage.to_numpy()))[okm].all())
    grp = grp_all[fm]
    exposure = {}
    D3c = dp3(Cc[fm], Ic[fm], grp, plans_c, A)
    for r in D3c.itertuples():
        exposure[r.group] = {"DP3": {"n_exposed": round(float(r.expected_exposed), 4), "quarter": r.quarter,
                                     "expected_withdrawals": round(float(r.expected_withdrawals), 4)}}
    warnings_json(S, exposure)
    m2 = v2dp.build_artifact_v2dp()
    A = reload_engine()
    same_fit = all(np.array_equal(A["fits"]["base_observed"][st]["params"].to_numpy(), fa[st]["params"].to_numpy()) for st in fa)
    print(f"   artifact pass 2 built (next-DP exposure); fit identical to pass 1: {same_fit} ({time.time() - T0:.0f}s)", flush=True)

    # ---------------- 5a. reproduction of 13f (before conditioning)
    e13 = pd.read_csv(DIR / "ticket13f_forecast_2025q4.csv")
    e13 = e13[e13.model_version.str.startswith("pjm_beta_v2dp")]
    E = {k: e13.pivot(index="project_key", columns="quarter_index", values=k) for k in KEYS}
    kf = act1.project_key[fm].to_numpy()
    R13 = np.stack([E[k].loc[kf].to_numpy() for k in KEYS], axis=-1)       # (750, H, 5)
    Cuf = Cu[fm]
    nine_f = act1.q_id[fm].isin(nine).to_numpy()
    T13 = totals(R13, grp)
    TEu = totals(Cuf, grp)
    T13_adj = totals(np.where(nine_f[:, None, None], Cuf, R13), grp)        # 13f with the 9 replaced by the engine's rows
    # research chain with the artifact fit, queue position as 13f (actual) and as the engine (ref_pos_v1)
    pf = prof1.iloc[np.where(fm)[0]].reset_index(drop=True).assign(q_id=act1.q_id[fm].to_numpy())
    T_act = M2.transition_tables(A["fits"]["base_observed"], pf, apply_c=True)
    ref = A["ref_pos"]
    T_ref = M2.transition_tables(A["fits"]["base_observed"], pf.assign(mw_ahead=ref["mw_ahead"], n_ahead=ref["n_ahead"]), apply_c=True)
    rates_d = {int(k[2:]): v["rate"] for k, v in A["dp"]["production"]["dp_share"].items()}
    rates_d["rri"] = A["dp"]["production"]["rri_share"]["rate"]
    floor = A["dp"]["production"]["ia_floor_before_final_dp"]["rate"]
    cf, rf = act1.cycle[fm].to_numpy(), act1.is_rri.fillna(False).to_numpy(bool)[fm]
    lag = A["dp"]["schedule"]["ia_lag_after_final_dp"]["default"]

    def research(T):
        st, cia, _ = D13.run_13d(T, pf, cf, rf, O, H, rates_d, "B", False, floor, lag)
        return np.stack([cia, st[:, :, 2], st[:, :, 3], st[:, :, 4], st[:, :, 0] + st[:, :, 1]], axis=-1)
    Ract, Rref = research(T_act), research(T_ref)
    Ract[(pf.stage == "ia").to_numpy(), :, 0] = 0.0
    Rref[(pf.stage == "ia").to_numpy(), :, 0] = 0.0
    dmax_ref = float(np.abs(Ract - Cuf).max())                      # engine == research chain, same tables (actual position)
    TRact, TRref = totals(Ract, grp), totals(Rref, grp)

    def pick(T, g="all", col="withdraw_pre_ia"):
        return [float(T[(T.group == g) & (T.horizon_q == h)][col].iloc[0]) for h in (4, 8, 12)]
    REP = pd.DataFrame([
        dict(view="13f published (ticket13f_forecast_2025q4.csv)", **dict(zip(["wd_pre_4q", "wd_pre_8q", "wd_pre_12q"], pick(T13))),
             **dict(zip(["still_4q", "still_8q", "still_12q"], pick(T13, col="still_waiting")))),
        dict(view="13f with the 9 TC1 projects replaced by the engine's rows (= the adjustment)",
             **dict(zip(["wd_pre_4q", "wd_pre_8q", "wd_pre_12q"], pick(T13_adj))),
             **dict(zip(["still_4q", "still_8q", "still_12q"], pick(T13_adj, col="still_waiting")))),
        dict(view="research chain, 13g fit, actual queue position (as 13f)",
             **dict(zip(["wd_pre_4q", "wd_pre_8q", "wd_pre_12q"], pick(TRact))),
             **dict(zip(["still_4q", "still_8q", "still_12q"], pick(TRact, col="still_waiting")))),
        dict(view="research chain, 13g fit, ref_pos_v1 (v1/v2 policy; not used by v2dp)",
             **dict(zip(["wd_pre_4q", "wd_pre_8q", "wd_pre_12q"], pick(TRref))),
             **dict(zip(["still_4q", "still_8q", "still_12q"], pick(TRref, col="still_waiting")))),
        dict(view="engine pjm_beta_v2dp, before conditioning",
             **dict(zip(["wd_pre_4q", "wd_pre_8q", "wd_pre_12q"], pick(TEu))),
             **dict(zip(["still_4q", "still_8q", "still_12q"], pick(TEu, col="still_waiting")))),
    ])
    D3u = dp3(Cuf, Iu[fm], grp, plans_u, A)
    d13 = pd.read_csv(DIR / "ticket13f_tc2_dp3.csv")
    d13 = d13[d13.model.str.startswith("v2dp_B")].set_index("group")
    D3u["13f_exposed"] = D3u.group.map(d13.expected_exposed)
    D3u["13f_withdrawals"] = D3u.group.map(d13.expected_withdrawals_2027Q1)
    eng_adj = TEu.set_index(["group", "horizon_q"])
    adj = T13_adj.set_index(["group", "horizon_q"])
    rep_diff = float((eng_adj[["withdraw_pre_ia", "still_waiting", "cod", "withdraw_post_ia"]]
                      - adj[["withdraw_pre_ia", "still_waiting", "cod", "withdraw_post_ia"]]).abs().max().max())
    dp3_diff = float(max(abs(D3u.expected_withdrawals - D3u["13f_withdrawals"]).max(), abs(D3u.expected_exposed - D3u["13f_exposed"]).max()))
    _c = ["withdraw_pre_ia", "ia", "withdraw_post_ia", "cod", "still_waiting"]
    adj9 = T13_adj.set_index(["group", "horizon_q"])[_c] - T13.set_index(["group", "horizon_q"])[_c]
    adj9 = adj9.loc["TC1"].reset_index()
    _o = ["withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"]
    pos_all = float((TRref.set_index(["group", "horizon_q"])[_o] - TRact.set_index(["group", "horizon_q"])[_o]).abs().max().max())
    pos_eff = float((TRref.set_index(["group", "horizon_q"]).withdraw_pre_ia - TRact.set_index(["group", "horizon_q"]).withdraw_pre_ia).abs().max())
    print(f"5a. reproduction: max |engine - 13f adjusted| over group totals {rep_diff:.4f}; DP3 {dp3_diff:.4f}; "
          f"engine vs research chain (same tables) {dmax_ref:.2e} ({time.time() - T0:.0f}s)", flush=True)

    # ---------------- 5b. conditioned totals
    Ccf = Cc[fm]
    TEc = totals(Ccf, grp)
    TEc_served = totals(Cc[okm], grp_all[okm])
    D3c = dp3(Ccf, Ic[fm], grp, plans_c, A)

    # ---------------- 5c. flag-set tests over the population (full records via the engine's own entry point)
    recs = FC._forecast_many(prof_e, MV, str(O), None, GEN)
    kinds = S.set_index("project_key").loc[keys, "known_kind"].to_numpy()
    kq = S.set_index("project_key").loc[keys, "known_quarter"].to_numpy()
    sum_bad, closed_bad, wd_bad, act_bad, n_pq = [], [], [], [], 0
    for r, k, q_, ok in zip(recs, kinds, kq, okm):
        o = r["outcomes"]
        lab = r["project"]["queue_id"]
        if k == "closed":
            if o["available"] or o.get("status") != CLOSED or r["forecast"]["p_ia"] is not None:
                closed_bad.append(lab)
            continue
        if not o["available"]:
            continue                                  # out of support (engine rule, as in v2)
        for row in o["quarters"]:
            n_pq += 1
            if abs(row["withdraw_pre_ia"] + row["withdraw_post_ia"] + row["cod"] + row["still_waiting"] - 1) > 1e-12:
                sum_bad.append((lab, row["quarter_index"]))
        qs = o["quarters"]
        if k == "withdrawn":
            t = (pd.Period(q_, freq="Q") - O).n if q_ else UPTO
            w = qs[t - 1]["withdraw_pre_ia"] + qs[t - 1]["withdraw_post_ia"]
            side = "withdraw_pre_ia" if o["stage_at_origin"] == "studies" else "withdraw_post_ia"
            if abs(w - 1) > 1e-12 or abs(qs[t - 1][side] - 1) > 1e-12 or (t > 1 and qs[t - 2][side] > 1e-12):
                wd_bad.append(lab)
        if k == "active":
            if qs[UPTO - 1]["withdraw_pre_ia"] + qs[UPTO - 1]["withdraw_post_ia"] > 1e-12:
                act_bad.append(lab)
    pop_kinds = pd.Series(kinds[fm]).value_counts().to_dict()
    TESTS = [
        ("outcomes sum to 1 per project-quarter (withdraw pre + post + COD + still waiting)", not sum_bad,
         f"{n_pq:,} project-quarters checked, {len(sum_bad)} violations"),
        ("closed-queue projects return no forecast", not closed_bad and int((kinds == "closed").sum()) == 509,
         f"{int((kinds == 'closed').sum())} closed-queue projects: outcomes available False, status '{CLOSED}', p_ia None; {len(closed_bad)} violations"),
        ("known-withdrawn projects return withdrawal = 1 (in the right stage and quarter)", not wd_bad,
         f"{int((kinds[okm] == 'withdrawn').sum())} served projects; {len(wd_bad)} violations"),
        ("still-active projects have 0 withdrawal mass in 2026Q1-Q3", not act_bad,
         f"{int((kinds[okm] == 'active').sum())} served projects; {len(act_bad)} violations"),
        ("engine stage / quarters-in-stage == 13g panel profiles (forecast population)", state_ok, f"{int(okm.sum())} served projects"),
        ("engine chain == research chain (13d run_13d) on the same tables, before conditioning", dmax_ref < 1e-12,
         f"max abs diff {dmax_ref:.1e}"),
        ("refit on the patched panel: forecast coefficients vs 13f's fit (~0; wave dummies are fit-only, reported separately)",
         same_index and max(coef.values()) < 0.05,
         "max abs diff " + ", ".join(f"{k} {v:.2e} ({coef_top[k]})" for k, v in coef.items())
         + "; wave dummies " + ", ".join(f"{k} {v[0]:.2e} ({v[1]})" for k, v in coef_wave.items())),
    ]
    # Monte Carlo + parity on one project of each kind (+ the worked examples)
    S_f = S[S.population_flag == "forecast"]

    def first(sel):
        return S_f[sel & ~S_f.q_id.isin(OOS.q_id)].sort_values("q_id").iloc[0]
    ex_rows = {
        "TC2 non-RRI in studies": first((S_f.cycle_group == "TC2 non-RRI") & (S_f.known_kind == "active") & (S_f.stage_2025Q4 == "in studies")),
        "TC1 in studies": first((S_f.cycle_group == "TC1") & (S_f.known_kind == "active") & (S_f.stage_2025Q4 == "in studies")
                                & ~S_f.q_id.isin(nine)),
        "non-cycle holding an IA": first((S_f.cycle_group == "non-cycle") & (S_f.known_kind == "active") & (S_f.stage_2025Q4 == "IA held")),
    }
    extra = {
        "withdrawn, dated (studies)": first((S_f.known_kind == "withdrawn") & (S_f.known_quarter != "") & (S_f.stage_2025Q4 == "in studies")),
        "withdrawn, no date (IA held)": first((S_f.known_kind == "withdrawn") & (S_f.known_quarter == "")),
        "TC2 RRI in studies": first((S_f.cycle_group == "TC2 RRI") & (S_f.known_kind == "active")),
        "closed queue": S[S.population_flag == "closed_queue"].sort_values("q_id").iloc[0],
    }
    allx = {**ex_rows, **extra}
    items = [{"label": f"{k} ({r.q_id})", "source": "existing", "project_id": r.project_key} for k, r in allx.items()]
    prof_x = api.build_profiles(items[:5], A["manifest"]["data_asof"], A["manifest"]["data_version"], min_n=1) + \
        api.build_profiles(items[5:], A["manifest"]["data_asof"], A["manifest"]["data_version"], min_n=1)
    s = sim.simulate_projects(prof_x, model_version=MV, n_paths=10_000, horizon_quarters=40, generated_at=GEN, include_internal=True)
    zmax = {pr["label"]: round(max(m["diff_in_se"] for m in pr["parity"]["metrics"].values()), 2) for pr in s["projects"] if pr.get("simulated")}
    closed_sim = [pr for pr in s["projects"] if not pr.get("simulated")]
    s2 = sim.simulate_projects(prof_x, model_version=MV, n_paths=10_000, horizon_quarters=40, generated_at=GEN)
    TESTS += [
        ("Monte Carlo == exact chain on the v2dp quarter tables (parity gate, 10,000 paths, 40 quarters)",
         s["validation"]["status"] == "passed", f"status {s['validation']['status']}; max |z| by project {zmax}"),
        ("closed-queue project is not simulated", len(closed_sim) == 1 and closed_sim[0]["reason"] == "queue_closed",
         f"reason {closed_sim[0]['reason'] if closed_sim else None}"),
        ("simulation reproducible (same request -> same output_sha256)", s2["output_sha256"] == s["output_sha256"], s2["output_sha256"][:16]),
    ]
    # API: meta + outcomes for the three worked examples
    meta = api.handle({"action": "meta"})["result"]
    TESTS.append(("API meta with the flag set: default model pjm_beta_v2dp, v2 and v1 still offered",
                  meta["model_version"] == MV and "pjm_beta_v2" in meta["models_available"] and "outputs" in meta,
                  f"models_available {meta['models_available']}; scenarios {[x['scenario_id'] for x in meta['simulation']['scenarios']]}"))
    ex_items = items[:3]
    resp = api.handle({"action": "outcomes", "profiles": ex_items, "n_paths": 10_000, "horizon_quarters": 40})
    assert resp["ok"], resp
    res = resp["result"]
    TESTS.append(("API outcomes (v2dp): additive fields present, existing fields unchanged in name",
                  all(all(k in p for k in ("cycle_group", "rri", "population_flag",
                                                                                    "known_status_2026q3", "next_dp", "label", "project",
                                                                                    "support", "confidence", "outcomes", "simulation"))
                      for p in res["projects"]) and len(res["warnings"]) == 3 and res["validation"]["status"] == "passed",
                  f"{len(res['projects'])} projects; warnings {len(res['warnings'])}; validation {res['validation']['status']}"))
    v2r = api.handle({"action": "outcomes", "model_version": "pjm_beta_v2", "profiles": ex_items[:1], "n_paths": 1000, "horizon_quarters": 12})
    TESTS.append(("API outcomes with model_version=pjm_beta_v2 under the flag: no v2dp fields",
                  v2r["ok"] and "warnings" not in v2r["result"] and "cycle_group" not in v2r["result"]["projects"][0],
                  "v2 response keys unchanged"))
    (DIR / "ticket13g_api_examples.json").write_text(json.dumps(res, indent=1, default=str) + "\n")

    # ---------------- CSVs
    TCSV = pd.concat([T13.assign(view="13f published"), T13_adj.assign(view="13f adjusted (9 TC1 -> engine)"),
                      TEu.assign(view="engine v2dp, before conditioning"), TEc.assign(view="engine v2dp, after conditioning")])
    TCSV.to_csv(DIR / "ticket13g_totals.csv", index=False)
    pd.concat([D3u.assign(view="before conditioning"), D3c.assign(view="after conditioning")]).to_csv(DIR / "ticket13g_tc2_dp3.csv", index=False)
    held9.to_csv(DIR / "ticket13g_tc1_nine.csv", index=False)
    pd.DataFrame(TESTS, columns=["test", "pass", "detail"]).to_csv(DIR / "ticket13g_tests.csv", index=False)
    # engine-format forecast CSV (conditioned), forecast population
    rows = []
    for r in recs:
        o = r["outcomes"]
        if not o["available"]:
            continue
        for x in o["quarters"]:
            rows.append(dict(queue_id=r["project"]["queue_id"], project_key=r["project"]["project_id"], model_version=MV,
                             scenario_id=o["scenario_id"], origin=o["origin"], as_of=o["as_of"], stage_at_origin=o["stage_at_origin"],
                             cycle_group=o["cycle_group"], known_status_2026q3=o["known_status_2026q3"],
                             quarter_index=x["quarter_index"], quarter=x["quarter"], **{k: x[k] for k in KEYS},
                             beyond_validated=";".join(x["beyond_validated"])))
    pd.DataFrame(rows).to_csv(DIR / "ticket13g_forecast_2025q4.csv", index=False)

    # ---------------- report
    suites = None
    if a.suite_logs:
        suites = pd.concat([suite_summary(a.suite_logs, "base"), suite_summary(a.suite_logs, "after")])
        diffp = Path(a.suite_logs) / "byte_identity.txt"
        byte_txt = diffp.read_text() if diffp.exists() else "(byte_identity.txt missing)"
    write_report(R, dict(PT=PT, SP=SP, S=S, TC1C=TC1C, held9=held9, coef=coef, coef_top=coef_top, coef_wave=coef_wave, REP=REP, adj9=adj9, D3u=D3u, D3c=D3c, TEc=TEc,
                         TEu=TEu, T13=T13, TEc_served=TEc_served, OOS=OOS, TESTS=TESTS, res=res, ex_rows=ex_rows, rep_diff=rep_diff, dp3_diff=dp3_diff,
                         pos_eff=pos_eff, pos_all=pos_all, pop_kinds=pop_kinds, suites=suites, byte_txt=byte_txt if a.suite_logs else None,
                         A=A, m2=m2, dmax_ref=dmax_ref))
    print(f"done ({time.time() - T0:.0f}s)")


ENGINE_FILES = [
    ("research/pjm_quarterly/engine/v2dp.py", "new: the pjm_beta_v2dp model version (DP layer B, known-status layer, "
                                               "actual-2025Q4 queue position, time-varying chain + Monte Carlo runner, "
                                               "artifact build/load)"),
    ("research/pjm_quarterly/engine/artifact.py", "register MODEL_VERSION_V2DP; is_v2() also true for v2dp (same v2 code "
                                                   "paths), is_v2dp(); load_artifact() loads the v2dp extras"),
    ("research/pjm_quarterly/engine/forecast.py", "v2dp hooks (gated on is_v2dp): known status in _plan, v2dp chain in "
                                                   "_simulate_many_v2, additive outcome fields, _assemble hook (queue-position provenance, "
                                                   "closed-queue copy)"),
    ("research/pjm_quarterly/engine/simulate.py", "v2dp scenario/horizon entries; time-varying path runner for v2dp; "
                                                   "'queue_closed' not-simulated reason"),
    ("research/pjm_quarterly/engine/api.py", "v2dp offered only when PJM_ENGINE_MODEL=pjm_beta_v2dp; outcomes accepts v2dp "
                                              "and adds the additive fields and warnings"),
]


def write_report(R, X):
    L = []
    w = L.append
    A = X["A"]
    w("# Ticket 13g: v2dp-B in the engine behind PJM_ENGINE_MODEL=pjm_beta_v2dp\n")
    w(f"Branch model-v2, pinned env (model/.venv, Python {A['manifest']['dependencies']['python']} / pandas "
      f"{A['manifest']['dependencies']['pandas']}). No commits. Engine default stays pjm_beta_v2. Script: "
      f"`out/dp/ticket13g.py`. Artifact `{v2dp.MODEL_VERSION_V2DP}` (data version `{v2dp.DATA_VERSION_V2DP}`, "
      f"git-ignored under research/pjm_quarterly/outputs/engine).\n")
    w("## Summary\n")
    t = {r[0]: r for r in X["TESTS"]}
    allpass = all(r[1] for r in X["TESTS"])
    w(f"- Flag set: {sum(r[1] for r in X['TESTS'])}/{len(X['TESTS'])} v2dp checks pass." + ("" if allpass else " **Some failed (see Tests).**"))
    if X["suites"] is not None:
        w("- Flag unset: suite results and byte-identity are under Tests (from the runner logs).")
    w(f"- Reproduction (before conditioning): the engine matches 13f within {X['rep_diff']:.2f} projects on every group "
      f"total at 4/8/12q, once 13f is adjusted for the 9 TC1 projects. TC2 DP3 matches within {X['dp3_diff']:.4f}.")
    tec = X["TEc"].set_index(["group", "horizon_q"])
    w(f"- After the 2026Q3 known-status update, the 750 forecast projects are expected to have "
      + ", ".join(f"{tec.loc[('all', h), 'withdraw_pre_ia']:.1f}" for h in (4, 8, 12)) + " withdrawals before IA at 4/8/12q, with "
      + ", ".join(f"{tec.loc[('all', h), 'still_waiting']:.1f}" for h in (4, 8, 12)) + " still waiting.")
    d3 = X["D3c"].set_index("group")
    w(f"- TC2 DP3 ({d3.quarter.iloc[0]}), after conditioning: non-RRI {d3.loc['TC2 non-RRI', 'expected_withdrawals']:.1f} expected "
      f"withdrawals out of {d3.loc['TC2 non-RRI', 'expected_exposed']:.1f} exposed; RRI {d3.loc['TC2 RRI', 'expected_withdrawals']:.2f} "
      f"out of {d3.loc['TC2 RRI', 'expected_exposed']:.1f}.")
    SP = X["SP"]
    nW = int(SP.export_raw_status.eq("Withdrawn").sum())
    w(f"- **Correction to the ticket:** of the 9 open-queue projects 13f counted as 'withdrawn with no date', only {nW} are "
      f"Withdrawn in the export. The other {len(SP) - nW} are '{SP[~SP.export_raw_status.eq('Withdrawn')].export_raw_status.iloc[0]}' "
      f"with no date: 13f's check counted every 'unknown: censored at 2025Q4' row, and its label was wrong. "
      f"The {nW} became known_withdrawn_by_2026q3 with no quarter. The in-service ones get known_status 'in service by 2026Q3' "
      f"and no conditioning, because the ticket defines none for in-service projects. This is a decision for you.\n")

    w("## 1. Patches\n")
    PT = X["PT"]
    w(f"`out/dp/ticket13g_tc1_ia_patch.csv` ({len(PT)} rows) holds every dated TC1 agreement from 13d (FERC effective dates in "
      f"ticket13d_gia_pdf_dates.csv, with 13d's date rules as in ticket13d_survivors.csv). "
      f"{int(PT.applies_to_panel.sum())} change the 2025Q4-origin panel. The rest are kept for reference with the reason in `note`:")
    w("\n" + md(PT.groupby("note").size().rename("n").reset_index(), "{:.0f}"))
    w("\nThe patch is applied in `engine/v2dp.patched_panel()` when the artifact is built. Each patched row's 2025Q4 studies "
      "row gets outcome = IA (ia_source = ticket13g_tc1_pdf), and the records snapshot gets ia_q = 2025Q4. "
      "out/dp/panel_pjm_v2q.parquet is not modified.\n")
    w("The 9 flagged TC1 projects now hold an IA at 2025Q4:\n")
    w("\n" + md(X["held9"], "{:.0f}"))
    w("\nTC1 forecast projects by stage at 2025Q4:\n")
    w("\n" + md(X["TC1C"], "{:.0f}"))
    w(f"\n`out/dp/ticket13g_status_patch.csv` lists the open-queue projects whose export status has no date:\n")
    w("\n" + md(SP[["q_id", "cycle_group", "stage_2025Q4", "export_raw_status", "known_status_2026q3"]], "{:.0f}"))
    w(f"\nKnown status of the 750 forecast projects (`ticket13g_project_status.csv`, copied into the artifact): "
      + ", ".join(f"{k} {v}" for k, v in sorted(X["pop_kinds"].items())) + ". The 509 closed-queue projects are `closed`.\n")

    w("## 2. Model version pjm_beta_v2dp\n")
    w("- Base: model_v2 refit on the v2q panel plus the patch (train 2005Q1-2025Q4), using v2q's in-studies and post-IA hazards "
      "(observed 2021+ post-IA withdrawal, as in v2). Max abs difference from 13f's fit in the coefficients used in forecasts, by stage: "
      + ", ".join(f"{k} {v:.3f} ({X['coef_top'][k]})" for k, v in X["coef"].items()) + ". The fit-only wave dummies differ by up to "
      + ", ".join(f"{k} {v[0]:.3f} ({v[1]})" for k, v in X["coef_wave"].items()) + ". The differences are not exactly 0 because "
      "the 9 new 2025Q4 IAs are training events. The TC1 2025Q4 wave dummy absorbs most of the change, and it is 0 in forecasts.")
    w("- DP layer: variant B. The artifact carries copies of dp_production.json, dp_schedule.json and population.json, plus "
      "project_status.csv and dp_extras.json. These are hashed in the manifest and read at load time. engine/v2dp.py "
      "contains no rates or dates.")
    w("- Registration: `PJM_ENGINE_MODEL=pjm_beta_v2dp` makes v2dp the default and adds it to models_available. "
      "With the variable unset, the API offers exactly v1 and v2, as before. Build: `python -m engine.v2dp`, run from "
      "research/pjm_quarterly. It follows build_artifact_v2: fits pickle, peers, ref_pos_v1 (copied from v2; v2dp uses it only for user-defined profiles), "
      "support thresholds, registry, config, c_hazards, warnings and a manifest with file and code hashes.")
    w("- IA-date variants: base_observed only. Every output's basis block carries `ia_date_sensitivity_note: \"not "
      "available for v2dp ...\"`. The `ia_date_sensitivity` rows keep `central`, with `lo`/`hi` set to null.")
    w("- **Queue position (decision for you):** v1 and v2 hold every profile at ref_pos_v1. v2dp uses each 2025Q4 queue project's "
      "actual mw_ahead/n_ahead at the origin instead (v2q panel), because those are the covariates the model is fit on and that "
      "13f's production forecast used. ref_pos_v1 stays for user-defined profiles. This is recorded in config.queue_position_policy, "
      "provenance.queue_position (`actual_2025Q4` / `ref_pos_v1`), drivers.held_constant.queue_position.v2dp and outcomes.queue_position. "
      f"With ref_pos_v1 instead, the 13f reproduction fails: group totals move by up to {X['pos_eff']:.1f} projects for withdrawals "
      f"before IA, and by up to {X['pos_all']:.1f} on any output (non-cycle COD at 12q falls from about 111 to 83). See the reproduction table.\n")

    O_ = X["OOS"]
    w(f"- Support check: {len(O_)} of the 750 fail the engine's existing support check, which v2 applies too (`ticket13g_out_of_support.csv`). "
      f"These are MW outside the 1st-99th percentile for the technology ({int(O_.reasons.str.contains('percentile').sum())}) "
      f"or more than 40 quarters in stage ({int(O_.reasons.str.contains('quarters in stage').sum())}). "
      "They return `outcomes.available = false` as in v2. By group: "
      + ", ".join(f"{g} {n}" for g, n in O_.cycle_group.value_counts().items()) + ". 13f forecast them. To keep the "
      "750-project totals and the reproduction like-for-like, the script adds them with the same v2dp arithmetic (actual 2025Q4 position, "
      "as v2dp) outside the engine.")
    w("- 'IA Executed' with no date: " + str(int(X["S"].query("population_flag == 'forecast'").ia_executed_undated.sum()))
      + " forecast projects have this LBNL phase but no IA date. v2 does not model them (signed_undated). v2dp follows the v2q panel "
      "(and 13f) and forecasts them from studies; each one's outcomes carry `ia_undated_note`. **This is a decision for you:** "
      "it keeps 13f's population, but it differs from v2's rule.\n")
    w("## 3. Known status as of 2026Q3 (origin stays 2025Q4)\n")
    w("- closed_queue: `outcomes.available = false` and `status = \"queue closed (moved to Cycle 1)\"`. These projects get no forecast and no "
      "simulation (reason `queue_closed`). The project block (MW, quarters in queue, quarters in stage) is filled as before.")
    w("- Withdrawn by 2026Q3: degenerate quarter tables, with stay = 1 until the withdrawal quarter and withdrawal = 1 in it. A project "
      "in studies at origin withdraws before IA, and one holding an IA withdraws after IA. The quarter comes from the export date; "
      "undated withdrawals use quarter 3 (2026Q3) and are labelled 'by 2026Q3'.")
    w("- Active at 2026Q3: exact conditioning on no withdrawal in 2026Q1-Q3. This is an h-transform of the quarter tables "
      "(withdrawal set to 0, with the remaining transitions reweighted by the probability of no withdrawal through 2026Q3). "
      "The paths without withdrawal keep their relative weights, which renormalises them exactly. IA is not conditioned. "
      "The deterministic chain and the Monte Carlo use the same conditioned tables.")
    w(f"- `as_of = \"{ASOF}\"` is set on the outcomes block, on each output's basis and on config.output_basis (meta).\n")

    w("## 4. API (/api/compare/outcomes, v2dp only, additive)\n")
    w("Each project in the response now carries `cycle_group`, `rri`, `population_flag`, `known_status_2026q3` and `next_dp` "
      "{name, quarter, withdrawal_share, n_exposed, p_exposed, p_withdraw_at_dp, n_exposed_note}. "
      "n_exposed is the expected number of the project's cycle group in studies at the start of the DP quarter "
      "(forecast population, after conditioning), and p_exposed is this project's own probability. The same fields are in "
      "`outcomes`, along with `as_of`, `known_status_note` and `dp_warnings`. The response gets a top-level `warnings` list "
      "with one line each:\n")
    for x in X["res"]["warnings"]:
        w(f"- {x}")
    w("\nAll existing fields are kept with the same meaning. The only value changes are `scenario_id` = \"pjm.v2dp.default\" "
      "and the null lo/hi above. A pjm_beta_v2 request gets the v2 response unchanged.\n")

    w("## 5. Tests\n")
    if X["suites"] is not None:
        w("Flag unset (base = before any engine edit, after = with the 13g changes). The ticket's 'web compare 7/7' is the "
          "fourth file of `npm run test:compare`, which runs 4 test files:\n")
        w("\n" + md(X["suites"], "{:.0f}"))
        w("\nByte identity of the flag-unset outputs:\n")
        w("```\n" + X["byte_txt"].strip() + "\n```\n")
    w("Flag set (`PJM_ENGINE_MODEL=pjm_beta_v2dp`):\n")
    w("\n" + md(pd.DataFrame(X["TESTS"], columns=["test", "pass", "detail"]), "{:.0f}"))
    w("\n### Reproduction of 13f (before conditioning)\n")
    w("Withdrawals before IA and still waiting, all 750 forecast projects:\n")
    w("\n" + md(X["REP"]))
    w("\n**Adjustment for the 9 TC1 changes:** 13f had these 9 projects in studies. Its layer let them sign at "
      "the measured lag (k = 1: 86% conditional, k = 2: the rest), with withdrawals only through the model in-studies rate. They now hold an IA "
      "from 2025Q4 and follow v2's post-IA hazards. The adjustment replaces 13f's rows for the 9 with the engine's rows. "
      "Its effect on TC1 group totals (adjusted minus published):\n")
    w("\n" + md(X["adj9"]))
    w(f"\nEngine before conditioning vs 13f adjusted: max |diff| over every group x {{4,8,12}}q x output = {X['rep_diff']:.3f} "
      f"projects (tolerance 0.5). The remaining gap is the refit (the 9 new IA "
      f"events are training data). On identical tables, the engine chain equals the research chain to {X['dmax_ref']:.0e}.\n")
    w("TC2 DP3, before conditioning (13f: non-RRI exposed 121.04 / withdrawals 40.04; RRI 22.13 / 2.21):\n")
    w("\n" + md(X["D3u"].drop(columns=["view"], errors="ignore")))
    w("\n### After conditioning (known status 2026Q3)\n")
    w("All 750 forecast projects. The 17 out-of-support projects use the same v2dp arithmetic, computed by the script; "
      "the engine does not serve them:\n")
    w("\n" + md(X["TEc"][X["TEc"].group == "all"].drop(columns=["group"])))
    srv = X["TEc_served"]
    w(f"\nServed by the engine only (n = {int(srv[srv.group == 'all'].n.iloc[0])}):\n")
    w("\n" + md(X["TEc_served"][X["TEc_served"].group == "all"].drop(columns=["group"])))
    w("\nBy group:\n")
    w("\n" + md(X["TEc"][X["TEc"].group != "all"]))
    w("\nTC2 DP3 expected withdrawals after conditioning:\n")
    w("\n" + md(X["D3c"]))
    w("\n### Worked API examples (`ticket13g_api_examples.json`)\n")
    for p in X["res"]["projects"]:
        o = p["outcomes"]
        qs = {x["quarter_index"]: x for x in o["quarters"]}
        w(f"**{p['label']}**: cycle_group {p['cycle_group']}, rri {p['rri']}, population_flag {p['population_flag']}, "
          f"known_status_2026q3 '{p['known_status_2026q3']}', stage at origin {o['stage_at_origin']}.")
        w(f"- next_dp: {json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in (p['next_dp'] or {}).items() if k != 'n_exposed_note'}) if p['next_dp'] else 'none (no DP after 2026Q3 for this project)'}")
        rows = [dict(quarter=qs[k]["quarter"], k=k, **{kk: qs[k][kk] for kk in KEYS}) for k in (1, 3, 4, 5, 8, 12, 20, 40)]
        w("\n" + md(pd.DataFrame(rows), "{:.3f}"))
        w(f"- dp_warnings: {[x['code'] for x in o.get('dp_warnings', [])]}; simulation parity: {p['simulation'].get('parity', {}).get('status')}\n")

    w("## 6. Engine files changed\n")
    for f, why in ENGINE_FILES:
        w(f"- `{f}`: {why}")
    w("\nNo UI/web code, model/pjmq code or source data was changed. New out/dp files: ticket13g.py, ticket13g_tc1_ia_patch.csv, "
      "ticket13g_status_patch.csv, ticket13g_project_status.csv, ticket13g_dp_warnings.json, ticket13g_totals.csv, "
      "ticket13g_tc2_dp3.csv, ticket13g_tc1_nine.csv, ticket13g_tests.csv, ticket13g_forecast_2025q4.csv, "
      "ticket13g_api_examples.json and ticket13g_report.md. The project-level CSVs and JSON are LBNL/PJM derivatives: do not commit them.\n")
    (DIR / "ticket13g_report.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

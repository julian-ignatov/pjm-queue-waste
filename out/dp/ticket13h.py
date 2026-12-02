"""Ticket 13h: v2dp start-state fixes (IA executed without a date, in service), then a freeze check.

1. The executed IAs with no IA date start in the post-IA state at 2025Q4 (time since IA = 0), not in studies.
   New patch file out/dp/ticket13h_ia_undated_patch.csv (read by engine/v2dp.build_records); the training panel is
   unchanged, so the fit is identical to 13g's.
2. Projects in service by 2026Q3 in the PJM export: COD with probability 1 in their quarter (undated: 2026Q3), the
   same handling as known withdrawals. out/dp/ticket13h_project_status.csv = 13g's status table with the 13h start
   state.
   The 17 projects outside the engine's support check stay excluded and now return the status
   "not supported (MW out of range or >40 quarters in stage)".
3. 13g's checks again (flag set here; flag unset from the runner logs in --suite-logs), the updated totals after
   the 2026Q3 update, and the move from 13g's totals split into fix 1 and fix 2.
4. Freeze check: every file pjm_beta_v2dp depends on, with path, hash, git state and whether it may be committed
   (out/dp/ticket13h_freeze_manifest.csv).
5. out/dp/ticket13h_report.md.

Run from the repo root:  model/.venv/bin/python out/dp/ticket13h.py --suite-logs <dir with base_/h13_ logs>
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

os.environ["PJM_ENGINE_MODEL"] = "pjm_beta_v2dp"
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


G = _load("ticket13g", "ticket13g.py")                   # 13g helpers (its main() is not run)
C13, D13, B13, M2, SC = G.C13, G.D13, G.B13, G.M2, G.SC
os.chdir(RQ)

from engine import api, artifact as AR, forecast as FC, v2dp  # noqa: E402
from engine import simulate as sim  # noqa: E402
from pjmq.features import tech_group  # noqa: E402

MV, O, H, GEN, UPTO, KEYS, GROUPS = G.MV, G.O, G.H, G.GEN, G.UPTO, G.KEYS, G.GROUPS
CLOSED = G.CLOSED
md, totals, dp3 = G.md, G.totals, G.dp3
OUT_KEYS = ["withdraw_pre_ia", "ia", "withdraw_post_ia", "cod", "still_waiting"]     # the ticket's order


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ================================================================================================================
# 1-2. patch + status files
# ================================================================================================================
def undated_patch(S13g, prq, prof1, act1):
    pr = prq.set_index("project_key")
    qis = pd.Series(prof1.quarters_in_stage.to_numpy(), index=act1.project_key.to_numpy())
    U = S13g[S13g.ia_executed_undated == "True"].copy()
    U = U.assign(queue_prefix=U.q_id.str.split("-").str[0], type_clean=U.project_key.map(pr.type_clean).astype(str),
                 tech=tech_group(U.project_key.map(pr.type_clean)).to_numpy(), mw=U.project_key.map(pr.mw_1).astype(float),
                 lbnl_ia_phase=U.project_key.map(pr.IA_phase_clean).astype(str),
                 quarters_in_studies_2025Q4_before=U.project_key.map(qis).astype(int),
                 stage_2025Q4_before="in studies", assumed_ia_q="2025Q4", time_since_ia_q=0,
                 note=v2dp.IA_UNDATED_NOTE, source="LBNL IA_phase_clean 'IA Executed', no IA date (Ticket 13h)")
    assert (U.lbnl_ia_phase == "IA Executed").all() and (U.stage_2025Q4 == "in studies").all()
    cols = ["q_id", "project_key", "cycle_group", "queue_prefix", "type_clean", "tech", "mw", "population_flag", "known_kind",
            "known_status_2026q3", "stage_2025Q4_before", "quarters_in_studies_2025Q4_before", "assumed_ia_q", "time_since_ia_q",
            "note", "source"]
    U = U[cols].sort_values("q_id")
    U.to_csv(v2dp.IA_UNDATED_PATCH, index=False)
    return U


def status_13h(S13g, U):
    S = S13g.copy()
    m = S.project_key.isin(U.project_key)
    S["start_state_2025Q4"] = np.where(m, "post-IA at 2025Q4 (" + v2dp.IA_UNDATED_NOTE + ")", "")
    S.loc[m, "stage_2025Q4"] = "IA held"
    S["known_rule"] = S.known_kind.map({"closed": "not forecast", "withdrawn": "withdrawal = 1 in its quarter",
                                        "in_service": "COD = 1 in its quarter", "active": "no withdrawal in 2026Q1-Q3",
                                        "unknown": "none"}).fillna("none")
    S.to_csv(v2dp.STATUS_SRC, index=False)
    return S


# ================================================================================================================
# script arithmetic (same functions as the engine) for the 13g -> fix 1 -> fix 2 split and the 17 out-of-support
# ================================================================================================================
def script_cum(A, pf, cyc, rri, kinds, kqs, in_service_known):
    T = M2.transition_tables(A["fits"]["base_observed"], pf, apply_c=True)
    n = len(pf)
    C, I = np.zeros((n, H, 5)), np.zeros((n, H))
    for j in range(n):
        k = kinds[j] if (kinds[j] != "in_service" or in_service_known) else "none"
        plan = {"dp": {"cycle": cyc[j], "rri": bool(rri[j]), "known_kind": k, "known_quarter": kqs[j]}, "origin": O,
                "covs": {"base_observed": {"stage": pf.stage.iloc[j]}}}
        Tt = v2dp.plan_tables(A, plan, T[j], H, True)
        ch = v2dp.exact_chain_tv(Tt, 0 if pf.stage.iloc[j] == "studies" else 1, int(pf.quarters_in_stage.iloc[j]), H)
        c = M2.cumulative_outcomes(ch)
        C[j] = np.c_[[c[x] for x in KEYS]].T
        I[j] = ch["in_studies"]
    return C, I


def ordered(T):
    return T[["group", "n", "horizon_q", "quarter"] + OUT_KEYS]


# ================================================================================================================
# 4. freeze check
# ================================================================================================================
def git_state(path):
    rel = str(Path(path).relative_to(ROOT))
    if subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT, capture_output=True).returncode == 0:
        d = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return "tracked, modified" if d else "tracked, clean"
    ign = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode == 0
    return "untracked, git-ignored" if ign else "untracked"


PID = re.compile(rb"\b(?:[A-Z]{1,2}\d?-\d{3}|PJM\|PJM\|)")


def has_project_ids(p):
    p = Path(p)
    if p.suffix in (".pkl", ".parquet"):
        return True
    if p.suffix in (".py", ".md"):
        return False
    try:
        return bool(PID.search(p.read_bytes()))
    except Exception:
        return True


def runtime_modules():
    """Repo modules imported by the engine when it serves v2dp (fresh process: meta + outcomes + simulate)."""
    code = ("import os, sys, json; os.environ['PJM_ENGINE_MODEL']='pjm_beta_v2dp'; sys.path.insert(0, '.');"
            "from engine import api; api.handle({'action': 'meta'});"
            "api.handle({'action': 'outcomes', 'profiles': [{'label': 'a', 'source': 'existing', 'project_id': 'PJM|PJM|AG2-014'}],"
            " 'n_paths': 500, 'horizon_quarters': 12});"
            "from engine import registry, support; from pjmq.features import tech_group; from pjmq.model import STAGES;"
            "print(json.dumps(sorted({getattr(m, '__file__', None) or '' for m in list(sys.modules.values())})))")
    r = subprocess.run([sys.executable, "-c", code], cwd=RQ, capture_output=True, text=True)
    files = json.loads(r.stdout.strip().splitlines()[-1])
    return sorted({str(Path(f).resolve()) for f in files if f and str(Path(f).resolve()).startswith(str(ROOT))
                   and "/.venv/" not in f})


def freeze(A, driver_modules):
    rows = []

    def add(group, p, role):
        p = Path(p)
        if not p.exists():
            rows.append(dict(group=group, path=str(p.relative_to(ROOT)), role=role, sha256="MISSING", bytes=0, git="", project_level=None))
            return
        rows.append(dict(group=group, path=str(p.relative_to(ROOT)), role=role, sha256=sha(p)[:16], bytes=p.stat().st_size,
                         git=git_state(p), project_level=has_project_ids(p)))
    rt = runtime_modules()
    for f in rt:
        g = "1 engine code (runtime)" if "/engine/" in f else "2 model code (runtime)"
        add(g, f, "imported when v2dp serves (meta, outcomes, simulation) or builds")
    for f in sorted(set(driver_modules) - set(rt)):
        add("7 build + report scripts", f, "driver chain (not the engine): writes the patch/status/warnings files and the report")
    for f in v2dp.DP_FILES:
        add("3 DP configs", DIR / f, "DP shares, schedule, lag, population rule; copied into the artifact, read at load")
    add("4 patches + status", v2dp.IA_PATCH, "TC1 IA dates (13g)")
    add("4 patches + status", v2dp.IA_UNDATED_PATCH, "undated executed IAs: start post-IA at 2025Q4 (13h)")
    add("4 patches + status", v2dp.STATUS_SRC, "known status 2026Q3, cycle group, RRI, 2025Q4 position (13h)")
    add("4 patches + status", v2dp.WARN_SRC, "warning lines, next-DP exposure, as_of (13h)")
    add("4 patches + status", DIR / "ticket13g_status_patch.csv", "open-queue export statuses with no date (13g; documentation)")
    for f in ("panel_pjm_v2q.parquet", "projects_pjm_v2q.pkl"):
        add("5 source data (build)", DIR / f, "v2q panel / projects (Ticket 13a); training data and records snapshot")
    for f in ("config.json", "ref_pos_v1.json", "c_hazards.json", "warnings.json", "manifest.json"):
        add("5 source data (build)", AR.ARTIFACTS / AR.MODEL_VERSION_V2 / f, "read from the pjm_beta_v2 artifact by build_artifact_v2dp")
    d = AR.ARTIFACTS / MV
    for f in sorted(d.iterdir()):
        add("6 artifact (generated)", f, "pjm_beta_v2dp artifact")
    s = AR.SNAPSHOTS / v2dp.DATA_VERSION_V2DP
    for f in sorted(s.iterdir()):
        add("6 artifact (generated)", f, f"data snapshot {v2dp.DATA_VERSION_V2DP}")
    F = pd.DataFrame(rows)

    def commit(r):
        if r.group.startswith("6"):
            return "no: generated (rebuild with `python -m engine.v2dp`); engine outputs are never committed"
        if r.group.startswith("5") and "artifacts" in r.path:
            return "no: pjm_beta_v2 artifact (generated); pin by its manifest hash"
        if r.project_level:
            return "no: project-level LBNL/PJM derivative"
        return "yes"
    F["commit"] = F.apply(commit, axis=1)
    F = F.sort_values(["group", "path"]).reset_index(drop=True)
    F.to_csv(DIR / "ticket13h_freeze_manifest.csv", index=False)
    return F


# ================================================================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite-logs", default=None)
    a = ap.parse_args()

    # ---------------- inputs (13g state)
    A13g = AR.load_artifact(MV)                                    # the 13g artifact, before the rebuild
    fit13g = {st: A13g["fits"]["base_observed"][st]["params"].copy() for st in A13g["fits"]["base_observed"]}
    Pq, prq, _, _ = B13.load()
    fits13f = M2.fit(M2.prepare_panel(Pq), (SC.TRAIN_START, str(O)))
    Pp, pt = v2dp.patched_panel()
    act1 = C13.simulate.active_after(M2.prepare_panel(Pp), str(O)).reset_index(drop=True)
    prof1 = C13.simulate.profiles_from_rows(act1)
    S13g = pd.read_csv(DIR / "ticket13g_project_status.csv", dtype=str, keep_default_na=False)
    assert (S13g.set_index("project_key").loc[act1.project_key].index == act1.project_key).all()

    # ---------------- 1-2. patch + status
    U = undated_patch(S13g, prq, prof1, act1)
    S = status_13h(S13g, U)
    Sx = S.set_index("project_key")
    keys = act1.project_key.tolist()
    fm = (Sx.loc[keys, "population_flag"] == "forecast").to_numpy()
    grp_all = Sx.loc[keys, "cycle_group"].to_numpy()
    und_all = act1.project_key.isin(U.project_key).to_numpy()
    prof13h = prof1.copy()
    prof13h.loc[und_all, "stage"] = "ia"
    prof13h.loc[und_all, "quarters_in_stage"] = 1
    INS = S[(S.population_flag == "forecast") & (S.known_kind == "in_service")].copy()
    pr = prq.set_index("project_key")
    INS = INS.assign(type_clean=INS.project_key.map(pr.type_clean).astype(str), mw=INS.project_key.map(pr.mw_1).astype(float),
                     quarter_used=np.where(INS.known_quarter == "", "2026Q3 (by 2026Q3, no date)", INS.known_quarter),
                     ia_undated=INS.project_key.isin(U.project_key))
    G.warnings_json(S, {}, path=v2dp.WARN_SRC)
    print(f"1-2. undated IA patch {len(U)} rows ({int((U.population_flag == 'forecast').sum())} forecast); in service {len(INS)} "
          f"({time.time() - T0:.0f}s)", flush=True)

    # ---------------- build pass 1
    v2dp.build_artifact_v2dp()
    A = G.reload_engine()
    fa = A["fits"]["base_observed"]
    same_fit_13g = all(np.array_equal(fa[st]["params"].to_numpy(), fit13g[st].to_numpy()) for st in fa)

    def _cd(st, wave):
        d = (fa[st]["params"] - fits13f[st]["params"]).abs()
        m = d.index.astype(str).str.startswith("wave_")
        d = d[m] if wave else d[~m]
        return float(d.to_numpy().max()) if d.size else 0.0, (str(d.stack().idxmax()) if d.size and d.to_numpy().max() > 0 else "-")
    coef = {st: _cd(st, False) for st in fa}
    coef_wave = {st: _cd(st, True) for st in fa}

    # ---------------- engine over the 2025Q4 population
    prof_e, plans_u, runs_u = G.engine_run(A, keys, condition=False)
    _, plans_c, runs_c = G.engine_run(A, keys, condition=True)
    Cu, Iu = G.cum_array(plans_u, runs_u, A)
    Cc, Ic = G.cum_array(plans_c, runs_c, A)
    okm = np.array([pl["model_ok"] for pl in plans_c])
    assert not (okm & ~fm).any()
    oos = fm & ~okm
    OOS = pd.DataFrame([dict(q_id=act1.q_id[i], cycle_group=grp_all[i], technology=plans_c[i]["p"].technology, mw=plans_c[i]["p"].mw,
                             stage_2025Q4=Sx.loc[keys[i], "stage_2025Q4"], reasons="; ".join(plans_c[i]["sup"]["reasons"]))
                        for i in np.where(oos)[0]])

    # script arithmetic for the 750: 13g (a), fix 1 (b), fix 1 + 2 (c)
    fidx = np.where(fm)[0]
    cyc = act1.cycle.to_numpy()[fidx]
    rri = act1.is_rri.fillna(False).to_numpy(bool)[fidx]
    kinds = Sx.loc[keys, "known_kind"].to_numpy()
    kq = Sx.loc[keys, "known_quarter"].to_numpy()
    qid_f = act1.q_id.to_numpy()[fidx]                          # profile_rows derives tc_group from q_id
    pf_g = prof1.iloc[fidx].reset_index(drop=True).assign(q_id=qid_f)
    pf_h = prof13h.iloc[fidx].reset_index(drop=True).assign(q_id=qid_f)
    Ca, _ = script_cum(A, pf_g, cyc, rri, kinds[fidx], kq[fidx], False)
    Cb, _ = script_cum(A, pf_h, cyc, rri, kinds[fidx], kq[fidx], False)
    Ccs, Ics = script_cum(A, pf_h, cyc, rri, kinds[fidx], kq[fidx], True)
    Cus, Ius = script_cum(A, pf_h, cyc, rri, np.array(["none"] * len(fidx)), kq[fidx], True)
    srv = okm[fm]
    d_engine_script = float(max(np.abs(Cc[fm][srv] - Ccs[srv]).max(), np.abs(Cu[fm][srv] - Cus[srv]).max()))
    Cc[fidx[~srv]], Ic[fidx[~srv]] = Ccs[~srv], Ics[~srv]            # the 17: same arithmetic, not served
    Cu[fidx[~srv]], Iu[fidx[~srv]] = Cus[~srv], Ius[~srv]
    grp = grp_all[fm]
    T13g_pub = pd.read_csv(DIR / "ticket13g_totals.csv")
    T13g_pub = T13g_pub[T13g_pub.view == "engine v2dp, after conditioning"].drop(columns="view").reset_index(drop=True)
    Ta, Tb, Tc = totals(Ca, grp), totals(Cb, grp), totals(Cc[fm], grp)
    d_13g = float((Ta[OUT_KEYS] - T13g_pub[OUT_KEYS]).abs().max().max())
    D3c = dp3(Cc[fm], Ic[fm], grp, plans_c, A)
    D3g = pd.read_csv(DIR / "ticket13g_tc2_dp3.csv")
    D3g = D3g[D3g.view == "after conditioning"].set_index("group")
    exposure = {r.group: {"DP3": {"n_exposed": round(float(r.expected_exposed), 4), "quarter": r.quarter,
                                  "expected_withdrawals": round(float(r.expected_withdrawals), 4)}} for r in D3c.itertuples()}
    G.warnings_json(S, exposure, path=v2dp.WARN_SRC)
    v2dp.build_artifact_v2dp()
    A = G.reload_engine()
    same_fit_pass = all(np.array_equal(A["fits"]["base_observed"][st]["params"].to_numpy(), fa[st]["params"].to_numpy()) for st in fa)
    print(f"build passes done; fit == 13g {same_fit_13g}; engine vs script {d_engine_script:.1e}; script(13g) vs 13g totals "
          f"{d_13g:.1e} ({time.time() - T0:.0f}s)", flush=True)

    # research chain (13d run_13d) on the same tables, before conditioning
    T_act = M2.transition_tables(A["fits"]["base_observed"], pf_h, apply_c=True)
    rates_d = {int(k[2:]): v["rate"] for k, v in A["dp"]["production"]["dp_share"].items()}
    rates_d["rri"] = A["dp"]["production"]["rri_share"]["rate"]
    st_, cia, _ = D13.run_13d(T_act, pf_h, cyc, rri, O, H, rates_d, "B", False, A["dp"]["production"]["ia_floor_before_final_dp"]["rate"],
                              A["dp"]["schedule"]["ia_lag_after_final_dp"]["default"])
    Ract = np.stack([cia, st_[:, :, 2], st_[:, :, 3], st_[:, :, 4], st_[:, :, 0] + st_[:, :, 1]], axis=-1)
    Ract[(pf_h.stage == "ia").to_numpy(), :, 0] = 0.0
    dmax_ref = float(np.abs(Ract - Cu[fm]).max())

    # ---------------- flag-set tests (full records through the engine's entry point)
    recs = FC._forecast_many(prof_e, MV, str(O), None, GEN)
    sum_bad, closed_bad, wd_bad, act_bad, ins_bad, und_bad, oos_bad, n_pq = [], [], [], [], [], [], [], 0
    for r, k, q_, ok, und, is_oos in zip(recs, kinds, kq, okm, und_all, oos):
        o = r["outcomes"]
        lab = r["project"]["queue_id"]
        if k == "closed":
            if o["available"] or o.get("status") != CLOSED or r["forecast"]["p_ia"] is not None:
                closed_bad.append(lab)
            continue
        if is_oos:
            if o["available"] or o.get("status") != v2dp.NOT_SUPPORTED_STATUS or o.get("reason") != v2dp.NOT_SUPPORTED_STATUS:
                oos_bad.append(lab)
            continue
        qs = o["quarters"]
        for row in qs:
            n_pq += 1
            if abs(row["withdraw_pre_ia"] + row["withdraw_post_ia"] + row["cod"] + row["still_waiting"] - 1) > 1e-12:
                sum_bad.append((lab, row["quarter_index"]))
        t = (pd.Period(q_, freq="Q") - O).n if q_ else UPTO
        if k == "withdrawn":
            side = "withdraw_pre_ia" if o["stage_at_origin"] == "studies" else "withdraw_post_ia"
            if abs(qs[t - 1][side] - 1) > 1e-12 or (t > 1 and qs[t - 2][side] > 1e-12):
                wd_bad.append(lab)
        if k == "in_service":
            if abs(qs[t - 1]["cod"] - 1) > 1e-12 or (t > 1 and qs[t - 2]["cod"] > 1e-12) or qs[-1]["withdraw_pre_ia"] + qs[-1]["withdraw_post_ia"] > 0:
                ins_bad.append(lab)
        if k == "active" and qs[UPTO - 1]["withdraw_pre_ia"] + qs[UPTO - 1]["withdraw_post_ia"] > 1e-12:
            act_bad.append(lab)
        if und and (o["stage_at_origin"] != "ia" or max(x["withdraw_pre_ia"] for x in qs) > 0 or max(x["ia"] for x in qs) > 0
                    or o.get("ia_undated_note") != v2dp.IA_UNDATED_NOTE):
            und_bad.append(lab)
    st_e = np.array([pl["covs"]["base_observed"]["stage"] if pl["covs"] else "-" for pl in plans_u])
    age_e = np.array([pl["covs"]["base_observed"]["quarters_in_stage"] if pl["covs"] else -1 for pl in plans_u])
    state_ok = bool(((st_e == prof13h.stage.to_numpy()) & (age_e == prof13h.quarters_in_stage.to_numpy()))[okm].all())
    und_srv = int((und_all & okm).sum())
    und_age = bool((age_e[und_all & okm] == 1).all() and (st_e[und_all & okm] == "ia").all())
    TESTS = [
        ("outcomes sum to 1 per project-quarter (withdraw pre + post + COD + still waiting)", not sum_bad,
         f"{n_pq:,} project-quarters checked, {len(sum_bad)} violations"),
        ("closed-queue projects return no forecast", not closed_bad and int((kinds == "closed").sum()) == 509,
         f"{int((kinds == 'closed').sum())} closed-queue projects; {len(closed_bad)} violations"),
        ("known-withdrawn projects return withdrawal = 1 (in the right stage and quarter)", not wd_bad,
         f"{int((kinds[okm] == 'withdrawn').sum())} served projects; {len(wd_bad)} violations"),
        ("still-active projects have 0 withdrawal mass in 2026Q1-Q3", not act_bad,
         f"{int((kinds[okm] == 'active').sum())} served projects; {len(act_bad)} violations"),
        ("engine stage / quarters-in-stage == 13h start states (panel profiles; undated IAs post-IA, quarters_in_stage 1)", state_ok,
         f"{int(okm.sum())} served projects"),
        ("engine chain == research chain (13d run_13d) on the same tables, before conditioning", dmax_ref < 1e-12, f"max abs diff {dmax_ref:.1e}"),
        ("refit: forecast coefficients vs 13f's fit (~0; wave dummies are fit-only); fit identical to 13g's",
         max(v[0] for v in coef.values()) < 0.05 and same_fit_13g and same_fit_pass,
         "max abs diff " + ", ".join(f"{k} {v[0]:.2e} ({v[1]})" for k, v in coef.items()) + "; wave dummies "
         + ", ".join(f"{k} {v[0]:.2e} ({v[1]})" for k, v in coef_wave.items()) + f"; identical to the 13g artifact's fit: {same_fit_13g}"),
    ]
    # Monte Carlo on one project of each kind
    S_f = S[S.population_flag == "forecast"]

    def first(sel):
        return S_f[sel & ~S_f.q_id.isin(OOS.q_id)].sort_values("q_id").iloc[0]
    nine = set(pt.q_id)
    allx = {
        "TC2 non-RRI in studies": first((S_f.cycle_group == "TC2 non-RRI") & (S_f.known_kind == "active") & (S_f.stage_2025Q4 == "in studies")),
        "TC1 in studies": first((S_f.cycle_group == "TC1") & (S_f.known_kind == "active") & (S_f.stage_2025Q4 == "in studies") & ~S_f.q_id.isin(nine)),
        "non-cycle holding an IA": first((S_f.cycle_group == "non-cycle") & (S_f.known_kind == "active") & (S_f.stage_2025Q4 == "IA held")
                                         & (S_f.ia_executed_undated == "False")),
        "IA executed, no date (TC1, active)": first((S_f.ia_executed_undated == "True") & (S_f.cycle_group == "TC1")),
        "in service, dated": first((S_f.known_kind == "in_service") & (S_f.known_quarter != "")),
        "in service, no date": first((S_f.known_kind == "in_service") & (S_f.known_quarter == "")),
        "withdrawn, dated (studies)": first((S_f.known_kind == "withdrawn") & (S_f.known_quarter != "") & (S_f.stage_2025Q4 == "in studies")),
        "TC2 RRI in studies": first((S_f.cycle_group == "TC2 RRI") & (S_f.known_kind == "active")),
        "closed queue": S[S.population_flag == "closed_queue"].sort_values("q_id").iloc[0],
        "not supported": S_f[S_f.q_id.isin(OOS.q_id)].sort_values("q_id").iloc[0],
    }
    items = [{"label": f"{k} ({r.q_id})", "source": "existing", "project_id": r.project_key} for k, r in allx.items()]
    prof_x = sum((api.build_profiles(items[i:i + 5], A["manifest"]["data_asof"], A["manifest"]["data_version"], min_n=1)
                  for i in range(0, len(items), 5)), [])
    s = sim.simulate_projects(prof_x, model_version=MV, n_paths=10_000, horizon_quarters=40, generated_at=GEN, include_internal=True)
    zmax = {pr_["label"]: round(max(m["diff_in_se"] for m in pr_["parity"]["metrics"].values()), 2) for pr_ in s["projects"] if pr_.get("simulated")}
    notsim = {pr_["label"]: pr_["reason"] for pr_ in s["projects"] if not pr_.get("simulated")}
    s2 = sim.simulate_projects(prof_x, model_version=MV, n_paths=10_000, horizon_quarters=40, generated_at=GEN)
    TESTS += [
        ("Monte Carlo == exact chain on the v2dp quarter tables (parity gate, 10,000 paths, 40 quarters)",
         s["validation"]["status"] == "passed", f"status {s['validation']['status']}; max |z| by project {zmax}"),
        ("closed-queue project is not simulated (and the not-supported one is not either)",
         sorted(notsim.values()) == ["OUT_OF_SUPPORT", "queue_closed"], f"not simulated: {notsim}"),
        ("simulation reproducible (same request -> same output_sha256)", s2["output_sha256"] == s["output_sha256"], s2["output_sha256"][:16]),
    ]
    meta = api.handle({"action": "meta"})["result"]
    TESTS.append(("API meta with the flag set: default model pjm_beta_v2dp, v2 and v1 still offered",
                  meta["model_version"] == MV and "pjm_beta_v2" in meta["models_available"] and "outputs" in meta,
                  f"models_available {meta['models_available']}; scenarios {[x['scenario_id'] for x in meta['simulation']['scenarios']]}"))
    resp = api.handle({"action": "outcomes", "profiles": items[:5] , "n_paths": 10_000, "horizon_quarters": 40})
    assert resp["ok"], resp
    res = resp["result"]
    resp_b = api.handle({"action": "outcomes", "profiles": items[5:7] + items[8:], "n_paths": 10_000, "horizon_quarters": 40})
    assert resp_b["ok"], resp_b
    res_b = resp_b["result"]
    flds = ("cycle_group", "rri", "population_flag", "known_status_2026q3", "next_dp", "status", "label", "project", "support",
            "confidence", "outcomes", "simulation")
    TESTS.append(("API outcomes (v2dp): additive fields present, existing fields unchanged in name",
                  all(all(k in p for k in flds) for p in res["projects"] + res_b["projects"]) and len(res["warnings"]) == 3
                  and res["validation"]["status"] == "passed",
                  f"{len(res['projects']) + len(res_b['projects'])} projects; warnings {len(res['warnings'])}; validation "
                  f"{res['validation']['status']}/{res_b['validation']['status']}"))
    v2r = api.handle({"action": "outcomes", "model_version": "pjm_beta_v2", "profiles": items[:1], "n_paths": 1000, "horizon_quarters": 12})
    TESTS.append(("API outcomes with model_version=pjm_beta_v2 under the flag: no v2dp fields",
                  v2r["ok"] and "warnings" not in v2r["result"] and "cycle_group" not in v2r["result"]["projects"][0], "v2 response keys unchanged"))
    nm = sum(1 for k, v in [(13, 0)])  # noqa: F841 (13g's 13 checks end here)
    TESTS += [
        ("13h: undated executed IAs start post-IA at 2025Q4 (quarters_in_stage 1): no withdrawal before IA, no new IA, note set",
         not und_bad and und_age, f"{und_srv} served of {int((und_all & fm).sum())} forecast; {len(und_bad)} violations; note "
                                  f"'{v2dp.IA_UNDATED_NOTE}'"),
        ("13h: in service by 2026Q3: COD = 1 in its quarter (undated: 2026Q3), no withdrawal", not ins_bad,
         f"{int((kinds[okm] == 'in_service').sum())} served projects; {len(ins_bad)} violations"),
        ("13h: out-of-support projects return outcomes.status/reason '" + v2dp.NOT_SUPPORTED_STATUS + "'", not oos_bad and len(OOS) > 0,
         f"{len(OOS)} projects; {len(oos_bad)} violations; API status field: "
         f"{[p['status'] for p in res_b['projects'] if p['label'].startswith('not supported')]}"),
        ("13h: engine == script arithmetic per project (served), so the 13g -> fix 1 -> fix 2 split adds up", d_engine_script < 1e-12,
         f"max abs diff {d_engine_script:.1e}"),
        ("13h: script arithmetic with 13g's start states and status rules == 13g's published totals", d_13g < 1e-9,
         f"max abs diff {d_13g:.1e}"),
    ]
    (DIR / "ticket13h_api_examples.json").write_text(json.dumps({"request_1": res, "request_2": res_b}, indent=1, default=str) + "\n")

    # ---------------- outputs
    MOVE = []
    for g in GROUPS + ["all"]:
        for h in (4, 8, 12):
            sel = lambda T: T[(T.group == g) & (T.horizon_q == h)][OUT_KEYS].iloc[0]
            a_, b_, c_ = sel(Ta), sel(Tb), sel(Tc)
            for k in OUT_KEYS:
                MOVE.append(dict(group=g, horizon_q=h, output=k, v13g=a_[k], fix1_undated_ia=b_[k] - a_[k], fix2_in_service=c_[k] - b_[k], v13h=c_[k]))
    MOVE = pd.DataFrame(MOVE)
    pd.concat([Ta.assign(view="13g (script, = published)"), Tb.assign(view="fix 1 only"), Tc.assign(view="13h (fix 1 + 2)")]
              ).to_csv(DIR / "ticket13h_totals.csv", index=False)
    MOVE.to_csv(DIR / "ticket13h_totals_move.csv", index=False)
    D3c.to_csv(DIR / "ticket13h_tc2_dp3.csv", index=False)
    INS.to_csv(DIR / "ticket13h_in_service.csv", index=False)
    OOS.to_csv(DIR / "ticket13h_out_of_support.csv", index=False)
    pd.DataFrame(TESTS, columns=["test", "pass", "detail"]).to_csv(DIR / "ticket13h_tests.csv", index=False)
    rows = []
    for r in recs:
        o = r["outcomes"]
        if not o["available"]:
            continue
        for x in o["quarters"]:
            rows.append(dict(queue_id=r["project"]["queue_id"], project_key=r["project"]["project_id"], model_version=MV,
                             scenario_id=o["scenario_id"], origin=o["origin"], as_of=o["as_of"], stage_at_origin=o["stage_at_origin"],
                             cycle_group=o["cycle_group"], known_status_2026q3=o["known_status_2026q3"],
                             quarter_index=x["quarter_index"], quarter=x["quarter"], **{k: x[k] for k in KEYS}))
    pd.DataFrame(rows).to_csv(DIR / "ticket13h_forecast_2025q4.csv", index=False)

    # ---------------- 4. freeze
    # repo modules the driver chain imported (13a-13c import the Ticket 12 harness and 07_waste_scorecard) + the out/dp
    # scripts it loads by path (13h -> 13g -> 13f -> 13d -> 13c -> 13b, 13a), which sys.modules does not hold
    drv = [str(Path(m.__file__).resolve()) for m in list(sys.modules.values())
           if getattr(m, "__file__", None) and str(Path(m.__file__).resolve()).startswith(str(ROOT))
           and "/.venv/" not in str(Path(m.__file__).resolve())]
    drv += [str(DIR / f"ticket13{x}.py") for x in "abcdfgh"]
    FZ = freeze(A, drv)
    print(f"tests {sum(t[1] for t in TESTS)}/{len(TESTS)}; freeze {len(FZ)} files ({time.time() - T0:.0f}s)", flush=True)

    suites = byte_txt = None
    if a.suite_logs:
        suites = pd.concat([G.suite_summary(a.suite_logs, "base"), G.suite_summary(a.suite_logs, "h13")])
        p = Path(a.suite_logs) / "byte_identity_13h.txt"
        byte_txt = p.read_text() if p.exists() else "(byte_identity_13h.txt missing)"
    write_report(dict(U=U, S=S, INS=INS, OOS=OOS, TESTS=TESTS, Tc=Tc, MOVE=MOVE, D3c=D3c, D3g=D3g, FZ=FZ, A=A, res=res, res_b=res_b,
                      suites=suites, byte_txt=byte_txt, fm=fm, und_all=und_all, okm=okm))
    print(f"done ({time.time() - T0:.0f}s)")


def write_report(X):
    L = []
    w = L.append
    A, U, S, INS, OOS, Tc, MOVE, FZ = X["A"], X["U"], X["S"], X["INS"], X["OOS"], X["Tc"], X["MOVE"], X["FZ"]
    Uf = U[U.population_flag == "forecast"]
    w("# Ticket 13h: v2dp start-state fixes (undated executed IAs, in service) and freeze check\n")
    w(f"Branch model-v2, pinned env (model/.venv, Python {A['manifest']['dependencies']['python']} / pandas "
      f"{A['manifest']['dependencies']['pandas']}). No commits. Builds on 13g. Script: `out/dp/ticket13h.py`. "
      f"Artifact `{MV}` rebuilt with data version `{v2dp.DATA_VERSION_V2DP}` (was `..._v1`). Only `engine/v2dp.py` changed "
      "in the engine (plus the 13g driver's warnings writer, which gained an output-path argument).\n")
    w("## Summary\n")
    nt = len(X["TESTS"])
    w(f"- Flag set: {sum(t[1] for t in X['TESTS'])}/{nt} checks pass (13g's 13, plus 5 new ones for 13h)."
      + ("" if all(t[1] for t in X["TESTS"]) else " **Some failed (see Tests).**"))
    if X["suites"] is not None:
        w("- Flag unset: suites and byte identity are under Tests.")
    al = MOVE[MOVE.group == "all"].set_index(["horizon_q", "output"])
    w(f"- Fix 1 ({len(Uf)} undated executed IAs start post-IA): withdrawals before IA fall by "
      + "/".join(f"{-al.loc[(h, 'withdraw_pre_ia'), 'fix1_undated_ia']:.1f}" for h in (4, 8, 12))
      + " at 4/8/12q and IA by " + "/".join(f"{-al.loc[(h, 'ia'), 'fix1_undated_ia']:.1f}" for h in (4, 8, 12))
      + "; withdrawals after IA rise by " + "/".join(f"{al.loc[(h, 'withdraw_post_ia'), 'fix1_undated_ia']:.1f}" for h in (4, 8, 12)) + ".")
    w(f"- Fix 2 ({len(INS)} in service by 2026Q3: {int((INS.known_quarter == '').sum())} undated, {int((INS.known_quarter != '').sum())} dated): "
      "COD rises by " + "/".join(f"{al.loc[(h, 'cod'), 'fix2_in_service']:.1f}" for h in (4, 8, 12)) + " at 4/8/12q.")
    t = Tc[Tc.group == "all"].set_index("horizon_q")
    w("- 13h totals for the 750 at 4/8/12q: withdrawals before IA " + "/".join(f"{t.loc[h, 'withdraw_pre_ia']:.1f}" for h in (4, 8, 12))
      + ", still waiting " + "/".join(f"{t.loc[h, 'still_waiting']:.1f}" for h in (4, 8, 12)) + ".")
    d3 = X["D3c"].set_index("group")
    w(f"- TC2 DP3 ({d3.quarter.iloc[0]}): non-RRI {d3.loc['TC2 non-RRI', 'expected_withdrawals']:.2f} of {d3.loc['TC2 non-RRI', 'expected_exposed']:.2f} "
      f"exposed; RRI {d3.loc['TC2 RRI', 'expected_withdrawals']:.2f} of {d3.loc['TC2 RRI', 'expected_exposed']:.2f} (13g: "
      f"{X['D3g'].loc['TC2 non-RRI', 'expected_withdrawals']:.2f} of {X['D3g'].loc['TC2 non-RRI', 'expected_exposed']:.2f}; "
      f"{X['D3g'].loc['TC2 RRI', 'expected_withdrawals']:.2f} of {X['D3g'].loc['TC2 RRI', 'expected_exposed']:.2f}). No undated executed IA is in TC2, so the change is fix 2 only."
      if not (Uf.cycle_group.str.startswith("TC2")).any() else "")
    w("- Non-cycle: all 75 non-cycle projects in studies at 2025Q4 were undated executed IAs. After fix 1, no non-cycle project "
      "is in studies, so non-cycle withdrawals before IA are 0. The non-cycle warning, which says withdrawals are under-predicted, "
      "now applies to withdrawals after IA. Its backtest numbers (13c, 13f) were measured with these projects in studies.")
    w(f"- **Scope note:** the ticket says 7 in-service projects. The export has {len(INS)} forecast projects in service by 2026Q3: the 7 with no "
      f"date and {int((INS.known_quarter != '').sum())} dated ones, which 13g also left unconditioned. Fix 2 covers all {len(INS)}, as "
      "'quarter if dated' implies.")
    w(f"- Freeze: {len(FZ)} files listed in `out/dp/ticket13h_freeze_manifest.csv`; {int((FZ.commit == 'yes').sum())} can be committed. "
      "The rest are project-level data or generated artifacts (section 4).\n")

    w("## 1. Executed IAs with no date: start post-IA at 2025Q4\n")
    w(f"`out/dp/ticket13h_ia_undated_patch.csv` lists the {len(U)} active projects LBNL marks 'IA Executed' with no IA date "
      f"({len(Uf)} in the forecast population, {len(U) - len(Uf)} in closed queues). `engine/v2dp.build_records` reads it and gives "
      "each record ia_q = 2025Q4 with `ia_q_source = assumed_2025Q4_ticket13h`, so the engine's own profile builder starts the project "
      "in the IA stage with time since IA = 0. That is the same start state as the 9 TC1 projects patched in 13g. The training panel "
      "is unchanged, so the fit is identical to 13g's. Outcomes carry `ia_undated_note: \"" + v2dp.IA_UNDATED_NOTE + "\"` and "
      "`next_dp` is null (no DP applies after IA). 13g modelled these projects from studies.\n")
    w("Who they are (forecast population):\n")
    ct = pd.crosstab(Uf.queue_prefix, Uf.cycle_group, margins=True, margins_name="total").reset_index()
    w("\n" + md(ct, "{:.0f}"))
    w("\n")
    ct2 = pd.crosstab(Uf.tech, Uf.cycle_group, margins=True, margins_name="total").reset_index()
    w(md(ct2, "{:.0f}"))
    w("\n")
    ct3 = pd.crosstab(Uf.known_kind, Uf.cycle_group, margins=True, margins_name="total").reset_index()
    w(md(ct3, "{:.0f}"))
    w(f"\nQuarters in studies at 2025Q4 before the fix: median {Uf.quarters_in_studies_2025Q4_before.median():.0f} "
      f"(range {Uf.quarters_in_studies_2025Q4_before.min()}-{Uf.quarters_in_studies_2025Q4_before.max()}).\n")
    w("<details><summary>All " + str(len(Uf)) + " projects</summary>\n")
    w(md(Uf[["q_id", "cycle_group", "queue_prefix", "type_clean", "mw", "known_status_2026q3", "quarters_in_studies_2025Q4_before"]], "{:.0f}"))
    w("\n</details>\n")

    w("## 2. In service by 2026Q3: COD = 1\n")
    w("Handled like the known withdrawals: degenerate quarter tables with stay = 1 until the quarter and COD = 1 in it. A project "
      "in studies at origin reaches COD from studies; one holding an IA reaches it from the IA stage. `known_status_note` says which "
      "quarter was used. The deterministic chain and the Monte Carlo use the same tables.\n")
    w("\n" + md(INS[["q_id", "cycle_group", "type_clean", "mw", "stage_2025Q4", "export_raw_status", "known_quarter", "quarter_used", "ia_undated"]], "{:.0f}"))
    w(f"\n**Out of support:** the {len(OOS)} projects outside the engine's support check stay excluded. Their outcomes now return "
      f"`status` and `reason` = \"{v2dp.NOT_SUPPORTED_STATUS}\", and the API item carries the same value in `status` "
      "(null for forecast projects). The 750-project totals still include them through the same arithmetic run by the script. "
      + (f"The count is unchanged from 13g ({len(OOS)})." if len(OOS) == 17 else f"The count changed from 17 to {len(OOS)}: fix 1 moved some out of the >40-quarters-in-studies rule.") + "\n")
    w("\n" + md(OOS, "{:.0f}"))

    w("\n## 3. Checks and totals\n")
    if X["suites"] is not None:
        w("Flag unset (base = before any 13g engine edit; h13 = with the 13g and 13h edits):\n")
        w("\n" + md(X["suites"], "{:.0f}"))
        w("\n```\n" + X["byte_txt"].strip() + "\n```\n")
    w("Flag set (`PJM_ENGINE_MODEL=pjm_beta_v2dp`):\n")
    w("\n" + md(pd.DataFrame(X["TESTS"], columns=["test", "pass", "detail"]), "{:.0f}"))
    w("\n### Totals after the 2026Q3 update (750 forecast projects)\n")
    w(f"Expected number of projects, cumulative from 2025Q4. The {len(OOS)} out-of-support projects are included through the script, as in 13g.\n")
    w("\n" + md(ordered(Tc[Tc.group == "all"]).drop(columns=["group"])))
    w("\nBy cycle group:\n")
    w("\n" + md(ordered(Tc[Tc.group != "all"])))
    w("\nMove from 13g, all 750 (fix 1 = undated executed IAs start post-IA; fix 2 = in service COD = 1):\n")
    mv = MOVE[MOVE.group == "all"].drop(columns=["group"])
    w("\n" + md(mv))
    w("\nMove by group at 12q:\n")
    w("\n" + md(MOVE[(MOVE.group != "all") & (MOVE.horizon_q == 12)].drop(columns=["horizon_q"])))
    w("\nTC2 DP3 after the 2026Q3 update:\n")
    w("\n" + md(X["D3c"]))

    w("\n## 4. Freeze check: files pjm_beta_v2dp depends on\n")
    w("Every file below is either code the engine imports when it serves or builds v2dp (traced in a fresh process), a config "
      "or patch the build reads, source data, a generated artifact file, or a script in the out/dp chain that writes the "
      "patch/status files. `commit` applies the standing rules: project-level LBNL/PJM derivatives and engine outputs are "
      "never committed. Hashes are the first 16 hex digits of SHA-256.\n")
    w("Committable as one unit:\n")
    w("\n" + md(FZ[FZ.commit == "yes"][["group", "path", "git", "sha256"]], "{:.0f}"))
    w("\nNot committable (keep locally; the artifact is rebuilt with `python -m engine.v2dp` from research/pjm_quarterly "
      "and pinned by its manifest):\n")
    w("\n" + md(FZ[FZ.commit != "yes"][["group", "path", "git", "sha256", "commit"]], "{:.0f}"))
    w(f"\nArtifact manifest: `research/pjm_quarterly/outputs/engine/artifacts/{MV}/manifest.json`. It records the hashes of the "
      "source data, DP configs and patch/status files, plus code_files for engine/*.py and model/pjmq/*.py. Its code_commit "
      f"is {A['manifest']['code_commit'][:10]}, which does not include the uncommitted v2dp code. Rebuild after the commit so "
      "code_commit and the code hashes point at it. The project-level patch and status files cannot be committed, so a "
      "fresh checkout can rebuild only with them supplied out of band. The manifest hashes let you verify them.\n")
    w("Notes on the unit:\n")
    w("- `out/` is untracked but not git-ignored. `git add out/` would pick up the project-level CSVs, pickles and parquet "
      "files, so add the committable paths by name.")
    w("- The engine does not import `research/pjm_quarterly/07_waste_scorecard.py`, but the driver chain (13a-13c) does, together "
      "with `24_ticket12_present_view.py` (untracked). 07_waste_scorecard.py already had uncommitted changes before 13g that are "
      "not mine. Its working-tree hash is in the table. Decide whether those changes belong in the unit, or check that the "
      "chain gives the same patch/status files with the committed version, before committing. The research/delay_* files "
      "are not used.")
    w("- After 13h, `out/dp/ticket13g.py` is superseded as a build driver: v2dp now reads the 13h status, patch and warnings files. "
      "Re-running 13g would rebuild the artifact with 13h's inputs.\n")
    w("## 5. Files changed in 13h\n")
    w("- `research/pjm_quarterly/engine/v2dp.py`: undated-IA start state (patch file), in-service known status (COD = 1), "
      "not-supported status, API `status` field, 13h input paths, data version v2.")
    w("- `out/dp/ticket13g.py`: `warnings_json` takes an optional output path (default unchanged).")
    w("- New in out/dp: ticket13h.py, ticket13h_ia_undated_patch.csv, ticket13h_project_status.csv, ticket13h_dp_warnings.json, "
      "ticket13h_in_service.csv, ticket13h_out_of_support.csv, ticket13h_totals.csv, ticket13h_totals_move.csv, ticket13h_tc2_dp3.csv, "
      "ticket13h_tests.csv, ticket13h_forecast_2025q4.csv, ticket13h_api_examples.json, ticket13h_freeze_manifest.csv, ticket13h_report.md.")
    (DIR / "ticket13h_report.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

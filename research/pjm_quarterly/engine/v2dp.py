"""pjm_beta_v2dp (Tickets 13g, 13h): pjm_beta_v2 tables refit on the v2q panel + TC1 IA patch, with the decision-point
(DP) layer variant B and a known-status layer as of 2026Q3. The engine default since Ticket 26.

The base model is unchanged pjmq.model_v2 (in-studies + post-IA hazards, observed 2021+ post-IA withdrawal). This
module only reshapes the one-quarter tables per forecast quarter:

  DP layer (variant B, studies rows only; Tickets 13b-13f):
    * DP quarter: withdrawal = the DP's production share s; the other events are scaled by (1 - s) / (1 - wd_model).
    * before the cycle's final DP: IA capped at the pre-final-DP floor (the capped mass stays in studies).
    * from the final DP: IA = the measured lag's conditional hazard w_k / (1 - cum_k); if a DP and the lag fall in the
      same quarter: wd = s, IA = (1 - s) h, the rest split between stay and COD in the model's proportions.
    * after the lag window: the floor again (after_window = floor).
  Known status as of 2026Q3 (PJM export; origin stays 2025Q4):
    * closed_queue projects: not forecast.
    * withdrawn by 2026Q3: withdrawal with probability 1 in its quarter (undated: the third quarter, 2026Q3).
    * in service by 2026Q3 (13h): COD with probability 1 in its quarter (undated: the third quarter, 2026Q3).
    * active at 2026Q3: conditioned on no withdrawal in quarters 1-3 (exact path conditioning: an h-transform of the
      quarter tables, so the deterministic chain and the Monte Carlo paths use the same conditioned tables).
  Start state (13h): an executed IA with no date starts in the post-IA state at 2025Q4 (time since IA = 0), from the
  patch file ticket13h_ia_undated_patch.csv. The training panel is unchanged.

Rates, schedule, lag and population are read from the artifact's dp_production.json, dp_schedule.json and
population.json at load time; the per-project known status from project_status.csv.

    python -m engine.v2dp            # (run from research/pjm_quarterly) builds the pjm_beta_v2dp snapshot + artifact
"""

import json
import pickle
import platform
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from engine.common import ARTIFACTS, ENGINE_DIR, ROOT, SNAPSHOTS, sha256_file

from pjmq import model_v2  # noqa: E402

MODEL_VERSION_V2DP = "pjm_beta_v2dp"
DATA_VERSION_V2DP = "pjm_v2q_tc1patch_thru2025_v2"      # v2 (13h): undated executed IAs start post-IA at 2025Q4
SCENARIO_V2DP = "pjm.v2dp.default"
DP_DIR = ROOT / "out" / "dp"
DP_FILES = ("dp_production.json", "dp_schedule.json", "population.json")
STATUS_FILE = "project_status.csv"
IA_PATCH = DP_DIR / "ticket13g_tc1_ia_patch.csv"
IA_UNDATED_PATCH = DP_DIR / "ticket13h_ia_undated_patch.csv"
STATUS_SRC = DP_DIR / "ticket13h_project_status.csv"
WARN_SRC = DP_DIR / "ticket13h_dp_warnings.json"
TOP = model_v2.TOP_AGE
STUDIES, IA = model_v2.STUDIES, model_v2.IA
STAY, WD, IAE, COD = 0, 1, 2, 3
IA_UNDATED_NOTE = "IA executed; date unknown, time since IA assumed 0"
NOT_SUPPORTED_STATUS = "not supported (MW out of range or >40 quarters in stage)"


# --- tables per quarter ------------------------------------------------------------------------------------------

def _quarter_weights(a, b):
    """Share of a date window's days in each calendar quarter (as ticket13b.quarter_weights)."""
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    tot = (b - a).days + 1
    out = {}
    for q in pd.period_range(a.to_period("Q"), b.to_period("Q"), freq="Q"):
        lo, hi = max(a, q.start_time.normalize()), min(b, q.end_time.normalize())
        out[q] = ((hi - lo).days + 1) / tot
    return out


def dp_mods(dp, cycle, rri, origin, H):
    """Per forecast quarter {dp, floor, ia} for a cycle project in studies (None outside TC1/TC2).
    Same arithmetic as out/dp ticket13c.mods_13c (variant A shares) + ticket13d.mods_13d (variant B, measured lag)."""
    sched = dp["schedule"]["cycles"]
    if cycle not in sched:
        return None
    prod = dp["production"]
    share = {int(k[2:]): v["rate"] for k, v in prod["dp_share"].items()}
    s_rri = prod["rri_share"]["rate"]
    floor = prod["ia_floor_before_final_dp"]["rate"]
    lag = dp["schedule"]["ia_lag_after_final_dp"]["default"]
    qs = [origin + t + 1 for t in range(H)]
    mods = [dict(dp=None, floor=None, ia=None) for _ in qs]
    final_q = None
    for name, ev in sched[cycle].items():
        if ev.get("final"):
            final_q = pd.Period(ev["quarter"], freq="Q")
        if ev.get("backtest_only"):
            continue
        k = int(name[2:])
        s = s_rri if (rri and k > 0) else share[k]
        hz = ({q: 1 - (1 - s) ** w for q, w in _quarter_weights(*ev["window"]).items()} if "window" in ev
              else {pd.Period(ev["quarter"], freq="Q"): s})
        for t, q in enumerate(qs):
            if q in hz:
                mods[t]["dp"] = 1 - (1 - (mods[t]["dp"] or 0.0)) * (1 - hz[q])
    start, wts = lag["start_lag"], lag["weights"]
    after = lag.get("after_window", "model")
    cum = np.cumsum([0.0] + list(wts))
    for t, q in enumerate(qs):
        k = q.ordinal - final_q.ordinal
        i = k - start
        if k < start:
            mods[t]["floor"] = floor
        elif i < len(wts):
            mods[t]["ia"] = 1.0 if cum[i] >= 1 - 1e-12 else min(1.0, wts[i] / (1 - cum[i]))
        elif after == "floor":
            mods[t]["floor"] = floor
    return mods


def _studies_rows(R, m):
    """Apply one quarter's mods to the studies rows R (TOP, 4) [stay, withdraw, ia, cod] (ticket13d.chain_13d)."""
    R = R.copy()
    if m["floor"] is not None:
        f = np.minimum(m["floor"], R[:, STAY] + R[:, IAE])
        R[:, STAY] += R[:, IAE] - f
        R[:, IAE] = f
    if m["dp"] is not None and m["ia"] is not None:
        s, h = m["dp"], m["ia"]
        rest = R[:, STAY] + R[:, COD]
        g = np.where(rest > 0, (1 - s) * (1 - h) / np.where(rest > 0, rest, 1), 0.0)
        R[:, STAY] *= g
        R[:, COD] *= g
        R[:, WD], R[:, IAE] = s, (1 - s) * h
    elif m["dp"] is not None:
        g = (1 - m["dp"]) / (1 - R[:, WD])
        R[:, [STAY, IAE, COD]] *= g[:, None]
        R[:, WD] = m["dp"]
    elif m["ia"] is not None:
        g = (1 - m["ia"]) / (1 - R[:, IAE])
        R[:, [STAY, WD, COD]] *= g[:, None]
        R[:, IAE] = m["ia"]
    return R


def dp_tables(T, mods, H):
    """(H, 2, TOP, 4) quarter tables: the base table with the DP layer on studies rows."""
    Tt = np.repeat(T[None], H, axis=0)
    if mods:
        for t in range(H):
            Tt[t, STUDIES] = _studies_rows(T[STUDIES], mods[t])
    return Tt


def _next_age(a):
    return min(a + 1, TOP - 1)          # 0-based age index after a stay (top age absorbs)


def condition_no_withdrawal(Tt, upto):
    """Exact conditioning on no withdrawal in quarters 1..upto: h-transform of the quarter tables.
    h[t][stage, a] = P(no withdrawal in quarters t+1..upto | in (stage, a) at the start of quarter t+1)."""
    Tt = Tt.copy()
    nxt = np.array([_next_age(a) for a in range(TOP)])
    h = np.ones((2, TOP))                                           # after quarter `upto`
    for t in range(upto - 1, -1, -1):
        R = Tt[t]
        hs = R[STUDIES, :, STAY] * h[STUDIES, nxt] + R[STUDIES, :, IAE] * h[IA, 0] + R[STUDIES, :, COD]
        hi = R[IA, :, STAY] * h[IA, nxt] + R[IA, :, COD]
        hn = np.stack([hs, hi])
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = np.where(hn > 0, 1.0 / hn, 0.0)
        out = np.zeros_like(R)
        out[STUDIES, :, STAY] = R[STUDIES, :, STAY] * h[STUDIES, nxt] * inv[STUDIES]
        out[STUDIES, :, IAE] = R[STUDIES, :, IAE] * h[IA, 0] * inv[STUDIES]
        out[STUDIES, :, COD] = R[STUDIES, :, COD] * inv[STUDIES]
        out[IA, :, STAY] = R[IA, :, STAY] * h[IA, nxt] * inv[IA]
        out[IA, :, COD] = R[IA, :, COD] * inv[IA]
        dead = hn <= 0                                              # unreachable states: keep a valid row
        out[dead] = np.array([1.0, 0.0, 0.0, 0.0])
        Tt[t] = out
        h = hn
    return Tt


def known_event_tables(H, quarter_index, event):
    """Degenerate tables: stay until quarter_index, `event` (WD or COD) with probability 1 in it."""
    Tt = np.zeros((H, 2, TOP, 4))
    Tt[..., STAY] = 1.0
    Tt[quarter_index - 1, :, :, STAY] = 0.0
    Tt[quarter_index - 1, :, :, event] = 1.0
    return Tt


def known_withdrawal_tables(H, quarter_index):
    return known_event_tables(H, quarter_index, WD)


def exact_chain_tv(Tt, start_stage, start_age, horizon):
    """model_v2.exact_chain over per-quarter tables Tt[t] (identical to it when every Tt[t] is the same table)."""
    S, I = np.zeros(TOP), np.zeros(TOP)
    (S if start_stage == STUDIES else I)[min(int(start_age), TOP) - 1] = 1.0
    out = {k: np.zeros(horizon) for k in ("ia", "wd_pre", "wd_post", "cod_studies", "cod_ia", "in_studies", "holding_ia")}
    for t in range(horizon):
        T = Tt[t]
        ia = S @ T[STUDIES, :, 2]
        out["ia"][t] = ia
        out["wd_pre"][t] = S @ T[STUDIES, :, 1]
        out["cod_studies"][t] = S @ T[STUDIES, :, 3]
        out["wd_post"][t] = I @ T[IA, :, 1]
        out["cod_ia"][t] = I @ T[IA, :, 3]
        s_stay, i_stay = S * T[STUDIES, :, 0], I * T[IA, :, 0]
        S = np.r_[0.0, s_stay[:-1]]; S[-1] += s_stay[-1]
        I = np.r_[0.0, i_stay[:-1]]; I[-1] += i_stay[-1]
        I[0] += ia
        out["in_studies"][t], out["holding_ia"][t] = S.sum(), I.sum()
    return out


def run_paths_tv(Tt, start_stage, start_age, start_studies_q, u):
    """engine.simulate.run_paths_full over per-quarter tables (same uniforms layout, same invariant checks)."""
    from engine import simulate as sim
    n, H = u.shape
    cum = np.cumsum(Tt[:H], axis=-1)[..., :3]
    stage = np.full(n, start_stage, np.int8)
    age = np.full(n, start_age, np.int16)
    studies_q = np.full(n, start_studies_q, np.int16)
    ia_q, cod_q, wd_q = (np.full(n, -1, np.int8) for _ in range(3))
    for t in range(1, H + 1):
        idx = np.flatnonzero(stage < sim.OPERATION)
        if idx.size == 0:
            break
        before = (stage.copy(), ia_q.copy(), cod_q.copy())
        s = stage[idx]
        a = np.minimum(age[idx], TOP) - 1
        ev = (u[idx, t - 1][:, None] >= cum[t - 1, s, a]).sum(1).astype(np.int8)
        studies_q[idx[s == sim.STUDIES]] += 1
        new_stage, new_age = s.copy(), age[idx] + 1
        new_stage[ev == sim.EV_WITHDRAW] = sim.WITHDRAWN
        new_stage[ev == sim.EV_IA] = sim.IA
        new_age[ev == sim.EV_IA] = 1
        new_stage[ev == sim.EV_COD] = sim.OPERATION
        ia_q[idx[ev == sim.EV_IA]] = t
        cod_q[idx[ev == sim.EV_COD]] = t
        wd_q[idx[ev == sim.EV_WITHDRAW]] = t
        stage[idx], age[idx] = new_stage, new_age
        sim.check_step(before, (stage, ia_q, cod_q), idx, s, ev, age)
    sim.check_final(stage, ia_q, cod_q, studies_q, start_stage, H)
    if ((wd_q > 0) & (cod_q > 0)).any() or ((stage == sim.WITHDRAWN) != (wd_q > 0)).any():
        raise sim.SimulationInvariantError("withdrawal and COD on the same path, or withdrawn state without a withdrawal quarter")
    return ia_q, cod_q, stage, wd_q


# --- per-project status --------------------------------------------------------------------------------------------

def status_of(A, p):
    """Known status row for a profile (queue projects in project_status.csv), or a default row."""
    st = A["dp"]["status"]
    row = st.get(p.project_id) if p.project_id else None
    if row is None:
        tg = str(model_v2.tc_group([p.queue_id or ""])[0])
        return {"cycle": "none", "cycle_group": "non-cycle" if tg == "other" else tg, "rri": False,
                "population_flag": "not_in_population", "known_kind": "none", "known_quarter": "",
                "known_status_2026q3": "not known (not a 2025Q4 queue project in the export)"}
    return row


def plan_tables(A, plan, T, H, condition=True):
    """(H, 2, TOP, 4) tables for one plan: DP layer, then the known-status layer (condition=False skips it)."""
    d, origin = plan["dp"], plan["origin"]
    if condition and d["known_kind"] in ("withdrawn", "in_service"):
        k = (pd.Period(d["known_quarter"], freq="Q") - origin).n if d["known_quarter"] else A["dp"]["known_upto"]
        return known_event_tables(H, k, WD if d["known_kind"] == "withdrawn" else COD)
    stage0 = STUDIES if plan["covs"][A["manifest"]["central_variant"]]["stage"] == "studies" else IA
    mods = dp_mods(A["dp"], d["cycle"], d["rri"], origin, H) if stage0 == STUDIES else None
    Tt = dp_tables(T, mods, H)
    if condition and d["known_kind"] == "active":
        Tt = condition_no_withdrawal(Tt, A["dp"]["known_upto"])
    return Tt


def attach(plan, A, origin):
    """_plan hook: known status; closed-queue projects are not forecast."""
    row = status_of(A, plan["p"])
    plan["dp"] = dict(row)
    plan["origin"] = origin
    if row["population_flag"] == "closed_queue":
        plan["model_ok"] = False
        plan["not_modelled_reason"] = "queue_closed"
    return plan


def queue_position(A, d):
    """v2dp position: the queue project's actual 2025Q4 mw_ahead / n_ahead (v2q panel, as fit and as in 13f); ref_pos_v1
    for profiles outside the 2025Q4 queue (user-defined, historical)."""
    if d.get("mw_ahead", "") not in ("", None):
        return float(d["mw_ahead"]), float(d["n_ahead"]), "actual_2025Q4"
    return float(A["ref_pos"]["mw_ahead"]), float(A["ref_pos"]["n_ahead"]), "ref_pos_v1"


def tables(A, variant, covs, dps):
    """(n, 2, TOP, 4) base v2 tables (observed post-IA withdrawal applied) at the v2dp queue position."""
    pos = [queue_position(A, d) for d in dps]
    frame = pd.DataFrame([{k: c[k] for k in ("type_clean", "service", "q_year", "mw")} for c in covs])
    frame = frame.assign(mw_ahead=[x[0] for x in pos], n_ahead=[x[1] for x in pos],
                         tc_group=[c.get("tc_group", "other") for c in covs])
    return model_v2.transition_tables(A["fits"][variant], frame, hazards=A["c_hazards"]["by_tech"])


def patch_record(A, plan, body, forecast, timing, flags):
    """_assemble hook: queue-position provenance; closed-queue copy."""
    mw, n, how = queue_position(A, plan["dp"])
    qp = {"policy": A["config"]["queue_position_policy"], "used": how, "mw_ahead": mw, "n_ahead": n}
    body["provenance"]["queue_position"] = how
    body["drivers"]["held_constant"]["queue_position"]["v2dp"] = qp
    if body.get("outcomes") is not None:
        body["outcomes"]["queue_position"] = qp
    if plan.get("not_modelled_reason") == "queue_closed":
        cs = A["config"]["closed_queue_status"]
        forecast["note"] = cs
        timing["ia"] = {"shown": False, "reason": "queue_closed"}
        timing["operation"] = {"shown": False, "reason": "queue_closed"}
        body["confidence"] = {"overall": "NOT_RATED", "flags": flags + ["queue_closed"], "rule_trace": [f"{cs}: no forecast"]}


def simulate_many(A, plans, scenarios, horizon, condition=True):
    """_simulate_many_v2 for v2dp: central variant only; tables kept on the plan for the Monte Carlo layer."""
    idx = [i for i, pl in enumerate(plans) if pl["model_ok"]]
    runs = [dict() for _ in plans]
    v = A["manifest"]["central_variant"]
    if not idx:
        return runs
    covs = [plans[i]["covs"][v] for i in idx]
    T = tables(A, v, covs, [plans[i]["dp"] for i in idx])
    for j, i in enumerate(idx):
        c = covs[j]
        Tt = plan_tables(A, plans[i], T[j], horizon, condition)
        plans[i]["dp_tables"] = Tt
        ch = exact_chain_tv(Tt, STUDIES if c["stage"] == "studies" else IA, c["quarters_in_stage"], horizon)
        cum = model_v2.cumulative_outcomes(ch)
        cum["in_studies"] = ch["in_studies"]
        for env in scenarios:
            runs[i][(v, env)] = cum
    return runs


def next_dp(A, plan, runs, first_q):
    """Next DP after the known-status quarter for the project's cycle: name, quarter, share, exposure."""
    d = plan["dp"]
    sched = A["dp"]["schedule"]["cycles"].get(d["cycle"])
    if not sched or not plan["model_ok"] or plan["covs"][A["manifest"]["central_variant"]]["stage"] != "studies":
        return None
    asof = pd.Period(A["dp"]["as_of_quarter"], freq="Q")
    prod = A["dp"]["production"]
    for name, ev in sched.items():
        if ev.get("backtest_only") or "quarter" not in ev:
            continue
        q = pd.Period(ev["quarter"], freq="Q")
        if q <= asof:
            continue
        k = int(name[2:])
        s = prod["rri_share"]["rate"] if (d["rri"] and k > 0) else prod["dp_share"][name]["rate"]
        t = (q - first_q).n                                      # 0-based quarter index of the DP
        c = runs[(A["manifest"]["central_variant"], A["config"]["environment_default"])]
        p_exp = 1.0 if t == 0 else float(c["in_studies"][t - 1])
        grp = A["dp"]["next_dp_exposure"].get(d["cycle_group"], {}).get(name)
        return {"name": f"{d['cycle']} {name}", "quarter": str(q), "withdrawal_share": float(s),
                "n_exposed": grp["n_exposed"] if grp else None, "p_exposed": p_exp,
                "p_withdraw_at_dp": float(p_exp * s),
                "n_exposed_note": f"expected {d['cycle_group']} projects in studies at the start of {q} (forecast "
                                  f"population, after the 2026Q3 known-status update); p_exposed is this project's probability"}
    return None


def decorate(A, plan, runs, out):
    """outcomes_v2 hook: additive v2dp fields. Existing fields keep their meaning."""
    d, cfg = plan["dp"], A["config"]
    out["scenario_id"] = SCENARIO_V2DP
    out["as_of"] = cfg["as_of"]
    out["cycle_group"] = d["cycle_group"]
    out["rri"] = bool(d["rri"])
    out["population_flag"] = d["population_flag"]
    out["known_status_2026q3"] = d["known_status_2026q3"]
    if not plan["model_ok"] and plan.get("not_modelled_reason") == "queue_closed":
        out["status"] = cfg["closed_queue_status"]
        out["reason"] = cfg["closed_queue_status"]
        out["next_dp"] = None
        out["dp_warnings"] = []
        return out
    if not out.get("available"):
        if plan["sup"]["level"] == "OUT_OF_SUPPORT":                  # 13h: explicit status (excluded, as in v2)
            out["status"] = out["reason"] = cfg["not_supported_status"]
        out["next_dp"] = None
        out["dp_warnings"] = []
        return out
    first_q = pd.Period(plan["st"]["first_quarter"], freq="Q")
    out["next_dp"] = next_dp(A, plan, runs, first_q)
    for o, b in out["outputs"].items():
        b["as_of"] = cfg["as_of"]
        b["ia_date_sensitivity_note"] = cfg["ia_date_sensitivity_note"]
        for r in b["ia_date_sensitivity"]:
            r["lo"] = r["hi"] = None
    if d["known_kind"] == "withdrawn":
        out["known_status_note"] = ("withdrawn by 2026Q3 in the PJM export: withdrawal with probability 1 in "
                                    + (d["known_quarter"] or "the quarter 'by 2026Q3' (no date in the export)"))
    elif d["known_kind"] == "in_service":
        out["known_status_note"] = ("in service by 2026Q3 in the PJM export: COD with probability 1 in "
                                    + (d["known_quarter"] or "the quarter 'by 2026Q3' (no date in the export)"))
    elif d["known_kind"] == "active":
        out["known_status_note"] = "active at 2026Q3 in the PJM export: conditioned on no withdrawal in 2026Q1-Q3 (IA not conditioned)"
    if plan["p"].source_status is not None and d.get("ia_executed_undated") == "True":
        out["ia_undated_note"] = IA_UNDATED_NOTE
    out["dp_warnings"] = [w for w in A["dp"]["warnings"] if d["cycle_group"] in w["applies_to"]]
    return out


def api_fields(rec):
    o = rec.get("outcomes") or {}
    return {k: o.get(k) for k in ("cycle_group", "rri", "population_flag", "known_status_2026q3", "next_dp", "status")}


def api_warnings(A):
    return [w["text"] for w in A["dp"]["warnings"]]


# --- load --------------------------------------------------------------------------------------------------------

def load_extras(d):
    rd = lambda f: json.loads((d / f).read_text())
    st = pd.read_csv(d / STATUS_FILE, dtype=str, keep_default_na=False)
    st["rri"] = st.rri == "True"
    status = {r["project_key"]: r for r in st.to_dict("records")}
    x = rd("dp_extras.json")
    return {"production": rd("dp_production.json"), "schedule": rd("dp_schedule.json"), "population": rd("population.json"),
            "status": status, "warnings": x["warnings"], "known_upto": int(x["known_upto_quarters"]),
            "as_of_quarter": x["as_of_quarter"], "next_dp_exposure": x["next_dp_exposure"]}


# --- build -------------------------------------------------------------------------------------------------------

def patched_panel():
    """v2q panel + Ticket 13g TC1 IA patch (new patch file; the source panel is not overwritten)."""
    P = pd.read_parquet(DP_DIR / "panel_pjm_v2q.parquet")
    pt = pd.read_csv(IA_PATCH, dtype=str, keep_default_na=False)
    pt = pt[pt.applies_to_panel == "True"]
    for r in pt.itertuples():
        m = (P.project_key == r.project_key) & (P.cal_q == r.ia_q)
        rows = P.index[m]
        assert len(rows) == 1, r
        i = rows[0]
        assert P.at[i, "stage"] == "studies" and P.at[i, "outcome"] == 0, r
        assert P.loc[(P.project_key == r.project_key) & (P.cal_q > r.ia_q)].empty, ("patch only at the last panel quarter", r)
        P.at[i, "outcome"] = 2
        P.at[i, "outcome_label"] = "ia"
        P.at[i, "ia_source"] = "ticket13g_tc1_pdf"
    return P, pt


def build_records(pt):
    prq = pickle.load(open(DP_DIR / "projects_pjm_v2q.pkl", "rb"))
    pr = prq[prq.drop_reason.isna()].copy()
    qs = lambda s: s.map(lambda x: str(x) if pd.notna(x) else "")
    rec = pd.DataFrame({
        "project_key": pr.project_key, "q_id": pr.q_id.astype(str), "type_clean": pr.type_clean.astype(str),
        "mw": pr.mw_1.astype(float), "service": pr.service.astype(str), "state": pr.state.astype(str),
        "utility": pr.utility.astype(str), "county": pr.county.astype(str), "q_status": pr.q_status.astype(str),
        "IA_phase_clean": pr.IA_phase_clean.astype(str), "entry_q": pr.entry_q.astype(str),
        "ia_q": qs(pr.ia_q_panel), "end_q": pr.end_q.astype(str), "final_event": pr.final_event.astype(str),
        "data_asof": "2025Q4", "legacy_redated_entry_q": ""})
    patch = pt.set_index("project_key").ia_q
    hit = rec.project_key.isin(patch.index)
    assert (rec.loc[hit, "ia_q"] == "").all()
    rec.loc[hit, "ia_q"] = rec.loc[hit, "project_key"].map(patch)
    # 13h: an executed IA with no date starts in the post-IA state at 2025Q4 (time since IA = 0). The records get
    # ia_q = 2025Q4 from the patch file (ia_q_source says it is assumed); the training panel is not changed.
    und = (rec.IA_phase_clean == "IA Executed") & (rec.ia_q == "") & (rec.final_event == "censored")
    up = pd.read_csv(IA_UNDATED_PATCH, dtype=str, keep_default_na=False).set_index("project_key")
    assert set(rec.project_key[und]) == set(up.index), "ticket13h_ia_undated_patch.csv must list every undated executed IA"
    rec["ia_q_source"] = np.where(hit, "ticket13g_tc1_pdf", np.where(rec.ia_q != "", "lbnl", ""))
    rec.loc[und, "ia_q"] = rec.loc[und, "project_key"].map(up.assumed_ia_q)
    rec.loc[und, "ia_q_source"] = "assumed_2025Q4_ticket13h (IA executed, date unknown)"
    rec = rec.sort_values("project_key").reset_index(drop=True)
    d = SNAPSHOTS / DATA_VERSION_V2DP
    d.mkdir(parents=True, exist_ok=True)
    rec.to_csv(d / "records.csv", index=False, lineterminator="\n")
    srcs = {"panel_pjm_v2q.parquet": DP_DIR / "panel_pjm_v2q.parquet", "projects_pjm_v2q.pkl": DP_DIR / "projects_pjm_v2q.pkl",
            "ticket13g_tc1_ia_patch.csv": IA_PATCH, "ticket13h_ia_undated_patch.csv": IA_UNDATED_PATCH}
    man = {"data_version": DATA_VERSION_V2DP, "data_asof": "2025Q4", "n_records": len(rec),
           "n_active": int((rec.final_event == "censored").sum()),
           "source": "Ticket 13a v2q projects (LBNL thru 2025 + TC2 entry-date fix) + Ticket 13g TC1 IA patch "
                     "(FERC effective dates from the GIA PDFs, Ticket 13d) + Ticket 13h start state for undated executed IAs "
                     "(post-IA at 2025Q4, time since IA 0)",
           "source_hashes": {k: sha256_file(v) for k, v in srcs.items()}, "files": {"records.csv": sha256_file(d / "records.csv")},
           "licence_note": "Project-level LBNL derivative: never commit or publish."}
    (d / "manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
    return man


def build_artifact_v2dp():
    from engine import artifact as AR, registry, support
    from pjmq.features import tech_group
    from pjmq.model import STAGES
    P, pt = patched_panel()
    snap = build_records(pt)
    d = ARTIFACTS / MODEL_VERSION_V2DP
    d.mkdir(parents=True, exist_ok=True)
    v = AR._vkey(AR.CENTRAL_V2)
    Pp = model_v2.prepare_panel(P)
    fits = model_v2.fit(Pp, AR.TRAIN)
    with open(d / f"fits_{v}.pkl", "wb") as fh:
        pickle.dump(fits, fh, protocol=4)
    for st in STAGES:
        AR._peer_table(Pp, st).to_csv(d / f"peers_{v}_{st}.csv", index=False, lineterminator="\n")
    (d / "environment_shifts.json").write_text(json.dumps({v: {"default": {st: [0.0] * (len(STAGES[st]["names"]) - 1)
                                                                          for st in fits}}}, indent=2, sort_keys=True) + "\n")
    S = P[(P.stage == "studies") & P.cal_year.between(2015, 2019)]
    ref = {"name": "ref_pos_v1", "definition": "median of mw_ahead and n_ahead over studies-stage project-quarters 2015-2019 "
                                               "(base/observed panel)",
           "mw_ahead": float(S.mw_ahead.median()), "n_ahead": int(S.n_ahead.median()),
           "sensitivity_p25": {"mw_ahead": float(S.mw_ahead.quantile(.25)), "n_ahead": int(S.n_ahead.quantile(.25))},
           "sensitivity_p75": {"mw_ahead": float(S.mw_ahead.quantile(.75)), "n_ahead": int(S.n_ahead.quantile(.75))},
           "n_rows": int(len(S)), "interpretation": "Holding queue position constant at typical 2015-19 studies-stage congestion"}
    v2ref = json.loads((ARTIFACTS / AR.MODEL_VERSION_V2 / "ref_pos_v1.json").read_text())
    # ref_pos_v1 is the approved fixed reference: use v2's unchanged; the v2q-panel median is recorded for information
    ref_v2q = {k: ref[k] for k in ("mw_ahead", "n_ahead", "n_rows")}
    ref = {**v2ref, "v2dp_note": "copied from pjm_beta_v2 (approved ref_pos_v1); the same median on the v2q panel is "
                                 f"{ref_v2q['mw_ahead']:.0f} MW / {ref_v2q['n_ahead']} ({ref_v2q['n_rows']} rows), not used"}
    (d / "ref_pos_v1.json").write_text(json.dumps(ref, indent=2, sort_keys=True) + "\n")
    first = P.groupby("project_key").head(1).copy()
    first["tech"] = tech_group(first.type_clean)
    first["svc"] = first.service.where(first.service.isin(["NRIS", "ERIS"]), "unknown")
    first["got_ia"] = first.project_key.isin(set(P.loc[P.outcome == 2, "project_key"]))
    (d / "support_thresholds.json").write_text(json.dumps(support.build_thresholds(first), indent=2, sort_keys=True) + "\n")
    (d / "deadline_registry.json").write_text(json.dumps(registry.REGISTRY, indent=2, sort_keys=True) + "\n")
    v2cfg = json.loads((ARTIFACTS / AR.MODEL_VERSION_V2 / "config.json").read_text())
    x = json.loads(WARN_SRC.read_text())
    cfg = {**v2cfg, "model_version": MODEL_VERSION_V2DP,
           "model_specification": v2cfg["model_specification"] + "; refit on the v2q panel (TC2 entry dates fixed) + TC1 IA "
                                  "patch; decision-point layer variant B (production DP shares, measured final-DP -> "
                                  "agreement lag, IA floor before the final DP); known status as of 2026Q3",
           "ia_data_method": "base/observed only; the IA-date sensitivity band is not available for v2dp",
           "ia_date_sensitivity_note": "not available for v2dp (base_observed only; lo/hi are null)",
           "queue_position_policy": "v2dp: each 2025Q4 queue project's actual mw_ahead / n_ahead at the origin (v2q panel; "
                                    "the covariates the model is fit on, as in Ticket 13f); ref_pos_v1 for profiles outside "
                                    "the 2025Q4 queue (user-defined, historical)",
           "as_of": x["as_of"], "closed_queue_status": x["closed_queue_status"], "not_supported_status": NOT_SUPPORTED_STATUS,
           "ia_undated_start_state": IA_UNDATED_NOTE + " (post-IA state at 2025Q4; ticket13h_ia_undated_patch.csv)",
           "dp_layer": {"variant": "B", "files": list(DP_FILES), "rule": __doc__.split("  DP layer")[1].split("  Known status")[0].strip()},
           "known_status": {"as_of": x["as_of"], "upto_quarters": x["known_upto_quarters"],
                            "rule": "closed_queue: not forecast; withdrawn by 2026Q3: withdrawal = 1 in its quarter (undated: "
                                    "by 2026Q3, the third quarter); in service by 2026Q3: COD = 1 in its quarter (undated: the "
                                    "third quarter); active at 2026Q3: conditioned on no withdrawal in 2026Q1-Q3 "
                                    "(exact path conditioning; IA not conditioned); not in the export: not conditioned"}}
    cfg["output_basis"] = {k: {**b, "as_of": x["as_of"]} for k, b in v2cfg["output_basis"].items()}
    (d / "config.json").write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n")
    for f in ("c_hazards.json", "warnings.json"):
        (d / f).write_text((ARTIFACTS / AR.MODEL_VERSION_V2 / f).read_text())
    for f in DP_FILES:
        (d / f).write_text((DP_DIR / f).read_text())
    (d / STATUS_FILE).write_text(STATUS_SRC.read_text())
    (d / "dp_extras.json").write_text(json.dumps({k: x[k] for k in ("warnings", "known_upto_quarters", "as_of_quarter",
                                                                    "next_dp_exposure", "as_of")}, indent=2, sort_keys=True) + "\n")
    import scipy, statsmodels
    used = {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
            "statsmodels": statsmodels.__version__, "scipy": scipy.__version__}
    v2man = json.loads((ARTIFACTS / AR.MODEL_VERSION_V2 / "manifest.json").read_text())
    files = sorted(p.name for p in d.iterdir() if p.is_file() and p.name != "manifest.json")
    manifest = {
        "model_version": MODEL_VERSION_V2DP, "model_specification": cfg["model_specification"],
        "training_start": AR.TRAIN[0], "training_end": AR.TRAIN[1], "ia_data_method": cfg["ia_data_method"],
        "cohort_method": cfg["cohort_method"], "environment_default": cfg["environment_default"],
        # adoption_note is kept as built: it is part of the committed manifest (scripts/compare_rebuild.py). The
        # default changed to pjm_beta_v2dp in Ticket 26 (engine/api.py).
        "queue_position_policy": cfg["queue_position_policy"], "adoption_note": "Tickets 13g/13h: behind PJM_ENGINE_MODEL=pjm_beta_v2dp; "
                                                                                "pjm_beta_v2 stays the default",
        "legacy_record_method": "none (v2q panel; no redated variant)",
        "forecast_origin_default": "2025Q4", "data_version": DATA_VERSION_V2DP, "data_asof": "2025Q4",
        "known_status_asof": x["as_of"],
        "data_snapshot_hash": snap["files"]["records.csv"], "source_data_hashes": snap["source_hashes"],
        "variants": [v], "central_variant": v,
        "sensitivity_variants_note": "base_observed only: the IA-date sensitivity band is not available for v2dp.",
        "scenarios": [SCENARIO_V2DP], "horizon_max_quarters": AR.MAX_HORIZON_V2,
        "validated_horizons": v2man["validated_horizons"],
        "validated_horizons_note": "copied from pjm_beta_v2 (Ticket 7b); the DP layer was checked in Tickets 13b-13f, not re-run here",
        "unprocessed_cohort_policy": v2man["unprocessed_cohort_policy"],
        "ref_pos_v1": {"mw_ahead": ref["mw_ahead"], "n_ahead": ref["n_ahead"]},
        "deadline_registry_version": registry.REGISTRY_VERSION, "dependencies": used, "pinned_versions": AR.PINNED_V2,
        "code_commit": AR._git("rev-parse", "HEAD"),
        "code_files": {str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
                       for p in sorted(list(ENGINE_DIR.glob("*.py")) + list((ROOT / "model" / "pjmq").glob("*.py")))},
        "dp_source_hashes": {f: sha256_file(DP_DIR / f) for f in DP_FILES + (STATUS_SRC.name, WARN_SRC.name, IA_UNDATED_PATCH.name)},
        "files": {f: sha256_file(d / f) for f in files},
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (d / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


if __name__ == "__main__":
    m = build_artifact_v2dp()
    print(json.dumps({k: m[k] for k in ["model_version", "data_version", "variants", "dependencies", "code_commit"]}, indent=2))

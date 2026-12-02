"""Model version v2 (pjm_beta_v2): the final waste-estimator model from Tickets 1-6d.

v1 (pjm_beta_v1) stays exactly as it was: this module adds a second model version and changes no v1 code path.
Select a version through MODEL_VERSIONS; v1 callers keep using pjmq.final_model / pjmq.simulate unchanged.

v2 specification (Ticket 6d V0 + storage era term V1s, adopted in Ticket 7 with a +0.01 tolerance on the
other-technology guard rail):
  in-studies  ridge MNL (lambda 3), production features, + TC group indicators (tc1, tc2; neither = 0/0)
              + per-group wave-quarter dummies (fit only; 0 in forecasts) + storage x (entry 2016+) for every
              outcome; no post-reform flag, no shared deadline flag, no cohort collapse; trained 2005Q1-2025Q4.
  post-IA     ridge MNL (lambda 3), production features + storage x (entry 2016+); no wave dummies, no
              recalibration (historical COD pace); trained 2005Q1-2025Q4.
  environment long-run intercepts only (scenario "default").
  output C    post-IA withdrawal replaced by observed 2021+ signer rates by technology (constant quarterly hazard
              within each year since signing; year-3 hazard after year 3; the all-signers row for technologies
              with fewer than 30 signers). The model's post-IA COD hazard is kept; stay = 1 - withdraw - COD.

One-quarter transition tables (stage x stage age x event) are the single interface: the exact probability-mass
chain here and the engine's Monte Carlo paths both read the same table.
"""

import numpy as np
import pandas as pd

from pjmq.features import tech_group
from pjmq.fitting import fit_stage_ridge, linear_predictor, softmax_stay
from pjmq.model import STAGES, stage_rows

LAM = 3.0
TRAIN = ("2005Q1", "2025Q4")
TOP_AGE = 21                                  # = pjmq.simulate.TOP_AGE (ages 21+ share one state)
TC1 = ["AE1", "AE2", "AF1", "AF2", "AG1"]
TC2 = ["AG2", "AH1"]
WAVES = {"TC1": ["2023Q3", "2024Q2", "2025Q1", "2025Q4"], "TC2": ["2024Q4", "2025Q1", "2025Q4"]}
WAVE_COLS = [f"wave_{g}_{q}" for g, qs in WAVES.items() for q in qs]
ERA_COL = "sto_2016"
STUDIES_EXTRA = ["tc1", "tc2"] + WAVE_COLS + [ERA_COL]
IA_EXTRA = [ERA_COL]

# Observed post-IA withdrawal, 2021+ signers, Aalen-Johansen (COD competing), extended panel.
# Source: research/pjm_quarterly/outputs/scorecard_ticket6.txt, section C-FALLBACK.
C_SOURCE = "research/pjm_quarterly/outputs/scorecard_ticket6.txt (C-FALLBACK)"
C_MIN_SIGNERS = 30
C_OBSERVED = {   # tech: (signers, cumulative withdrawal within 1y, 2y, 3y of signing)
    "Gas/fossil": (13, (0.000, 0.385, 0.385)),
    "Hybrid": (50, (0.220, 0.446, 0.677)),
    "Other": (5, (0.200, 0.200, 0.200)),
    "Solar": (401, (0.058, 0.152, 0.229)),
    "Storage": (64, (0.156, 0.261, 0.362)),
    "Wind": (24, (0.042, 0.172, 0.172)),
    "all": (557, (0.083, 0.197, 0.281)),
}

MODEL_VERSIONS = {
    "pjm_beta_v1": {"module": "pjmq.final_model + pjmq.simulate", "note": "unchanged"},
    "pjm_beta_v2": {"module": "pjmq.model_v2", "lam": LAM, "train": TRAIN, "studies_extra": STUDIES_EXTRA,
                    "ia_extra": IA_EXTRA, "environment": "long-run (default)", "c_source": C_SOURCE},
}

S_EV = ["stay", "withdraw", "ia", "cod"]      # table event order (IA stage has ia = 0)
STUDIES, IA = 0, 1


# --- panel columns and fit ---------------------------------------------------------------------------------

def tc_group(q_id):
    pre = pd.Series(np.asarray(q_id, dtype=object)).astype(str).str.extract(r"^([A-Z]+\d?)-")[0]
    return np.select([pre.isin(TC1), pre.isin(TC2)], ["TC1", "TC2"], "other")


def storage_era(type_clean, q_year):
    return ((tech_group(pd.Series(np.asarray(type_clean, dtype=object))) == "Storage").to_numpy()
            & (np.asarray(q_year, float) >= 2016)).astype(float)


def prepare_panel(P):
    """Add the v2 design columns to a panel (copy)."""
    P = P.copy()
    grp = tc_group(P.q_id.to_numpy())
    qo = pd.PeriodIndex(P.cal_q, freq="Q").asi8
    P["tc1"] = (grp == "TC1").astype(float)
    P["tc2"] = (grp == "TC2").astype(float)
    for g, qs in WAVES.items():
        for qq in qs:
            P[f"wave_{g}_{qq}"] = ((grp == g) & (qo == pd.Period(qq, freq="Q").ordinal)).astype(float)
    P[ERA_COL] = storage_era(P.type_clean, P.q_year)
    return P


def fit(P, train=TRAIN, lam=LAM):
    """v2 fits {studies, ia} on a prepared panel. Extra columns without variation in the training rows are dropped."""
    out = {}
    for st, extra in (("studies", STUDIES_EXTRA), ("ia", IA_EXTRA)):
        r = stage_rows(P, st, train)
        ex = [c for c in extra if r[c].nunique() > 1]
        f = fit_stage_ridge(P, st, train, lam=lam, extra=ex)
        if not f["converged"]:
            raise RuntimeError(f"v2 {st} fit did not converge ({train})")
        out[st] = f
    return out


# --- output C hazards --------------------------------------------------------------------------------------

def c_hazards(observed=C_OBSERVED, min_signers=C_MIN_SIGNERS):
    """Quarterly post-IA withdrawal hazard per technology for years 1, 2, 3 since signing (year 3 applies after)."""
    out = {}
    for t, (n, F) in observed.items():
        src = t if (n >= min_signers or t == "all") else "all"
        F = observed[src][1]
        prev, hz = 0.0, []
        for f in F:
            ratio = (1 - f) / (1 - prev)
            hz.append(1 - ratio ** 0.25)
            prev = f
        out[t] = {"source_row": src, "signers": n, "cumulative": list(F), "quarterly_hazard": hz}
    return out


def c_hazard_by_age(hz_years):
    """(TOP_AGE,) hazard for IA-stage ages 1..TOP_AGE (age 1-4 = year 1 after signing, ...)."""
    ages = np.arange(1, TOP_AGE + 1)
    yr = np.minimum((ages - 1) // 4, 2)
    return np.asarray(hz_years, float)[yr]


# --- transition tables -------------------------------------------------------------------------------------

def profile_rows(profiles):
    """Prediction rows: production columns + v2 extras (waves 0 in forecasts)."""
    p = profiles.reset_index(drop=True)
    grp = p["tc_group"].to_numpy() if "tc_group" in p else tc_group(p.get("q_id", pd.Series([""] * len(p))).to_numpy())
    rows = p[["type_clean", "service", "q_year", "mw", "mw_ahead", "n_ahead"]].copy()
    rows["tc1"] = (grp == "TC1").astype(float)
    rows["tc2"] = (grp == "TC2").astype(float)
    for c in WAVE_COLS:
        rows[c] = 0.0
    rows[ERA_COL] = storage_era(rows.type_clean, rows.q_year)
    return rows


def stage_probs(fit_st, rows):
    """(n, TOP_AGE, K) model probabilities for every profile and stage age, stay first."""
    n = len(rows)
    big = pd.concat([rows.assign(age_state=a) for a in range(1, TOP_AGE + 1)], ignore_index=True)
    P = softmax_stay(linear_predictor(fit_st, big))
    return P.reshape(TOP_AGE, n, -1).transpose(1, 0, 2)


def transition_tables(fits, profiles, hazards=None, apply_c=True):
    """(n, 2, TOP_AGE, 4) tables [stay, withdraw, ia, cod]. apply_c replaces the IA-stage withdrawal hazard."""
    rows = profile_rows(profiles)
    n = len(rows)
    T = np.zeros((n, 2, TOP_AGE, 4))
    T[:, STUDIES] = stage_probs(fits["studies"], rows)
    Pi = stage_probs(fits["ia"], rows)           # stay, withdraw, cod
    T[:, IA, :, 0], T[:, IA, :, 1], T[:, IA, :, 3] = Pi[..., 0], Pi[..., 1], Pi[..., 2]
    if apply_c:
        hazards = hazards or c_hazards()
        tg = tech_group(rows.type_clean).to_numpy()
        for j in range(n):
            h = c_hazard_by_age(hazards.get(tg[j], hazards["all"])["quarterly_hazard"])
            T[j, IA, :, 1] = h
            T[j, IA, :, 0] = 1.0 - h - T[j, IA, :, 3]
        if (T[:, IA, :, 0] < -1e-12).any():
            raise ValueError("post-IA hazards: withdrawal + COD exceed 1")
        T[:, IA, :, 0] = np.maximum(T[:, IA, :, 0], 0.0)
    return T


# --- exact probability-mass chain ----------------------------------------------------------------------------

def exact_chain(T, start_stage, start_age, horizon):
    """Per-quarter event probabilities for one table. Returns dict of (horizon,) arrays:
    ia, wd_pre, wd_post, cod_studies, cod_ia (events during quarter t) and in_studies, holding_ia (state after t)."""
    S, I = np.zeros(TOP_AGE), np.zeros(TOP_AGE)
    (S if start_stage == STUDIES else I)[min(int(start_age), TOP_AGE) - 1] = 1.0
    out = {k: np.zeros(horizon) for k in ("ia", "wd_pre", "wd_post", "cod_studies", "cod_ia", "in_studies", "holding_ia")}
    for t in range(horizon):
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


def cumulative_outcomes(chain):
    """Cumulative IA, withdraw before IA, withdraw after IA, COD, still waiting (sum of the last four = 1)."""
    c = {"ia": np.cumsum(chain["ia"]), "withdraw_pre_ia": np.cumsum(chain["wd_pre"]),
         "withdraw_post_ia": np.cumsum(chain["wd_post"]), "cod": np.cumsum(chain["cod_studies"] + chain["cod_ia"])}
    c["still_waiting"] = chain["in_studies"] + chain["holding_ia"]
    return c


def sim_interface(fits, profiles, horizon, apply_c=False):
    """Scorecard interface (research 07_waste_scorecard sim_fn columns) over the v2 tables and exact chain."""
    profiles = profiles.reset_index(drop=True)
    T = transition_tables(fits, profiles, apply_c=apply_c)
    st = (profiles.stage == "ia").to_numpy().astype(int)
    age = profiles.quarters_in_stage.to_numpy(int)
    cols = {c: np.empty((len(profiles), horizon)) for c in ["p_ia", "p_withdraw", "p_cod", "p_withdraw_studies", "p_withdraw_ia"]}
    for j in range(len(profiles)):
        ch = exact_chain(T[j], st[j], age[j], horizon)
        cols["p_ia"][j], cols["p_cod"][j] = ch["ia"], ch["cod_studies"] + ch["cod_ia"]
        cols["p_withdraw_studies"][j], cols["p_withdraw_ia"][j] = ch["wd_pre"], ch["wd_post"]
        cols["p_withdraw"][j] = ch["wd_pre"] + ch["wd_post"]
    return pd.DataFrame({c: v.ravel() for c, v in cols.items()})


def coefficient_table(fits):
    return {st: f["params"] for st, f in fits.items()}


"""Canonical ProjectProfile (profile_v1) and source adapters.

Every source (existing queue record, historical record, user form) normalizes to the same
ProjectProfile. The forecasting engine reads only profile fields, never the source.
"""

from dataclasses import asdict, dataclass, field
from typing import Optional

import pandas as pd

from engine.common import q, qstr

PROFILE_VERSION = "profile_v1"
SOURCES = ("existing_queue_project", "historical_project", "user_defined_project")
STAGES = ("pre_queue", "studies", "ia_signed")
IA_STATUS = ("not_signed", "signed_dated", "signed_undated")

# User-facing technology names -> a raw LBNL type the model maps to the same group.
TECH_ALIASES = {"storage": "Battery", "battery": "Battery", "hybrid": "Solar+Battery", "solar+storage": "Solar+Battery",
                "gas/fossil": "Gas", "gas": "Gas", "solar": "Solar", "wind": "Wind", "offshore wind": "Offshore Wind"}


@dataclass
class ProjectProfile:
    project_source: str
    technology: str                                  # raw LBNL type (e.g. "Solar", "Battery", "Solar+Battery")
    mw: float
    current_stage: str                               # pre_queue | studies | ia_signed
    label: Optional[str] = None
    project_id: Optional[str] = None
    queue_id: Optional[str] = None
    service_type: str = "unknown"                    # NRIS | ERIS | unknown
    state: Optional[str] = None
    zone: Optional[str] = None                       # transmission owner (LBNL 'utility')
    county: Optional[str] = None
    queue_entry_quarter: Optional[str] = None        # required for studies / ia_signed
    expected_queue_entry_quarter: Optional[str] = None   # required for pre_queue
    ia_quarter: Optional[str] = None                 # required when ia_status == signed_dated
    ia_status: str = "not_signed"
    state_as_of: Optional[str] = None                # quarter the stage/ia fields describe (records: data_asof)
    legacy_redated_entry_quarter: Optional[str] = None   # G1: TC2 legacy records only (records adapter)
    reported_mw_ahead: Optional[float] = None        # research-only, never used centrally
    reported_n_ahead: Optional[int] = None           # research-only, never used centrally
    source_status: Optional[str] = None              # e.g. LBNL q_status, for display only
    assumptions: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)

    def validate(self):
        errs = []
        if self.project_source not in SOURCES: errs.append(f"project_source must be one of {SOURCES}")
        if self.current_stage not in STAGES: errs.append(f"current_stage must be one of {STAGES}")
        if self.ia_status not in IA_STATUS: errs.append(f"ia_status must be one of {IA_STATUS}")
        if not (isinstance(self.mw, (int, float)) and self.mw > 0): errs.append("mw must be > 0")
        if self.service_type not in ("NRIS", "ERIS", "unknown"): errs.append("service_type must be NRIS, ERIS or unknown")
        if self.current_stage == "pre_queue" and not self.expected_queue_entry_quarter:
            errs.append("pre_queue requires expected_queue_entry_quarter")
        if self.current_stage in ("studies", "ia_signed") and not self.queue_entry_quarter:
            errs.append("in-queue profiles require queue_entry_quarter")
        if self.ia_status == "signed_dated" and not self.ia_quarter:
            errs.append("signed_dated requires ia_quarter")
        if self.current_stage == "ia_signed" and self.ia_status == "not_signed":
            errs.append("ia_signed stage requires ia_status signed_dated or signed_undated")
        if self.project_source != "user_defined_project" and not self.project_id:
            errs.append("records require project_id")
        if errs:
            raise ValueError("; ".join(errs))
        return self


def canonical_technology(t):
    return TECH_ALIASES.get(str(t).strip().lower(), str(t).strip())


# --- adapters --------------------------------------------------------------------------------------

def from_user_form(form):
    """Normalize a manual form. Unknown fields stay unknown; nothing is inferred silently."""
    f = dict(form)
    stage = f.get("current_stage", "pre_queue")
    assumptions = []
    svc = f.get("service_type") or "unknown"
    if svc == "unknown":
        assumptions.append("service type not provided")
    ia_q = qstr(q(f.get("ia_date") or f.get("ia_quarter")))
    if stage == "ia_signed":
        ia_status = "signed_dated" if ia_q else "signed_undated"
    else:
        ia_status = "not_signed"
        ia_q = None
    p = ProjectProfile(
        project_source="user_defined_project", label=f.get("label"), project_id=f.get("project_id"),
        queue_id=f.get("queue_id"), technology=canonical_technology(f["technology"]), mw=float(f["mw"]),
        service_type=svc, state=f.get("state"), zone=f.get("zone"), county=f.get("county"), current_stage=stage,
        queue_entry_quarter=qstr(q(f.get("queue_entry_date") or f.get("queue_entry_quarter"))),
        expected_queue_entry_quarter=qstr(q(f.get("expected_queue_entry_quarter"))),
        ia_quarter=ia_q, ia_status=ia_status, state_as_of=qstr(q(f.get("state_as_of"))),
        reported_mw_ahead=f.get("reported_mw_ahead"), reported_n_ahead=f.get("reported_n_ahead"),
        assumptions=assumptions)
    return p.validate()


def from_lbnl_record(rec, origin):
    """Profile from one row of the records snapshot (see artifact.build_snapshot), as of `origin`.

    `origin` <= data_asof. Stage at origin follows the panel rules: a project is in the IA stage
    from the quarter after its (observed/FERC) IA quarter. An executed IA with no usable date is
    `signed_undated`; its date is never imputed into the project state.
    """
    O = q(origin)
    entry = q(rec["entry_q"])
    end = q(rec["end_q"]) if rec["final_event"] != "censored" else None
    if entry is None or entry > O or (end is not None and end <= O):
        raise ValueError(f"{rec['project_key']} is not active after {O}")
    ia = q(rec["ia_q"])
    if ia is not None and ia <= O:
        stage, ia_status = "ia_signed", "signed_dated"
    else:
        # An IA dated after the origin is future information and is never used.
        undated = (rec["IA_phase_clean"] == "IA Executed") and ia is None
        stage = "studies"
        ia_status = "signed_undated" if undated else "not_signed"
        ia = None
    source = "existing_queue_project" if rec["final_event"] == "censored" and str(O) == rec["data_asof"] else "historical_project"
    return ProjectProfile(
        project_source=source, label=rec.get("q_id"), project_id=rec["project_key"], queue_id=rec.get("q_id"),
        technology=str(rec["type_clean"]), mw=float(rec["mw"]),
        service_type=rec["service"] if rec["service"] in ("NRIS", "ERIS") else "unknown",
        state=rec.get("state"), zone=rec.get("utility"), county=rec.get("county"), current_stage=stage,
        queue_entry_quarter=str(entry), ia_quarter=qstr(ia) if stage == "ia_signed" else None, ia_status=ia_status,
        state_as_of=str(O), legacy_redated_entry_quarter=rec.get("legacy_redated_entry_q") or None,
        source_status=rec.get("q_status"),
        assumptions=[] if rec["service"] in ("NRIS", "ERIS") else ["service type unknown in LBNL"]).validate()


# --- derived state -------------------------------------------------------------------------------

def derive_state(p, origin, entry_override=None):
    """Model-facing state at the forecast origin. No age advances beyond `state_as_of` silently.

    Returns dict(stage_model, sim_age, stage_age_quarters, queue_age_quarters, entry_year, horizon_anchor).
    sim_age is the panel age_state of the first simulated quarter (origin + 1, or the entry quarter
    for pre-queue projects).
    """
    O = q(origin)
    if p.current_stage == "pre_queue":
        e = q(p.expected_queue_entry_quarter)
        return dict(stage_model="studies", sim_age=1, stage_age_quarters=None, queue_age_quarters=None,
                    entry_year=e.year, horizon_anchor="expected_queue_entry", first_quarter=str(e))
    as_of = q(p.state_as_of) or O
    if as_of != O:
        raise ValueError(f"profile state is described at {as_of}, not at forecast origin {O}; "
                         "re-describe the state at the origin instead of ageing it silently")
    entry = q(entry_override or p.queue_entry_quarter)
    if entry > O:
        raise ValueError("queue entry after forecast origin: use current_stage='pre_queue'")
    queue_age = O.ordinal - entry.ordinal + 1
    if p.ia_status == "signed_undated":
        # IA executed, date unknown: the model stage and stage age are not knowable.
        return dict(stage_model=None, sim_age=None, stage_age_quarters=None, queue_age_quarters=queue_age,
                    entry_year=entry.year, horizon_anchor="forecast_origin", first_quarter=str(O + 1))
    if p.current_stage == "ia_signed" and p.ia_status == "signed_dated":
        ia = q(p.ia_quarter)
        if ia > O or ia < entry:
            raise ValueError("ia_quarter must lie between queue entry and the forecast origin")
        stage_age = O.ordinal - ia.ordinal
        return dict(stage_model="ia", sim_age=stage_age + 1, stage_age_quarters=stage_age, queue_age_quarters=queue_age,
                    entry_year=entry.year, horizon_anchor="forecast_origin", first_quarter=str(O + 1))
    stage_age = queue_age
    return dict(stage_model="studies", sim_age=stage_age + 1, stage_age_quarters=stage_age, queue_age_quarters=queue_age,
                entry_year=entry.year, horizon_anchor="forecast_origin", first_quarter=str(O + 1))

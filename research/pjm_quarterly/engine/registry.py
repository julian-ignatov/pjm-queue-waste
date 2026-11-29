"""Versioned deadline registry and four-state deadline exposure. Rules-based; never a probability."""

import re

REGISTRY_VERSION = "pjm_deadlines_v1"

# Content mirrors research/pjm_quarterly/beta_generator.py (approved under G7); sources as cited there.
REGISTRY = {
    "version": REGISTRY_VERSION,
    "as_of": "2025Q4",
    "groups": {
        "TC1": {"prefixes": ["AE1", "AE2", "AF1", "AF2", "AG1"], "process": "Transition Cycle 1",
                "source": "PJM transition rules, FERC ER22-2110 (Nov 2022)", "upcoming": []},
        "TC2": {"prefixes": ["AG2", "AH1"], "process": "Transition Cycle 2",
                "source": "PJM transition rules, FERC ER22-2110 (Nov 2022)",
                "upcoming": [{"when": "2026Q2-2026Q3 (estimated)",
                              "what": "Transition Cycle 2 Decision Point II: opens after Phase 2 (expected to end "
                                      "around June 2026) and runs 30 days; projects must meet DP II requirements "
                                      "or be terminated.",
                              "source": "PJM IPS materials (Nov 2024; Mar 2026 summary)"}],
                "legacy_dating_sensitive": True},
    },
    "history": [
        {"label": "TC1 affected group, 2023Q3", "withdrawn_share": 0.112, "source": "research/pjm_quarterly/outputs/g7_out.txt"},
        {"label": "TC2 affected group, 2024Q4", "withdrawn_share": 0.769, "source": "research/pjm_quarterly/outputs/g7_out.txt"},
        {"label": "Projects not exposed (same quarters)", "withdrawn_share": 0.035, "source": "research/pjm_quarterly/outputs/g7_out.txt"},
    ],
    "note": "Exposure is flagged by rule. The size of a future withdrawal wave cannot be forecast from past events.",
}


def queue_prefix(queue_id):
    if not queue_id:
        return None
    m = re.match(r"^([A-Z]+\d?)-", str(queue_id))
    return m.group(1) if m else None


def group_of(queue_id, registry=REGISTRY):
    pre = queue_prefix(queue_id)
    for name, g in registry["groups"].items():
        if pre in g["prefixes"]:
            return name
    return None


def deadline_state(profile, registry=REGISTRY):
    """{'state': exposed|not_exposed|unknown|not_applicable, 'group', 'basis', 'upcoming', 'registry_version'}."""
    base = {"registry_version": registry["version"], "group": None, "upcoming": []}
    if profile.current_stage == "pre_queue":
        return {**base, "state": "not_applicable",
                "basis": "Pre-queue project: no documented PJM decision point applies; reformed-cycle deadlines are not modelled."}
    if not profile.queue_id:
        return {**base, "state": "unknown", "basis": "Queue ID not provided, so the transition group cannot be determined."}
    pre = queue_prefix(profile.queue_id)
    if pre is None:
        return {**base, "state": "unknown", "basis": f"Queue ID '{profile.queue_id}' does not follow the PJM prefix format."}
    g = group_of(profile.queue_id, registry)
    if g is None:
        return {**base, "state": "not_exposed",
                "basis": f"Queue prefix {pre} is not in a registered transition group with an upcoming decision point."}
    grp = registry["groups"][g]
    if grp["upcoming"]:
        return {**base, "state": "exposed", "group": g, "upcoming": grp["upcoming"],
                "basis": f"Queue prefix {pre} belongs to {grp['process']}, which has a documented upcoming decision point."}
    return {**base, "state": "not_exposed", "group": g,
            "basis": f"{grp['process']} has no documented upcoming decision point as of {registry['as_of']}."}


def legacy_dating_sensitive(profile, registry=REGISTRY):
    g = group_of(profile.queue_id, registry)
    return bool(g and registry["groups"][g].get("legacy_dating_sensitive"))

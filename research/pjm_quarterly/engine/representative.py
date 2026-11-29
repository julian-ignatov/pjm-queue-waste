"""Representative test set + mixed comparison + simulation-interface smoke test.  python -m engine.representative"""

import json

import pandas as pd

from engine.artifact import load_records
from engine.common import OUT, dumps
from engine.forecast import forecast_projects, transition_probabilities
from engine.profile import from_lbnl_record, from_user_form

GEN = "2026-11-23T00:00:00Z"
rec = load_records()
act = rec[rec.final_event == "censored"].copy()
act["ey"] = act.entry_q.str[:4].astype(int)
clean = act[(act.ey <= 2020) & (act.legacy_redated_entry_q == "") & ~((act.IA_phase_clean == "IA Executed") & (act.ia_q == ""))]


def pick(df, mw_target):
    df = df.assign(d=(df.mw - mw_target).abs()).sort_values(["d", "project_key"])
    return df.iloc[0]


studies = clean[clean.ia_q == ""]
cases = {
    "1 small solar, studies": from_lbnl_record(pick(studies[studies.type_clean == "Solar"], 20), "2025Q4"),
    "2 large solar, studies": from_lbnl_record(pick(studies[studies.type_clean == "Solar"], 180), "2025Q4"),
    "3 storage, studies": from_lbnl_record(pick(studies[studies.type_clean == "Battery"], 100), "2025Q4"),
    "4 wind, studies": (from_lbnl_record(pick(studies[studies.type_clean == "Wind"], 150), "2025Q4")
                        if (studies.type_clean == "Wind").any() else
                        from_user_form(dict(label="Wind 150 MW (user)", technology="Wind", mw=150, service_type="NRIS", state="IL",
                                            zone="ComEd", current_stage="studies", queue_entry_quarter="2019Q2", state_as_of="2025Q4"))),
    "5 gas, studies": from_lbnl_record(pick(studies[studies.type_clean == "Gas"], 300), "2025Q4"),
    "6 IA-stage project": from_lbnl_record(pick(clean[(clean.ia_q != "") & (clean.type_clean == "Solar")], 100), "2025Q4"),
    "7 2021+ unprocessed cohort": from_lbnl_record(pick(act[(act.ey >= 2021) & (act.type_clean == "Solar") & (act.ia_q == "")
                                                            & act.q_id.str.startswith("AH1")], 100), "2025Q4"),
    "8 signed-undated": from_lbnl_record(pick(act[(act.IA_phase_clean == "IA Executed") & (act.ia_q == "") & (act.type_clean == "Solar")], 50), "2025Q4"),
    "9 pre-queue solar (hypothetical)": from_user_form(dict(label="Planned solar 200 MW", technology="Solar", mw=200, service_type="NRIS",
                                                             state="VA", zone="Dominion", current_stage="pre_queue",
                                                             expected_queue_entry_quarter="2027Q1")),
    "10 pre-queue storage (hypothetical)": from_user_form(dict(label="Planned storage 100 MW", technology="Storage", mw=100,
                                                                service_type="NRIS", state="NJ", zone="PSEG", current_stage="pre_queue",
                                                                expected_queue_entry_quarter="2027Q2")),
    "11 out-of-support (hypothetical)": from_user_form(dict(label="Solar 1,500 MW (user)", technology="Solar", mw=1500, service_type="NRIS",
                                                             state="PA", zone="PPL", current_stage="studies",
                                                             queue_entry_quarter="2019Q1", state_as_of="2025Q4")),
}
res = forecast_projects(list(cases.values()), generated_at=GEN)
summ = []
for (name, p), r in zip(cases.items(), res["projects"]):
    f, t, pr, sc = r["forecast"], r["timing"], r["peers"], r["scenarios"]["values"]
    summ.append({
        "case": name,
        "profile": {k: r["project"][k] for k in ["label", "source", "technology", "mw", "service_type", "zone", "current_stage",
                                                  "ia_status", "queue_entry_quarter", "expected_queue_entry_quarter",
                                                  "quarters_in_queue", "quarters_in_stage"]},
        "support": {"level": r["support"]["level"], "reasons": r["support"]["reasons"]},
        "basis": f["basis"],
        "headline_p_ia": [x["display"] for x in f["p_ia"]] if f.get("p_ia") else None,
        "next_quarter": f.get("next_quarter"),
        "operation": [x["band"] for x in f["operation"]] if f.get("operation") else None,
        "scenarios": {env: ({k: v["display"] for k, v in vals.items()} if "p_ia_3y" in vals else vals) for env, vals in sc.items()},
        "timing": {k: ({kk: v[kk] for kk in ("p10", "p50", "p90", "relative_to")} if v.get("shown") else v.get("reason")) for k, v in t.items()},
        "peers": ({"definition": pr["definition"], "n": pr["n"], "events": pr["events"],
                   **({"reached_by_age": pr["reached_by_age"], "waited_longer_than": pr["waited_longer_than"], "quarters": pr["quarters_in_stage"]}
                      if "reached_by_age" in pr else {"progression": pr.get("progression")})} if pr.get("status") == "shown" else pr),
        "deadline": r["drivers"]["rules_based"]["deadline"]["state"],
        "confidence": r["confidence"]["overall"], "flags": r["confidence"]["flags"], "rule_trace": r["confidence"]["rule_trace"],
        "copy": r["support"].get("copy") or f.get("note") or f.get("scenario_note"),
        "provenance": {k: r["provenance"][k] for k in ["model_version", "data_version", "forecast_origin", "project_source",
                                                       "central_variant", "queue_position", "cohort_assumption", "output_sha256"]},
        "currency": r["currency"]["staleness_status"],
    })
(OUT / "representative.json").write_text(json.dumps(summ, indent=2, default=str) + "\n")
pd.DataFrame(res["comparison"]).to_csv(OUT / "representative_comparison.csv", index=False, lineterminator="\n")
(OUT / "representative_pairwise.json").write_text(json.dumps(res["pairwise"], indent=2) + "\n")

# mixed comparison: existing vs existing vs user-defined
mix = forecast_projects([cases["1 small solar, studies"], cases["2 large solar, studies"], cases["9 pre-queue solar (hypothetical)"],
                         from_user_form(dict(label="User solar 30 MW 2019", technology="Solar", mw=30, service_type="NRIS", current_stage="studies",
                                             queue_entry_quarter="2019Q3", state_as_of="2025Q4"))], generated_at=GEN)
(OUT / "mixed_comparison.json").write_text(json.dumps({"comparison": mix["comparison"], "pairwise": mix["pairwise"]}, indent=2, default=str) + "\n")

# simulation interface smoke test (one quarter, unchanged fitted model)
states = pd.DataFrame([dict(type_clean="Solar", service="NRIS", q_year=2019.0, mw=20.0, stage="studies", age_state=12),
                       dict(type_clean="Solar", service="NRIS", q_year=2019.0, mw=20.0, stage="ia", age_state=3)])
tp = transition_probabilities(states)
print(tp.round(4).to_string())
print(json.dumps(summ, indent=1, default=str))
print(json.dumps(mix["pairwise"], indent=1))

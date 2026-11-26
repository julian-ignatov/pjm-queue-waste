// Display copy and formatting for the Comparison UI. Translates backend states into words;
// it never computes probabilities, rankings or support levels.
import type { Basis, Deadline, ForecastRecord, PairResult, PairStatus, Peers, ScenarioKey, SupportLevel } from "./types";

export const BASIS_LABEL: Record<Basis, string> = {
  forecast: "Forecast",
  scenario_outlook: "Scenario outlook",
  historical_analog: "Historical analog",
  not_available: "Not modelled",
};

export const BASIS_NOUN: Record<Basis, string> = {
  forecast: "a modeled in-queue forecast",
  scenario_outlook: "a scenario outlook for an unprocessed 2021+ cohort",
  historical_analog: "a historical analog for a planned project",
  not_available: "not modelled",
};

export const BASIS_STYLE: Record<Basis, string> = {
  forecast: "bg-model-bg text-model border-model/40",
  scenario_outlook: "bg-scen-bg text-scen border-scen/60 border-dashed",
  historical_analog: "bg-bench-bg text-bench border-bench/40",
  not_available: "bg-surface text-muted border-line",
};

export const SUPPORT_LABEL: Record<SupportLevel, string> = {
  IN_SUPPORT: "In model support",
  LIMITED_SUPPORT: "Limited support",
  UNPROCESSED_COHORT: "Unprocessed cohort",
  HISTORICAL_ANALOG_ONLY: "Historical analog only",
  OUT_OF_SUPPORT: "Outside model support",
};

export const SCENARIO_LABEL: Record<ScenarioKey, string> = {
  long_run: "Long-run processing",
  recent_processing: "Recent processing",
  baseline_2015_19: "2015–19 environment",
};
export const SCENARIOS: ScenarioKey[] = ["long_run", "recent_processing", "baseline_2015_19"];

export const STAGE_LABEL = { pre_queue: "Pre-queue (planned)", studies: "In studies", ia_signed: "IA signed" } as const;

export const DEADLINE_LABEL: Record<Deadline["state"], string> = {
  exposed: "Exposed",
  not_exposed: "Not exposed",
  unknown: "Unknown",
  not_applicable: "Not applicable",
};

export const CONFIDENCE_STYLE: Record<string, string> = {
  HIGH: "bg-ok-bg text-ok",
  MEDIUM: "bg-model-bg text-model",
  LOW: "bg-warn-bg text-warn",
  NOT_RATED: "bg-surface text-muted",
};

export const FLAG_COPY: Record<string, string> = {
  IA_data_sensitive: "IA-date data sensitivity: the 3-year IA range across plausible IA-date constructions is wide.",
  probability_capped: "At least one IA probability is 40% or higher and is shown as “40%+”: high probabilities were over-confident in validation.",
  probability_upper_range: "At least one IA probability is 20% or higher, where calibration is weaker.",
  weak_technology: "This technology had weak IA calibration or ranking in historical validation.",
  weak_operation_support: "Low chance of operation within 3 years; operation is shown in coarse bands only.",
  deadline_exposure: "The project is in a group facing a documented PJM decision point. This is a rules-based flag, not a probability.",
  legacy_dating_sensitive: "Transition Cycle 2 legacy record: results move if the 2025 queue date is treated as a re-dated 2020–21 request.",
  peer_sample_weak: "The peer benchmark fell back to technology-only peers or is not available.",
  sparse_zone_support: "Few historical IA events in this zone. Zone is not a model input.",
  extrapolated_MW: "Project size is outside the typical historical range for this technology.",
  assumed_service: "Service type not provided; scored as NRIS.",
  hypothetical_input: "User-entered project: inputs are not verified against PJM records.",
  pre_queue_assumption: "Planned project: outputs describe how comparable historical projects progressed, not PJM's reformed process.",
  unprocessed_cohort: "2021+ entrants have almost no resolved outcomes (12 IAs among 1,905), so only scenario values are shown.",
  signed_undated: "IA executed but the date is unknown: IA probability and timing are not applicable.",
  stale_data_warning: "Model data are 2–3 quarters old; some project states may have changed.",
  stale_data_restricted: "Model data are 4+ quarters old (as of 2025Q4): not a current-queue forecast.",
};

export function flagLabel(f: string) {
  return f.replace(/^stale_data_/, "stale data: ").replace(/_/g, " ").replace(/\bIA\b/i, "IA").replace(/\bMW\b/i, "MW");
}

export const pctText = (x: number) => `${Math.round(x * 100)}%`;
export const bandText = (b: { lo: number; hi: number }) => `${Math.round(b.lo * 100)}–${Math.round(b.hi * 100)}%`;

export function quarterIndex(q: string) {
  const [y, n] = q.split("Q").map(Number);
  return y * 4 + (n - 1);
}
export const quarterLabel = (q: string) => q.replace("Q", " Q");

export function peerSentence(p: Peers): string {
  if (p.status !== "shown") return p.status === "too_early" ? "Peer benchmark shown after 4 quarters in stage." : "Peer group too small for a benchmark.";
  if (p.reached_by_age && p.quarters_in_stage != null) {
    return `${pctText(p.reached_by_age.central)} (${bandText(p.reached_by_age)}) of ${p.n.toLocaleString("en-US")} comparable projects reached ${p.event} by ${p.quarters_in_stage} quarters in stage.`;
  }
  if (p.progression) {
    const last = p.progression[p.progression.length - 1];
    return `${pctText(last.central)} (${bandText(last)}) of ${p.n.toLocaleString("en-US")} comparable projects reached ${p.event} within ${last.quarters} quarters.`;
  }
  return "";
}

// --- pairwise and summary: words for backend statuses only -----------------------------------------

export function pairSentence(pr: PairResult): string {
  const s: PairStatus = pr.comparison_status;
  const basisWords = pr.basis_a === "forecast" ? "modeled IA outlook" : pr.basis_a === "scenario_outlook" ? "scenario IA outlook" : "historical-analog IA outlook";
  if (s === "A_HIGHER") return `${pr.a} has a stronger ${basisWords} than ${pr.b}; the sensitivity ranges do not overlap.`;
  if (s === "B_HIGHER") return `${pr.b} has a stronger ${basisWords} than ${pr.a}; the sensitivity ranges do not overlap.`;
  if (s === "NOT_DISTINGUISHABLE") return `${pr.a} vs ${pr.b}: the difference is not meaningful given the model's data sensitivity.`;
  if (s === "DIFFERENT_BASIS") return `${pr.a} vs ${pr.b}: shown on different analytical bases (${BASIS_LABEL[pr.basis_a].toLowerCase()} vs ${BASIS_LABEL[pr.basis_b].toLowerCase()}) and should not be ranked directly.`;
  return `${pr.a} vs ${pr.b}: the current model does not support a direct comparison.`;
}

export const PAIR_BADGE: Record<PairStatus, { text: string; style: string }> = {
  A_HIGHER: { text: "Meaningful difference", style: "bg-model-bg text-model" },
  B_HIGHER: { text: "Meaningful difference", style: "bg-model-bg text-model" },
  NOT_DISTINGUISHABLE: { text: "Not distinguishable", style: "bg-surface text-foreground" },
  DIFFERENT_BASIS: { text: "Different basis", style: "bg-scen-bg text-scen" },
  NOT_COMPARABLE: { text: "Not comparable", style: "bg-surface text-muted" },
};

function whyNotComparable(r: ForecastRecord) {
  if (r.support.level === "OUT_OF_SUPPORT") return `${r.project.label} is outside historical model support`;
  if (r.project.ia_status === "signed_undated") return `${r.project.label} has an executed IA with no date`;
  if (r.project.current_stage === "ia_signed") return `${r.project.label} has already signed its IA`;
  return `${r.project.label} has no comparable IA value`;
}

/** Decision summary assembled only from backend pairwise statuses. */
export function summarize(pairs: PairResult[], recs: ForecastRecord[]): { headline: string; details: string[] } {
  const ranked = pairs.filter((p) => p.comparison_status === "A_HIGHER" || p.comparison_status === "B_HIGHER");
  const overlap = pairs.filter((p) => p.comparison_status === "NOT_DISTINGUISHABLE");
  const diff = pairs.filter((p) => p.comparison_status === "DIFFERENT_BASIS");
  const notComparable = recs.filter((_, i) => pairs.some((p) => p.comparison_status === "NOT_COMPARABLE" && (p.a_index === i || p.b_index === i)))
    .filter((r) => r.forecast.basis === "not_available" || !r.forecast.p_ia && r.project.current_stage === "ia_signed");
  const details: string[] = [];
  if (diff.length) details.push(`${diff.length} pair${diff.length > 1 ? "s are" : " is"} on different analytical bases and not ranked.`);
  if (notComparable.length) details.push(`Not compared: ${notComparable.map(whyNotComparable).join("; ")}.`);
  details.push("Statuses use the 3-year IA outlook under long-run processing and its IA-date sensitivity range.");

  if (pairs.length === 1) {
    const p = pairs[0];
    const ra = recs[p.a_index], rb = recs[p.b_index];
    if (p.comparison_status === "A_HIGHER" || p.comparison_status === "B_HIGHER") {
      const win = p.comparison_status === "A_HIGHER" ? p.a : p.b;
      return { headline: `${win} has the stronger ${p.basis_a === "forecast" ? "modeled" : BASIS_LABEL[p.basis_a].toLowerCase()} IA outlook. The sensitivity ranges do not overlap.`, details };
    }
    if (p.comparison_status === "NOT_DISTINGUISHABLE") return { headline: "Neither project has a clearly stronger outlook. Their sensitivity ranges overlap.", details };
    if (p.comparison_status === "DIFFERENT_BASIS")
      return { headline: `These projects cannot be ranked directly: ${ra.project.label} is ${BASIS_NOUN[p.basis_a]} and ${rb.project.label} is ${BASIS_NOUN[p.basis_b]}.`, details };
    return { headline: `The current model does not support a direct comparison of these projects.`, details };
  }
  // 3-5 projects: a project is "strongest" only if every same-basis pair involving it ranks it higher
  const n = recs.length;
  const strongest: number[] = [];
  for (let i = 0; i < n; i++) {
    const mine = pairs.filter((p) => (p.a_index === i || p.b_index === i) && ["A_HIGHER", "B_HIGHER", "NOT_DISTINGUISHABLE"].includes(p.comparison_status));
    if (mine.length && mine.every((p) => (p.comparison_status === "A_HIGHER" && p.a_index === i) || (p.comparison_status === "B_HIGHER" && p.b_index === i)))
      strongest.push(i);
  }
  if (!ranked.length && !overlap.length)
    return { headline: "These projects cannot be ranked directly: none of them share an analytical basis that supports comparison.", details };
  if (strongest.length === 1) {
    const i = strongest[0];
    const peersN = pairs.filter((p) => (p.a_index === i || p.b_index === i) && p.comparison_status !== "DIFFERENT_BASIS" && p.comparison_status !== "NOT_COMPARABLE").length;
    return { headline: `${recs[i].project.label} has the strongest ${recs[i].forecast.basis === "forecast" ? "modeled" : BASIS_LABEL[recs[i].forecast.basis].toLowerCase()} IA outlook among the ${peersN + 1} projects on the same basis.`, details };
  }
  if (!ranked.length) return { headline: "No project has a clearly stronger outlook: every directly comparable pair has overlapping sensitivity ranges.", details };
  return { headline: `Some differences are meaningful (${ranked.length} of ${ranked.length + overlap.length} comparable pairs), but no single project is clearly strongest.`, details };
}

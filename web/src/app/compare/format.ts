// Display copy and formatting for the Project and Cost screens. Translates backend states into words;
// it never computes probabilities, rankings or support levels.
import type { Basis, ForecastRecord, PairResult, SupportLevel } from "./types";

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

export const SUPPORT_LABEL: Record<SupportLevel, string> = {
  IN_SUPPORT: "In model support",
  LIMITED_SUPPORT: "Limited support",
  UNPROCESSED_COHORT: "Unprocessed cohort",
  HISTORICAL_ANALOG_ONLY: "Historical analog only",
  OUT_OF_SUPPORT: "Outside model support",
};

export const STAGE_LABEL = { pre_queue: "Pre-queue (planned)", studies: "In studies", ia_signed: "IA signed" } as const;

export function quarterIndex(q: string) {
  const [y, n] = q.split("Q").map(Number);
  return y * 4 + (n - 1);
}
export const quarterLabel = (q: string) => q.replace("Q", " Q");

// --- pairwise and summary: words for backend statuses only -----------------------------------------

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

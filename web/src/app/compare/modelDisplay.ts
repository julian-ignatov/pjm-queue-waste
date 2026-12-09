// Model-aware display rules and exact path-table summaries (pure; no React).
//
// The engine's numbers are never changed here. These helpers only decide how an existing engine value is worded
// (the 40%+ display cap and the IA-date sensitivity range are v1 conventions) and summarise the engine's own exact
// path table (v2 / v2dp) by counting its rows. No statistical adjustment, smoothing or re-weighting.
import type { ExitType, PathTable, SimulatedProject, SimOutcomes } from "./types";

export const MODEL_V1 = "pjm_beta_v1";
export const MODEL_V2 = "pjm_beta_v2";
export const MODEL_V2DP = "pjm_beta_v2dp";

/** v1 behaviour applies to pjm_beta_v1 and, conservatively, while the model is not known yet. */
export const isV1 = (model?: string | null) => !model || model === MODEL_V1;

/** The 40%+ display cap was a pjm_beta_v1 guardrail (over-confident high probabilities in v1 validation). */
export const V1_IA_DISPLAY_CAP = 0.4;
export const iaCapApplies = (model?: string | null) => isV1(model);

export const IA_BAND_NOT_AVAILABLE = "Not available";

/**
 * Is the IA-date sensitivity range meaningful for this model? pjm_beta_v2dp has a single IA-date variant
 * (base/observed), so the engine's min-max over variants collapses to the central value; that is "not available",
 * not a zero-width range. Explicit nulls (v2dp outcomes block) are also "not available".
 */
export function iaBandAvailable(model?: string | null, b?: { lo: number | null; hi: number | null } | null): boolean {
  if (model === MODEL_V2DP) return false;
  if (b && (b.lo == null || b.hi == null)) return false;
  return true;
}

/** IA probability text: capped at "40%+" only for v1; the model's native value otherwise. */
export function iaPct(x: number, model?: string | null, digits = 0): string {
  if (iaCapApplies(model) && x >= V1_IA_DISPLAY_CAP) return `${V1_IA_DISPLAY_CAP * 100}%+`;
  return `${(x * 100).toFixed(digits)}%`;
}

/** Sensitivity range text ("12–18%"), or "Not available" where the model has no IA-date band. */
export function iaRangeText(b: { lo: number | null; hi: number | null }, model?: string | null): string {
  if (!iaBandAvailable(model, b)) return IA_BAND_NOT_AVAILABLE;
  const hi = iaCapApplies(model) && (b.hi as number) >= V1_IA_DISPLAY_CAP ? `${V1_IA_DISPLAY_CAP * 100}%+` : `${Math.round((b.hi as number) * 100)}%`;
  return `${Math.round((b.lo as number) * 100)}–${hi}`;
}

/**
 * Headline IA value for a forecast-record band. v1 keeps the engine's own display string (e.g. "40%+" or
 * "18% (12-24%)"); v2 / v2dp show the native central value, plus the range only where it exists.
 */
export function iaValueText(p: { central: number; lo: number | null; hi: number | null; display?: string }, model?: string | null): string {
  if (isV1(model) && p.display) return p.display;
  const c = iaPct(p.central, model);
  return iaBandAvailable(model, p) ? `${c} (${iaRangeText(p, model)})` : c;
}

/** Upper end of an IA probability axis: v1 draws values at the cap; v2 / v2dp use the full native range. */
export function iaAxisMax(model: string | null | undefined, values: number[]): number {
  if (iaCapApplies(model)) return V1_IA_DISPLAY_CAP;
  const m = Math.max(0, ...values);
  return m <= 0.4 ? 0.4 : m <= 0.6 ? 0.6 : m <= 0.8 ? 0.8 : 1;
}

// --- exact path table (v2 / v2dp) ------------------------------------------------------------------------

export type Milestone = "ia" | "cod";
/** Next-milestone outcome of one path: reached the milestone, reached COD directly from studies (IA rows only),
 *  withdrew before the milestone, or still unresolved at the horizon end. */
export type PathOutcome = "milestone" | "cod_direct" | "withdrawn" | "waiting";
export type OutcomeGroup = { kind: PathOutcome; q: number | null; count: number };

const KIND_ORDER: Record<PathOutcome, number> = { milestone: 0, cod_direct: 1, withdrawn: 2, waiting: 3 };

/** Classify every path-table row against the row's next milestone (IA for projects in studies, COD for IA holders). */
export function pathOutcomes(pt: PathTable, milestone: Milestone): OutcomeGroup[] {
  const out: OutcomeGroup[] = [];
  for (const r of pt.rows) {
    let kind: PathOutcome;
    let q: number | null;
    if (milestone === "ia" && r.ia_quarter_index != null) { kind = "milestone"; q = r.ia_quarter_index; }
    else if (r.exit_type === "cod") { kind = milestone === "cod" ? "milestone" : "cod_direct"; q = r.exit_quarter_index; }
    else if (r.exit_type === "withdraw_pre_ia" || r.exit_type === "withdraw_post_ia") { kind = "withdrawn"; q = r.exit_quarter_index; }
    else { kind = "waiting"; q = null; }
    out.push({ kind, q, count: r.count });
  }
  return out.sort((a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind] || (a.q ?? 1e9) - (b.q ?? 1e9));
}

/**
 * Systematic sample of paths at evenly spaced ranks (line i takes rank floor((i + 0.5) / lines * n)) of the full
 * sample ordered by outcome: milestone by quarter first, then COD-direct, withdrawn, unresolved. The milestone
 * quarters sampled are therefore identical to sampleEvents() on the milestone histogram; the remaining lines are
 * split into withdrawn / unresolved instead of one gray group. Every line is a recorded path outcome.
 */
export function sampleOutcomes(groups: OutcomeGroup[], n: number, lines = 100): { kind: PathOutcome; q: number | null }[] {
  const out: { kind: PathOutcome; q: number | null }[] = [];
  for (let i = 0; i < lines; i++) {
    const rank = Math.floor(((i + 0.5) / lines) * n);
    let cum = 0;
    let pick: OutcomeGroup | null = null;
    for (const g of groups) {
      cum += g.count;
      if (rank < cum) { pick = g; break; }
    }
    out.push(pick ? { kind: pick.kind, q: pick.q } : { kind: "waiting", q: null });
  }
  return out;
}

/** Per-quarter counts (index 0 = quarter 1) of one outcome kind. */
export function countsByQuarter(groups: OutcomeGroup[], kind: PathOutcome, H: number): number[] {
  const c = Array.from({ length: H }, () => 0);
  for (const g of groups) if (g.kind === kind && g.q != null && g.q >= 1 && g.q <= H) c[g.q - 1] += g.count;
  return c;
}

/** Path counts at the horizon end by exit type, straight from the path table (sums to n_paths). */
export function horizonSplit(pt: PathTable): Record<ExitType, number> {
  const s: Record<ExitType, number> = { cod: 0, withdraw_pre_ia: 0, withdraw_post_ia: 0, still_waiting: 0 };
  for (const r of pt.rows) s[r.exit_type] += r.count;
  return s;
}

/** The path table is usable only if it accounts for every simulated path. */
export function pathTableOk(p: SimulatedProject, n: number): p is SimulatedProject & { path_table: PathTable } {
  const pt = p.path_table;
  return !!pt && pt.rows.reduce((a, r) => a + r.count, 0) === n;
}

/** Simulated cumulative outcome shares at whole-year horizons within H (1, 2, 3, 5, 10 years where available). */
export function simulatedOutcomeRows(o: SimOutcomes, H: number) {
  return [4, 8, 12, 20, 40].filter((k) => k <= H).map((k) => o.quarters.find((x) => x.quarter_index === k)).filter((x) => !!x);
}

/** Validated horizon (quarters) of an engine output, when the engine reports one shorter than the run. */
export function validatedHorizon(p: SimulatedProject, output: "ia" | "cod", H: number): number | null {
  const v = p.outcomes?.basis?.[output]?.validated_horizon_quarters;
  return typeof v === "number" && v > 0 && v < H ? v : null;
}

// --- responsive timeline axis -------------------------------------------------------------------------------

/** Approximate rendered width of one axis label (10px monospace ≈ 6.2px per character) plus a minimum gap. */
const AXIS_CHAR_PX = 6.2;
const AXIS_GAP_PX = 10;
const labelPx = (chars: number) => chars * AXIS_CHAR_PX + AXIS_GAP_PX;

/**
 * Axis ticks for a quarterly timeline (labels "2026Q1", ...) that fit in `widthPx`. Display only.
 * Short horizons (<= 16 quarters) label quarters ("26 Q1"): every quarter up to 8, at most every other quarter
 * beyond (the original layout), thinned further when narrow. Longer horizons label years at each Q1, every 1, 2,
 * 5 or 10 years, as "2026" or "’26" when four digits would not fit at that spacing. The densest layout whose
 * labels do not overlap is chosen; if even that cannot fit, only the first label is kept.
 */
export function axisTicks(labels: string[], H: number, widthPx: number): { i: number; text: string }[] {
  const n = Math.min(H, labels.length);
  const fits = (count: number, chars: number) => count * labelPx(chars) <= widthPx;
  const pick = (idx: number[], text: (l: string) => string) => idx.map((i) => ({ i, text: text(labels[i]) }));
  if (H <= 16) {
    const quarterText = (l: string) => l.replace("Q", " Q").slice(2);
    for (const s of (H <= 8 ? [1, 2, 4] : [2, 4])) {
      const idx = Array.from({ length: n }, (_, i) => i).filter((i) => i % s === 0);
      if (fits(idx.length, 5)) return pick(idx, quarterText);
    }
  }
  const q1 = Array.from({ length: n }, (_, i) => i).filter((i) => labels[i].endsWith("Q1"));
  for (const s of [1, 2, 5, 10]) {                        // densest year spacing first; short "’26" before thinning
    const idx = q1.filter((_, k) => k % s === 0);
    for (const [chars, text] of [[4, (l: string) => l.slice(0, 4)], [3, (l: string) => `’${l.slice(2, 4)}`]] as const) {
      if (idx.length && fits(idx.length, chars)) return pick(idx, text);
    }
  }
  return q1.length ? pick(q1.slice(0, 1), (l) => `’${l.slice(2, 4)}`) : [];
}

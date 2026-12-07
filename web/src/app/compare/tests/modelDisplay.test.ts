// Run: npm run test:compare
//
// Contract tests for the V2DP integration layer (display rules, exact path-table summaries, financial request).
// ALL FIXTURES BELOW ARE SYNTHETIC: hand-built objects in the shape of the engine output contract
// (engine.simulate / engine.forecast). They are not model results and do not validate the V2DP runtime.
import assert from "node:assert/strict";
import { test } from "node:test";
import { buildFinancialRequest, DEFAULT_ASSUMPTIONS } from "../financialModel";
import {
  horizonSplit, iaAxisMax, iaBandAvailable, iaPct, iaRangeText, iaValueText, IA_BAND_NOT_AVAILABLE, MODEL_V1, MODEL_V2,
  MODEL_V2DP, pathOutcomes, pathTableOk, sampleOutcomes, simulatedOutcomeRows, validatedHorizon, countsByQuarter, axisTicks,
} from "../modelDisplay";
import { sampleEvents } from "../pathSample";
import { EMPTY_FORM } from "../projectModel";
import type { PathTable, ProjectInput, SimOutcomes, SimulatedProject, SimulationResult, UserForm } from "../types";

// --- synthetic 40-quarter path table: 10,000 paths ------------------------------------------------------------
const H = 40;
const row = (exit_type: PathTable["rows"][number]["exit_type"], exit_q: number | null, ia_q: number | null, count: number) => ({
  exit_type, exit_quarter_index: exit_q, exit_quarter: null, ia_quarter_index: ia_q, ia_quarter: null, count, share: count / 10000,
});
const PT: PathTable = {
  n_paths: 10000, horizon_quarters: H, ia_before_origin: false,
  rows: [
    row("cod", 18, 6, 900), row("cod", 30, 14, 600), row("cod", 9, null, 100),        // COD after IA; COD direct from studies
    row("withdraw_post_ia", 25, 10, 800),                                              // IA then withdrew
    row("still_waiting", null, 20, 1100), row("still_waiting", null, 36, 500),        // IA, unresolved at horizon end
    row("withdraw_pre_ia", 4, null, 2500), row("withdraw_pre_ia", 33, null, 1500),    // withdrew in studies (incl. beyond q12)
    row("still_waiting", null, null, 2000),                                            // no IA, unresolved
  ],
};

test("IA display cap and sensitivity band: v1 keeps 40%+ and its range; v2dp is native with 'Not available'", () => {
  assert.equal(iaPct(0.65, MODEL_V1), "40%+");
  assert.equal(iaPct(0.65, undefined), "40%+");             // model not known yet -> conservative v1 rule
  assert.equal(iaPct(0.65, MODEL_V2DP), "65%");
  assert.equal(iaPct(0.65, MODEL_V2), "65%");
  assert.equal(iaBandAvailable(MODEL_V2DP, { lo: 0.65, hi: 0.65 }), false);
  assert.equal(iaBandAvailable(MODEL_V2, { lo: null, hi: null }), false);
  assert.equal(iaBandAvailable(MODEL_V1, { lo: 0.1, hi: 0.2 }), true);
  assert.equal(iaRangeText({ lo: 0.65, hi: 0.65 }, MODEL_V2DP), IA_BAND_NOT_AVAILABLE);
  assert.equal(iaRangeText({ lo: 0.12, hi: 0.45 }, MODEL_V1), "12–40%+");
  // v1 keeps the engine's own display string byte for byte; v2dp never shows a zero-width "65% (65-65%)"
  assert.equal(iaValueText({ central: 0.18, lo: 0.12, hi: 0.24, display: "18% (12-24%)" }, MODEL_V1), "18% (12-24%)");
  assert.equal(iaValueText({ central: 0.65, lo: 0.65, hi: 0.65, display: "40%+" }, MODEL_V2DP), "65%");
  assert.equal(iaAxisMax(MODEL_V1, [0.9]), 0.4);
  assert.equal(iaAxisMax(MODEL_V2DP, [0.65]), 0.8);
  assert.equal(iaAxisMax(MODEL_V2DP, [0.95]), 1);
});

test("path table accounts for every path and splits horizon outcomes exactly", () => {
  const sp = { path_table: PT } as unknown as SimulatedProject;
  assert.equal(pathTableOk(sp, 10000), true);
  assert.equal(pathTableOk(sp, 9999), false);
  assert.deepEqual(horizonSplit(PT), { cod: 1600, withdraw_pre_ia: 4000, withdraw_post_ia: 800, still_waiting: 3600 });
});

test("IA milestone: sampled milestone quarters equal sampleEvents on the IA histogram; withdrawals stay distinct", () => {
  const g = pathOutcomes(PT, "ia");
  const iaHist = countsByQuarter(g, "milestone", H);
  assert.equal(iaHist.reduce((a, b) => a + b, 0), 3900);
  const lines = sampleOutcomes(g, 10000, 100);
  const ref = sampleEvents(iaHist, 10000, 100);
  assert.deepEqual(lines.filter((l) => l.kind === "milestone").map((l) => l.q), ref.filter((q) => q !== null));
  const kinds = (k: string) => lines.filter((l) => l.kind === k).length;
  assert.equal(kinds("cod_direct"), 1);
  assert.equal(kinds("withdrawn"), 40);                        // 4,000 of 10,000 withdraw before IA
  assert.equal(kinds("waiting"), 20);
  assert.ok(lines.every((l) => l.kind === "waiting" ? l.q === null : l.q !== null && l.q >= 1 && l.q <= H));
  assert.ok(lines.some((l) => l.kind === "withdrawn" && (l.q as number) > 12), "events beyond quarter 12 are kept");
});

test("COD milestone: withdrawals before and after IA are withdrawn, never COD", () => {
  const g = pathOutcomes(PT, "cod");
  assert.equal(countsByQuarter(g, "milestone", H).reduce((a, b) => a + b, 0), 1600);
  assert.equal(countsByQuarter(g, "withdrawn", H).reduce((a, b) => a + b, 0), 4800);
  assert.equal(g.filter((x) => x.kind === "cod_direct").length, 0);
});

test("simulated outcome rows reach 10 years at H=40 and stop at 3 years at H=12; validated horizon only when shorter", () => {
  const q = (k: number) => ({ quarter_index: k, quarter: `Q${k}`, ia: 0, withdraw_pre_ia: 0, withdraw_post_ia: 0, cod: 0, still_waiting: 1 });
  const o: SimOutcomes = { quarters: Array.from({ length: H }, (_, i) => q(i + 1)), basis: { cod: { validated_horizon_quarters: 12 }, ia: { validated_horizon_quarters: 40 } } };
  assert.deepEqual(simulatedOutcomeRows(o, 40).map((x) => x.quarter_index), [4, 8, 12, 20, 40]);
  assert.deepEqual(simulatedOutcomeRows(o, 12).map((x) => x.quarter_index), [4, 8, 12]);
  const sp = { outcomes: o } as unknown as SimulatedProject;
  assert.equal(validatedHorizon(sp, "cod", 40), 12);
  assert.equal(validatedHorizon(sp, "ia", 40), null);
  assert.equal(validatedHorizon(sp, "cod", 12), null);
});

// --- financial request: model-agnostic ------------------------------------------------------------------------
const form: UserForm = {
  ...EMPTY_FORM, technology: "Solar", mw: "120", state: "VA", zone: "Dominion", current_stage: "studies",
  queue_entry_quarter: "2021Q2", pricing_pnode_id: "34964545",
};
const p: ProjectInput = { id: "x", label: "A", source: "user", form };
const hist40 = Array.from({ length: H }, (_, i) => ({ quarter_index: i + 1, quarter: `Q${i + 1}`, count: i === 17 ? 900 : i === 29 ? 600 : i === 8 ? 100 : 0, share: 0 }));
const base = {
  label: "A", profile_hash: "h", support: "IN_SUPPORT", analytical_basis: "forecast", current_stage: "studies", ia_status: "not_signed",
  simulated: true, simulation_mode: "forecast_paths", copy: "",
  quarter_axis: { first_quarter: "Q1", labels: hist40.map((h) => h.quarter), relative_to: "x" },
  operation: [{ years: 10, band: "10-25%", deterministic_band: "10-25%" }],
  operation_timing: { shown: true, p10: "Q9", p50: "Q18", p90: "Q30", quarters: [9, 18, 30], event_count: 1600, conditioning: "", histogram: hist40 },
} as unknown as SimulatedProject;
const v1Shaped = base;
const v2dpShaped = { ...base, outcomes: { quarters: [], basis: {} }, path_table: PT } as unknown as SimulatedProject;
const resFor = (model: string) => ({ simulation_id: "s1", model_version: model, scenario: { scenario_id: "pjm.long_run@v1" }, forecast_origin: "2025Q4", horizon_quarters: H } as unknown as SimulationResult);

test("financial request is identical for identical timing inputs regardless of model; 40 quarters pass through", () => {
  const a = buildFinancialRequest(p, v1Shaped, resFor(MODEL_V1), DEFAULT_ASSUMPTIONS);
  const b = buildFinancialRequest(p, v2dpShaped, resFor(MODEL_V2DP), DEFAULT_ASSUMPTIONS);
  assert.deepEqual(a, b);
  assert.equal(b.simulation.horizon_quarters, 40);
  assert.ok(b.simulation.operation_timing.shown);
  if (b.simulation.operation_timing.shown) {
    assert.equal((b.simulation.operation_timing.histogram ?? []).length, 40);
    // only COD-within-horizon counts are sent: withdrawals / unresolved paths carry no date or loss
    assert.equal((b.simulation.operation_timing.histogram ?? []).reduce((s, h) => s + h.count, 0), 1600);
  }
  assert.ok(!("path_table" in b.simulation) && !("outcomes" in b.simulation));
});

// --- responsive timeline axis (display only) ------------------------------------------------------------------
const qLabels = (H: number) => Array.from({ length: H }, (_, i) => `${2026 + Math.floor(i / 4)}Q${(i % 4) + 1}`);
const noOverlap = (ticks: { i: number; text: string }[], H: number, w: number) =>
  ticks.every((t, k) => k === 0 || ((t.i - ticks[k - 1].i) / H) * w >= (t.text.length + ticks[k - 1].text.length) / 2 * 6.2);

test("axis: 12-quarter layout unchanged when wide (every other quarter), thinned when narrow", () => {
  const L = qLabels(12);
  assert.deepEqual(axisTicks(L, 12, 600).map((t) => t.text), ["26 Q1", "26 Q3", "27 Q1", "27 Q3", "28 Q1", "28 Q3"]);
  assert.deepEqual(axisTicks(qLabels(8), 8, 600).length, 8);
  const narrow = axisTicks(L, 12, 150);
  assert.ok(narrow.length < 6 && noOverlap(narrow, 12, 150));
});

test("axis: 40 quarters labels years and reduces frequency with width, never overlapping", () => {
  const L = qLabels(40);
  const wide = axisTicks(L, 40, 900);
  assert.deepEqual(wide.map((t) => t.text), ["2026", "2027", "2028", "2029", "2030", "2031", "2032", "2033", "2034", "2035"]);
  let prev = Infinity;
  for (const w of [900, 500, 300, 200, 120, 60]) {
    const t = axisTicks(L, 40, w);
    assert.ok(t.length >= 1 && t.length <= prev, `width ${w}`);
    assert.ok(t.every((x) => L[x.i].endsWith("Q1")), `width ${w}: ticks on year starts`);
    assert.ok(noOverlap(t, 40, w), `width ${w}: no overlap`);
    prev = t.length;
  }
  assert.ok(axisTicks(L, 40, 300).some((t) => t.text.startsWith("’")), "short year labels when narrow");
});

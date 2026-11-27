// Run: npm run test:compare
import assert from "node:assert/strict";
import { test } from "node:test";
import type { KV } from "../projectLibrary";
import { EMPTY_FORM, toPayload } from "../projectModel";
import {
  COMPARE_CACHE_KEY, getCompare, getSimulation, latestForProfiles, putCompare, putSimulation, readSimCache, reusableForProject, SIM_CACHE_MAX,
  simKey, type SimIdentity,
} from "../simulationCache";
import type { CompareResult, ProjectInput, SimulationResult } from "../types";

class MemKV implements KV {
  m = new Map<string, string>();
  limit = Infinity;
  getItem(k: string) { return this.m.get(k) ?? null; }
  setItem(k: string, v: string) { if (v.length > this.limit) throw new Error("QuotaExceededError"); this.m.set(k, v); }
  removeItem(k: string) { this.m.delete(k); }
}

const MODEL = "pjm_beta_v1";
const SIMV = "pjm_sim_v1";
const proj = (label: string, mw = "100"): ProjectInput => ({ id: label, label, source: "user",
  form: { ...EMPTY_FORM, technology: "Solar", mw, state: "VA", zone: "Dominion", current_stage: "studies", queue_entry_quarter: "2019Q3" } });
const A = proj("A");
const B = proj("B", "200");
const result = (labels: string[], status: "passed" | "withheld" = "passed", model = MODEL, id = "sim1") => ({
  simulation_id: id, model_version: model, validation: { status, message: "", failures: [], tolerance_mc_se: 4 },
  scenario: { scenario_id: "pjm.long_run@v1", display_name: "Long-run processing" }, n_paths: 10000, horizon_quarters: 12, seed: 12345,
  projects: labels.map((label) => ({ label, simulated: true })),
}) as unknown as SimulationResult;
const ident = (profiles: unknown[], patch: Partial<SimIdentity> = {}): SimIdentity => ({
  profiles, scenario: "pjm.long_run@v1", seed: 12345, n_paths: 10000, horizon_quarters: 12, model_version: MODEL, simulation_version: SIMV,
  source: "compare", ...patch,
});

test("cache identity covers inputs, scenario, seed, paths, horizon, model and simulation version (not provenance)", () => {
  const base = ident([toPayload(A), toPayload(B)]);
  const k = simKey(base);
  assert.equal(simKey({ ...base, source: "waste_estimator" } as SimIdentity), k);
  for (const patch of [
    { scenario: "pjm.recent_processing@v1" }, { seed: 1 }, { n_paths: 1000 }, { horizon_quarters: 8 }, { model_version: "other" },
    { simulation_version: "pjm_sim_v2" }, { profiles: [toPayload(A)] }, { profiles: [toPayload(B), toPayload(A)] },
    { profiles: [toPayload(proj("A", "101")), toPayload(B)] },
  ] as Partial<SimIdentity>[]) assert.notEqual(simKey({ ...base, ...patch }), k, JSON.stringify(patch));
});

test("a Compare simulation is reused for each of its projects in the Waste Estimator", () => {
  const kv = new MemKV();
  const id = ident([toPayload(A), toPayload(B)]);
  putSimulation(kv, id, result(["A", "B"]));
  assert.ok(getSimulation(kv, id));
  const r = reusableForProject(kv, toPayload(B), MODEL, SIMV);
  assert.equal(r.length, 1);
  assert.equal(r[0].project.label, "B");
  assert.equal(r[0].batch_size, 2);
  assert.equal(latestForProfiles(kv, [toPayload(A), toPayload(B)], MODEL, SIMV)?.key, simKey(id));
  assert.equal(latestForProfiles(kv, [toPayload(B), toPayload(A)], MODEL, SIMV), null, "Compare restore needs the same profiles and order");
});

test("stale results are not reused: edited project, renamed project, other model or simulation version", () => {
  const kv = new MemKV();
  putSimulation(kv, ident([toPayload(A), toPayload(B)]), result(["A", "B"]));
  assert.equal(reusableForProject(kv, toPayload(proj("A", "150")), MODEL, SIMV).length, 0, "edited MW");
  assert.equal(reusableForProject(kv, toPayload({ ...A, label: "A2" }), MODEL, SIMV).length, 0, "renamed (label is part of the engine payload)");
  assert.equal(reusableForProject(kv, toPayload(A), "pjm_beta_v2", SIMV).length, 0, "model version");
  assert.equal(reusableForProject(kv, toPayload(A), MODEL, "pjm_sim_v2").length, 0, "simulation version");
  // the pricing zone is not an engine input, so changing it keeps the simulation valid (forecasts are unaffected)
  const a = A as Extract<ProjectInput, { source: "user" }>;
  const priced: ProjectInput = { ...a, form: { ...a.form, pricing_pnode_id: "34964545" } };
  assert.equal(reusableForProject(kv, toPayload(priced), MODEL, SIMV).length, 1);
});

test("withheld runs are never reused; results from another model are not stored", () => {
  const kv = new MemKV();
  putSimulation(kv, ident([toPayload(A)]), result(["A"], "withheld"));
  assert.equal(reusableForProject(kv, toPayload(A), MODEL, SIMV).length, 0);
  assert.equal(putSimulation(kv, ident([toPayload(B)]), result(["B"], "passed", "pjm_other")), null);
  assert.equal(readSimCache(kv).length, 1);
});

test("most recent first, bounded size, re-putting an identity replaces it", () => {
  const kv = new MemKV();
  for (let s = 1; s <= SIM_CACHE_MAX + 2; s++) putSimulation(kv, ident([toPayload(A)], { seed: s }), result(["A"], "passed", MODEL, `s${s}`), s);
  const list = readSimCache(kv);
  assert.equal(list.length, SIM_CACHE_MAX);
  assert.equal(list[0].identity.seed, SIM_CACHE_MAX + 2);
  putSimulation(kv, ident([toPayload(A)], { seed: 5 }), result(["A"], "passed", MODEL, "again"), 99);
  assert.equal(readSimCache(kv).length, SIM_CACHE_MAX);
  assert.equal(readSimCache(kv)[0].result.simulation_id, "again");
  assert.deepEqual(reusableForProject(kv, toPayload(A), MODEL, SIMV).map((r) => r.entry.identity.seed)[0], 5);
});

test("storage quota: oldest entries dropped, never throws; corrupt cache reads as empty", () => {
  const kv = new MemKV();
  putSimulation(kv, ident([toPayload(A)], { seed: 1 }), result(["A"]));
  kv.limit = (kv.getItem("pjm-sim-cache-v1") ?? "").length + 10;
  putSimulation(kv, ident([toPayload(A)], { seed: 2 }), result(["A"]));
  assert.deepEqual(readSimCache(kv).map((e) => e.identity.seed), [2]);
  kv.m.set("pjm-sim-cache-v1", "{bad");
  assert.deepEqual(readSimCache(kv), []);
});

test("deterministic Compare result restores only for the same payload and model", () => {
  const kv = new MemKV();
  const res = { model_version: MODEL, projects: [] } as unknown as CompareResult;
  putCompare(kv, "P1", MODEL, res);
  assert.ok(getCompare(kv, "P1", MODEL));
  assert.equal(getCompare(kv, "P2", MODEL), null);
  assert.equal(getCompare(kv, "P1", "other"), null);
  kv.m.set(COMPARE_CACHE_KEY, "nope");
  assert.equal(getCompare(kv, "P1", MODEL), null);
});

// Run: npm run test:compare
import assert from "node:assert/strict";
import { test } from "node:test";
import { DEMO_PROJECTS, DEMO_STORAGE_KEY } from "../demoProjects";
import {
  addExistingProject, COMPARE_MAX, deleteProject, duplicateDraft, LIBRARY_KEY, loadLibrary, loadSelection, parseLibrary, parseSelection,
  renameProject, selectedProjects, SELECTION_KEY, setExistingPricing, toggleSelection, upsertUserProject, withWorkspace, workspaceFromSearch,
  type KV,
} from "../projectLibrary";
import { EMPTY_FORM, normalizeProject, toPayload } from "../projectModel";
import type { ExistingProject, ProjectInput } from "../types";

class MemKV implements KV {
  m = new Map<string, string>();
  writes = 0;
  getItem(k: string) { return this.m.get(k) ?? null; }
  setItem(k: string, v: string) { this.writes++; this.m.set(k, v); }
  removeItem(k: string) { this.writes++; this.m.delete(k); }
}

const rec: ExistingProject = { project_id: "k1", queue_id: "AJ1-001", technology: "Solar", mw: 50, zone: "ODEC", state: "VA", county: "X",
  queue_entry_quarter: "2020Q1", ia_quarter: null, ia_executed: false, status: "Active" };

// A list exactly as the previous Compare page stored it: ids r0.., one project saved before the pricing field
// existed (no pricing_pnode_id), one with pricing, one PJM record, and six entries in total (old cap was 5 on load).
const legacyForm = { technology: "Solar", mw: "100", service_type: "NRIS", state: "VA", zone: "Dominion", county: "", queue_id: "",
  current_stage: "studies", expected_queue_entry_quarter: "2027Q1", queue_entry_quarter: "2019Q3", ia_quarter: "", ia_date_unknown: false };
const LEGACY = [
  { id: "r0", label: "Virginia Solar 100 MW", source: "user", form: legacyForm },
  { id: "r1", label: "Virginia Solar 200 MW", source: "user", form: { ...legacyForm, mw: "200", pricing_pnode_id: "34964545" } },
  { id: "p4", label: "AJ1-001", source: "existing", project: rec },
  { id: "p5", label: "Wind IL", source: "user", form: { ...legacyForm, technology: "Wind", state: "IL", zone: "ComEd" } },
  { id: "p6", label: "Planned", source: "user", form: { ...legacyForm, current_stage: "pre_queue" } },
  { id: "p7", label: "Sixth", source: "user", form: { ...legacyForm, mw: "60" } },
];
const RAW = JSON.stringify(LEGACY);

test("legacy saved projects load unchanged: same order, ids, labels and model inputs", () => {
  const lib = parseLibrary(RAW);
  assert.deepEqual(lib.map((p) => p.id), ["r0", "r1", "p4", "p5", "p6", "p7"]);
  assert.deepEqual(lib.map((p) => p.label), LEGACY.map((p) => p.label));
  // the same normalisation the old Compare page applied on restore
  for (let i = 0; i < lib.length; i++) assert.deepEqual(lib[i], { ...normalizeProject(LEGACY[i] as ProjectInput), id: LEGACY[i].id });
  const first = lib[0];
  assert.ok(first.source === "user" && first.form.pricing_pnode_id === "", "pre-pricing project gets an unset pricing zone");
});

test("loading never writes storage (no silent migration or deletion)", () => {
  const kv = new MemKV();
  kv.m.set(LIBRARY_KEY, RAW);
  const ws = workspaceFromSearch("");
  const lib = loadLibrary(kv, ws);
  loadSelection(kv, ws, lib);
  assert.equal(kv.writes, 0);
  assert.equal(kv.getItem(LIBRARY_KEY), RAW);
});

test("Compare parity: default selection sends byte-identical engine payloads to the old Compare page", () => {
  const lib = parseLibrary(RAW);
  const sel = parseSelection(null, lib);
  assert.deepEqual(sel, ["r0", "r1", "p4", "p5", "p6"]);
  // old behaviour: saved.slice(0, 5).map(normalizeProject) -> toPayload, in stored order
  const oldPayload = JSON.stringify(LEGACY.slice(0, 5).map((p) => toPayload(normalizeProject(p as ProjectInput))));
  const newPayload = JSON.stringify(selectedProjects(lib, sel).map(toPayload));
  assert.equal(newPayload, oldPayload);
});

test("library parsing is robust: corrupt data, bad entries, missing or repeated ids", () => {
  assert.deepEqual(parseLibrary("{not json"), []);
  assert.deepEqual(parseLibrary("{}"), []);
  assert.deepEqual(parseLibrary(null), []);
  const lib = parseLibrary(JSON.stringify([LEGACY[0], { label: "bad" }, { ...LEGACY[1], id: "r0" }, { ...LEGACY[3], id: undefined }]));
  assert.deepEqual(lib.map((p) => p.id), ["r0", "legacy-2", "legacy-3"]);
  assert.deepEqual(parseLibrary(JSON.stringify([LEGACY[0], { ...LEGACY[1], id: "r0" }])).map((p) => p.id), ["r0", "legacy-1"], "deterministic");
});

test("selection: filtered to saved ids, deduplicated, capped at 5, explicit empty kept", () => {
  const lib = parseLibrary(RAW);
  assert.deepEqual(parseSelection(JSON.stringify(["p5", "gone", "p5", "r0"]), lib), ["p5", "r0"]);
  assert.deepEqual(parseSelection(JSON.stringify(lib.map((p) => p.id)), lib).length, COMPARE_MAX);
  assert.deepEqual(parseSelection("[]", lib), []);
  assert.deepEqual(parseSelection("oops", lib), ["r0", "r1", "p4", "p5", "p6"]);
  assert.deepEqual(selectedProjects(lib, ["p5", "r0"]).map((p) => p.label), ["Wind IL", "Virginia Solar 100 MW"], "selection order");
});

test("create, edit, rename, duplicate, delete", () => {
  let lib = parseLibrary(RAW);
  lib = upsertUserProject(lib, "n1", "New", { ...EMPTY_FORM, technology: "Wind", mw: "80" });
  assert.equal(lib.length, 7);
  assert.equal(lib.at(-1)!.id, "n1");
  lib = upsertUserProject(lib, "n1", "New renamed", { ...EMPTY_FORM, technology: "Wind", mw: "90" });
  assert.equal(lib.length, 7);
  const n1 = lib.find((p) => p.id === "n1")!;
  assert.ok(n1.source === "user" && n1.form.mw === "90" && n1.label === "New renamed");

  assert.equal(renameProject(lib, "p4", "Virginia Solar 100 MW"), lib, "duplicate label refused");
  assert.equal(renameProject(lib, "p4", "  "), lib, "empty label refused");
  assert.equal(renameProject(lib, "p4", "My record").find((p) => p.id === "p4")!.label, "My record");

  // duplicate of a pricing-selected project keeps the pricing zone and gets a unique label
  const d = duplicateDraft(lib, lib[1]);
  assert.equal(d.label, "Virginia Solar 200 MW (copy)");
  assert.equal(d.form.pricing_pnode_id, "34964545");
  const withCopy = upsertUserProject(lib, "c1", d.label, d.form);
  assert.equal(duplicateDraft(withCopy, lib[1]).label, "Virginia Solar 200 MW (copy) (2)");
  // duplicate of a PJM record becomes an editable hypothetical form with the record's characteristics
  const dr = duplicateDraft(lib, lib[2]);
  assert.equal(dr.form.mw, "50");
  assert.equal(dr.form.zone, "ODEC");

  const del = deleteProject(lib, ["r0", "p4", "n1"], "p4");
  assert.ok(!del.lib.some((p) => p.id === "p4"));
  assert.deepEqual(del.selection, ["r0", "n1"]);
});

test("PJM record: add with unique label, confirm and reset pricing zone", () => {
  let lib = addExistingProject(parseLibrary(RAW), "e2", rec);
  assert.equal(lib.at(-1)!.label, "AJ1-001 (2)");
  lib = setExistingPricing(lib, "e2", "34964545");
  const e = lib.find((p) => p.id === "e2")!;
  assert.ok(e.source === "existing" && e.pricing_pnode_id === "34964545");
  const reset = setExistingPricing(lib, "e2", "").find((p) => p.id === "e2")!;
  assert.ok(reset.source === "existing" && reset.pricing_pnode_id === undefined);
});

test("toggle selection respects the 5-project limit", () => {
  let sel: string[] = [];
  for (const id of ["a", "b", "c", "d", "e", "f"]) sel = toggleSelection(sel, id);
  assert.deepEqual(sel, ["a", "b", "c", "d", "e"]);
  assert.deepEqual(toggleSelection(sel, "c"), ["a", "b", "d", "e"]);
});

test("demo workspace uses its own keys and never touches the developer's list", () => {
  const ws = workspaceFromSearch("?demo=financial");
  assert.equal(ws.libraryKey, DEMO_STORAGE_KEY);
  assert.notEqual(ws.selectionKey, SELECTION_KEY);
  const kv = new MemKV();
  kv.m.set(LIBRARY_KEY, RAW);
  assert.deepEqual(loadLibrary(kv, ws).map((p) => p.label), DEMO_PROJECTS.map((p) => p.label));
  assert.equal(kv.writes, 0);
  assert.equal(withWorkspace("/compare", ws), "/compare?demo=financial");
  assert.equal(withWorkspace("/waste-estimator?project=x", ws), "/waste-estimator?project=x&demo=financial");
  assert.equal(withWorkspace("/compare", workspaceFromSearch("")), "/compare");
});

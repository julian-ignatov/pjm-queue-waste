// Run: npm run test:compare   (compiles the pure modules with tsc, then node --test)
import assert from "node:assert/strict";
import { test } from "node:test";
import { PRICING_ZONES, QUEUE_ZONE_CROSSWALK } from "../pricingZones";
import {
  crosswalkZone, duplicateForm, EMPTY_FORM, financialEligible, normalizeProject, resolvePricing, searchZones, toPayload,
} from "../projectModel";
import type { ExistingProject, ProjectInput, UserForm } from "../types";

const DOM = PRICING_ZONES.find((z) => z.id === "DOM")!;
const PSEG = PRICING_ZONES.find((z) => z.id === "PSEG")!;
const form = (patch: Partial<UserForm> = {}): UserForm => ({
  ...EMPTY_FORM, technology: "Solar", mw: "100", state: "VA", zone: "Dominion", current_stage: "studies", queue_entry_quarter: "2019Q3", ...patch,
});
const user = (f: UserForm, label = "A"): ProjectInput => ({ id: "x", label, source: "user", form: f });
const rec = (zone: string, pricing?: string): ProjectInput => ({
  id: "r", label: "AJ1-001", source: "existing", pricing_pnode_id: pricing,
  project: { project_id: "k1", queue_id: "AJ1-001", technology: "Solar", mw: 50, zone, state: "VA", county: "X",
    queue_entry_quarter: "2020Q1", ia_quarter: null, ia_executed: false, status: "Active" } as ExistingProject,
});

test("lookup: exactly 21 transmission zones, unique ids and pnode ids, no system aggregates", () => {
  assert.equal(PRICING_ZONES.length, 21);
  assert.equal(new Set(PRICING_ZONES.map((z) => z.id)).size, 21);
  assert.equal(new Set(PRICING_ZONES.map((z) => z.pnodeId)).size, 21);
  assert.ok(!PRICING_ZONES.some((z) => z.pnodeId === 1 || z.pnodeId === 3), "PJM-RTO / MID-ATL/APS excluded");
  assert.equal(DOM.pnodeId, 34964545);
  assert.equal(PSEG.pnodeId, 51301);
  for (const z of PRICING_ZONES) assert.match(z.coverageStart, /^\d{4}-\d{2}-\d{2}$/);
});

test("crosswalk: 21 exact aliases map one-to-one; others require confirmation", () => {
  const exact = Object.entries(QUEUE_ZONE_CROSSWALK).filter(([, m]) => m.status === "exact_alias");
  assert.equal(exact.length, 21);
  assert.equal(new Set(exact.map(([, m]) => (m as { zoneId: string }).zoneId)).size, 21);
  assert.equal(crosswalkZone("Dominion")?.id, "DOM");
  assert.equal(crosswalkZone("ComEd")?.id, "COMED");
  assert.equal(crosswalkZone("ODEC"), null);
  assert.equal(crosswalkZone("Duke"), null);
  assert.equal(crosswalkZone(""), null);
});

test("engine payload is identical when only the pricing zone changes", () => {
  const a = toPayload(user(form({ pricing_pnode_id: "" })));
  const b = toPayload(user(form({ pricing_pnode_id: String(DOM.pnodeId) })));
  const c = toPayload(user(form({ pricing_pnode_id: String(PSEG.pnodeId) })));
  assert.deepEqual(a, b);
  assert.deepEqual(b, c);
  assert.ok(!JSON.stringify(c).includes("pricing"), "pricing never reaches the engine");
  assert.deepEqual(toPayload(rec("ODEC", String(DOM.pnodeId))), toPayload(rec("ODEC")));
});

test("user projects: an exact-alias queue zone is associated automatically; other labels still need a choice", () => {
  const s = resolvePricing(user(form()));
  assert.equal(s.status, "from_queue_zone");
  assert.ok(financialEligible(s) && s.zone.id === "DOM" && s.provenance === "queue_zone_crosswalk");
  const none = resolvePricing(user(form({ zone: "ODEC" })));   // confirm_required label: never substituted
  assert.equal(none.status, "missing");
  assert.equal(financialEligible(none), false);
  assert.equal(resolvePricing(user(form({ zone: "" }))).status, "missing");
  const sel = resolvePricing(user(form({ pricing_pnode_id: String(PSEG.pnodeId) })));
  assert.equal(sel.status, "selected"); // explicit choice wins, even if it differs from the queue zone
  assert.ok(financialEligible(sel) && sel.zone.id === "PSEG");
  assert.equal(resolvePricing(user(form({ pricing_pnode_id: "1" }))).status, "invalid"); // PJM-RTO is not a zone
});

test("existing records keep their source zone; exact alias derives pricing, others need confirmation", () => {
  const r = rec("Dominion");
  const s = resolvePricing(r);
  assert.equal(s.status, "from_queue_zone");
  assert.equal(r.source === "existing" && r.project.zone, "Dominion");
  const amb = resolvePricing(rec("ODEC"));
  assert.equal(amb.status, "needs_confirmation");
  assert.equal(financialEligible(amb), false);
  assert.equal(resolvePricing(rec("ODEC", String(DOM.pnodeId))).status, "selected");
});

test("backward compatibility: projects saved without a pricing field load unchanged", () => {
  const legacyForm = { ...form() } as Partial<UserForm>;
  delete legacyForm.pricing_pnode_id;
  const legacy = { id: "r0", label: "Old", source: "user", form: legacyForm } as ProjectInput;
  const n = normalizeProject(legacy);
  assert.equal(n.source === "user" && n.form.pricing_pnode_id, "");
  assert.deepEqual(toPayload(n), toPayload(user(form(), "Old")));
  const legacyRec = { id: "r1", label: "AJ1-001", source: "existing", project: (rec("AEP") as { project: ExistingProject }).project } as ProjectInput;
  assert.equal(resolvePricing(normalizeProject(legacyRec)).status, "from_queue_zone");
});

test("add / edit / duplicate keep the pricing selection", () => {
  const f = form({ pricing_pnode_id: String(PSEG.pnodeId) });
  const dupUser = duplicateForm(user(f));
  assert.equal(dupUser.pricing_pnode_id, String(PSEG.pnodeId));
  assert.notEqual(dupUser, f); // a copy, editing it does not mutate the original
  assert.equal(duplicateForm(rec("Dominion")).pricing_pnode_id, String(DOM.pnodeId));
  assert.equal(duplicateForm(rec("Dominion")).zone, "Dominion"); // queue zone preserved
  assert.equal(duplicateForm(rec("ODEC")).pricing_pnode_id, ""); // ambiguous stays unconfirmed
  assert.equal(duplicateForm(rec("ODEC", String(DOM.pnodeId))).pricing_pnode_id, String(DOM.pnodeId));
  const edited = { ...f, mw: "200" };
  assert.equal(resolvePricing(user(edited)).status, "selected");
});

test("search finds zones by utility, code and pnode id", () => {
  assert.deepEqual(searchZones("dominion").map((z) => z.id), ["DOM"]);
  assert.ok(searchZones("51301").some((z) => z.id === "PSEG"));
  assert.equal(searchZones("").length, 21);
});

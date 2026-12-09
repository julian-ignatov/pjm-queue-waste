// Run: npm run test:compare
import assert from "node:assert/strict";
import { test } from "node:test";
import { buildFinancialRequest, DEFAULT_ASSUMPTIONS, gasCapacityEligibility, financialReadiness, fmtUSD, isResearchMode, preSimulationReason, projectMw, withPriceDefault } from "../financialModel";
import { EMPTY_FORM, toPayload } from "../projectModel";
import type { ProjectInput, SimulatedProject, SimulationResult, UserForm } from "../types";

const form = (patch: Partial<UserForm> = {}): UserForm => ({
  ...EMPTY_FORM, technology: "Solar", mw: "120", state: "VA", zone: "Dominion", current_stage: "studies",
  queue_entry_quarter: "2021Q2", pricing_pnode_id: "34964545", ...patch,
});
const user = (f: UserForm, label = "A"): ProjectInput => ({ id: "x", label, source: "user", form: f });
const hist = [{ quarter_index: 1, quarter: "2026Q1", count: 0, share: 0 }, { quarter_index: 2, quarter: "2026Q2", count: 40, share: 0.004 }];
const simP = (patch: Partial<SimulatedProject> = {}): SimulatedProject => ({
  label: "A", profile_hash: "h", support: "IN_SUPPORT", analytical_basis: "forecast", current_stage: "studies", ia_status: "not_signed",
  simulated: true, simulation_mode: "forecast_paths", copy: "",
  quarter_axis: { first_quarter: "2026Q1", labels: ["2026Q1", "2026Q2"], relative_to: "x" },
  operation: [{ years: 1, band: "<10%", deterministic_band: "<10%" }, { years: 3, band: "10-25%", deterministic_band: "10-25%" }],
  operation_timing: { shown: true, p10: "2026Q2", p50: "2026Q2", p90: "2026Q2", quarters: [2, 2, 2], event_count: 40, conditioning: "", histogram: hist },
  ...patch,
});
const res = { simulation_id: "s1", scenario: { scenario_id: "pjm.long_run@v1" }, forecast_origin: "2025Q4", horizon_quarters: 12 } as unknown as SimulationResult;

test("readiness: solar/wind/gas with pricing zone and shown operation timing only", () => {
  assert.equal(financialReadiness(user(form()), simP()).ok, true);
  assert.equal(financialReadiness(user(form({ technology: "Wind" })), simP()).ok, true);
  assert.equal(financialReadiness(user(form({ technology: "Gas" })), simP()).ok, true); // combined-cycle gas (plant type confirmed in its panel)
  assert.equal(financialReadiness(user(form({ technology: "Battery" })), simP()).ok, false);
  // no developer selection: an exact-alias queue zone (Dominion -> DOM) is matched automatically; a label without a
  // one-to-one pricing zone (ODEC) is never substituted and blocks finance
  assert.equal(financialReadiness(user(form({ pricing_pnode_id: "" })), simP()).ok, true);
  const noZone = financialReadiness(user(form({ pricing_pnode_id: "", zone: "ODEC" })), simP());
  assert.ok(!noZone.ok && /pricing zone/.test(noZone.reason));
  assert.equal(financialReadiness(user(form({ pricing_pnode_id: "1" })), simP()).ok, false); // PJM-RTO is not a pricing zone
  assert.equal(financialReadiness(user(form()), simP({ operation_timing: { shown: false, reason: "under 10%" } })).ok, false);
  assert.equal(financialReadiness(user(form()), simP({ current_stage: "pre_queue" })).ok, false);
});

test("request: forwards per-quarter counts and the selected pricing zone, nothing path-level", () => {
  const r = buildFinancialRequest(user(form()), simP(), res, { ...DEFAULT_ASSUMPTIONS, capacity_factor_pct: "22", reference_cod_quarter: " 2027q2 " });
  assert.equal(r.project.pricing_pnode_id, "34964545");
  assert.equal(r.project.pricing_zone_id, "DOM");
  assert.equal(r.project.mw, 120);
  assert.equal(r.assumptions.reference_cod_quarter, "2027Q2");
  assert.equal(r.simulation.forecast_origin, "2025Q4");
  assert.equal(r.simulation.operation_band, "10-25%");
  assert.deepEqual(r.simulation.operation_timing, { shown: true, histogram: [{ quarter: "2026Q1", count: 0 }, { quarter: "2026Q2", count: 40 }] });
  assert.equal(projectMw(user(form())), 120);
});

test("forecast payload is unchanged by financial inputs (engine never sees them)", () => {
  const p = user(form());
  const before = JSON.stringify(toPayload(p));
  buildFinancialRequest(p, simP(), res, { ...DEFAULT_ASSUMPTIONS, capacity_factor_pct: "30", discount_rate_pct: "9" });
  assert.equal(JSON.stringify(toPayload(p)), before);
  assert.ok(!/capacity_factor|discount|pricing/.test(before));
});

test("currency formatting keeps the sign", () => {
  assert.equal(fmtUSD(1_234_567), "$1.23M");
  assert.equal(fmtUSD(-2_500_000), "−$2.50M");
  assert.equal(fmtUSD(0), "$0");
});

test("research mode: explicit local opt-in only, never on a hosted deployment", () => {
  assert.equal(isResearchMode({}), false);
  assert.equal(isResearchMode({ AMPLYTICO_LOCAL_RESEARCH: "true" }), false);
  assert.equal(isResearchMode({ AMPLYTICO_LOCAL_RESEARCH: "1" }), true);
  assert.equal(isResearchMode({ AMPLYTICO_LOCAL_RESEARCH: "1", VERCEL: "1" }), false);
  assert.equal(isResearchMode({ AMPLYTICO_LOCAL_RESEARCH: "1", VERCEL_ENV: "production" }), false);
});

test("readiness parity: reasons and order unchanged after splitting out the project-only check", () => {
  const reason = (r: ReturnType<typeof financialReadiness>) => (r.ok ? `ok:${r.zoneId}:${r.pnodeId}` : r.reason);
  assert.equal(reason(financialReadiness(undefined, simP())), "Project not found in the simulation results.");
  assert.equal(reason(financialReadiness(user(form({ technology: "Gas" })), simP())), "ok:DOM:34964545");
  assert.equal(reason(financialReadiness(user(form({ technology: "Battery" })), simP())), "Financial scenarios cover solar, wind and combined-cycle gas only (Battery is out of scope).");
  assert.equal(reason(financialReadiness(user(form({ pricing_pnode_id: "", zone: "ODEC" })), simP())), "Confirm a PJM pricing zone for this project first (edit the project).");
  assert.equal(reason(financialReadiness(user(form()), simP({ simulated: false }))), "This project was not simulated, so there is no COD distribution.");
  assert.equal(reason(financialReadiness(user(form()), simP({ current_stage: "pre_queue" }))), "Operation timing is suppressed for planned (pre-queue) projects, so there is no simulated COD to value.");
  assert.equal(reason(financialReadiness(user(form()), simP({ operation_timing: { shown: false, reason: "under 10%" } }))), "Simulated operation timing is not shown for this project (under 10%).");
  assert.equal(reason(financialReadiness(user(form()), simP())), "ok:DOM:34964545");
  // technology is checked before the pricing zone, as before
  assert.match(reason(financialReadiness(user(form({ technology: "Battery", pricing_pnode_id: "", zone: "ODEC" })), simP())), /out of scope/);
  assert.match(reason(financialReadiness(user(form({ technology: "Gas", pricing_pnode_id: "", zone: "ODEC" })), simP())), /pricing zone/);
});

test("pre-simulation check (Waste Estimator): same rules, decided from inputs alone", () => {
  assert.equal(preSimulationReason(user(form())), null);
  assert.equal(preSimulationReason(user(form({ technology: "Gas" }))), null);
  assert.match(preSimulationReason(user(form({ technology: "Storage" }))) ?? "", /out of scope/);
  assert.match(preSimulationReason(user(form({ pricing_pnode_id: "", zone: "ODEC" }))) ?? "", /pricing zone/);
  assert.match(preSimulationReason(user(form({ current_stage: "pre_queue" }))) ?? "", /pre-queue/);
});

test("price source: PJM zonal price by default; saved inputs switch once, explicit choices are kept", () => {
  assert.equal(DEFAULT_ASSUMPTIONS.price_basis, "historical_zonal_da");
  const old = { ...DEFAULT_ASSUMPTIONS, price_basis: "user_entered" as const, user_price_per_mwh: "40" };
  const migrated = withPriceDefault(old);
  assert.equal(migrated.price_basis, "historical_zonal_da");
  assert.equal(migrated.user_price_per_mwh, "40", "entered price kept for switching back");
  const chosen = { ...old, price_basis_set: true };
  assert.equal(withPriceDefault(chosen), chosen, "an explicit 'My own price' choice is respected");
  // PJM basis: the request carries the pricing node and no user price; the engine payload is unchanged
  const r = buildFinancialRequest(user(form()), simP(), res, { ...DEFAULT_ASSUMPTIONS, capacity_factor_pct: "22", reference_cod_quarter: "2027Q2" });
  assert.equal(r.assumptions.price_basis, "historical_zonal_da");
  assert.equal(r.assumptions.user_price_per_mwh, null);
  assert.equal(r.project.pricing_pnode_id, "34964545");
});

test("gas request: My Projects fields + gas inputs only; solar request keys unchanged", () => {
  const solar = buildFinancialRequest(user(form()), simP(), res, { ...DEFAULT_ASSUMPTIONS, discount_rate_pct: "8", reference_cod_quarter: "2027Q2" });
  assert.deepEqual(Object.keys(solar.assumptions).sort(),
    ["capacity_factor_pct", "discount_rate_pct", "operating_margin_pct", "price_basis", "reference_cod_quarter", "user_price_per_mwh"]);
  assert.equal("service_type" in solar.project, false);
  const g = user(form({ technology: "Gas", mw: "600", service_type: "ERIS" }));
  const r = buildFinancialRequest(g, simP(), res, { ...DEFAULT_ASSUMPTIONS, discount_rate_pct: "8", reference_cod_quarter: " 2029q1 ", gas_configuration: "combined_cycle" });
  assert.equal(r.project.technology, "Gas");
  assert.equal((r.project as Record<string, unknown>).service_type, "ERIS");
  assert.deepEqual(r.assumptions, { gas_configuration: "combined_cycle", price_scenario: "average_2019_2025", long_run_capacity: "lr_cp_history",
    capacity_eligibility: null, discount_rate_pct: "8", reference_cod_quarter: "2029Q1", escalation_pct: "2.5" });
  assert.equal(r.simulation.operation_timing.shown, true);
});

test("gas capacity eligibility: override, else service type, else unknown", () => {
  assert.equal(gasCapacityEligibility(user(form({ technology: "Gas", service_type: "NRIS" })), DEFAULT_ASSUMPTIONS), "capacity_rights");
  assert.equal(gasCapacityEligibility(user(form({ technology: "Gas", service_type: "ERIS" })), DEFAULT_ASSUMPTIONS), "eris");
  assert.equal(gasCapacityEligibility(user(form({ technology: "Gas", service_type: "ERIS" })), { ...DEFAULT_ASSUMPTIONS, gas_capacity_eligibility: "capacity_rights" }), "capacity_rights");
  assert.equal(gasCapacityEligibility(user(form({ technology: "Gas", service_type: "unknown" })), DEFAULT_ASSUMPTIONS), "");
});

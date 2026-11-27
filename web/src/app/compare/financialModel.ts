// Pure helpers for the preliminary Financial Impact section (no React, no analytics).
// The calculation itself runs in research/financial_layer/financial_impact (Python) via /api/compare/financial.
// Nothing here is sent to the forecasting engine: toPayload() is unchanged and never sees these fields.
import { financialEligible, resolvePricing } from "./projectModel";
import type { ProjectInput, SimulatedProject, SimulationResult } from "./types";

/** Local research mode (G9 lifted for local development only): explicit env opt-in, never on a hosted deployment. */
export function isResearchMode(env: Record<string, string | undefined>): boolean {
  return env.AMPLYTICO_LOCAL_RESEARCH === "1" && !env.VERCEL && !env.VERCEL_ENV;
}

export const OPERATING_LIFE_YEARS = 25; // fixed prototype assumption (shown to the user)
export const BENCHMARK_YEARS = "2019–2025";

export type PriceBasis = "historical_zonal_da" | "user_entered";
export type FinancialAssumptions = {
  capacity_factor_pct: string;
  operating_margin_pct: string;
  discount_rate_pct: string;
  reference_cod_quarter: string;
  price_basis: PriceBasis;
  user_price_per_mwh: string;
  /** true once the developer has chosen the price source explicitly (PJM zonal price or their own). */
  price_basis_set?: boolean;
};

export const DEFAULT_ASSUMPTIONS: FinancialAssumptions = {
  capacity_factor_pct: "", operating_margin_pct: "", discount_rate_pct: "", reference_cod_quarter: "",
  price_basis: "historical_zonal_da", user_price_per_mwh: "",
};

/**
 * Saved assumptions from before PJM prices were enabled (2026-11-27) used a hypothetical price because no other
 * source existed. They switch to the PJM zonal price unless the developer has explicitly chosen a price source;
 * the entered price is kept, so choosing "My own price" restores it.
 */
export function withPriceDefault(a: FinancialAssumptions): FinancialAssumptions {
  return a.price_basis_set ? a : { ...a, price_basis: "historical_zonal_da" };
}

export function projectTechnology(p: ProjectInput): string {
  return p.source === "user" ? p.form.technology : p.project.technology;
}

export function projectMw(p: ProjectInput): number {
  return p.source === "user" ? Number(p.form.mw) : p.project.mw;
}

export type Readiness =
  | { ok: true; zoneId: string; pnodeId: number }
  | { ok: false; reason: string };

const PRE_QUEUE_REASON = "Operation timing is suppressed for planned (pre-queue) projects, so there is no simulated COD to value.";

/** The project-only part of financialReadiness (technology and pricing zone), checked before any simulation. */
export function projectFinancialCheck(p: ProjectInput): Readiness {
  const tech = projectTechnology(p);
  if (tech === "Gas") return { ok: false, reason: "Natural-gas financial mode is disabled pending a validated dispatch model." };
  if (tech !== "Solar" && tech !== "Wind") return { ok: false, reason: `Financial scenarios cover solar and wind only (${tech} is out of scope).` };
  const pr = resolvePricing(p);
  if (!financialEligible(pr)) return { ok: false, reason: "Confirm a PJM pricing zone for this project first (edit the project)." };
  return { ok: true, zoneId: pr.zone.id, pnodeId: pr.zone.pnodeId };
}

/**
 * Why a simulation could not produce a valuable COD distribution for this project, known from its inputs alone
 * (null = run or reuse the simulation; financialReadiness still decides afterwards). Same rules and wording as
 * financialReadiness; a planned hypothetical project is pre-queue by its form.
 */
export function preSimulationReason(p: ProjectInput): string | null {
  const pre = projectFinancialCheck(p);
  if (!pre.ok) return pre.reason;
  if (p.source === "user" && p.form.current_stage === "pre_queue") return PRE_QUEUE_REASON;
  return null;
}

/** Can this project get a financial scenario? Technology, pricing zone and simulated COD timing must all be present. */
export function financialReadiness(p: ProjectInput | undefined, sp: SimulatedProject | undefined): Readiness {
  if (!p || !sp) return { ok: false, reason: "Project not found in the simulation results." };
  const pre = projectFinancialCheck(p);
  if (!pre.ok) return pre;
  if (!sp.simulated) return { ok: false, reason: "This project was not simulated, so there is no COD distribution." };
  if (sp.current_stage === "pre_queue") return { ok: false, reason: PRE_QUEUE_REASON };
  if (!sp.operation_timing?.shown) return { ok: false, reason: `Simulated operation timing is not shown for this project (${sp.operation_timing?.reason ?? "not available"}).` };
  return pre;
}

/** Request body for /api/compare/financial. Only per-quarter COD counts are forwarded, never path-level data. */
export function buildFinancialRequest(p: ProjectInput, sp: SimulatedProject, res: SimulationResult, a: FinancialAssumptions) {
  const pr = resolvePricing(p);
  const t = sp.operation_timing;
  return {
    project: {
      label: p.label, technology: projectTechnology(p), mw: projectMw(p),
      pricing_pnode_id: financialEligible(pr) ? String(pr.zone.pnodeId) : null,
      pricing_zone_id: financialEligible(pr) ? pr.zone.id : null,
    },
    assumptions: {
      capacity_factor_pct: a.capacity_factor_pct, operating_margin_pct: a.operating_margin_pct,
      discount_rate_pct: a.discount_rate_pct, reference_cod_quarter: a.reference_cod_quarter.trim().toUpperCase(),
      price_basis: a.price_basis, user_price_per_mwh: a.price_basis === "user_entered" ? a.user_price_per_mwh : null,
    },
    simulation: {
      simulation_id: res.simulation_id, scenario_id: res.scenario.scenario_id, forecast_origin: res.forecast_origin,
      horizon_quarters: res.horizon_quarters, quarter_axis: sp.quarter_axis ?? null,
      operation_band: sp.operation?.at(-1)?.band ?? null,
      operation_timing: t?.shown
        ? { shown: true, histogram: t.histogram.map((h) => ({ quarter: h.quarter, count: h.count })) }
        : { shown: false, reason: t && !t.shown ? t.reason ?? null : null },
    },
  };
}

export function fmtUSD(x: number): string {
  const s = x < 0 ? "−" : "";
  const v = Math.abs(x);
  if (v >= 1e9) return `${s}$${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `${s}$${(v / 1e6).toFixed(2)}M`;
  if (v >= 1e3) return `${s}$${(v / 1e3).toFixed(0)}k`;
  return `${s}$${v.toFixed(0)}`;
}

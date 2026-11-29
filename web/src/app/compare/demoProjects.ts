// Local demonstration set for the Financial Impact prototype (/compare?demo=financial).
// Three HYPOTHETICAL projects, not real PJM queue records. Screened through the real pjm_beta_v1 engine
// (10,000 paths, 12 quarters): each is IN_SUPPORT with forecast paths and passes the engine's existing
// operation-timing rule (deterministic P(operation within 12 quarters) >= 10%). No threshold was changed.
// The demo uses its own localStorage key, so the user's saved project list is never read or overwritten.
import { EMPTY_FORM } from "./projectModel";
import type { FinancialAssumptions } from "./financialModel";
import type { ProjectInput, UserForm } from "./types";

export const DEMO_PARAM = "financial";
export const DEMO_STORAGE_KEY = "pjm-compare-projects-demo-financial-v1";

const f = (patch: Partial<UserForm>): UserForm => ({ ...EMPTY_FORM, service_type: "NRIS", current_stage: "ia_signed", ...patch });

export const DEMO_PROJECTS: ProjectInput[] = [
  { id: "d0", label: "Demo A: Solar 100 MW (DOM)", source: "user",
    form: f({ technology: "Solar", mw: "100", state: "VA", zone: "Dominion", queue_entry_quarter: "2019Q1", ia_quarter: "2024Q2", pricing_pnode_id: "34964545" }) },
  { id: "d1", label: "Demo B: Wind 150 MW (COMED)", source: "user",
    form: f({ technology: "Wind", mw: "150", state: "IL", zone: "ComEd", queue_entry_quarter: "2018Q3", ia_quarter: "2023Q4", pricing_pnode_id: "33092371" }) },
  { id: "d2", label: "Demo C: Solar 200 MW (AEP)", source: "user",
    form: f({ technology: "Solar", mw: "200", state: "OH", zone: "AEP", queue_entry_quarter: "2020Q1", ia_quarter: "2025Q1", pricing_pnode_id: "8445784" }) },
];

// Illustrative developer inputs (hypothetical prices; no PJM price data). Common reference COD 2027Q1.
export const DEMO_ASSUMPTIONS: Record<string, FinancialAssumptions> = {
  "Demo A: Solar 100 MW (DOM)": { capacity_factor_pct: "22", operating_margin_pct: "60", discount_rate_pct: "8", reference_cod_quarter: "2027Q1", price_basis: "user_entered", user_price_per_mwh: "40", price_basis_set: true },
  "Demo B: Wind 150 MW (COMED)": { capacity_factor_pct: "35", operating_margin_pct: "55", discount_rate_pct: "8", reference_cod_quarter: "2027Q1", price_basis: "user_entered", user_price_per_mwh: "45", price_basis_set: true },
  "Demo C: Solar 200 MW (AEP)": { capacity_factor_pct: "21", operating_margin_pct: "60", discount_rate_pct: "8", reference_cod_quarter: "2027Q1", price_basis: "user_entered", user_price_per_mwh: "42", price_basis_set: true },
};

export function isDemoUrl(search: string): boolean {
  return new URLSearchParams(search).get("demo") === DEMO_PARAM;
}

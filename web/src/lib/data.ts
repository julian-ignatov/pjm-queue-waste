import fs from "node:fs";
import path from "node:path";

// Runs from web/, so the shared data folder is one level up. readFileSync is
// resolved during prerender, which bakes the JSON into each page at build time.
function readData<T>(file: string): T {
  const fullPath = path.join(process.cwd(), "..", "data", file);
  return JSON.parse(fs.readFileSync(fullPath, "utf-8")) as T;
}

type WasteBreakdown = { n: number; withdrawn_gw: number; gw_years: number; study_quarters: number };

export type RealizedWaste = {
  placeholder: boolean;
  n_withdrawn: number;
  total_withdrawn_gw: number;
  total_built_gw: number;
  gw_years_wasted: number;
  median_years_to_withdrawal: number;
  study_quarters_wasted: number;
  n_withdrew_after_ia: number;
  gw_withdrew_after_ia: number;
  n_ia_executed_without_usable_date: number;
  gw_ia_executed_without_usable_date: number;
  dollars_forfeited_est: number | null;
  by_cohort: (WasteBreakdown & { cohort: string })[];
  by_tech: (WasteBreakdown & { tech: string })[];
  by_stage_at_withdrawal: (WasteBreakdown & { stage: string })[];
  by_withdrawal_year: (WasteBreakdown & {
    year: number;
    in_studies_gw: number;
    after_ia_gw: number;
  })[];
};

export const getRealizedWaste = () => readData<RealizedWaste>("realized_waste.json");

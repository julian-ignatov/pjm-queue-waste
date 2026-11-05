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

export type EstimatorRow = {
  tech: string;
  mw_bin: string;
  stage: string;
  age_bin: string;
  p_cod_5y: number;
  p_withdraw_5y: number;
  p_waiting_5y: number;
  exp_quarters_lost: number;
  exp_mw_years_wasted: number;
  exp_dollars_lo: number;
  exp_dollars_hi: number;
  exp_study_phases: number;
};

export type EstimatorLookup = { placeholder: boolean; rows: EstimatorRow[] };

export type Forecast = {
  placeholder: boolean;
  rows: {
    quarter: string;
    ias_pred: number;
    withdrawals_pred: number;
    cods_pred: number;
    lo: number;
    hi: number;
  }[];
};

export type Drivers = {
  placeholder: boolean;
  model: {
    name: string;
    train_window: string;
    comparison: string;
    ci_method: string;
    not_estimated: string[];
  };
  overall_withdraw_share: number;
  rows: {
    source: "model" | "descriptive";
    stage: string | null;
    factor: string;
    level: string;
    reference: string | null;
    withdraw_odds_ratio: number | null;
    ci_lo: number | null;
    ci_hi: number | null;
    withdraw_share: number | null;
    n: number | null;
    n_withdrawn: number | null;
    effect_size: number;
    plain_language: string;
    suggestion: string;
  }[];
};

export const getRealizedWaste = () => readData<RealizedWaste>("realized_waste.json");
export const getEstimatorLookup = () => readData<EstimatorLookup>("estimator_lookup.json");
export const getForecast = () => readData<Forecast>("forecast.json");
export const getDrivers = () => readData<Drivers>("drivers.json");

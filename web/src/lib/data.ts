import fs from "node:fs";
import path from "node:path";

// Runs from web/, so the shared data folder is one level up. readFileSync is
// resolved during prerender, which bakes the JSON into each page at build time.
function readData<T>(file: string): T {
  const fullPath = path.join(process.cwd(), "..", "data", file);
  return JSON.parse(fs.readFileSync(fullPath, "utf-8")) as T;
}

export type RealizedWaste = {
  placeholder: boolean;
  total_withdrawn_gw: number;
  total_built_gw: number;
  gw_years_wasted: number;
  dollars_forfeited_est: number;
  study_phases_wasted: number;
  by_cohort: { cohort: string; withdrawn_gw: number; gw_years: number }[];
  by_tech: { tech: string; withdrawn_gw: number; gw_years: number }[];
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
  rows: {
    factor: string;
    level: string;
    withdraw_odds_ratio: number;
    plain_language: string;
    suggestion: string;
  }[];
};

export const getRealizedWaste = () => readData<RealizedWaste>("realized_waste.json");
export const getEstimatorLookup = () => readData<EstimatorLookup>("estimator_lookup.json");
export const getForecast = () => readData<Forecast>("forecast.json");
export const getDrivers = () => readData<Drivers>("drivers.json");

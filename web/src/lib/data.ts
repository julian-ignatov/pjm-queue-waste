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

type CumYear = { year: number; p_cod: number; p_withdraw: number };

export type EstimatorRow = {
  tech: string;
  mw_bin: string;
  mw: number;
  service_type: string;
  cohort: string;
  scored_as_cohort?: string;
  stage: "in_studies" | "ia_signed";
  stage_age_bin: string;
  quarters_in_stage: number;
  prior_studies_quarters: number;
  prior_studies_is_cohort_median?: boolean;
  p_cod_5y_today: number;
  p_withdraw_5y_today: number;
  p_waiting_5y_today: number;
  cum_by_year_today: CumYear[];
  exp_quarters_lost_today: number;
  exp_mw_years_wasted_today: number;
  exp_study_quarters_today: number;
  p_withdraw_after_ia_today: number;
  p_cod_5y_hist: number;
  p_withdraw_5y_hist: number;
  p_waiting_5y_hist: number;
  cum_by_year_hist: CumYear[];
  exp_quarters_lost_hist: number;
  exp_mw_years_wasted_hist: number;
  exp_study_quarters_hist: number;
  p_withdraw_after_ia_hist: number;
  risk_flags: string[];
  exp_dollars_lo: number | null;
  exp_dollars_hi: number | null;
};

export type EstimatorLookup = {
  placeholder: boolean;
  horizon_quarters: number;
  cum_years: number[];
  notes: string[];
  rows: EstimatorRow[];
};

export type ForecastMetric = "ias" | "withdrawals" | "cods";
type ForecastValue = `${ForecastMetric}${"" | "_gw"}`;
type ForecastBand = `${ForecastValue}_${"lo" | "hi"}`;

export type ForecastRow = { quarter: string; actual: boolean } & Record<ForecastValue, number> &
  Partial<Record<ForecastBand, number>>;

export type Forecast = {
  placeholder: boolean;
  n_active: number;
  active_by_stage: Record<string, number>;
  band_label: string;
  notes: string[];
  rows: ForecastRow[];
  deadline_wave: {
    label: string;
    withdraw_odds_multiplier: number;
    series_by_shock_quarter: Record<string, ForecastRow[]>;
  };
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

type Band = { central: number; lo: number; hi: number };

export type OutlookExample = {
  status: string;
  source: string;
  as_of: string;
  project: {
    region: string;
    location: string;
    technology: string;
    mw: number;
    service: string;
    stage: "in_studies" | "ia_signed";
    quarters_in_stage: number;
  };
  environments: { key: string; label: string; note: string; ia_3y: Band }[];
  deadline: {
    flagged: boolean;
    message: string;
    scope: string;
    history: { label: string; share: number }[];
  };
  queue_position: { sensitive: boolean; ia_3y_reported: number; ia_3y_neutral: number };
  next_quarter: { quarter: string; ia: Band; operation: string; no_ia_or_operation: number };
  ia_by_horizon: ({ years: number } & Band)[];
  operation_by_horizon: { years: number; coarse: string }[];
  ia_timing: { p10: string; central: string; p90: string; axis_start: string; axis_end: string };
  peer: { group: string; n: number; quarters: number; reached_ia: Band; waited_longer_than: Band };
  flags: { label: string; level: "warn" | "info" }[];
  validation: { ia_1y_auc: number; timing_coverage: number; origins: number; origin_range: string };
};

export const getOutlookExample = () => readData<OutlookExample>("outlook_example.json");
export const getRealizedWaste = () => readData<RealizedWaste>("realized_waste.json");
export const getEstimatorLookup = () => readData<EstimatorLookup>("estimator_lookup.json");
export const getForecast = () => readData<Forecast>("forecast.json");
export const getDrivers = () => readData<Drivers>("drivers.json");

export type TrackKey = "serial/legacy" | "TC1" | "TC2" | "unclassified";

export type TrackRow = {
  track: "serial/legacy" | "TC1";
  tech: string;
  mw_bin: string;
  service_type: string;
  cohort: string;
  stage_age_bin: string;
  mw: number;
  quarters_in_stage: number;
  ia_1y: number;
  ia_2y: number;
  ia_3y: number;
  ia_5y: number;
  ia_1y_anchor1y?: number;
  ia_2y_anchor1y?: number;
  ia_3y_anchor1y?: number;
  timing: { p10: string; p50: string; p90: string } | null;
};

type CalibRange = { n_origins: number; ratio_q25: number; ratio_q75: number; lo_mult: number; hi_mult: number };
type EraStat = { origins: string; mean: number; min: number; min_origin: string; max: number; max_origin: string };

export type EstimatorTrack = {
  placeholder: boolean;
  data_quarter: string;
  generated_by: string;
  track_rule: Record<TrackKey | "source", string>;
  active_queue: { track: TrackKey; stage: "studies" | "ia"; n: number; gw: number }[];
  model: {
    fit: string;
    anchor_rule: string;
    anchors: Record<"serial/legacy" | "TC1", { rule: string; window: string; ias: number; ias_1y?: number }>;
    calibration: Record<"serial/legacy" | "TC1", Record<"1y" | "2y" | "3y", CalibRange>>;
    calibration_source: string;
    timing_note: string;
  };
  rows: TrackRow[];
  cost_if_fails: {
    studies: Record<string, { median_q: number; p25_q: number; p75_q: number; n_withdrawn: number; source: string }>;
    note: string;
    backtest: string;
  };
  era: {
    by_horizon: Record<"1y" | "3y" | "5y", EraStat>;
    era_averages: Record<string, { "1y": number; "3y": number; "5y": number | null }>;
    note: string;
  };
  deadline: {
    history: { label: string; share: number; n: number }[];
    notes: string[];
    upcoming: Partial<Record<TrackKey, string>>;
    upcoming_note: string;
  };
  manual_14h: {
    source: string;
    scope: string;
    study_deposit: { max_mw: number | null; usd: number }[];
    study_deposit_nonrefundable: number;
    rd1_per_mw: number;
    phases: { key: string; label: string; rd1_at_risk: number }[];
  };
};

export const getEstimatorTrack = () => readData<EstimatorTrack>("estimator_track.json");

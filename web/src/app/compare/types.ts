// TypeScript mirror of the engine contract (research/pjm_quarterly/engine): pjm_beta_v1, pjm_beta_v2 and pjm_beta_v2dp.
// v2 / v2dp responses are supersets of v1 (optional fields below). Display only: nothing here recomputes analytics.

export type SupportLevel =
  | "IN_SUPPORT"
  | "LIMITED_SUPPORT"
  | "UNPROCESSED_COHORT"
  | "HISTORICAL_ANALOG_ONLY"
  | "OUT_OF_SUPPORT";
export type Basis = "forecast" | "scenario_outlook" | "historical_analog" | "not_available";
export type PairStatus = "A_HIGHER" | "B_HIGHER" | "NOT_DISTINGUISHABLE" | "DIFFERENT_BASIS" | "NOT_COMPARABLE";
export type Stage = "pre_queue" | "studies" | "ia_signed";
export type Band = { central: number; lo: number; hi: number };
export type ScenarioKey = "long_run" | "recent_processing" | "baseline_2015_19";

export type ForecastRecord = {
  output_version: string;
  project: {
    label: string;
    source: "existing_queue_project" | "historical_project" | "user_defined_project";
    project_id: string | null;
    queue_id: string | null;
    technology: string;
    tech_group: string;
    mw: number;
    service_type: string;
    state: string | null;
    zone: string | null;
    current_stage: Stage;
    ia_status: "not_signed" | "signed_dated" | "signed_undated";
    queue_entry_quarter: string | null;
    expected_queue_entry_quarter: string | null;
    quarters_in_queue: number | null;
    quarters_in_stage: number | null;
    mode: string;
  };
  support: {
    level: SupportLevel;
    reasons: string[];
    checks: Record<string, { level: SupportLevel; reason: string | null }>;
    copy: string | null;
  };
  forecast: {
    basis: Basis;
    horizon_origin: string;
    horizon_note: string;
    next_quarter: { quarter: string; p_ia?: Band; operation_band: string } | null;
    p_ia: (Band & { years: number; capped: boolean; display: string })[] | null;
    p_ia_note?: string;
    operation: { years: number; band: string; basis?: string }[] | null;
    scenario_note?: string;
    note?: string;
    suppressed: string[];
  };
  timing: {
    ia: TimingBlock;
    operation: TimingBlock;
  };
  peers: Peers;
  scenarios: {
    metric: string | null;
    values: Partial<Record<ScenarioKey, Record<string, (Band & { display: string }) | string>>>;
  };
  drivers: {
    rules_based: { deadline: Deadline };
    held_constant: { queue_position: { note: string } };
  };
  confidence: { overall: "HIGH" | "MEDIUM" | "LOW" | "NOT_RATED"; flags: string[]; rule_trace: string[] };
  currency: {
    data_asof: string;
    forecast_origin: string;
    staleness_quarters: number;
    staleness_status: "normal" | "warning" | "restricted";
    generated_quarter: string;
    message: string;
  };
  provenance: Record<string, unknown> & { model_version: string; output_sha256: string; generated_at: string };
  /** v2 / v2dp only: exact outcome probabilities and (v2dp) decision-point / known-status fields. */
  outcomes?: Outcomes | null;
};

// --- v2 / v2dp outcomes block (engine.forecast.outcomes_v2 + engine.v2dp.decorate); ported from demo-simplify ---
export type OutcomeQuarter = {
  quarter_index: number;
  quarter: string;
  ia: number;                 // cumulative new IA
  withdraw_pre_ia: number;    // cumulative
  withdraw_post_ia: number;   // cumulative
  cod: number;                // cumulative
  still_waiting: number;      // wd_pre + wd_post + cod + still_waiting = 1
  beyond_validated: string[];
};
export type NextDp = {
  name: string;
  quarter: string;
  withdrawal_share: number;
  n_exposed: number | null;
  p_exposed: number;
  p_withdraw_at_dp: number;   // unconditional: p_exposed x withdrawal_share
  n_exposed_note?: string;
};
export type Outcomes = {
  available: boolean;
  reason?: string | null;
  status?: string | null;
  as_of?: string;
  cycle_group?: string;
  rri?: boolean;
  population_flag?: "forecast" | "closed_queue" | "not_in_population";
  known_status_2026q3?: string;
  known_status_note?: string;
  ia_undated_note?: string;
  next_dp?: NextDp | null;
  dp_warnings?: { code: string; text: string; applies_to: string[] }[];
  quarters?: OutcomeQuarter[];
  outputs?: Record<string, { validated_horizon_quarters?: number | null; first_quarter_beyond_validated?: number; basis?: string;
    ia_date_sensitivity?: { quarters: number; central: number; lo: number | null; hi: number | null }[] }>;
};

/** v2 / v2dp simulation: exact path table (engine.simulate.path_table), compressed to identical-path rows. */
export type ExitType = "cod" | "withdraw_pre_ia" | "withdraw_post_ia" | "still_waiting";
export type PathTable = {
  n_paths: number;
  horizon_quarters: number;
  ia_before_origin: boolean;
  rows: { exit_type: ExitType; exit_quarter_index: number | null; exit_quarter: string | null;
          ia_quarter_index: number | null; ia_quarter: string | null; count: number; share: number }[];
};
/** v2 / v2dp simulation: simulated cumulative outcome shares per quarter (engine.simulate._v2_outcomes). */
export type SimOutcomes = {
  quarters: { quarter_index: number; quarter: string; ia: number; withdraw_pre_ia: number; withdraw_post_ia: number; cod: number; still_waiting: number }[];
  basis: Record<string, { basis?: string; validated_horizon_quarters?: number | null; note?: string }>;
};

export type TimingBlock =
  | { shown: true; p10: string; p50: string; p90: string; relative_to: string; coverage?: string; basis?: Basis }
  | { shown: false; reason?: string };

export type Peers =
  | {
      status: "shown";
      definition: string;
      level_used: string;
      fallback_used: boolean;
      n: number;
      events: number;
      event: string;
      quarters_in_stage?: number;
      reached_by_age?: Band;
      waited_longer_than?: Band;
      progression?: (Band & { quarters: number })[];
    }
  | { status: "below_threshold" | "too_early"; reason?: string; definition?: string; n?: number };

export type Deadline = {
  state: "exposed" | "not_exposed" | "unknown" | "not_applicable";
  group: string | null;
  basis: string;
  upcoming: { when: string; what: string; source: string }[];
  registry_version: string;
};

export type ComparisonRow = Record<string, string | number | null> & {
  label: string;
  comparison_status: "DISTINGUISHABLE" | "NOT_DISTINGUISHABLE" | "NOT_COMPARABLE";
};

export type PairResult = {
  a: string;
  b: string;
  a_index: number;
  b_index: number;
  metric: string;
  basis_a: Basis;
  basis_b: Basis;
  comparison_status: PairStatus;
};

export type CompareResult = {
  model_version: string;
  forecast_origin: string;
  projects: ForecastRecord[];
  comparison: ComparisonRow[];
  pairwise: PairResult[];
  excluded_metrics: string[];
};

export type ExistingProject = {
  project_id: string;
  queue_id: string;
  technology: string;
  mw: number;
  zone: string;
  state: string;
  county: string;
  queue_entry_quarter: string;
  ia_quarter: string | null;
  ia_executed: boolean;
  status: string;
};

export type EngineMeta = {
  model_version: string;
  data_version: string;
  data_asof: string;
  staleness_quarters: number;
  staleness_status: "normal" | "warning" | "restricted";
  generated_quarter: string;
  training_window: [string, string];
  options: { technologies: { label: string; value: string }[]; zones: string[]; states: string[]; services: string[] };
  existing_projects: { available: boolean; as_of: string; items: ExistingProject[] };
  simulation?: SimulationMeta;
  models_available?: string[];
  /** v2dp only (Ticket 27): picker status per queue ID; see lib/queueOverview.ts getProjectTags. */
  project_status?: Record<string, ProjectTag>;
};

// --- project input (UI state) ---
export type UserForm = {
  technology: string;
  mw: string;
  service_type: string;
  state: string;
  zone: string;
  county: string;
  queue_id: string;
  current_stage: Stage;
  expected_queue_entry_quarter: string;
  queue_entry_quarter: string;
  ia_quarter: string;
  ia_date_unknown: boolean;
  // Financial pricing location: official PJM aggregate pnode ID ("" = not selected). Separate from `zone`
  // (the queue/model label) and never sent to the forecasting engine.
  pricing_pnode_id: string;
};

export type ProjectInput =
  | { id: string; label: string; source: "user"; form: UserForm }
  // `project.zone` keeps the record's source (queue) zone; `pricing_pnode_id` is a developer confirmation.
  | { id: string; label: string; source: "existing"; project: ExistingProject; pricing_pnode_id?: string };

// --- Simulation V1 (engine.simulate.simulate_projects) ---
export type SimulationMode = "forecast_paths" | "scenario_paths" | "historical_analog_paths";
export type SimTiming =
  | { shown: true; p10: string; p50: string; p90: string; quarters: [number, number, number]; event_count: number; conditioning: string;
      histogram: { quarter_index: number; quarter: string; count: number; share: number }[] }
  | { shown: false; reason?: string };
export type MetricParity = { deterministic?: number; simulated?: number; abs_diff?: number; mc_se?: number; diff_in_se: number; pass: boolean };

export type SimulatedProject = {
  label: string;
  profile_hash: string;
  support: SupportLevel;
  analytical_basis: Basis;
  current_stage: Stage;
  ia_status: string;
  simulated: boolean;
  simulation_mode: SimulationMode | null;
  copy: string;
  reason?: string;
  status?: "ok" | "invariant_failed";
  quarter_axis?: { first_quarter: string; labels: string[]; relative_to: string };
  ia?: { p_ia: { years: number; simulated: number; mc_se: number; display: string; deterministic_band: Band }[]; band_note: string; display_basis: string } | null;
  ia_timing?: SimTiming;
  operation?: { years: number; band: string; deterministic_band: string }[] | null;
  operation_timing?: SimTiming;
  representative_paths?: { quantile: number; path_index: number; ia_quarter: string | null; cod_quarter: string | null; summary: string }[];
  parity?: { status: "reconciles" | "failed"; tolerance_mc_se: number; metrics: Record<string, MetricParity>;
             timing: Record<string, { events: number; max_abs_cdf_diff: number | null; pass: boolean }> };
  provenance?: Record<string, string | number>;
  /** v2 / v2dp only (absent for v1, whose simulation suppresses withdrawal). */
  outcomes?: SimOutcomes;
  path_table?: PathTable;
};

export type SimulationResult = {
  simulation_version: string;
  simulation_id: string;
  model_version: string;
  scenario: { scenario_id: string; display_name: string; environment: string; description: string; assumptions: string[]; version: string };
  seed: number;
  n_paths: number;
  horizon_quarters: number;
  forecast_origin: string;
  validation: { status: "passed" | "withheld"; message: string; failures: string[]; tolerance_mc_se: number };
  parameter_uncertainty: string;
  suppressed: string[];
  semantics: string;
  projects: SimulatedProject[];
  output_sha256: string;
};

export type SimulationMeta = {
  version: string;
  default_scenario: string;
  default_seed: number;
  default_paths: number;
  path_presets: number[];
  max_horizon_quarters: number;
  horizon_options: number[];
  scenarios: { scenario_id: string; display_name: string; environment: string; description: string }[];
};

/** Per-project picker status (engine /meta project_status, v2dp). Missing = "status unknown" on the site. */
export type ProjectTag = {
  tag: "forecast" | "closed_queue" | "not_supported" | "withdrawn_2026q3" | "in_service_2026q3" | "not_forecast";
  cycle_group: string | null;
  rri: boolean;
  stage: string;
  reason: string | null;
};

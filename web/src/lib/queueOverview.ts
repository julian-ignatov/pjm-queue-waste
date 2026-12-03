import fs from "node:fs";
import path from "node:path";

// Ticket 20: Queue screen data, written by research/export_queue_overview_v2dp.py (aggregates only).
// web/data/ sits next to src/; read at request/prerender time like lib/data.ts.

type Pop = { n: number; gw: number };
type Cell = { n: number; gw: number };
export type OutcomeHorizon = {
  quarters: number;
  years: number;
  quarter: string;
  ia: Cell;
  withdraw_pre_ia: Cell;
  withdraw_post_ia: Cell;
  cod: Cell;
  still_waiting: Cell;
  beyond_validated: string[];
};

export type QueueOverview = {
  about: string;
  provenance: {
    model_version: string;
    data_version: string;
    artifact_manifest_sha256: string;
    artifact_built_at: string;
    artifact_code_commit: string;
    forecast_origin: string;
    known_status_as_of: string;
    generated_at: string;
    generator: string;
  };
  population: Record<"active" | "forecast" | "closed_queue" | "not_supported" | "other_not_forecast" | "known_withdrawn_2026q3" | "known_in_service_2026q3", Pop>;
  outcomes: OutcomeHorizon[];
  groups: (Pop & { key: string; label: string; by_stage: Record<string, number>; outcomes: OutcomeHorizon[] })[];
  next_dp: {
    name: string;
    quarter: string;
    cycle_group: string;
    withdrawal_share: number;
    projects: number;
    exposed: number;
    exposed_gw: number;
    withdrawals: number;
    withdrawals_gw: number;
  }[];
  warnings: string[];
};

export function getQueueOverview(): QueueOverview | null {
  try {
    return JSON.parse(fs.readFileSync(path.join(process.cwd(), "data", "queue_overview_v2dp.json"), "utf-8")) as QueueOverview;
  } catch {
    return null;
  }
}

export type ProjectTag = {
  tag: "forecast" | "closed_queue" | "not_supported" | "withdrawn_2026q3" | "in_service_2026q3" | "not_forecast";
  cycle_group: string | null;
  rri: boolean;
  stage: string;
  reason: string | null;
};

/** Per-project picker tags (git-ignored, LBNL-derived). Empty if the export has not been run on this machine. */
export function getProjectTags(): Record<string, ProjectTag> {
  try {
    const d = JSON.parse(fs.readFileSync(path.join(process.cwd(), "data", "project_tags_v2dp.json"), "utf-8"));
    return (d?.projects ?? {}) as Record<string, ProjectTag>;
  } catch {
    return {};
  }
}

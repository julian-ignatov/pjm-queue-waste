import fs from "node:fs";
import path from "node:path";
import type { EngineMeta, ProjectTag } from "@/app/compare/types";
import { callEngine } from "@/lib/pjmEngine";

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

export type { ProjectTag } from "@/app/compare/types";

/**
 * Per-project picker status, keyed by queue ID. Ticket 27: read from the engine's /meta (`project_status`: the v2dp
 * artifact's project_status.csv plus the support check), not from a separate exported file. Empty when the engine is
 * unavailable; the pages then show every project as "status unknown".
 */
export async function getProjectTags(): Promise<Record<string, ProjectTag>> {
  const m = await callEngine<EngineMeta>("meta");
  return m.ok ? m.result.project_status ?? {} : {};
}

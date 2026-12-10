// Session cache of engine results so Compare Projects and Waste Estimator can reuse a simulation (pure, no React).
//
// Results are cached exactly as the engine returned them; nothing is recomputed here. A cached simulation is only
// reused when its full identity matches: engine payloads of every profile (all project inputs, including labels),
// scenario, seed, path count, horizon, model version and simulation version. Editing a project changes its payload,
// so its old results stop matching (stale results are never shown). Runs whose validation was withheld are never
// reused. The engine keys each project's random stream on that project's own profile, independent of which other
// projects were in the batch, so one project's paths from a Compare run equal a solo run with the same settings.
import type { CompareResult, SimulatedProject, SimulationResult } from "./types";
import type { KV } from "./projectLibrary";

export const SIM_CACHE_KEY = "pjm-sim-cache-v1";
export const COMPARE_CACHE_KEY = "pjm-compare-result-cache-v1";
export const SIM_CACHE_MAX = 6;

export type SimSettings = { scenario: string; seed: number; n_paths: number; horizon_quarters: number };
export type SimIdentity = SimSettings & { profiles: unknown[]; model_version: string; simulation_version: string; source: "compare" | "project" | "pair" | "waste_estimator" };
export type SimEntry = { key: string; identity: SimIdentity; result: SimulationResult; saved_at: number };

const canon = (x: unknown) => JSON.stringify(x);

/** Cache identity. `source` is provenance only and deliberately not part of the key. */
export function simKey(id: Omit<SimIdentity, "source">): string {
  return canon([id.model_version, id.simulation_version, id.scenario, id.seed, id.n_paths, id.horizon_quarters, id.profiles]);
}

export function readSimCache(kv: KV): SimEntry[] {
  try {
    const d = JSON.parse(kv.getItem(SIM_CACHE_KEY) ?? "[]");
    return Array.isArray(d) ? (d as SimEntry[]).filter((e) => e && typeof e.key === "string" && e.result && e.identity) : [];
  } catch {
    return [];
  }
}

function write(kv: KV, entries: SimEntry[]) {
  // drop the oldest entries if the browser refuses the write (quota)
  for (let list = entries; list.length; list = list.slice(0, -1)) {
    try {
      kv.setItem(SIM_CACHE_KEY, JSON.stringify(list));
      return;
    } catch {
      /* try with fewer entries */
    }
  }
  try { kv.removeItem(SIM_CACHE_KEY); } catch { /* ignore */ }
}

/** Store a result under its identity (most recent first). Only results from the identity's model version are kept. */
export function putSimulation(kv: KV, identity: SimIdentity, result: SimulationResult, now = Date.now()): SimEntry | null {
  if (result.model_version !== identity.model_version) return null;
  const key = simKey(identity);
  const entry: SimEntry = { key, identity, result, saved_at: now };
  write(kv, [entry, ...readSimCache(kv).filter((e) => e.key !== key)].slice(0, SIM_CACHE_MAX));
  return entry;
}

export function getSimulation(kv: KV, identity: Omit<SimIdentity, "source">): SimEntry | null {
  const key = simKey(identity);
  return readSimCache(kv).find((e) => e.key === key) ?? null;
}

const current = (e: SimEntry, model: string, simVersion: string) =>
  e.identity.model_version === model && e.identity.simulation_version === simVersion && e.result.model_version === model;

/** Most recent cached run for exactly these profiles (any settings) — restores the Compare simulation view. */
export function latestForProfiles(kv: KV, profiles: unknown[], model: string, simVersion: string): SimEntry | null {
  const p = canon(profiles);
  return readSimCache(kv).find((e) => current(e, model, simVersion) && canon(e.identity.profiles) === p) ?? null;
}

export type Reusable = { entry: SimEntry; project: SimulatedProject; batch_size: number };

/**
 * Validated cached runs that include this exact project profile (same payload, same label), most recent first.
 * Withheld runs are excluded, as are runs from another model or simulation version.
 */
export function reusableForProject(kv: KV, profile: unknown, model: string, simVersion: string): Reusable[] {
  const want = canon(profile);
  const label = (profile as { label?: string })?.label;
  const out: Reusable[] = [];
  for (const e of readSimCache(kv)) {
    if (!current(e, model, simVersion) || e.result.validation?.status !== "passed") continue;
    if (!e.identity.profiles.some((p) => canon(p) === want)) continue;
    const sp = e.result.projects.find((p) => p.label === label);
    if (sp) out.push({ entry: e, project: sp, batch_size: e.identity.profiles.length });
  }
  return out;
}

// --- deterministic Compare result (one entry): restores the comparison when returning to the page ---

type CompareEntry = { payload: string; model_version: string; result: CompareResult };

export function putCompare(kv: KV, payload: string, model: string, result: CompareResult) {
  if (result.model_version !== model) return;
  try { kv.setItem(COMPARE_CACHE_KEY, JSON.stringify({ payload, model_version: model, result } satisfies CompareEntry)); } catch { /* ignore */ }
}

export function getCompare(kv: KV, payload: string, model: string): CompareResult | null {
  try {
    const e = JSON.parse(kv.getItem(COMPARE_CACHE_KEY) ?? "null") as CompareEntry | null;
    return e && e.payload === payload && e.model_version === model && e.result?.model_version === model ? e.result : null;
  } catch {
    return null;
  }
}

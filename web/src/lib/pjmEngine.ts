// Server-side only: imported by route handlers under app/api/compare.
import { spawn } from "node:child_process";
import path from "node:path";

// The smallest boundary between the site and the canonical Python engine (research/pjm_quarterly/engine).
// Primary transport: the persistent local engine service (engine.service), which loads every artifact in api.MODELS
// once (pjm_beta_v1, pjm_beta_v2, and pjm_beta_v2dp when the service runs with PJM_ENGINE_MODEL=pjm_beta_v2dp; that
// flag also sets the site's default model). The demo starts it with scripts/demo_v2dp.sh.
// Fallback (developer convenience): spawn `<PJM_PYTHON> -m engine.api` for one request, as before (it inherits
// PJM_ENGINE_MODEL from next's environment). Set PJM_ENGINE_FALLBACK=off to disable it. No analytical logic lives here.

export type EngineAction = "meta" | "compare" | "forecast" | "simulate" | "outcomes";
export type EngineResponse<T> = { ok: true; result: T } | { ok: false; error: string; index: number | null };

const ENGINE_URL = process.env.PJM_ENGINE_URL ?? `http://127.0.0.1:${process.env.PJM_ENGINE_PORT ?? "8765"}`;
const FALLBACK = (process.env.PJM_ENGINE_FALLBACK ?? "spawn") !== "off";
const ENGINE_CWD = path.join(process.cwd(), "..", "research", "pjm_quarterly");
const PYTHON = process.env.PJM_PYTHON ?? (process.platform === "win32" ? "py" : "python3");
const TIMEOUT_MS = 90_000;
const ROUTE: Record<EngineAction, { method: "GET" | "POST"; path: string }> = {
  meta: { method: "GET", path: "/meta" },
  compare: { method: "POST", path: "/compare" },
  forecast: { method: "POST", path: "/forecast" },
  simulate: { method: "POST", path: "/simulate" },
  outcomes: { method: "POST", path: "/outcomes" },
};
const START_HINT =
  "Start the engine service from the repo root: py research/pjm_quarterly/engine/service.py (listens on 127.0.0.1:8765).";

let warnedFallback = false;

function isConnectionError(e: unknown) {
  const code = (e as { cause?: { code?: string } })?.cause?.code;
  return code === "ECONNREFUSED" || code === "ECONNRESET" || code === "ENOTFOUND" || code === "UND_ERR_SOCKET";
}

async function callService<T>(action: EngineAction, body: Record<string, unknown>): Promise<EngineResponse<T>> {
  const r = ROUTE[action];
  const res = await fetch(ENGINE_URL + r.path, {
    method: r.method,
    headers: r.method === "POST" ? { "Content-Type": "application/json" } : undefined,
    body: r.method === "POST" ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(TIMEOUT_MS),
    cache: "no-store",
  });
  try {
    return (await res.json()) as EngineResponse<T>;
  } catch {
    return { ok: false, error: `Engine service returned HTTP ${res.status} without JSON.`, index: null };
  }
}

function callCli<T>(request: unknown): Promise<EngineResponse<T>> {
  return new Promise((resolve) => {
    const child = spawn(PYTHON, ["-m", "engine.api"], { cwd: ENGINE_CWD, windowsHide: true });
    let out = "";
    let err = "";
    const timer = setTimeout(() => {
      child.kill();
      resolve({ ok: false, error: "The forecasting engine timed out.", index: null });
    }, TIMEOUT_MS);
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (err += d));
    child.on("error", (e) => {
      clearTimeout(timer);
      resolve({ ok: false, error: `Engine service not running and could not start ${PYTHON}: ${e.message}. ${START_HINT}`, index: null });
    });
    child.on("close", () => {
      clearTimeout(timer);
      try {
        resolve(JSON.parse(out) as EngineResponse<T>);
      } catch {
        resolve({ ok: false, error: `Engine error: ${err.trim().split("\n").slice(-1)[0] || "no output"}`, index: null });
      }
    });
    child.stdin.end(JSON.stringify(request));
  });
}

export async function callEngine<T>(action: EngineAction, body: Record<string, unknown> = {}): Promise<EngineResponse<T>> {
  try {
    return await callService<T>(action, body);
  } catch (e) {
    if (!isConnectionError(e)) {
      const msg = e instanceof Error && e.name === "TimeoutError" ? "The engine service timed out." : `Engine service error: ${String(e)}`;
      return { ok: false, error: msg, index: null };
    }
    if (!FALLBACK) return { ok: false, error: `The engine service is not running. ${START_HINT}`, index: null };
    if (!warnedFallback) {
      console.warn(`[pjmEngine] engine service unreachable at ${ENGINE_URL}; falling back to one Python process per request (slow). ${START_HINT}`);
      warnedFallback = true;
    }
    return callCli<T>({ action, ...body });
  }
}

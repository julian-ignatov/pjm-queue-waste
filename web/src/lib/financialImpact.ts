// Server-side only: bridge to the local Financial Impact prototype (research/financial_layer/financial_impact).
// One short Python process per request; no analytical logic on this side. Never touches the forecasting engine.
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { isResearchMode } from "@/app/compare/financialModel";

const CWD = path.join(process.cwd(), "..", "research", "financial_layer");
const PYTHON = process.env.PJM_PYTHON ?? (process.platform === "win32" ? "py" : "python3");
const TIMEOUT_MS = 30_000;

/** Local research mode: explicit opt-in on this machine only (never on a hosted deployment). Default off. */
export function researchModeEnabled(): boolean {
  return isResearchMode(process.env);
}

/** Is the local validated PJM price copy (data/raw/pjm_lmp, git-ignored) on this machine? (Ticket 20) */
export function pjmPricesAvailable(): boolean {
  try {
    return fs.statSync(path.join(process.cwd(), "..", "data", "raw", "pjm_lmp")).isDirectory();
  } catch {
    return false;
  }
}

export type FinancialResponse = { ok: true; result: Record<string, unknown> } | { ok: false; error: string };

export function runFinancial(request: Record<string, unknown>): Promise<FinancialResponse> {
  return new Promise((resolve) => {
    const child = spawn(PYTHON, ["-m", "financial_impact"], { cwd: CWD, windowsHide: true });
    let out = "";
    const timer = setTimeout(() => {
      child.kill();
      resolve({ ok: false, error: "The financial calculation timed out." });
    }, TIMEOUT_MS);
    child.stdout.on("data", (d) => (out += d));
    child.on("error", (e) => {
      clearTimeout(timer);
      resolve({ ok: false, error: `Could not start ${PYTHON} for the financial calculation: ${e.message}` });
    });
    child.on("close", () => {
      clearTimeout(timer);
      try {
        resolve(JSON.parse(out) as FinancialResponse);
      } catch {
        resolve({ ok: false, error: "The financial calculation returned no result." });
      }
    });
    child.stdin.end(JSON.stringify(request));
  });
}

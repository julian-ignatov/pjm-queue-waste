// Server-side only: bridge to the Financial Impact calculation (research/financial_layer/financial_impact).
// One short Python process per request; no analytical logic on this side. Never touches the forecasting engine.
// Ticket 27: no research-mode switch and no local PJM price copy; the developer's own price is the only price.
import { spawn } from "node:child_process";
import path from "node:path";

const CWD = path.join(process.cwd(), "..", "research", "financial_layer");
const PYTHON = process.env.PJM_PYTHON ?? (process.platform === "win32" ? "py" : "python3");
const TIMEOUT_MS = 30_000;

export type FinancialResponse = { ok: true; result: Record<string, unknown> } | { ok: false; error: string };

export function runFinancial(request: Record<string, unknown>): Promise<FinancialResponse> {
  return new Promise((resolve) => {
    const child = spawn(/*turbopackIgnore: true*/ PYTHON, ["-m", "financial_impact"], { cwd: CWD, windowsHide: true });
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

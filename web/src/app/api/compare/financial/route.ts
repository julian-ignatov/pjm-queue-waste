import { pjmPricesAvailable, researchModeEnabled, runFinancial } from "@/lib/financialImpact";

// GET  /api/compare/financial            -> { research_mode, pjm_prices_available }
// POST /api/compare/financial { project, assumptions, simulation } -> preliminary Financial Impact (local prototype).
// research_mode is decided here on the server (env AMPLYTICO_LOCAL_RESEARCH=1, never on a hosted deployment);
// the browser cannot switch it on. Outside research mode the PV-loss distribution (G9) is withheld. Historical
// PJM-derived prices are withheld in every mode until usage rights are confirmed.
export async function GET() {
  return Response.json({ research_mode: researchModeEnabled(), pjm_prices_available: pjmPricesAvailable() });
}

export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "Invalid JSON body." }, { status: 400 });
  }
  const research_mode = researchModeEnabled();
  const res = await runFinancial({ project: body.project, assumptions: body.assumptions, simulation: body.simulation, research_mode });
  return Response.json({ ...res, research_mode }, { status: res.ok ? 200 : 422 });
}

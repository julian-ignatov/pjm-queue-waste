import { runFinancial } from "@/lib/financialImpact";

// POST /api/compare/financial { project, assumptions, simulation } -> preliminary Financial Impact (cost of delay).
// Ticket 27: one behaviour everywhere (no research mode). The price is always the developer's own; gas returns
// "unavailable" (its valuation needs licensed PJM price data).
export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "Invalid JSON body." }, { status: 400 });
  }
  const res = await runFinancial({ project: body.project, assumptions: body.assumptions, simulation: body.simulation });
  return Response.json(res, { status: res.ok ? 200 : 422 });
}

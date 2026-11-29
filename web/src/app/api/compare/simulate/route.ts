import { callEngine } from "@/lib/pjmEngine";
import type { SimulationResult } from "@/app/compare/types";

// POST /api/compare/simulate { profiles, scenario, seed, n_paths, horizon_quarters } -> engine.simulate.simulate_projects()
export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "Invalid JSON body.", index: null }, { status: 400 });
  }
  const { profiles, scenario, seed, n_paths, horizon_quarters } = body;
  const res = await callEngine<SimulationResult>("simulate", { profiles: profiles ?? [], scenario, seed, n_paths, horizon_quarters });
  return Response.json(res, { status: res.ok ? 200 : 422 });
}

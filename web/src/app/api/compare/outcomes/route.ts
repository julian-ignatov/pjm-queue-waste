import { callEngine } from "@/lib/pjmEngine";

// POST /api/compare/outcomes { profiles, seed, n_paths, horizon_quarters, path_detail } -> engine.api.outcomes() (pjm_beta_v2 or
// pjm_beta_v2dp; v2dp adds cycle_group, rri, population_flag, known_status_2026q3, next_dp, status and top-level warnings):
// per-quarter cumulative IA / withdraw before IA / withdraw after IA / COD / still waiting, basis, warnings and the path table.
export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "Invalid JSON body.", index: null }, { status: 400 });
  }
  const { profiles, seed, n_paths, horizon_quarters, path_detail } = body;
  const res = await callEngine<unknown>("outcomes", { profiles: profiles ?? [], seed, n_paths, horizon_quarters, path_detail });
  return Response.json(res, { status: res.ok ? 200 : 422 });
}

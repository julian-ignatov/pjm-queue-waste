import { callEngine } from "@/lib/pjmEngine";
import type { CompareResult } from "@/app/compare/types";

// POST /api/compare  { profiles: CompareProfileInput[] }  ->  engine.forecast_projects() output
export async function POST(request: Request) {
  let body: { profiles?: unknown };
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "Invalid JSON body.", index: null }, { status: 400 });
  }
  const res = await callEngine<CompareResult>("compare", { profiles: body.profiles ?? [] });
  return Response.json(res, { status: res.ok ? 200 : 422 });
}

import { callEngine } from "@/lib/pjmEngine";
import type { ForecastRecord } from "@/app/compare/types";

// POST /api/compare/forecast { profile } -> engine.api.forecast(): the single-project forecast record
// (same engine, same profile payload as one Compare entry). Used by My Projects for a one-project outlook.
export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return Response.json({ ok: false, error: "Invalid JSON body.", index: null }, { status: 400 });
  }
  const res = await callEngine<ForecastRecord>("forecast", { profile: body.profile ?? {} });
  return Response.json(res, { status: res.ok ? 200 : 422 });
}

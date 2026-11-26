import { connection } from "next/server";
import { callEngine } from "@/lib/pjmEngine";
import type { EngineMeta } from "@/app/compare/types";

// GET /api/compare/meta -> model/data metadata, form options and the 2025Q4 active-project list
export async function GET() {
  await connection(); // staleness depends on today's date: always run at request time
  const res = await callEngine<EngineMeta>("meta");
  return Response.json(res, { status: res.ok ? 200 : 500 });
}

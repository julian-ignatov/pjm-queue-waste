"use client";

// Single-project forecast inside My Projects: the engine's own forecast record for one saved project
// (POST /api/compare/forecast, the same profile payload Compare sends). Display only; nothing is recomputed here.
import { useEffect, useState } from "react";
import { DEADLINE_LABEL, SUPPORT_LABEL, quarterLabel } from "../compare/format";
import { toPayload } from "../compare/projectModel";
import { NativeOutcomes } from "../compare/NativeOutcomes";
import { BasisBadge, IACell, TIMING_REASON, Trust } from "../compare/Results";
import type { ForecastRecord, ProjectInput } from "../compare/types";

export function ProjectForecast({ project }: { project: ProjectInput }) {
  const payload = JSON.stringify(toPayload(project));
  const [state, setState] = useState<{ payload: string; rec?: ForecastRecord; error?: string } | null>(null);

  useEffect(() => {
    let live = true;
    fetch("/api/compare/forecast", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ profile: JSON.parse(payload) }) })
      .then((r) => r.json())
      .then((d) => live && setState(d.ok ? { payload, rec: d.result } : { payload, error: d.error }))
      .catch((e) => live && setState({ payload, error: String(e) }));
    return () => {
      live = false;
    };
  }, [payload]);

  if (!state || state.payload !== payload) return <p className="text-sm text-muted">Running the forecast…</p>;
  if (state.error) return <p className="text-sm text-warn" role="alert">{state.error}</p>;
  const r = state.rec!;
  const ia = r.timing.ia;
  const op = r.timing.operation;
  const d = r.drivers.rules_based.deadline;
  return (
    <div className="grid gap-4 md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <BasisBadge r={r} />
          <span className="rounded border border-line px-1.5 py-0.5 text-[11px]">{SUPPORT_LABEL[r.support.level]}</span>
          <span className="text-[11px] text-muted">Forecast origin {r.currency.forecast_origin}</span>
        </div>
        <p className="mt-3 text-xs font-medium text-muted">Chance of reaching IA (within 1, 2, 3 years)</p>
        <div className="mt-1.5"><IACell r={r} /></div>
      </div>
      <div className="grid content-start gap-2 text-sm">
        <p>
          <span className="text-xs text-muted">IA timing, if it signs: </span>
          {ia.shown ? <>{quarterLabel(ia.p10)} – {quarterLabel(ia.p90)}, central <b>{quarterLabel(ia.p50)}</b></> : <span className="text-muted">{ia.reason ? TIMING_REASON[ia.reason] ?? ia.reason : "not shown"}</span>}
        </p>
        <p>
          <span className="text-xs text-muted">Reach operation (1, 2, 3 years): </span>
          {r.forecast.operation ? <b className="tabular-nums">{r.forecast.operation.map((o) => o.band).join(" · ")}</b> : <span className="text-muted">not shown</span>}
          {op.shown && <span className="block text-xs text-muted">Timing {quarterLabel(op.p10)} – {quarterLabel(op.p90)}, central {quarterLabel(op.p50)}</span>}
        </p>
        <p>
          <span className="text-xs text-muted">Deadline exposure (rules-based): </span>
          <b>{DEADLINE_LABEL[d.state]}</b>
        </p>
        <Trust r={r} />
      </div>
      {r.outcomes && (
        <div className="md:col-span-2">
          <p className="mb-2 text-xs font-medium text-muted">All outcomes over time ({r.provenance.model_version}): withdrawal, COD or still waiting</p>
          <NativeOutcomes r={r} years={[1, 2, 3, 5, 10]} />
        </div>
      )}
    </div>
  );
}

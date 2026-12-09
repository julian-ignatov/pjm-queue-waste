"use client";

import { useState } from "react";
import { quarterIndex, quarterLabel, STAGE_LABEL } from "./format";
import type { SimTiming, SimulatedProject, SimulationResult } from "./types";

// Simulated commercial operation (COD) for one or more projects, straight from a validated Simulation V1 result.
// Display only: every number is the engine's own output (operation bands, operation_timing p10/p50/p90, histogram).
// Two different quantities are kept apart on purpose:
//   * UNCONDITIONAL: share of ALL simulated paths reaching operation within 1, 2, 3 years (engine coarse bands) and
//     the count of paths reaching COD within the horizon;
//   * CONDITIONAL: COD timing among only the paths that reach operation (median = model-estimated COD, 80% range).
// Used by Compare Projects (all simulated projects) and the Waste Estimator (one project); same result object, so
// the same figures appear in both places.

type ShownTiming = Extract<SimTiming, { shown: true }>;
const pct1 = (x: number) => `${(x * 100).toFixed(1)}%`;

export function codStats(p: SimulatedProject, n: number) {
  const t = p.operation_timing;
  if (!t?.shown) return null;
  return { median: t.p50, p10: t.p10, p90: t.p90, reached: t.event_count, share: t.event_count / n, conditioning: t.conditioning };
}

/** One-line model COD summary (Waste Estimator header, Compare table). */
export function ModelCodLine({ p, n, horizon }: { p: SimulatedProject; n: number; horizon: number }) {
  const s = codStats(p, n);
  if (!s) return <span className="text-muted">{p.operation_timing && !p.operation_timing.shown ? `Not shown: ${p.operation_timing.reason ?? "not available"}` : "—"}</span>;
  return (
    <span>
      <b className="tabular-nums">{quarterLabel(s.median)}</b> <span className="text-muted">model-estimated COD (median of the {s.reached.toLocaleString("en-US")} paths,
        {" "}{pct1(s.share)}, that reach COD within {horizon} quarters) · 80% of those paths {quarterLabel(s.p10)} – {quarterLabel(s.p90)}</span>
    </span>
  );
}

function CodHistogram({ p, t, n, referenceCod }: { p: SimulatedProject; t: ShownTiming; n: number; referenceCod?: string | null }) {
  const [hover, setHover] = useState<{ q: string; count: number; share: number } | null>(null);
  const labels = p.quarter_axis?.labels ?? t.histogram.map((h) => h.quarter);
  const byQ = new Map(t.histogram.map((h) => [h.quarter, h]));
  const ymax = Math.max(...t.histogram.map((h) => h.share), 1e-9);
  const [lo, mid, hi] = [t.p10, t.p50, t.p90].map(quarterIndex);
  const ref = referenceCod && /^\d{4}Q[1-4]$/.test(referenceCod) ? referenceCod : null;
  const refInAxis = ref ? labels.includes(ref) : false;
  return (
    <div>
      <div className="flex h-24 items-end gap-[2px] border-b border-line" role="img"
        aria-label={`${p.label}: share of all simulated paths reaching COD in each quarter; median of COD paths ${t.p50}, 80% between ${t.p10} and ${t.p90}`}>
        {labels.map((q) => {
          const h = byQ.get(q);
          const qi = quarterIndex(q);
          const inRange = qi >= lo && qi <= hi;
          return (
            <div key={q} className="relative flex h-full flex-1 items-end"
              onMouseEnter={() => h && setHover({ q, count: h.count, share: h.share })} onMouseLeave={() => setHover(null)}>
              {h && h.count > 0 && (
                <span className={`block w-full rounded-t-[4px] bg-ok ${inRange ? "" : "opacity-40"} ${hover?.q === q ? "outline-2 outline-foreground" : ""}`}
                  style={{ height: `${Math.max((h.share / ymax) * 100, 2)}%` }} />
              )}
              {qi === mid && <span className="absolute -bottom-[7px] left-1/2 size-2 -translate-x-1/2 rotate-45 bg-foreground" title="model-estimated COD (median)" />}
              {ref === q && <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 border-l border-dashed border-[var(--loss)]" title="your reference COD" />}
            </div>
          );
        })}
      </div>
      <div className="mt-1 flex gap-[2px]">
        {labels.map((q, i) => (
          <span key={q} className="flex-1 text-center font-mono text-[10px] text-muted">{i % 2 === 0 || labels.length <= 8 ? q.replace("Q", " Q").slice(2) : ""}</span>
        ))}
      </div>
      <p className="mt-1.5 min-h-4 text-[11px] text-muted">
        {hover
          ? <><b className="text-foreground">{quarterLabel(hover.q)}</b>: {hover.count.toLocaleString("en-US")} paths · {pct1(hover.share)} of all {n.toLocaleString("en-US")} paths (unconditional)
            {" "}· {pct1(hover.count / t.event_count)} of the paths that reach COD (conditional)</>
          : <>Bar height: share of all paths reaching COD in that quarter · solid bars = 80% range of COD paths · ◆ model-estimated COD (median)
            {ref && <> · <span className="text-[var(--loss)]">┆ your reference COD {quarterLabel(ref)}{!refInAxis && " (outside the simulated window)"}</span></>}</>}
      </p>
    </div>
  );
}

/** Operation-focused results for one simulated project. */
export function OperationCard({ p, res, referenceCod, compact }: {
  p: SimulatedProject; res: SimulationResult; referenceCod?: string | null; compact?: boolean;
}) {
  const n = res.n_paths;
  const H = res.horizon_quarters;
  const t = p.operation_timing;
  const scenarioOnly = p.simulation_mode !== "forecast_paths";
  const ref = referenceCod && /^\d{4}Q[1-4]$/.test(referenceCod) ? referenceCod : null;
  return (
    <div className={compact ? "mt-3" : "rounded-xl border border-line px-4 py-3"}>
      {!compact && (
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-sm font-medium">{p.label}</p>
          <span className="text-[11px] text-muted">{STAGE_LABEL[p.current_stage] ?? p.current_stage}{scenarioOnly && ` · ${p.copy}`}</span>
        </div>
      )}
      <div className="mt-2 grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="grid content-start gap-2.5">
          <div>
            <p className="text-[10.5px] font-medium tracking-wide text-muted uppercase">Unconditional bands · all {n.toLocaleString("en-US")} paths</p>
            <div className="mt-1 grid grid-cols-3 gap-1.5">
              {(p.operation ?? []).map((o) => (
                <div key={o.years} className="rounded-lg border border-line px-2 py-1.5">
                  <p className="text-[10.5px] text-muted">COD within {o.years} yr</p>
                  <p className="text-sm font-semibold tabular-nums">{o.band}</p>
                  {o.band !== o.deterministic_band && <p className="text-[10px] text-muted">deterministic {o.deterministic_band}</p>}
                </div>
              ))}
            </div>
            {t?.shown && (
              <p className="mt-1.5 text-xs text-muted">
                <b className="text-foreground tabular-nums">{t.event_count.toLocaleString("en-US")}</b> paths
                {" "}(<b className="text-foreground tabular-nums">{pct1(t.event_count / n)}</b>) reach COD within {H} quarters.
              </p>
            )}
          </div>
          <div>
            <p className="text-[10.5px] font-medium tracking-wide text-muted uppercase">Conditional · paths reaching COD</p>
            {t?.shown ? (
              <div className="mt-1 flex flex-wrap items-baseline gap-x-3 rounded-lg border border-ok/40 bg-ok-bg/40 px-3 py-2">
                <span className="text-xl font-semibold tracking-tight tabular-nums">{quarterLabel(t.p50)}</span>
                <span className="text-xs text-muted">model-estimated COD (median) · 80% {quarterLabel(t.p10)} – {quarterLabel(t.p90)}</span>
              </div>
            ) : (
              <p className="mt-1 rounded-lg border border-line px-3 py-2 text-xs text-muted">COD timing not shown: {t && !t.shown ? t.reason ?? "not available" : "not available"}.</p>
            )}
            {ref && (
              <p className="mt-1.5 text-xs text-muted">
                Your reference COD <b className="text-[var(--loss)]">{quarterLabel(ref)}</b> is a developer-entered assumption, not a model output.
              </p>
            )}
          </div>
        </div>
        <div>
          <p className="text-[10.5px] font-medium tracking-wide text-muted uppercase">Quarterly COD distribution</p>
          {t?.shown ? <div className="mt-1.5"><CodHistogram p={p} t={t} n={n} referenceCod={referenceCod} /></div>
            : <p className="mt-1.5 text-xs text-muted">No distribution to show.</p>}
        </div>
      </div>
    </div>
  );
}

/** Projects whose COD timing passed the engine's existing eligibility guardrails (operation_timing.shown). */
export function codEligible(res: SimulationResult): SimulatedProject[] {
  return res.projects.filter((p) => p.simulated && p.operation && p.operation_timing?.shown);
}

/** Compare Projects: one card per COD-eligible project; renders nothing when none qualifies. */
export function OperationResults({ res }: { res: SimulationResult }) {
  const eligible = codEligible(res);
  if (!eligible.length) return null;
  return <div className="grid gap-2.5">{eligible.map((p) => <OperationCard key={p.label} p={p} res={res} />)}</div>;
}

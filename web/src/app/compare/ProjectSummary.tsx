"use client";

// Shared one-line project description and pricing-zone status (moved unchanged from CompareApp so My Projects,
// Compare Projects and Waste Estimator describe a saved project the same way).
import { STAGE_LABEL } from "./format";
import { PRICING_ZONES } from "./pricingZones";
import { financialEligible, resolvePricing } from "./projectModel";
import type { EngineMeta, ProjectInput } from "./types";

export function techLabel(meta: EngineMeta | null, value: string) {
  return meta?.options.technologies.find((t) => t.value === value)?.label ?? value;
}

export function describe(p: ProjectInput, meta: EngineMeta | null) {
  if (p.source === "existing") {
    const e = p.project;
    return `${techLabel(meta, e.technology)} · ${e.mw.toLocaleString("en-US")} MW · ${e.zone} / ${e.state} · entered ${e.queue_entry_quarter}`;
  }
  const f = p.form;
  const where = [f.zone, f.state].filter(Boolean).join(" / ");
  const when = f.current_stage === "pre_queue" ? `entry ${f.expected_queue_entry_quarter}` : `entered ${f.queue_entry_quarter}`;
  return `${techLabel(meta, f.technology)} · ${f.mw} MW · ${f.service_type} · ${where} · ${STAGE_LABEL[f.current_stage]} · ${when}`;
}

export function SourceTag({ p, meta }: { p: ProjectInput; meta: EngineMeta | null }) {
  return p.source === "existing"
    ? <span className="mr-1.5 rounded bg-warn-bg px-1 text-warn">PJM record · data as of {meta?.data_asof}</span>
    : <span className="mr-1.5 rounded bg-surface px-1">Hypothetical</span>;
}

// Pricing-zone status per project (financial analysis only; the queue comparison ignores it).
export function PricingBadge({ p, onConfirm }: { p: ProjectInput; onConfirm?: (pnodeId: string) => void }) {
  const s = resolvePricing(p);
  if (financialEligible(s)) {
    return (
      <p className="text-[11px] text-muted">
        Pricing zone: <b className="text-foreground">{s.zone.name}</b> · pnode {s.zone.pnodeId}
        {s.status === "from_queue_zone" ? ` · from queue zone ${s.queueZone} (same transmission zone)` : " · selected"}
        {onConfirm && p.source === "existing" && s.status === "selected" && (
          <button type="button" className="ml-1.5 underline" onClick={() => onConfirm("")}>
            reset
          </button>
        )}
      </p>
    );
  }
  const msg =
    s.status === "needs_confirmation"
      ? `Queue zone ${s.queueZone}: ${s.note}. Confirm a pricing zone before financial analysis.`
      : s.status === "invalid"
        ? `Saved pricing zone ${s.value} is not in the current lookup. Choose again before financial analysis.`
        : "No pricing zone selected: needed before financial analysis (the queue forecast is unaffected).";
  return (
    <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-warn">
      <span>{msg}</span>
      {onConfirm && p.source === "existing" && (
        <select
          aria-label={`Confirm pricing zone for ${p.label}`}
          className="rounded border border-line bg-background px-1 py-0.5 text-[11px] text-foreground"
          value=""
          onChange={(e) => onConfirm(e.target.value)}
        >
          <option value="">Choose pricing zone…</option>
          {PRICING_ZONES.map((z) => (
            <option key={z.pnodeId} value={String(z.pnodeId)}>
              {z.name}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}

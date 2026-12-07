"use client";

import { useMemo, useState } from "react";
import { PRICING_LOOKUP_VERSION } from "./pricingZones";
import { crosswalkZone, EMPTY_FORM, pricingZoneByPnode, searchZones } from "./projectModel";
import type { EngineMeta, Stage, UserForm } from "./types";

export { EMPTY_FORM };

const field = "mt-1 w-full rounded-md border border-line bg-background px-2.5 py-1.5 text-sm";
const labelCls = "block text-xs font-medium text-muted";

// Searchable picker over the 21 validated PJM transmission-zone pricing nodes (pricing_zones_v1).
// Financial input only: it is never sent to the forecasting engine.
function PricingZonePicker({ value, onChange, queueZone }: { value: string; onChange: (pnodeId: string) => void; queueZone: string }) {
  const [query, setQuery] = useState("");
  const options = useMemo(() => searchZones(query), [query]);
  const chosen = pricingZoneByPnode(value);
  const suggestion = !value ? crosswalkZone(queueZone) : null;
  return (
    <div className="rounded-lg border border-line p-3 sm:col-span-2 lg:col-span-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <label className={labelCls} htmlFor="pricing-zone-search">
          Pricing zone for financial analysis <span className="font-normal">(PJM transmission zone, official aggregate pricing node)</span>
        </label>
        <span className="text-[11px] text-muted">{PRICING_LOOKUP_VERSION} · not used by the queue forecast</span>
      </div>
      <div className="mt-1 grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <input
          id="pricing-zone-search"
          type="search"
          className={field.replace("mt-1 ", "")}
          placeholder="Search: utility, zone or pnode ID (e.g. Dominion, PSEG, 51301)"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-controls="pricing-zone-list"
        />
        <select
          id="pricing-zone-list"
          aria-label="Pricing zone"
          size={5}
          className={field.replace("mt-1 ", "")}
          value={chosen ? String(chosen.pnodeId) : ""}
          onChange={(e) => onChange(e.target.value)}
        >
          {options.map((z) => (
            <option key={z.pnodeId} value={String(z.pnodeId)}>
              {z.name} · pnode {z.pnodeId}
            </option>
          ))}
        </select>
      </div>
      <div className="mt-2 text-xs text-muted">
        {chosen ? (
          <p>
            Selected <b className="text-foreground">{chosen.name}</b>, PJM pricing node {chosen.pnodeName} ({chosen.pnodeId}). Validated day-ahead
            prices {chosen.coverageStart} to {chosen.coverageEnd}.{chosen.limitations ? ` Note: ${chosen.limitations}.` : ""}{" "}
            <button type="button" className="underline" onClick={() => onChange("")}>Clear</button>
          </p>
        ) : (
          suggestion ? (
            <p>
              Matched automatically: queue zone <b className="text-foreground">{queueZone}</b> is the same transmission zone as{" "}
              <b className="text-foreground">{suggestion.name}</b> (pnode {suggestion.pnodeId}), so its validated prices are used. Choose another zone above to
              override.
            </p>
          ) : (
            <p>
              Not selected. The queue forecast still runs; financial analysis needs a confirmed pricing zone.
              {queueZone && <> Queue zone {queueZone} has no one-to-one pricing zone, so choose one explicitly (no zone is substituted).</>}
            </p>
          )
        )}
      </div>
    </div>
  );
}

function QuarterPicker({ value, onChange, years, id }: { value: string; onChange: (v: string) => void; years: number[]; id: string }) {
  const [y, qn] = value ? value.split("Q") : ["", ""];
  return (
    <div className="mt-1 flex gap-2">
      <select id={id} aria-label="Year" className={field.replace("mt-1 ", "")} value={y} onChange={(e) => onChange(`${e.target.value}Q${qn || "1"}`)}>
        <option value="">Year</option>
        {years.map((yr) => (
          <option key={yr} value={yr}>{yr}</option>
        ))}
      </select>
      <select aria-label="Quarter" className={field.replace("mt-1 ", "")} value={qn} onChange={(e) => onChange(`${y || years[0]}Q${e.target.value}`)}>
        {[1, 2, 3, 4].map((n) => (
          <option key={n} value={n}>Q{n}</option>
        ))}
      </select>
    </div>
  );
}

const range = (a: number, b: number) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

export function validateForm(label: string, f: UserForm, dataAsof: string): string[] {
  const errs: string[] = [];
  const asofIdx = Number(dataAsof.slice(0, 4)) * 4 + Number(dataAsof.slice(5)) - 1;
  const idx = (q: string) => Number(q.slice(0, 4)) * 4 + Number(q.slice(5)) - 1;
  if (!label.trim()) errs.push("Add a project label.");
  if (!(Number(f.mw) > 0)) errs.push("Enter a capacity above 0 MW.");
  if (!f.state && !f.zone) errs.push("Choose a PJM state or zone.");
  if (f.current_stage === "pre_queue") {
    if (!/^\d{4}Q[1-4]$/.test(f.expected_queue_entry_quarter) || idx(f.expected_queue_entry_quarter) <= asofIdx)
      errs.push(`Expected queue entry must be after ${dataAsof}.`);
  } else {
    if (!/^\d{4}Q[1-4]$/.test(f.queue_entry_quarter) || idx(f.queue_entry_quarter) > asofIdx)
      errs.push(`Queue entry must be on or before ${dataAsof}.`);
    if (f.current_stage === "ia_signed" && !f.ia_date_unknown) {
      if (!/^\d{4}Q[1-4]$/.test(f.ia_quarter)) errs.push("Enter the IA quarter or mark the date as unknown.");
      else if (idx(f.ia_quarter) < idx(f.queue_entry_quarter) || idx(f.ia_quarter) > asofIdx)
        errs.push(`IA quarter must be between queue entry and ${dataAsof}.`);
    }
  }
  return errs;
}

export function ProjectForm({
  meta, initialLabel, initial, title, onSave, onCancel, takenLabels,
}: {
  meta: EngineMeta;
  initialLabel: string;
  initial: UserForm;
  title: string;
  onSave: (label: string, form: UserForm) => void;
  onCancel: () => void;
  takenLabels: string[];
}) {
  const [label, setLabel] = useState(initialLabel);
  const [f, setF] = useState<UserForm>(initial);
  const [errors, setErrors] = useState<string[]>([]);
  const set = (patch: Partial<UserForm>) => setF((x) => ({ ...x, ...patch }));
  const asof = meta.data_asof;
  const asofYear = Number(asof.slice(0, 4));

  function save() {
    const errs = validateForm(label, f, asof);
    if (takenLabels.includes(label.trim())) errs.push("Another project already uses this label.");
    setErrors(errs);
    if (!errs.length) onSave(label.trim(), f);
  }

  return (
    <section className="rounded-xl border border-line p-4" aria-label={title}>
      <h3 className="text-sm font-semibold">{title}</h3>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className={labelCls}>
          Project label
          <input className={field} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Virginia Solar" />
        </label>
        <label className={labelCls}>
          Technology
          <select className={field} value={f.technology} onChange={(e) => set({ technology: e.target.value })}>
            {meta.options.technologies.map((t) => (
              <option key={t.value} value={t.value}>{t.label}</option>
            ))}
          </select>
        </label>
        <label className={labelCls}>
          Capacity (MW)
          <input className={field} inputMode="decimal" value={f.mw} onChange={(e) => set({ mw: e.target.value })} placeholder="200" />
        </label>
        <label className={labelCls}>
          Service type
          <select className={field} value={f.service_type} onChange={(e) => set({ service_type: e.target.value })}>
            <option value="NRIS">NRIS (network)</option>
            <option value="ERIS">ERIS (energy only)</option>
            <option value="unknown">Not sure</option>
          </select>
        </label>
        <label className={labelCls}>
          PJM state
          <select className={field} value={f.state} onChange={(e) => set({ state: e.target.value })}>
            <option value="">—</option>
            {meta.options.states.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className={labelCls}>
          Queue zone (transmission owner, model input)
          <select className={field} value={f.zone} onChange={(e) => set({ zone: e.target.value })}>
            <option value="">—</option>
            {meta.options.zones.map((z) => (
              <option key={z} value={z}>{z}</option>
            ))}
          </select>
        </label>
        <fieldset className="sm:col-span-2">
          <legend className={labelCls}>Project stage</legend>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {(["pre_queue", "studies", "ia_signed"] as Stage[]).map((s) => (
              <button
                key={s}
                type="button"
                aria-pressed={f.current_stage === s}
                onClick={() => set({ current_stage: s })}
                className={`rounded-md border px-3 py-1.5 text-sm ${f.current_stage === s ? "border-foreground bg-foreground text-background" : "border-line hover:bg-surface"}`}
              >
                {s === "pre_queue" ? "Pre-queue (planned)" : s === "studies" ? "In queue: studies" : "In queue: IA signed"}
              </button>
            ))}
          </div>
        </fieldset>

        {f.current_stage === "pre_queue" ? (
          <div className="sm:col-span-2">
            <label className={labelCls} htmlFor="exp-entry">Expected queue-entry quarter</label>
            <QuarterPicker id="exp-entry" value={f.expected_queue_entry_quarter} onChange={(v) => set({ expected_queue_entry_quarter: v })} years={range(asofYear, asofYear + 6)} />
            <p className="mt-1 text-xs text-muted">Outlook horizons count from this quarter.</p>
          </div>
        ) : (
          <>
            <div>
              <label className={labelCls} htmlFor="entry">Queue-entry quarter</label>
              <QuarterPicker id="entry" value={f.queue_entry_quarter} onChange={(v) => set({ queue_entry_quarter: v })} years={range(2005, asofYear).reverse()} />
            </div>
            {f.current_stage === "ia_signed" && (
              <div>
                <label className={labelCls} htmlFor="ia">IA quarter</label>
                {f.ia_date_unknown ? (
                  <p className="mt-2 text-sm text-muted">Date unknown</p>
                ) : (
                  <QuarterPicker id="ia" value={f.ia_quarter} onChange={(v) => set({ ia_quarter: v })} years={range(2005, asofYear).reverse()} />
                )}
                <label className="mt-1 flex items-center gap-1.5 text-xs text-muted">
                  <input type="checkbox" checked={f.ia_date_unknown} onChange={(e) => set({ ia_date_unknown: e.target.checked })} />
                  IA executed, date unknown
                </label>
              </div>
            )}
            <p className="text-xs text-muted sm:col-span-2 lg:col-span-4">
              Describe the project&apos;s stage as of <b className="text-foreground">{asof}</b>, the model&apos;s data date. Stage age is not advanced past {asof}.
            </p>
          </>
        )}

        <PricingZonePicker value={f.pricing_pnode_id} onChange={(v) => set({ pricing_pnode_id: v })} queueZone={f.zone} />

        <details className="sm:col-span-2 lg:col-span-4">
          <summary className="cursor-pointer text-xs font-medium text-muted">Optional details</summary>
          <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className={labelCls}>
              County
              <input className={field} value={f.county} onChange={(e) => set({ county: e.target.value })} />
            </label>
            <label className={labelCls}>
              PJM queue ID (if known)
              <input className={field} value={f.queue_id} onChange={(e) => set({ queue_id: e.target.value.toUpperCase() })} placeholder="e.g. AJ1-123" />
            </label>
            <p className="self-end text-xs text-muted sm:col-span-2">
              A queue ID lets the backend check documented PJM deadline groups. Queue position is not an input: every project is held at
              the model&apos;s reference position.
            </p>
          </div>
        </details>
      </div>
      {errors.length > 0 && (
        <ul className="mt-3 list-disc rounded-md bg-warn-bg py-2 pr-3 pl-7 text-sm text-warn" role="alert">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <div className="mt-4 flex gap-2">
        <button type="button" onClick={save} className="rounded-md bg-foreground px-3.5 py-1.5 text-sm font-medium text-background">
          Save project
        </button>
        <button type="button" onClick={onCancel} className="rounded-md border border-line px-3.5 py-1.5 text-sm hover:bg-surface">
          Cancel
        </button>
      </div>
    </section>
  );
}

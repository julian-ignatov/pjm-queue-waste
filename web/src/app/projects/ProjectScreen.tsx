"use client";

// Ticket 20, screen 2 of 3: pick an existing PJM project, see its outcome odds and its next decision point.
// Ticket 25: "+ Compare with another project" adds a second project (max 2), shown side by side; "Estimate cost →"
// opens the Cost screen with the selected project(s) (/cost?ids=A,B). The selection lives in the URL (?ids=A,B;
// older ?queue_id=A links still work), so it survives a refresh.
// Display only. Everything comes from POST /api/compare/forecast (forecast record incl. the v2dp `outcomes` block)
// and, in the collapsed Monte Carlo section, the existing SimulationPanel (/api/compare/simulate; with two projects
// it runs both in one batch and shows main's Milestone Explorer for both).
// The earlier My Projects view (saved projects, hand-entry form) is kept in ProjectsApp.tsx, unused here.
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight } from "@/components/ArrowRight";
import { OutcomeBars, type OutcomeRow } from "@/components/outcomes/OutcomeBars";
import type { ProjectTag } from "@/lib/queueOverview";
import { quarterLabel } from "../compare/format";
import { toPayload } from "../compare/projectModel";
import { techLabel } from "../compare/ProjectSummary";
import { ProjectFinder } from "./ProjectFinder";
import { SimulationPanel } from "../compare/SimulationPanel";
import { useEngineMeta } from "../compare/useEngineMeta";
import type { EngineMeta, ExistingProject, ForecastRecord, OutcomeQuarter, ProjectInput } from "../compare/types";

const HORIZONS = [4, 8, 12];
export const MAX_PROJECTS = 2;
const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Transient project input for one PJM record (not saved in My Projects). Same engine payload as the Cost screen. */
export function existingInput(e: ExistingProject): ProjectInput {
  return { id: `pjm:${e.queue_id}`, label: e.queue_id, source: "existing", project: e };
}

/** Selected queue IDs from the URL: ?ids=A,B (Ticket 25) or the older ?queue_id=A. At most two, no duplicates. */
export function idsFromUrl(search: string): string[] {
  const sp = new URLSearchParams(search);
  const raw = sp.get("ids") ?? sp.get("queue_id") ?? "";
  return [...new Set(raw.split(",").map((s) => s.trim()).filter(Boolean))].slice(0, MAX_PROJECTS);
}

export const costHref = (ids: string[]) => `/cost?ids=${ids.map(encodeURIComponent).join(",")}`;

function groupLabel(r: ForecastRecord, tag?: ProjectTag) {
  const g = r.outcomes?.cycle_group ?? tag?.cycle_group;
  if (!g) return "—";
  if (g === "non-cycle") return "Non-cycle (serial queue)";
  return g;
}

function stageLabel(r: ForecastRecord) {
  if (r.project.current_stage === "studies") return "In studies";
  if (r.project.ia_status === "signed_undated") return "IA signed (date unknown)";
  if (r.project.current_stage === "ia_signed") return "IA signed";
  return "Planned";
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-muted">{label}</p>
      <p className="text-base font-medium">{value}</p>
    </div>
  );
}

function outlookRows(qs: OutcomeQuarter[]): OutcomeRow[] {
  // Ticket 25: no "beyond validated horizon" label under the rows; the numbers are unchanged.
  return HORIZONS.filter((h) => qs[h - 1]).map((h) => {
    const q = qs[h - 1];
    return {
      label: `${h / 4} year${h > 4 ? "s" : ""}`,
      sublabel: `by ${quarterLabel(q.quarter)}`,
      values: { withdraw_pre_ia: q.withdraw_pre_ia, withdraw_post_ia: q.withdraw_post_ia, cod: q.cod, still_waiting: q.still_waiting },
    };
  });
}

function StatusNote({ tone, title, children }: { tone: "muted" | "warn" | "info"; title: string; children?: React.ReactNode }) {
  const cls = tone === "warn" ? "border-warn/40 bg-warn-bg text-warn" : tone === "info" ? "border-model/30 bg-model-bg text-model" : "border-line bg-surface text-foreground";
  return (
    <div className={`rounded-2xl border px-5 py-4 ${cls}`} role="status">
      <p className="text-lg font-semibold">{title}</p>
      {children && <div className="mt-1 text-sm">{children}</div>}
    </div>
  );
}

// --- forecast per project ---

type Forecast = { profile: string; rec?: ForecastRecord; error?: string };

const profileOf = (e: ExistingProject) => JSON.stringify(toPayload(existingInput(e)));

function useForecast(e: ExistingProject | null): Forecast | null {
  const profile = e ? profileOf(e) : "";
  const [state, setState] = useState<Forecast | null>(null);
  useEffect(() => {
    if (!profile) return;
    let live = true;
    fetch("/api/compare/forecast", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ profile: JSON.parse(profile) }) })
      .then((r) => r.json())
      .then((d) => live && setState(d.ok ? { profile, rec: d.result } : { profile, error: d.error }))
      .catch((err) => live && setState({ profile, error: String(err) }));
    return () => { live = false; };
  }, [profile]);
  return state && state.profile === profile ? state : null;
}

function describeRecord(r: ForecastRecord) {
  const o = r.outcomes;
  const closed = o?.population_flag === "closed_queue" || r.timing.ia.shown === false && (r.timing.ia as { reason?: string }).reason === "queue_closed";
  const known = o?.known_status_2026q3 ?? "";
  return {
    o,
    closed,
    unsupported: !closed && r.support.level === "OUT_OF_SUPPORT",
    forecastable: !!o?.available && !!o.quarters?.length,
    knownWd: known.startsWith("withdrawn"),
    knownCod: known.startsWith("in service"),
    canSign: r.project.current_stage === "studies",
    qs: o?.quarters ?? [],
  };
}

/** Status notes shown under the project card (queue closed, outside support, known 2026 Q3 status). */
function hasStatusNote(f: Forecast | null | undefined) {
  if (!f?.rec) return false;
  const d = describeRecord(f.rec);
  return d.closed || d.unsupported || ((d.knownWd || d.knownCod) && !!d.o?.known_status_note);
}

/** Compare layout: which card rows the two columns share (header, then status notes and outlook when either has one). */
type Rows = { note?: number; outlook?: number; span: number };

/** Row placement inside the shared compare grid (lg and up); nothing when the column is on its own. */
const rowStyle = (row?: number) => (row ? ({ "--row": row } as React.CSSProperties) : undefined);
const ROW = "lg:row-start-(--row)";

/** One project: card, status notes and outcome outlook. `slot` ("A" / "B") and `onRemove` only in compare mode. */
function ProjectColumn({ e, f, meta, tag, compact, slot, onRemove, rows }: {
  e: ExistingProject; f: Forecast | null; meta: EngineMeta; tag?: ProjectTag; compact?: boolean; slot?: string; onRemove?: () => void;
  rows?: Rows; // compare: place the cards on rows shared with the other column (CSS subgrid)
}) {
  const remove = onRemove && (
    <button type="button" onClick={onRemove} aria-label={`Remove ${e.queue_id}`}
      className="ml-auto rounded-lg border border-line px-2.5 py-1 text-xs text-muted hover:bg-surface hover:text-foreground">Remove ×</button>
  );
  if (!f) return <div className="flex items-center gap-3"><p className="text-sm text-muted">Running the forecast for {e.queue_id}…</p>{remove}</div>;
  if (f.error) return <div className="flex items-center gap-3"><p className="text-sm text-warn" role="alert">{e.queue_id}: {f.error}</p>{remove}</div>;
  const r = f.rec!;
  const d = describeRecord(r);
  const { o, qs } = d;
  const ia = r.timing.ia;
  const notes = hasStatusNote(f);

  return (
    <div className={`grid content-start gap-6 ${rows ? "lg:row-span-(--span) lg:grid-rows-subgrid" : ""}`}
      style={rows ? ({ "--span": rows.span } as React.CSSProperties) : undefined}>
      <section aria-label={`Project ${r.project.queue_id}`} className={`relative overflow-hidden rounded-2xl border border-line bg-panel ${compact ? "p-5" : "p-6"}`}>
        <span className="absolute inset-x-0 top-0 h-0.5 bg-accent" aria-hidden="true" />
        <div className="flex flex-wrap items-center gap-3">
          {slot && <span className="grid size-7 place-items-center rounded-full bg-accent-bg text-sm font-semibold text-accent" aria-hidden="true">{slot}</span>}
          <h3 className={`${compact ? "text-2xl" : "text-3xl"} font-semibold tracking-tight`}>{r.project.queue_id}</h3>
          {d.knownWd && <span className="rounded-full border border-o-wdpre/50 px-2.5 py-0.5 text-xs font-semibold">Withdrawn by 2026 Q3</span>}
          {d.knownCod && <span className="rounded-full border border-ok/50 bg-ok-bg px-2.5 py-0.5 text-xs font-semibold text-ok">In service by 2026 Q3</span>}
          {d.closed && <span className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-xs font-semibold text-muted">Queue closed</span>}
          {d.unsupported && <span className="rounded-full border border-warn/40 bg-warn-bg px-2.5 py-0.5 text-xs font-semibold text-warn">Outside model support</span>}
          {remove}
        </div>
        <div className={`mt-4 grid gap-4 ${compact ? "grid-cols-2 sm:grid-cols-3" : "sm:grid-cols-3 lg:grid-cols-6"}`}>
          <Fact label="Technology" value={techLabel(meta, r.project.technology)} />
          <Fact label="Size" value={`${r.project.mw.toLocaleString("en-US")} MW`} />
          <Fact label="Zone / state" value={`${r.project.zone ?? "—"} / ${r.project.state ?? "—"}`} />
          <Fact label="Queue group" value={`${groupLabel(r, tag)}${o?.rri ? " · RRI" : ""}`} />
          <Fact label="Stage" value={stageLabel(r)} />
          <Fact label="Time in queue" value={r.project.quarters_in_queue != null ? `${r.project.quarters_in_queue} quarters` : "—"} />
        </div>
        <p className="mt-3 text-xs text-muted">State as of {r.currency.forecast_origin}; entered the queue {quarterLabel(r.project.queue_entry_quarter ?? "")}.</p>
      </section>

      {notes && (
      <div className={`grid content-start gap-6 ${rows ? ROW : ""}`} style={rowStyle(rows?.note)}>
      {d.closed && (
        <StatusNote tone="muted" title="Queue Closed (Moved to Cycle 1). Not Forecast.">
          PJM closed this queue and moved its projects to Cycle 1, so the model makes no forecast for it.
        </StatusNote>
      )}
      {d.unsupported && (
        <StatusNote tone="warn" title="Outside Model Support">
          {r.support.reasons.length ? r.support.reasons.join(" ") : o?.reason ?? "The project is outside the range the model was fit on."}
        </StatusNote>
      )}
      {(d.knownWd || d.knownCod) && o?.known_status_note && (
        <StatusNote tone="info" title={d.knownWd ? "Withdrawn by 2026 Q3 (PJM Export)" : "In Service by 2026 Q3 (PJM Export)"}>
          {o.known_status_note[0].toUpperCase() + o.known_status_note.slice(1)}.
        </StatusNote>
      )}
      </div>
      )}

      {d.forecastable && (
        <section aria-label={`Outcome outlook ${r.project.queue_id}`} className={`rounded-2xl border border-line ${compact ? "p-5" : "p-6"} ${rows ? ROW : ""}`}
          style={rowStyle(rows?.outlook)}>
          <h3 className="text-xl font-semibold">Outcome Outlook</h3>
          <p className="mt-1 mb-5 text-sm text-muted">Chance of each outcome by each horizon, counted from the end of {r.currency.forecast_origin}. Each bar adds up to 100%.</p>
          <OutcomeBars rows={outlookRows(qs)} kind="pct" total={1} />
          <div className={`mt-5 grid gap-3 border-t border-line pt-4 ${compact ? "text-sm" : "text-base"}`}>
            <p>
              <span className="mr-2 inline-block h-0.5 w-4 bg-model align-middle" aria-hidden="true" />
              <b>Chance of signing an IA</b>{" "}
              {d.canSign ? (
                <span className="tabular-nums">
                  {HORIZONS.map((h, i) => qs[h - 1] && (
                    <span key={h}>{i > 0 && <span className="text-muted"> · </span>}{h / 4}y <b>{pct(qs[h - 1].ia)}</b></span>
                  ))}
                </span>
              ) : <span className="text-muted">already signed</span>}
            </p>
            {o?.next_dp ? (
              <p>
                <span className="mr-2 inline-block size-2.5 rotate-45 bg-o-wdpre align-middle" aria-hidden="true" />
                <b>Next decision point:</b> {o.next_dp.name}, {quarterLabel(o.next_dp.quarter)}: chance this project withdraws there{" "}
                <b className="tabular-nums">{pct(o.next_dp.p_withdraw_at_dp)}</b>
              </p>
            ) : compact && (
              <p className="text-muted">
                <span className="mr-2 inline-block size-2.5 rotate-45 bg-line align-middle" aria-hidden="true" />
                <b className="text-foreground">Next decision point:</b> none ahead
              </p>
            )}
            {d.canSign && ia.shown && (
              <p>
                <span className="mr-2 inline-block size-2.5 rounded-full bg-model align-middle" aria-hidden="true" />
                <b>IA timing, if it signs:</b> most likely {quarterLabel(ia.p50)} <span className="text-muted">(80% range {quarterLabel(ia.p10)} – {quarterLabel(ia.p90)})</span>
              </p>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

export function ProjectScreen({ tags }: { tags: Record<string, ProjectTag> }) {
  const { meta, error } = useEngineMeta();
  const [ids, setIdsState] = useState<string[] | null>(null);
  const [adding, setAdding] = useState(false);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read the deep link once after mount
    setIdsState(idsFromUrl(window.location.search));
  }, []);
  const byQid = useMemo(() => new Map((meta?.existing_projects.items ?? []).map((e) => [e.queue_id, e])), [meta]);
  const sel = (ids ?? []).map((q) => ({ qid: q, e: byQid.get(q) ?? null }));
  const a = sel[0]?.e ?? null;
  const b = sel[1]?.e ?? null;
  const fa = useForecast(a);
  const fb = useForecast(b);

  function setIds(next: string[]) {
    const v = [...new Set(next)].slice(0, MAX_PROJECTS);
    setIdsState(v);
    const u = new URL(window.location.href);
    u.searchParams.delete("queue_id");
    if (v.length) u.searchParams.set("ids", v.join(","));
    else u.searchParams.delete("ids");
    window.history.replaceState(null, "", u);
  }
  const pick = (e: ExistingProject) => { setAdding(false); setIds([e.queue_id]); };
  const add = (e: ExistingProject) => {
    setAdding(false);
    const first = sel.find((s) => s.e)?.qid;
    if (first && first !== e.queue_id) setIds([first, e.queue_id]);
  };
  const remove = (i: number) => setIds((ids ?? []).filter((_, j) => j !== i));

  if (error) return <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {error}</p>;
  if (!meta) return <p className="text-sm text-muted">Loading the forecasting engine…</p>;

  const compareMode = sel.length === 2;
  const found = sel.filter((s) => s.e) as { qid: string; e: ExistingProject }[];
  const missing = sel.filter((s) => !s.e);
  const forecasts = [fa, fb];
  // Monte Carlo and cost only for the selected projects that have a forecast
  const forecastOf = (s: { qid: string }) => forecasts[sel.findIndex((x) => x.qid === s.qid)];
  const forecastable = found.filter((s) => {
    const f = forecastOf(s);
    return !!f?.rec && describeRecord(f.rec).forecastable;
  });
  const payload = JSON.stringify(forecastable.map((s) => JSON.parse(profileOf(s.e))));
  const allLoaded = found.every((s) => forecastOf(s));
  const selectedIds = found.map((s) => s.qid);
  // side by side: header cards on row 1, then status notes and outlooks on shared rows when either column has one
  const anyNote = found.some((s) => hasStatusNote(forecastOf(s)));
  const anyOutlook = found.some((s) => { const f = forecastOf(s); return !!f?.rec && describeRecord(f.rec).forecastable; });
  const compareRows: Rows = { note: anyNote ? 2 : undefined, outlook: anyOutlook ? (anyNote ? 3 : 2) : undefined, span: 1 + +anyNote + +anyOutlook };

  return (
    <div className="grid gap-6">
      <ProjectFinder meta={meta} tags={tags} onPick={pick} />
      {missing.map((s) => (
        <p key={s.qid} className="text-sm text-warn">{s.qid} is not an active PJM queue record in the model data ({meta.data_asof}).</p>
      ))}
      {!sel.length && ids !== null && <p className="text-sm text-muted">Pick a project to see its outlook.</p>}

      {compareMode && found.length === 2 ? (
        <>
          <p className="text-sm text-muted">Comparing <b className="text-foreground">{found[0].qid}</b> and <b className="text-foreground">{found[1].qid}</b> side by side.</p>
          <div className="grid gap-6 lg:grid-cols-2">
            {found.map((s, i) => (
              <ProjectColumn key={s.qid} e={s.e} f={forecastOf(s)} meta={meta} tag={tags[s.qid]} compact slot={i === 0 ? "A" : "B"} onRemove={() => remove(i)}
                rows={compareRows} />
            ))}
          </div>
        </>
      ) : found.length === 1 ? (
        <ProjectColumn key={found[0].qid} e={found[0].e} f={forecastOf(found[0])} meta={meta} tag={tags[found[0].qid]} />
      ) : null}

      {found.length === 1 && (
        adding ? (
          <section aria-label="Add a project to compare" className="grid gap-2 rounded-2xl border border-dashed border-line p-5">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-medium">Compare {found[0].qid} with another project</p>
              <button type="button" className="text-xs text-muted underline-offset-2 hover:underline" onClick={() => setAdding(false)}>Cancel</button>
            </div>
            <ProjectFinder meta={meta} tags={tags} onPick={add} exclude={[found[0].qid]} />
          </section>
        ) : (
          <div>
            <button type="button" onClick={() => setAdding(true)}
              className="rounded-xl border border-line px-4 py-2 text-sm font-medium hover:bg-surface">+ Compare with another project</button>
          </div>
        )
      )}

      {/* Monte Carlo + cost */}
      {allLoaded && forecastable.length > 0 && (
        <details className="group rounded-2xl border border-line">
          <summary className="cursor-pointer list-none px-6 py-4 text-lg font-semibold">
            <span className="mr-2 inline-block text-xs text-muted transition-transform group-open:rotate-90" aria-hidden="true">▶</span>
            Simulated futures (Monte Carlo){forecastable.length === 2 ? ": both projects" : ""}
          </summary>
          <div className="px-4 pb-4">
            <SimulationPanel key={payload} payload={payload} meta={meta.simulation} modelVersion={meta.model_version}
              stale={false} wasteHref={costHref(forecastable.map((s) => s.qid))} variant={forecastable.length === 2 ? "pair" : "project"} />
          </div>
        </details>
      )}
      {allLoaded && selectedIds.length > 0 && (
        <div className="flex justify-end">
          <Link href={costHref(selectedIds)} className="inline-flex items-center gap-1.5 rounded-xl bg-foreground px-5 py-2.5 text-sm font-semibold text-background">
            Estimate cost{selectedIds.length === 2 ? " for both" : ""} <ArrowRight />
          </Link>
        </div>
      )}
    </div>
  );
}

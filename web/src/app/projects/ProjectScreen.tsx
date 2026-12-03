"use client";

// Ticket 20, screen 2 of 3: pick an existing PJM project, see its outcome odds and its next decision point.
// Display only. Everything comes from POST /api/compare/forecast (forecast record incl. the v2dp `outcomes` block)
// and, in the collapsed Monte Carlo section, the existing SimulationPanel (/api/compare/simulate).
// The earlier My Projects view (saved projects, hand-entry form) is kept in ProjectsApp.tsx, unused here.
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { OutcomeBars, type OutcomeRow } from "@/components/outcomes/OutcomeBars";
import type { ProjectTag } from "@/lib/queueOverview";
import { quarterLabel } from "../compare/format";
import { toPayload } from "../compare/projectModel";
import { techLabel } from "../compare/ProjectSummary";
import { SimulationPanel } from "../compare/SimulationPanel";
import { useEngineMeta } from "../compare/useEngineMeta";
import type { EngineMeta, ExistingProject, ForecastRecord, OutcomeQuarter, ProjectInput } from "../compare/types";

const HORIZONS = [4, 8, 12];
const pct = (x: number) => `${Math.round(x * 100)}%`;
const OUTCOME_WORD: Record<string, string> = { ia: "IA", withdraw_pre_ia: "withdrawal before IA", withdraw_post_ia: "withdrawal after IA", cod: "COD", still_waiting: "still waiting" };

export const TAG_LABEL: Record<ProjectTag["tag"], string | null> = {
  forecast: null,
  closed_queue: "Queue closed",
  not_supported: "Not supported",
  withdrawn_2026q3: "Withdrawn by 2026 Q3",
  in_service_2026q3: "In service by 2026 Q3",
  not_forecast: "Not forecast",
};
const TAG_STYLE: Record<ProjectTag["tag"], string> = {
  forecast: "",
  closed_queue: "border-line bg-surface text-muted",
  not_supported: "border-warn/40 bg-warn-bg text-warn",
  withdrawn_2026q3: "border-o-wdpre/40 bg-surface text-foreground",
  in_service_2026q3: "border-ok/40 bg-ok-bg text-ok",
  not_forecast: "border-line bg-surface text-muted",
};

export function TagChip({ tag }: { tag?: ProjectTag }) {
  const label = tag ? TAG_LABEL[tag.tag] : null;
  if (!tag || !label) return null;
  return <span className={`ml-2 inline-flex rounded border px-1.5 py-px text-[11px] font-medium ${TAG_STYLE[tag.tag]}`}>{label}</span>;
}

/** Transient project input for one PJM record (not saved in My Projects). Same engine payload as the Cost screen. */
export function existingInput(e: ExistingProject): ProjectInput {
  return { id: `pjm:${e.queue_id}`, label: e.queue_id, source: "existing", project: e };
}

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

export function ProjectPicker({ meta, tags, onPick, placeholder }: {
  meta: EngineMeta; tags: Record<string, ProjectTag>; onPick: (e: ExistingProject) => void; placeholder?: string;
}) {
  const [query, setQuery] = useState("");
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (q.length < 2) return [];
    const items = meta.existing_projects.items;
    const exact = items.filter((e) => e.queue_id.toLowerCase().startsWith(q));
    const rest = items.filter((e) => !e.queue_id.toLowerCase().startsWith(q)
      && [e.queue_id, e.zone, e.state, e.county].some((v) => String(v ?? "").toLowerCase().includes(q)));
    return [...exact, ...rest].slice(0, 10);
  }, [meta, query]);
  return (
    <div className="relative w-full max-w-xl">
      <input
        className="w-full rounded-xl border border-line bg-background px-4 py-3 text-base"
        placeholder={placeholder ?? `Search ${meta.existing_projects.items.length.toLocaleString("en-US")} active PJM projects by queue ID (e.g. AG2-411), zone, state or county`}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        aria-label="Search PJM projects"
      />
      {matches.length > 0 && (
        <ul className="absolute z-10 mt-1 w-full divide-y divide-line rounded-xl border border-line bg-background shadow-sm">
          {matches.map((e) => (
            <li key={e.project_id}>
              <button type="button" className="w-full px-4 py-2.5 text-left text-sm hover:bg-surface"
                onClick={() => { setQuery(""); onPick(e); }}>
                <b>{e.queue_id}</b>
                <span className="text-muted"> · {techLabel(meta, e.technology)} · {e.mw} MW · {e.zone} / {e.state}</span>
                <TagChip tag={tags[e.queue_id]} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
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
  return HORIZONS.filter((h) => qs[h - 1]).map((h) => {
    const q = qs[h - 1];
    return {
      label: `${h / 4} year${h > 4 ? "s" : ""}`,
      sublabel: `by ${quarterLabel(q.quarter)}`,
      values: { withdraw_pre_ia: q.withdraw_pre_ia, withdraw_post_ia: q.withdraw_post_ia, cod: q.cod, still_waiting: q.still_waiting },
      note: q.beyond_validated.length ? "beyond validated horizon" : undefined,
      noteDetail: q.beyond_validated.length ? `Beyond the backtested horizon for: ${q.beyond_validated.map((b) => OUTCOME_WORD[b] ?? b).join(", ")}` : undefined,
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

function ProjectView({ e, meta, tag }: { e: ExistingProject; meta: EngineMeta; tag?: ProjectTag }) {
  const input = existingInput(e);
  const profile = JSON.stringify(toPayload(input));
  const [state, setState] = useState<{ profile: string; rec?: ForecastRecord; error?: string } | null>(null);
  useEffect(() => {
    let live = true;
    fetch("/api/compare/forecast", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ profile: JSON.parse(profile) }) })
      .then((r) => r.json())
      .then((d) => live && setState(d.ok ? { profile, rec: d.result } : { profile, error: d.error }))
      .catch((err) => live && setState({ profile, error: String(err) }));
    return () => { live = false; };
  }, [profile]);

  if (!state || state.profile !== profile) return <p className="text-sm text-muted">Running the forecast for {e.queue_id}…</p>;
  if (state.error) return <p className="text-sm text-warn" role="alert">{state.error}</p>;
  const r = state.rec!;
  const o = r.outcomes;
  const closed = o?.population_flag === "closed_queue" || r.timing.ia.shown === false && (r.timing.ia as { reason?: string }).reason === "queue_closed";
  const unsupported = !closed && r.support.level === "OUT_OF_SUPPORT";
  const forecastable = !!o?.available && !!o.quarters?.length;
  const known = o?.known_status_2026q3 ?? "";
  const knownWd = known.startsWith("withdrawn");
  const knownCod = known.startsWith("in service");
  const canSign = r.project.current_stage === "studies";
  const qs = o?.quarters ?? [];
  const ia = r.timing.ia;
  const notes = [o?.ia_undated_note, ...(o?.dp_warnings ?? []).map((w) => w.text)].filter(Boolean) as string[];

  return (
    <div className="grid gap-6">
      {/* project card */}
      <section aria-label="Project" className="relative overflow-hidden rounded-2xl border border-line bg-panel p-6">
        <span className="absolute inset-x-0 top-0 h-0.5 bg-accent" aria-hidden="true" />
        <div className="flex flex-wrap items-baseline gap-3">
          <h3 className="text-3xl font-semibold tracking-tight">{r.project.queue_id}</h3>
          {knownWd && <span className="rounded-full border border-o-wdpre/50 px-2.5 py-0.5 text-xs font-semibold">Withdrawn by 2026 Q3</span>}
          {knownCod && <span className="rounded-full border border-ok/50 bg-ok-bg px-2.5 py-0.5 text-xs font-semibold text-ok">In service by 2026 Q3</span>}
          {closed && <span className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-xs font-semibold text-muted">Queue closed</span>}
          {unsupported && <span className="rounded-full border border-warn/40 bg-warn-bg px-2.5 py-0.5 text-xs font-semibold text-warn">Outside model support</span>}
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <Fact label="Technology" value={techLabel(meta, r.project.technology)} />
          <Fact label="Size" value={`${r.project.mw.toLocaleString("en-US")} MW`} />
          <Fact label="Zone / state" value={`${r.project.zone ?? "—"} / ${r.project.state ?? "—"}`} />
          <Fact label="Queue group" value={`${groupLabel(r, tag)}${o?.rri ? " · RRI" : ""}`} />
          <Fact label="Stage" value={stageLabel(r)} />
          <Fact label="Time in queue" value={r.project.quarters_in_queue != null ? `${r.project.quarters_in_queue} quarters` : "—"} />
        </div>
        <p className="mt-3 text-xs text-muted">State as of {r.currency.forecast_origin}; entered the queue {quarterLabel(r.project.queue_entry_quarter ?? "")}.</p>
      </section>

      {/* status */}
      {closed && (
        <StatusNote tone="muted" title="Queue closed (moved to Cycle 1). Not forecast.">
          PJM closed this queue and moved its projects to Cycle 1, so the model makes no forecast for it.
        </StatusNote>
      )}
      {unsupported && (
        <StatusNote tone="warn" title="Outside model support">
          {r.support.reasons.length ? r.support.reasons.join(" ") : o?.reason ?? "The project is outside the range the model was fit on."}
        </StatusNote>
      )}
      {(knownWd || knownCod) && o?.known_status_note && (
        <StatusNote tone="info" title={knownWd ? "Withdrawn by 2026 Q3 (PJM export)" : "In service by 2026 Q3 (PJM export)"}>
          {o.known_status_note[0].toUpperCase() + o.known_status_note.slice(1)}.
        </StatusNote>
      )}

      {/* outcome outlook */}
      {forecastable && (
        <section aria-labelledby="p-out" className="rounded-2xl border border-line p-6">
          <h3 id="p-out" className="text-xl font-semibold">Outcome outlook</h3>
          <p className="mt-1 mb-5 text-sm text-muted">Chance of each outcome by each horizon, counted from the end of {r.currency.forecast_origin}. Each bar adds up to 100%.</p>
          <OutcomeBars rows={outlookRows(qs)} kind="pct" total={1} />
          <div className="mt-5 grid gap-3 border-t border-line pt-4 text-base">
            <p>
              <span className="mr-2 inline-block h-0.5 w-4 bg-model align-middle" aria-hidden="true" />
              <b>Chance of signing an IA</b>{" "}
              {canSign ? (
                <span className="tabular-nums">
                  {HORIZONS.map((h, i) => qs[h - 1] && (
                    <span key={h}>{i > 0 && <span className="text-muted"> · </span>}{h / 4}y <b>{pct(qs[h - 1].ia)}</b></span>
                  ))}
                </span>
              ) : <span className="text-muted">already signed</span>}
            </p>
            {o?.next_dp && (
              <p>
                <span className="mr-2 inline-block size-2.5 rotate-45 bg-o-wdpre align-middle" aria-hidden="true" />
                <b>Next decision point:</b> {o.next_dp.name}, {quarterLabel(o.next_dp.quarter)}: chance this project withdraws there{" "}
                <b className="tabular-nums">{pct(o.next_dp.p_withdraw_at_dp)}</b>
              </p>
            )}
            {canSign && ia.shown && (
              <p>
                <span className="mr-2 inline-block size-2.5 rounded-full bg-model align-middle" aria-hidden="true" />
                <b>IA timing, if it signs:</b> most likely {quarterLabel(ia.p50)} <span className="text-muted">(80% range {quarterLabel(ia.p10)} – {quarterLabel(ia.p90)})</span>
              </p>
            )}
          </div>
          {notes.length > 0 && (
            <ul className="mt-4 grid gap-1 text-xs text-muted">
              {notes.map((n) => <li key={n}>Note: {n}</li>)}
            </ul>
          )}
        </section>
      )}

      {/* Monte Carlo + cost */}
      {forecastable && (
        <>
          <details className="group rounded-2xl border border-line">
            <summary className="cursor-pointer list-none px-6 py-4 text-lg font-semibold">
              <span className="mr-2 inline-block text-xs text-muted transition-transform group-open:rotate-90" aria-hidden="true">▶</span>
              Simulated futures (Monte Carlo)
            </summary>
            <div className="px-4 pb-4">
              <SimulationPanel payload={JSON.stringify([JSON.parse(profile)])} meta={meta.simulation} modelVersion={meta.model_version}
                stale={false} wasteHref={`/waste-estimator?queue_id=${encodeURIComponent(e.queue_id)}`} variant="project" />
            </div>
          </details>
          <div className="flex justify-end">
            <Link href={`/waste-estimator?queue_id=${encodeURIComponent(e.queue_id)}`}
              className="rounded-xl bg-foreground px-5 py-2.5 text-sm font-semibold text-background">See the cost for this project →</Link>
          </div>
        </>
      )}
      <p className="font-mono text-[10.5px] text-muted">{r.provenance.model_version} · origin {r.currency.forecast_origin}{o?.as_of ? ` · known status ${o.as_of}` : ""}</p>
    </div>
  );
}

export function ProjectScreen({ tags }: { tags: Record<string, ProjectTag> }) {
  const { meta, error } = useEngineMeta();
  const [qid, setQid] = useState<string | null>(null);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read the deep link once after mount
    setQid(new URLSearchParams(window.location.search).get("queue_id"));
  }, []);
  const byQid = useMemo(() => new Map((meta?.existing_projects.items ?? []).map((e) => [e.queue_id, e])), [meta]);
  const selected = qid ? byQid.get(qid) ?? null : null;
  const examples = useMemo(() => {
    const wd = Object.entries(tags).find(([, t]) => t.tag === "withdrawn_2026q3")?.[0];
    return ["AG2-411", "AC2-186", "AH2-010", "AC1-164", wd].filter((x): x is string => !!x && byQid.has(x));
  }, [tags, byQid]);

  function pick(e: ExistingProject) {
    setQid(e.queue_id);
    const u = new URL(window.location.href);
    u.searchParams.set("queue_id", e.queue_id);
    window.history.replaceState(null, "", u);
  }

  if (error) return <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {error}</p>;
  if (!meta) return <p className="text-sm text-muted">Loading the forecasting engine…</p>;
  return (
    <div className="grid gap-6">
      <div className="grid gap-2">
        <ProjectPicker meta={meta} tags={tags} onPick={pick} />
        {examples.length > 0 && (
          <p className="text-xs text-muted">
            Examples:{" "}
            {examples.map((q, i) => (
              <span key={q}>{i > 0 && " · "}
                <button type="button" className="underline-offset-2 hover:text-foreground hover:underline" onClick={() => pick(byQid.get(q)!)}>{q}</button>
                <TagChip tag={tags[q]} />
              </span>
            ))}
          </p>
        )}
      </div>
      {qid && !selected && <p className="text-sm text-warn">{qid} is not an active PJM queue record in the model data ({meta.data_asof}).</p>}
      {selected && <ProjectView key={selected.queue_id} e={selected} meta={meta} tag={tags[selected.queue_id]} />}
      {!selected && !qid && <p className="text-sm text-muted">Pick a project to see its outlook.</p>}
    </div>
  );
}

"use client";

import { useEffect, useMemo, useState } from "react";
import { EMPTY_FORM, ProjectForm } from "./ProjectForm";
import { PRICING_ZONES } from "./pricingZones";
import { duplicateForm, financialEligible, normalizeProject, resolvePricing, toPayload } from "./projectModel";
import { Results } from "./Results";
import { SimulationPanel } from "./SimulationPanel";
import { STAGE_LABEL } from "./format";
import type { CompareResult, EngineMeta, ExistingProject, ProjectInput, UserForm } from "./types";

const MAX = 5;
const STORAGE_KEY = "pjm-compare-projects-v1";
let seq = 0;
const newId = () => `p${++seq}`;

function techLabel(meta: EngineMeta | null, value: string) {
  return meta?.options.technologies.find((t) => t.value === value)?.label ?? value;
}

function uniqueLabel(base: string, taken: string[]) {
  if (!taken.includes(base)) return base;
  for (let i = 2; ; i++) if (!taken.includes(`${base} (${i})`)) return `${base} (${i})`;
}

function describe(p: ProjectInput, meta: EngineMeta | null) {
  if (p.source === "existing") {
    const e = p.project;
    return `${techLabel(meta, e.technology)} · ${e.mw.toLocaleString("en-US")} MW · ${e.zone} / ${e.state} · entered ${e.queue_entry_quarter}`;
  }
  const f = p.form;
  const where = [f.zone, f.state].filter(Boolean).join(" / ");
  const when = f.current_stage === "pre_queue" ? `entry ${f.expected_queue_entry_quarter}` : `entered ${f.queue_entry_quarter}`;
  return `${techLabel(meta, f.technology)} · ${f.mw} MW · ${f.service_type} · ${where} · ${STAGE_LABEL[f.current_stage]} · ${when}`;
}

const EXAMPLE: { label: string; form: UserForm }[] = [
  { label: "Virginia Solar 100 MW", form: { ...EMPTY_FORM, technology: "Solar", mw: "100", state: "VA", zone: "Dominion", current_stage: "studies", queue_entry_quarter: "2019Q3" } },
  { label: "Virginia Solar 200 MW", form: { ...EMPTY_FORM, technology: "Solar", mw: "200", state: "VA", zone: "Dominion", current_stage: "studies", queue_entry_quarter: "2019Q3" } },
];

export function CompareApp() {
  const [meta, setMeta] = useState<EngineMeta | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [projects, setProjects] = useState<ProjectInput[]>([]);
  const [editing, setEditing] = useState<{ id: string | null; label: string; form: UserForm } | null>(null);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<CompareResult | null>(null);
  const [ranWith, setRanWith] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  // keep the project list across reloads (inputs only; results are always recomputed by the backend)
  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]") as ProjectInput[];
      if (Array.isArray(saved) && saved.length) {
        seq = saved.length + 1;
        // normalizeProject: projects saved before the pricing field existed load unchanged (pricing unset)
        // eslint-disable-next-line react-hooks/set-state-in-effect -- one-time restore from localStorage after mount
        setProjects(saved.slice(0, MAX).map((p, i) => ({ ...normalizeProject(p), id: `r${i}` })));
      }
    } catch {
      /* ignore corrupt storage */
    }
  }, []);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(projects));
  }, [projects]);

  useEffect(() => {
    fetch("/api/compare/meta")
      .then((r) => r.json())
      .then((d) => (d.ok ? setMeta(d.result) : setMetaError(d.error)))
      .catch((e) => setMetaError(String(e)));
  }, []);

  const labels = projects.map((p) => p.label);
  const payload = useMemo(() => JSON.stringify(projects.map(toPayload)), [projects]);
  const stale = !!result && ranWith !== payload;

  const matches = useMemo(() => {
    if (!meta || query.trim().length < 2) return [];
    const q = query.trim().toLowerCase();
    return meta.existing_projects.items
      .filter((e) => [e.queue_id, e.zone, e.state, e.county, e.technology].some((v) => String(v).toLowerCase().includes(q)))
      .slice(0, 8);
  }, [meta, query]);

  function saveForm(label: string, form: UserForm) {
    if (!editing) return;
    setProjects((ps) =>
      editing.id && ps.some((p) => p.id === editing.id)
        ? ps.map((p) => (p.id === editing.id ? { id: p.id, label, source: "user", form } : p))
        : [...ps, { id: newId(), label, source: "user", form }],
    );
    setEditing(null);
  }

  function duplicate(p: ProjectInput) {
    if (projects.length >= MAX) return;
    const form = duplicateForm(p); // keeps the queue zone and the pricing-zone selection
    const label = uniqueLabel(`${p.label} (copy)`, labels);
    // a duplicate becomes an editable hypothetical project so one characteristic can be changed
    setEditing({ id: newId(), label, form });
  }

  function addExisting(e: ExistingProject) {
    setProjects((ps) => [...ps, { id: newId(), label: uniqueLabel(e.queue_id, ps.map((p) => p.label)), source: "existing", project: e }]);
    setQuery("");
  }

  async function run() {
    setRunning(true);
    setRunError(null);
    try {
      const res = await fetch("/api/compare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ profiles: JSON.parse(payload) }) });
      const d = await res.json();
      if (d.ok) {
        setResult(d.result);
        setRanWith(payload);
      } else setRunError(d.error);
    } catch (e) {
      setRunError(String(e));
    } finally {
      setRunning(false);
    }
  }

  if (metaError) return <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {metaError}</p>;

  return (
    <div>
      {meta && (
        <p className="mb-4 rounded-lg border border-line px-3 py-2 text-xs text-muted">
          <b className="text-foreground">PJM calibration · {meta.model_version}</b> · model data as of <b className="text-foreground">{meta.data_asof}</b> ({meta.staleness_quarters} quarters old,{" "}
          {meta.staleness_status}). Existing queue records show their {meta.data_asof} state, not the current queue. Every project is held at the
          model&apos;s reference queue position.
        </p>
      )}

      <section aria-label="Projects to compare">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-base font-semibold">Projects <span className="font-normal text-muted">({projects.length} of {MAX})</span></h3>
          {projects.length === 0 && meta && (
            <button type="button" className="text-sm text-model underline" onClick={() => setProjects(EXAMPLE.map((e) => ({ id: newId(), label: e.label, source: "user", form: e.form })))}>
              Load an example (100 MW vs 200 MW solar)
            </button>
          )}
        </div>

        {projects.length > 0 && (
          <ol className="mt-2 divide-y divide-line rounded-xl border border-line">
            {projects.map((p, i) => (
              <li key={p.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
                <span className="font-mono text-xs text-muted">{String.fromCharCode(65 + i)}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold">{p.label}</p>
                  <p className="truncate text-xs text-muted">
                    {p.source === "existing" ? <span className="mr-1.5 rounded bg-warn-bg px-1 text-warn">PJM record · data as of {meta?.data_asof}</span> : <span className="mr-1.5 rounded bg-surface px-1">Hypothetical</span>}
                    {describe(p, meta)}
                  </p>
                  <PricingBadge
                    p={p}
                    onConfirm={(pnode) =>
                      setProjects((ps) => ps.map((x) => (x.id === p.id && x.source === "existing" ? { ...x, pricing_pnode_id: pnode || undefined } : x)))
                    }
                  />
                </div>
                <div className="flex gap-1 text-xs">
                  {p.source === "user" ? (
                    <button type="button" className="rounded border border-line px-2 py-1 hover:bg-surface" onClick={() => setEditing({ id: p.id, label: p.label, form: p.form })}>Edit</button>
                  ) : (
                    <button type="button" className="rounded border border-line px-2 py-1 hover:bg-surface" onClick={() => {
                      const l = window.prompt("Project label", p.label)?.trim();
                      if (l && !labels.filter((x) => x !== p.label).includes(l)) setProjects((ps) => ps.map((x) => (x.id === p.id ? { ...x, label: l } : x)));
                    }}>Rename</button>
                  )}
                  <button type="button" disabled={projects.length >= MAX} className="rounded border border-line px-2 py-1 hover:bg-surface disabled:opacity-40" onClick={() => duplicate(p)}>Duplicate</button>
                  <button type="button" className="rounded border border-line px-2 py-1 hover:bg-surface" onClick={() => setProjects((ps) => ps.filter((x) => x.id !== p.id))}>Remove</button>
                </div>
              </li>
            ))}
          </ol>
        )}

        {editing && meta ? (
          <div className="mt-3">
            <ProjectForm
              key={editing.id ?? "new"}
              meta={meta}
              title={projects.some((p) => p.id === editing.id) ? `Edit ${editing.label}` : "Add a hypothetical project"}
              initialLabel={editing.label}
              initial={editing.form}
              takenLabels={labels.filter((l) => !(projects.find((p) => p.id === editing.id)?.label === l))}
              onSave={saveForm}
              onCancel={() => setEditing(null)}
            />
          </div>
        ) : (
          projects.length < MAX && (
            <div className="mt-3 grid gap-3 md:grid-cols-[auto_minmax(0,1fr)] md:items-start">
              <button
                type="button"
                disabled={!meta}
                className="rounded-md border border-foreground px-3.5 py-2 text-sm font-medium hover:bg-surface disabled:opacity-40"
                onClick={() => setEditing({ id: null, label: uniqueLabel(`Project ${String.fromCharCode(65 + projects.length)}`, labels), form: EMPTY_FORM })}
              >
                + Add hypothetical project
              </button>
              {meta?.existing_projects.available && (
                <div className="relative">
                  <input
                    className="w-full rounded-md border border-line bg-background px-3 py-2 text-sm"
                    placeholder={`Or search ${meta.existing_projects.items.length.toLocaleString("en-US")} active PJM queue records (data as of ${meta.data_asof}): queue ID, zone, state, county`}
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    aria-label="Search existing PJM projects"
                  />
                  {matches.length > 0 && (
                    <ul className="absolute z-10 mt-1 w-full divide-y divide-line rounded-md border border-line bg-background shadow-sm">
                      {matches.map((e) => (
                        <li key={e.project_id}>
                          <button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-surface" onClick={() => addExisting(e)}>
                            <b>{e.queue_id}</b> <span className="text-muted">· {techLabel(meta, e.technology)} · {e.mw} MW · {e.zone} / {e.state} · entered {e.queue_entry_quarter}</span>
                            <span className="ml-2 rounded bg-warn-bg px-1 text-[11px] text-warn">data as of {meta.data_asof}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          )
        )}
        {!meta && <p className="mt-3 text-sm text-muted">Loading the forecasting engine…</p>}

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={run}
            disabled={projects.length < 2 || running || !!editing}
            className="rounded-md bg-foreground px-4 py-2 text-sm font-semibold text-background disabled:opacity-40"
          >
            {running ? "Running comparison…" : result && !stale ? "Comparison up to date" : "Run comparison"}
          </button>
          {projects.length < 2 && <span className="text-xs text-muted">Add at least two projects.</span>}
          {stale && !running && <span className="text-xs text-warn">Projects changed since the last run. Re-run to update.</span>}
          {runError && <span className="text-sm text-warn" role="alert">{runError}</span>}
        </div>
      </section>

      {result && (
        <div className="mt-8">
          <Results result={result} stale={stale}
            simulation={<SimulationPanel key={ranWith} payload={ranWith} meta={meta?.simulation} stale={stale} />} />
        </div>
      )}
    </div>
  );
}

// Pricing-zone status per project (financial analysis only; the queue comparison ignores it).
function PricingBadge({ p, onConfirm }: { p: ProjectInput; onConfirm: (pnodeId: string) => void }) {
  const s = resolvePricing(p);
  if (financialEligible(s)) {
    return (
      <p className="text-[11px] text-muted">
        Pricing zone: <b className="text-foreground">{s.zone.name}</b> · pnode {s.zone.pnodeId}
        {s.status === "from_queue_zone" ? ` · from queue zone ${s.queueZone} (same transmission zone)` : " · selected"}
        {p.source === "existing" && s.status === "selected" && (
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
      {p.source === "existing" && (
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

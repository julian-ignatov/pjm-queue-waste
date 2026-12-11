"use client";

import Link from "next/link";
import { ArrowRight } from "@/components/ArrowRight";
import { useMemo, useState } from "react";
import { EMPTY_FORM, ProjectForm } from "../compare/ProjectForm";
import {
  addExistingProject, deleteProject, duplicateDraft, newProjectId, renameProject, setExistingPricing, uniqueLabel, upsertUserProject,
  withWorkspace,
} from "../compare/projectLibrary";
import { PricingBadge, SourceTag, describe, techLabel } from "../compare/ProjectSummary";
import { useEngineMeta } from "../compare/useEngineMeta";
import { useProjectLibrary } from "../compare/useProjectLibrary";
import type { ExistingProject, UserForm } from "../compare/types";
import { ProjectForecast } from "./ProjectForecast";

const EXAMPLE: { label: string; form: UserForm }[] = [
  { label: "Virginia Solar 100 MW", form: { ...EMPTY_FORM, technology: "Solar", mw: "100", state: "VA", zone: "Dominion", current_stage: "studies", queue_entry_quarter: "2019Q3" } },
  { label: "Virginia Solar 200 MW", form: { ...EMPTY_FORM, technology: "Solar", mw: "200", state: "VA", zone: "Dominion", current_stage: "studies", queue_entry_quarter: "2019Q3" } },
];

const btn = "rounded border border-line px-2 py-1 hover:bg-surface disabled:opacity-40";

export function ProjectsApp() {
  const { meta, error: metaError } = useEngineMeta();
  const lib = useProjectLibrary();
  const { projects, selection, saveProjects, workspace } = lib;
  const [editing, setEditing] = useState<{ id: string; label: string; form: UserForm; kind: "new" | "edit" | "duplicate" } | null>(null);
  const [query, setQuery] = useState("");
  const [forecastId, setForecastId] = useState<string | null>(null);
  const labels = projects.map((p) => p.label);
  const href = (h: string) => withWorkspace(h, workspace);

  const matches = useMemo(() => {
    if (!meta || query.trim().length < 2) return [];
    const q = query.trim().toLowerCase();
    return meta.existing_projects.items
      .filter((e) => [e.queue_id, e.zone, e.state, e.county, e.technology].some((v) => String(v).toLowerCase().includes(q)))
      .slice(0, 8);
  }, [meta, query]);

  function save(label: string, form: UserForm) {
    if (!editing) return;
    saveProjects(upsertUserProject(projects, editing.id, label, form));
    setEditing(null);
  }

  function addExisting(e: ExistingProject) {
    saveProjects(addExistingProject(projects, newProjectId(), e));
    setQuery("");
  }

  function remove(id: string, label: string) {
    const inCompare = selection.includes(id);
    if (!window.confirm(`Delete "${label}"?${inCompare ? " It is also removed from the Compare selection." : ""} This cannot be undone.`)) return;
    const next = deleteProject(projects, selection, id);
    saveProjects(next.lib, next.selection);
    if (editing?.id === id) setEditing(null);
    if (forecastId === id) setForecastId(null);
  }

  if (!lib.ready) return <p className="text-sm text-muted">Loading saved projects…</p>;

  return (
    <div>
      {workspace?.demo && (
        <p className="mb-4 rounded-md border border-scen/60 border-dashed bg-scen-bg px-3 py-2 text-sm text-scen" role="note">
          <b>Demonstration set:</b> hypothetical projects for testing the Waste Estimator, not real PJM projects. Your own saved
          projects are untouched (the demo set is stored separately); open{" "}
          <a className="underline" href="/projects">/projects</a> to return to them.
        </p>
      )}
      {metaError && <p className="mb-4 rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {metaError}. Saved projects are shown, but new projects need the engine&apos;s options.</p>}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={!meta || !!editing}
          className="rounded-md bg-foreground px-3.5 py-2 text-sm font-semibold text-background disabled:opacity-40"
          onClick={() => setEditing({ id: newProjectId(), label: uniqueLabel(`Project ${String.fromCharCode(65 + (projects.length % 26))}`, labels), form: EMPTY_FORM, kind: "new" })}
        >
          + New project
        </button>
        {meta?.existing_projects.available && !editing && (
          <div className="relative min-w-72 flex-1">
            <input
              className="w-full rounded-md border border-line bg-background px-3 py-2 text-sm"
              placeholder={`Or add one of ${meta.existing_projects.items.length.toLocaleString("en-US")} active PJM queue records (data as of ${meta.data_asof}): queue ID, zone, state, county`}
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
      {!meta && !metaError && <p className="mt-2 text-sm text-muted">Loading the forecasting engine…</p>}

      {editing && meta && (
        <div className="mt-4">
          <ProjectForm
            key={editing.id}
            meta={meta}
            title={editing.kind === "new" ? "New Project" : editing.kind === "duplicate" ? "Duplicate Project (change any characteristic, then save)" : `Edit ${editing.label}`}
            initialLabel={editing.label}
            initial={editing.form}
            takenLabels={projects.filter((p) => p.id !== editing.id).map((p) => p.label)}
            onSave={save}
            onCancel={() => setEditing(null)}
          />
        </div>
      )}

      <section aria-label="Saved Projects" className="mt-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-base font-semibold">Saved Projects <span className="font-normal text-muted">({projects.length})</span></h3>
          {projects.length === 0 && meta && (
            <button type="button" className="text-sm text-model underline"
              onClick={() => saveProjects(EXAMPLE.reduce((acc, e) => upsertUserProject(acc, newProjectId(), e.label, e.form), projects))}>
              Load an example (100 MW vs 200 MW solar)
            </button>
          )}
        </div>

        {projects.length === 0 ? (
          <p className="mt-2 rounded-xl border border-dashed border-line px-4 py-6 text-sm text-muted">
            No saved projects yet. Create a hypothetical project or add a PJM queue record. Saved projects are available in Compare Projects and
            the Waste Estimator without re-entry.
          </p>
        ) : (
          <ul className="mt-2 divide-y divide-line rounded-xl border border-line">
            {projects.map((p) => (
              <li key={p.id} className="px-4 py-3">
                <div className="flex flex-wrap items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold">
                      {p.label}
                      {selection.includes(p.id) && <span className="ml-2 rounded border border-model/40 bg-model-bg px-1.5 py-px text-[10.5px] font-medium text-model">In comparison</span>}
                    </p>
                    <p className="truncate text-xs text-muted"><SourceTag p={p} meta={meta} />{describe(p, meta)}</p>
                    <PricingBadge p={p} onConfirm={(pnode) => saveProjects(setExistingPricing(projects, p.id, pnode))} />
                  </div>
                  <div className="flex flex-wrap gap-1 text-xs">
                    <button type="button" className={btn} aria-expanded={forecastId === p.id} disabled={!meta}
                      onClick={() => setForecastId(forecastId === p.id ? null : p.id)}>
                      {forecastId === p.id ? "Hide forecast" : "Forecast"}
                    </button>
                    {p.source === "user" ? (
                      <button type="button" className={btn} disabled={!meta || !!editing} onClick={() => setEditing({ id: p.id, label: p.label, form: p.form, kind: "edit" })}>Edit</button>
                    ) : (
                      <button type="button" className={btn} onClick={() => {
                        const l = window.prompt("Project label", p.label);
                        if (l != null) saveProjects(renameProject(projects, p.id, l));
                      }}>Rename</button>
                    )}
                    <button type="button" className={btn} disabled={!meta || !!editing}
                      onClick={() => setEditing({ id: newProjectId(), ...duplicateDraft(projects, p), kind: "duplicate" })}>Duplicate</button>
                    <button type="button" className={btn} onClick={() => remove(p.id, p.label)}>Delete</button>
                    <Link className={`${btn} inline-flex items-center gap-1 text-model`} href={href(`/waste-estimator?project=${encodeURIComponent(p.id)}`)}>Waste estimate <ArrowRight className="size-3" /></Link>
                  </div>
                </div>
                {forecastId === p.id && (
                  <div className="mt-3 rounded-lg border border-line p-3">
                    <ProjectForecast project={p} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
          <Link href={href("/compare")} className="inline-flex items-center gap-1.5 rounded-md border border-foreground px-3.5 py-1.5 font-medium hover:bg-surface">Compare projects <ArrowRight /></Link>
          <Link href={href("/waste-estimator")} className="inline-flex items-center gap-1.5 rounded-md border border-line px-3.5 py-1.5 hover:bg-surface">Waste Estimator <ArrowRight /></Link>
          <span className="text-xs text-muted">
            Projects are saved in this browser only. A PJM queue record keeps its {meta?.data_asof ?? "model-data"} state; duplicate it to change a characteristic.{" "}
            <Link href="/projects/example" className="underline">Validated example outlook</Link>
          </span>
        </div>
      </section>
    </div>
  );
}

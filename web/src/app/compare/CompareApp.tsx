"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { CompareOverview, projColor } from "./CompareOverview";
import { COMPARE_MAX, COMPARE_MIN, selectedProjects, toggleSelection, withWorkspace } from "./projectLibrary";
import { toPayload } from "./projectModel";
import { describe } from "./ProjectSummary";
import { Results } from "./Results";
import { SimulationPanel } from "./SimulationPanel";
import { getCompare, putCompare } from "./simulationCache";
import { useEngineMeta } from "./useEngineMeta";
import { WorkflowSteps } from "./WorkflowSteps";
import { useProjectLibrary } from "./useProjectLibrary";
import type { CompareResult } from "./types";

// Compare Projects: select 2–5 saved projects from My Projects and run the existing comparison.
// Project creation and editing live in My Projects; the engine request is unchanged (toPayload of each selected
// project, in selection order). Layout: selector -> overview (cards, IA chart, timing, takeaway) -> collapsed
// detailed analysis (the full existing comparison grid) -> Monte Carlo card -> workflow steps.
export function CompareApp() {
  const { meta, error: metaError } = useEngineMeta();
  const { ready, workspace, projects, selection, setSelection } = useProjectLibrary();
  const [result, setResult] = useState<CompareResult | null>(null);
  const [ranWith, setRanWith] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [simulated, setSimulated] = useState(false);
  const detailRef = useRef<HTMLDetailsElement>(null);
  const href = (h: string) => withWorkspace(h, workspace);

  const chosen = useMemo(() => selectedProjects(projects, selection), [projects, selection]);
  const payload = useMemo(() => JSON.stringify(chosen.map(toPayload)), [chosen]);
  const stale = !!result && ranWith !== payload;

  // returning to the page: show the last comparison if it was run on exactly these inputs and this model
  useEffect(() => {
    if (!meta || !ready || result || chosen.length < COMPARE_MIN) return;
    const cached = getCompare(sessionStorage, payload, meta.model_version);
    if (cached) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- restore a cached result once inputs are known
      setResult(cached);
      setRanWith(payload);
    }
  }, [meta, ready, payload, result, chosen.length]);

  async function run() {
    setRunning(true);
    setRunError(null);
    try {
      const res = await fetch("/api/compare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ profiles: JSON.parse(payload) }) });
      const d = await res.json();
      if (d.ok) {
        setResult(d.result);
        setRanWith(payload);
        setSimulated(false);
        if (meta) putCompare(sessionStorage, payload, meta.model_version, d.result);
      } else setRunError(d.error);
    } catch (e) {
      setRunError(String(e));
    } finally {
      setRunning(false);
    }
  }

  function showDetail() {
    const d = detailRef.current;
    if (!d) return;
    d.open = true;
    d.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  if (metaError) return <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {metaError}</p>;

  const upToDate = !!result && !stale;
  return (
    <div className="grid gap-5">
      {workspace?.demo && (
        <p className="rounded-xl border border-dashed border-scen/60 bg-scen-bg px-4 py-2.5 text-sm text-scen" role="note">
          <b>Demonstration set:</b> hypothetical projects for testing the Waste Estimator, not real PJM projects. Your own saved
          projects are untouched; open <a className="underline" href="/compare">/compare</a> to return to them.
        </p>
      )}

      {/* project selection: compact chips over the saved library */}
      <section aria-label="Projects to compare" className="rounded-2xl border border-line bg-panel px-5 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm">
            <span className="font-semibold">Projects</span>{" "}
            <span className="text-muted">· {selection.length} of {COMPARE_MAX} selected · choose {COMPARE_MIN}–{COMPARE_MAX}</span>
          </p>
          <div className="flex items-center gap-4">
            <Link href={href("/projects")} className="text-xs text-muted underline-offset-2 hover:text-foreground hover:underline">Create or edit in My Projects</Link>
            <button type="button" onClick={run} disabled={chosen.length < COMPARE_MIN || running || !meta || upToDate}
              className={`rounded-lg px-4 py-2 text-sm font-semibold disabled:cursor-default ${upToDate ? "border border-line text-muted" : "bg-foreground text-background disabled:opacity-40"}`}>
              {running ? "Running…" : upToDate ? "Comparison up to date" : result ? "Update comparison" : "Run comparison"}
            </button>
          </div>
        </div>
        {!ready ? (
          <p className="mt-3 text-sm text-muted">Loading saved projects…</p>
        ) : projects.length === 0 ? (
          <p className="mt-3 text-sm text-muted">
            No saved projects yet. <Link href={href("/projects")} className="text-accent underline">Open My Projects</Link> to create one or load the example pair.
          </p>
        ) : (
          <ul className="mt-3 flex flex-wrap gap-2">
            {projects.map((p) => {
              const idx = selection.indexOf(p.id);
              const on = idx >= 0;
              const full = !on && selection.length >= COMPARE_MAX;
              return (
                <li key={p.id}>
                  <label title={describe(p, meta)}
                    className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm transition has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent ${on ? "border-foreground/30 bg-surface text-foreground" : "border-line text-muted hover:border-foreground/30"} ${full ? "cursor-not-allowed opacity-40" : "cursor-pointer"}`}>
                    <input type="checkbox" className="sr-only" checked={on} disabled={full || running} onChange={() => setSelection(toggleSelection(selection, p.id))} aria-label={`Compare ${p.label}`} />
                    <span className="size-2 rounded-full" style={{ background: on ? projColor(idx) : "var(--line)" }} aria-hidden="true" />
                    {p.label}
                    {p.source === "existing" && <span className="text-[10.5px] text-warn">PJM record</span>}
                  </label>
                </li>
              );
            })}
          </ul>
        )}
        {(stale || runError || (ready && projects.length > 0 && chosen.length < COMPARE_MIN)) && (
          <p className={`mt-3 text-xs ${runError || stale ? "text-warn" : "text-muted"}`} role={runError ? "alert" : undefined}>
            {runError ?? (stale ? "Selection or projects changed since the last run. Update the comparison to refresh." : "Select at least two projects.")}
          </p>
        )}
      </section>

      {result && (
        <>
          <CompareOverview result={result} stale={stale} onShowDetail={showDetail} />

          <details ref={detailRef} className="group scroll-mt-4 rounded-2xl border border-line bg-panel">
            <summary className="flex cursor-pointer list-none items-center gap-3 px-5 py-4 [&::-webkit-details-marker]:hidden">
              <span className="text-lg leading-none text-muted transition group-open:rotate-90" aria-hidden="true">›</span>
              <span className="font-semibold">Detailed analysis</span>
              <span className="hidden truncate text-sm text-muted sm:inline">Pairwise statuses, scenario robustness, historical peers, operation outlook, risks and confidence</span>
            </summary>
            <div className="border-t border-line px-5 py-4">
              {meta && (
                <p className="mb-4 text-xs text-muted">
                  <b className="text-foreground">PJM calibration · {meta.model_version}</b> · model data as of <b className="text-foreground">{meta.data_asof}</b> ({meta.staleness_quarters} quarters old,{" "}
                  {meta.staleness_status}). Existing queue records show their {meta.data_asof} state, not the current queue. Every project is held at the
                  model&apos;s reference queue position.
                </p>
              )}
              <Results result={result} stale={stale} hideSummary />
            </div>
          </details>

          <SimulationPanel key={ranWith} payload={ranWith} meta={meta?.simulation} modelVersion={meta?.model_version} stale={stale}
            wasteHref={href("/waste-estimator")} onResult={setSimulated} onRefresh={chosen.length >= COMPARE_MIN && !running ? run : undefined} />
        </>
      )}

      <WorkflowSteps steps={[
        { label: "My Projects", state: projects.length ? "done" : "todo", href: href("/projects") },
        { label: "Compare Projects", state: "current" },
        { label: "Simulation", state: simulated && upToDate ? "done" : "todo" },
        { label: "Waste Estimator", state: "todo", href: href("/waste-estimator") },
      ]} />
    </div>
  );
}

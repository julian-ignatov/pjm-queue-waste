"use client";

// Waste Estimator: financial impact of COD delay for ONE saved project (from My Projects).
// It reuses a validated simulation from this browser session when one exists for exactly this project's inputs,
// model and simulation version (e.g. from Compare Projects); otherwise it runs the existing Simulation V1 for this
// project alone. The financial arithmetic is the existing local research prototype (FinancialImpactPanel ->
// /api/compare/financial; combined-cycle gas uses GasFinancialPanel, local research mode only); nothing here
// forecasts, and the simulation eligibility rules are unchanged.
import Link from "next/link";
import { useEffect, useState } from "react";
import { DEMO_ASSUMPTIONS } from "../compare/demoProjects";
import { TechIcon } from "../compare/CompareOverview";
import { FinancialImpactPanel } from "../compare/FinancialImpactPanel";
import { GasFinancialPanel } from "../compare/GasFinancialPanel";
import { OperationCard } from "../compare/OperationDistribution";
import { DEFAULT_ASSUMPTIONS, preSimulationReason, projectTechnology, withPriceDefault, type FinancialAssumptions } from "../compare/financialModel";
import { quarterLabel } from "../compare/format";
import { toPayload } from "../compare/projectModel";
import { PricingBadge, SourceTag, describe } from "../compare/ProjectSummary";
import { Wave } from "../compare/SimulationPanel";
import { putSimulation, reusableForProject, type Reusable } from "../compare/simulationCache";
import { useEngineMeta } from "../compare/useEngineMeta";
import { useProjectLibrary } from "../compare/useProjectLibrary";
import { WorkflowSteps } from "../compare/WorkflowSteps";
import type { ProjectInput, SimulationResult } from "../compare/types";
import { ProjectFinder } from "../projects/ProjectFinder";
import { existingInput } from "../projects/ProjectScreen";
import type { ProjectTag } from "@/lib/queueOverview";

const ASSUMPTIONS_KEY = "pjm-waste-assumptions-v1"; // developer financial inputs per project id (not project data)
const DEMO_ASSUMPTIONS_KEY = "pjm-waste-assumptions-demo-financial-v1";
const LAST_PROJECT_KEY = "pjm-waste-last-project-v1"; // session only: which saved project was open last

function loadAssumptions(key: string): Record<string, FinancialAssumptions> {
  try {
    const d = JSON.parse(localStorage.getItem(key) ?? "{}");
    return d && typeof d === "object" && !Array.isArray(d) ? d : {};
  } catch {
    return {};
  }
}

const sel = "rounded-lg border border-line bg-background px-2.5 py-1.5 text-sm";

// Ticket 20: closed-queue and not-supported projects have no forecast, so no cost of delay.
const NO_FORECAST: Partial<Record<ProjectTag["tag"], string>> = {
  closed_queue: "Queue closed (moved to Cycle 1). No forecast, so there is no cost of delay to compute.",
  not_supported: "Outside model support. No forecast, so there is no cost of delay to compute.",
};

export function WasteEstimatorApp({ tags = {} }: { tags?: Record<string, ProjectTag> }) {
  const { meta, error: metaError } = useEngineMeta();
  const { ready, workspace, projects: saved } = useProjectLibrary();
  const sm = meta?.simulation;

  // --- project selection: ?queue_id=<PJM queue ID> from the Project screen (a transient PJM record, not saved), or
  // ?project=<id> / the last one chosen this session / the first saved project from My Projects ---
  const [projectId, setProjectId] = useState<string | null>(null);
  const [queueId, setQueueId] = useState<string | null>(null);
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const qid = sp.get("queue_id");
    const linked = qid ? `pjm:${qid}` : sp.get("project");
    if (linked) sessionStorage.setItem(LAST_PROJECT_KEY, linked);
    /* eslint-disable react-hooks/set-state-in-effect -- read the deep-link once after mount */
    setQueueId(qid ?? sessionStorage.getItem(LAST_PROJECT_KEY)?.replace(/^pjm:/, "") ?? null);
    setProjectId(linked ?? sessionStorage.getItem(LAST_PROJECT_KEY));
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);
  const pjmRecord = queueId && meta ? meta.existing_projects.items.find((e) => e.queue_id === queueId) : undefined;
  const transient: ProjectInput | null = pjmRecord ? existingInput(pjmRecord) : null;
  const projects = transient ? [transient, ...saved.filter((p) => p.id !== transient.id)] : saved;
  const project = projects.find((p) => p.id === projectId) ?? projects[0] ?? null;
  const tag = project?.source === "existing" ? tags[project.project.queue_id] : undefined;
  const noForecast = tag ? NO_FORECAST[tag.tag] ?? null : null;
  const blocked = project ? noForecast ?? preSimulationReason(project) : null;

  // --- PJM price copy present on this machine? If not, default to "my own price" (Ticket 20) ---
  const [pjmPrices, setPjmPrices] = useState<boolean | null>(null);
  useEffect(() => {
    fetch("/api/compare/financial").then((r) => r.json()).then((d) => setPjmPrices(d.pjm_prices_available !== false)).catch(() => setPjmPrices(true));
  }, []);

  function pickPjm(e: { queue_id: string }) {
    const id = `pjm:${e.queue_id}`;
    setQueueId(e.queue_id);
    setProjectId(id);
    sessionStorage.setItem(LAST_PROJECT_KEY, id);
    const u = new URL(window.location.href);
    u.searchParams.delete("project");
    u.searchParams.set("queue_id", e.queue_id);
    window.history.replaceState(null, "", u);
  }
  const profileJson = project ? JSON.stringify(toPayload(project)) : "";

  function choose(id: string) {
    setProjectId(id);
    sessionStorage.setItem(LAST_PROJECT_KEY, id);
    const u = new URL(window.location.href);
    if (id.startsWith("pjm:")) {
      u.searchParams.delete("project");
      u.searchParams.set("queue_id", id.slice(4));
    } else {
      u.searchParams.delete("queue_id");
      u.searchParams.set("project", id);
    }
    window.history.replaceState(null, "", u);
  }

  // --- developer assumptions, kept per project id ---
  const aKey = workspace?.demo ? DEMO_ASSUMPTIONS_KEY : ASSUMPTIONS_KEY;
  const [byId, setById] = useState<Record<string, FinancialAssumptions>>({});
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restore saved inputs once the workspace is known
    if (workspace) setById(loadAssumptions(aKey));
  }, [workspace, aKey]);
  const base = project
    ? (byId[project.id] ? withPriceDefault(byId[project.id]) : undefined) ?? (workspace?.demo ? DEMO_ASSUMPTIONS[project.label] : undefined) ?? DEFAULT_ASSUMPTIONS
    : DEFAULT_ASSUMPTIONS;
  // no local PJM price copy: own price is the default unless the developer explicitly picked the PJM price
  const assumptions = pjmPrices === false && base.price_basis === "historical_zonal_da" && !base.price_basis_set
    ? { ...base, price_basis: "user_entered" as const } : base;
  const setAssumptions = (a: FinancialAssumptions) => {
    if (!project) return;
    const next = { ...byId, [project.id]: a };
    setById(next);
    try { localStorage.setItem(aKey, JSON.stringify(next)); } catch { /* ignore */ }
  };

  // --- reusable simulations for exactly this project's inputs ---
  const [tick, setTick] = useState(0);
  const [reusable, setReusable] = useState<Reusable[]>([]);
  const [chosenKey, setChosenKey] = useState<string | null>(null);
  useEffect(() => {
    if (!profileJson || !meta || !sm) return;
    const list = reusableForProject(sessionStorage, JSON.parse(profileJson), meta.model_version, sm.version);
    /* eslint-disable react-hooks/set-state-in-effect -- read the session cache when the project or cache changes */
    setReusable(list);
    setChosenKey((k) => (list.some((r) => r.entry.key === k) ? k : list[0]?.entry.key ?? null));
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [profileJson, meta, sm, tick]);
  const run = reusable.find((r) => r.entry.key === chosenKey) ?? null;

  // --- run the existing simulation for this project alone ---
  const [settings, setSettings] = useState<{ scenario: string; seed: string; n_paths: number; horizon_quarters: number } | null>(null);
  const s = settings ?? (sm ? { scenario: sm.default_scenario, seed: String(sm.default_seed), n_paths: sm.default_paths, horizon_quarters: sm.max_horizon_quarters } : null);
  const [showRun, setShowRun] = useState(false);
  const [running, setRunning] = useState(false);
  const [runErr, setRunErr] = useState<string | null>(null);
  const [withheld, setWithheld] = useState<SimulationResult | null>(null);
  const seedOk = !!s && /^\d{1,18}$/.test(s.seed);

  async function simulate() {
    if (!s || !meta || !sm || !profileJson) return;
    setRunning(true);
    setRunErr(null);
    setWithheld(null);
    const profiles = [JSON.parse(profileJson)];
    try {
      const r = await fetch("/api/compare/simulate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profiles, scenario: s.scenario, seed: Number(s.seed), n_paths: s.n_paths, horizon_quarters: s.horizon_quarters }),
      });
      const d = await r.json();
      if (!d.ok) setRunErr(d.error);
      else {
        const e = putSimulation(sessionStorage, {
          profiles, scenario: s.scenario, seed: Number(s.seed), n_paths: s.n_paths, horizon_quarters: s.horizon_quarters,
          model_version: meta.model_version, simulation_version: sm.version, source: "waste_estimator",
        }, d.result);
        if (d.result.validation?.status !== "passed") setWithheld(d.result);
        else if (e) {
          setChosenKey(e.key);
          setShowRun(false);
        }
        setTick((t) => t + 1);
      }
    } catch (e) {
      setRunErr(String(e));
    } finally {
      setRunning(false);
    }
  }


  if (metaError) return <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {metaError}</p>;
  if (!ready || !meta) return <p className="text-sm text-muted">Loading…</p>;
  if (!projects.length) {
    return (
      <div className="grid gap-3 rounded-2xl border border-dashed border-line bg-panel px-5 py-8">
        <p className="text-sm text-muted">
          Pick a PJM project, or open one on the <Link href="/projects" className="text-accent underline">Project screen</Link> and use &ldquo;See the cost
          for this project&rdquo;.
        </p>
        <ProjectFinder meta={meta} tags={tags} onPick={pickPjm} />
      </div>
    );
  }

  const sp = run?.project;
  const opT = sp?.operation_timing;
  const res = run?.entry.result;
  const chip = "inline-flex items-center rounded-full border border-line px-2.5 py-0.5 text-[11px] text-muted";
  const settingsForm = meta && sm && s && (
    <div className="flex flex-wrap items-end gap-3 text-sm">
      <label className="grid gap-1">
        <span className="text-xs text-muted">Scenario</span>
        <select className={sel} value={s.scenario} onChange={(e) => setSettings({ ...s, scenario: e.target.value })}>
          {sm.scenarios.map((x) => <option key={x.scenario_id} value={x.scenario_id}>{x.display_name}{x.scenario_id === sm.default_scenario ? " (default)" : ""}</option>)}
        </select>
      </label>
      <label className="grid gap-1">
        <span className="text-xs text-muted">Seed</span>
        <input className={`w-28 rounded-lg border bg-background px-2 py-1.5 font-mono ${seedOk ? "border-line" : "border-warn"}`} value={s.seed}
          inputMode="numeric" aria-invalid={!seedOk} onChange={(e) => setSettings({ ...s, seed: e.target.value.trim() })} />
      </label>
      <label className="grid gap-1">
        <span className="text-xs text-muted">Paths</span>
        <select className={sel} value={s.n_paths} onChange={(e) => setSettings({ ...s, n_paths: Number(e.target.value) })}>
          {sm.path_presets.map((p) => <option key={p} value={p}>{p.toLocaleString("en-US")}</option>)}
        </select>
      </label>
      <label className="grid gap-1">
        <span className="text-xs text-muted">Horizon</span>
        <select className={sel} value={s.horizon_quarters} onChange={(e) => setSettings({ ...s, horizon_quarters: Number(e.target.value) })}>
          {sm.horizon_options.map((h) => <option key={h} value={h}>{h} quarters{h === sm.max_horizon_quarters ? " (max)" : ""}</option>)}
        </select>
      </label>
      <button type="button" onClick={simulate} disabled={running || !seedOk}
        className="rounded-lg bg-accent px-4 py-1.5 text-sm font-semibold text-background disabled:opacity-40">
        {running ? "Simulating…" : "Run simulation"}
      </button>
    </div>
  );

  return (
    <div className="grid gap-5">
      {workspace?.demo && (
        <p className="rounded-xl border border-dashed border-scen/60 bg-scen-bg px-4 py-2.5 text-sm text-scen" role="note">
          <b>Demonstration set:</b> hypothetical projects and illustrative assumptions, not real PJM projects or prices. Your own saved projects are
          untouched; open <a className="underline" href="/waste-estimator">/waste-estimator</a> to return to them.
        </p>
      )}

      {/* project */}
      {project && (
        <section aria-label="Project" className="relative overflow-hidden rounded-2xl border border-line bg-panel p-5">
          <span className="absolute inset-x-0 top-0 h-0.5 bg-accent" aria-hidden="true" />
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex min-w-0 items-start gap-3.5">
              <span className="mt-0.5 text-accent"><TechIcon tech={projectTechnology(project)} /></span>
              <div className="min-w-0">
                <p className="text-lg font-semibold">{project.label}</p>
                <p className="text-xs text-muted"><SourceTag p={project} meta={meta} />{describe(project, meta)}</p>
                <div className="mt-1"><PricingBadge p={project} /></div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <label className="sr-only" htmlFor="we-project-select">Project</label>
              <select id="we-project-select" aria-label="Project" className={`${sel} max-w-56`} value={project.id} onChange={(e) => choose(e.target.value)}>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.id.startsWith("pjm:") ? `${p.label} (PJM project)` : `${p.label} (saved)`}</option>)}
              </select>
              {project.source === "existing" && (
                <Link href={`/projects?queue_id=${encodeURIComponent(project.project.queue_id)}`} className="text-xs text-muted underline-offset-2 hover:text-foreground hover:underline">Back to the project</Link>
              )}
            </div>
          </div>
          {blocked && (
            <p className={`mt-4 rounded-xl border px-4 py-3 ${noForecast ? "border-line bg-surface text-base font-medium" : "border-line bg-background/40 text-sm text-muted"}`} role="status">
              {blocked}
            </p>
          )}
          <div className="mt-4 border-t border-line pt-4">
            <p className="mb-1.5 text-xs text-muted">Another PJM project:</p>
            <ProjectFinder meta={meta} tags={tags} onPick={pickPjm} />
          </div>
        </section>
      )}

      {/* simulation */}
      {project && !blocked && (
        !meta ? (
          <p className="text-sm text-muted">Loading the forecasting engine…</p>
        ) : run && res ? (
          <section aria-labelledby="we-sim" className="rounded-2xl border border-accent-line bg-panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex gap-3.5">
                <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent-bg text-accent" aria-hidden="true">✓</span>
                <div>
                  <h3 id="we-sim" className="text-[15px] font-semibold">COD distribution ready</h3>
                  <p className="mt-0.5 text-sm text-muted" role="status">
                    Validated simulation for this project&apos;s current inputs · {run.entry.identity.source === "compare" ? `reused from Compare Projects (run with ${run.batch_size} projects)` : run.entry.identity.source === "project" ? "reused from the Project screen's Monte Carlo run" : "run here this session"}
                  </p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-xs text-muted">Model-estimated COD (median of paths reaching COD)</p>
                <p className="text-lg font-semibold tabular-nums">{opT?.shown ? quarterLabel(opT.p50) : "—"}</p>
                <p className="text-[11px] text-muted tabular-nums">
                  {opT?.shown ? `80% of COD paths ${quarterLabel(opT.p10)} – ${quarterLabel(opT.p90)} · ${opT.event_count.toLocaleString("en-US")} of ${res.n_paths.toLocaleString("en-US")} paths (${((opT.event_count / res.n_paths) * 100).toFixed(1)}%) reach COD within ${res.horizon_quarters}q`
                    : opT && !opT.shown ? opT.reason ?? "not shown" : ""}
                </p>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className={chip}>{res.scenario.display_name}</span>
              <span className={chip}>{res.n_paths.toLocaleString("en-US")} paths</span>
              <span className={chip}>{res.horizon_quarters} quarters</span>
              <span className={chip}>seed {res.seed}</span>
              {reusable.length > 1 && (
                <select aria-label="Cached simulation" className={`${sel} py-0.5 text-xs`} value={chosenKey ?? ""} onChange={(e) => setChosenKey(e.target.value)}>
                  {reusable.map((x) => (
                    <option key={x.entry.key} value={x.entry.key}>
                      {x.entry.result.scenario.display_name} · {x.entry.result.n_paths.toLocaleString("en-US")} paths · {x.entry.result.horizon_quarters}q · seed {x.entry.result.seed}
                    </option>
                  ))}
                </select>
              )}
              <button type="button" className="ml-auto text-xs text-muted underline-offset-2 hover:text-foreground hover:underline" onClick={() => setShowRun((v) => !v)}>
                {showRun ? "Hide simulation settings" : "Run with different settings"}
              </button>
            </div>
            {showRun && <div className="mt-4 border-t border-line pt-4">{settingsForm}</div>}
            {sp && (
              <details className="mt-4 rounded-xl border border-line px-4 py-2.5">
                <summary className="cursor-pointer text-sm font-medium">Simulated COD distribution <span className="font-normal text-muted">· the same result shown in Compare Projects</span></summary>
                <OperationCard p={sp} res={res} referenceCod={assumptions.reference_cod_quarter.trim().toUpperCase() || null} compact />
              </details>
            )}
            <p className="mt-3 font-mono text-[10.5px] text-muted">
              {res.model_version} · {run.entry.identity.simulation_version} · simulation {res.simulation_id}
              {run.batch_size > 1 && " · each project's paths come from its own random stream, so they equal a solo run with the same settings"}
            </p>
          </section>
        ) : (
          <section className="relative overflow-hidden rounded-2xl border border-accent-line bg-gradient-to-br from-accent-bg via-panel to-panel p-6 md:p-8" aria-labelledby="we-sim">
            <Wave />
            <div className="relative flex flex-wrap items-center justify-between gap-6">
              <div className="flex max-w-2xl gap-5">
                <span className="grid size-14 shrink-0 place-items-center rounded-full border border-accent-line bg-accent-bg text-accent" aria-hidden="true">
                  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 12 9 5 9-5M3 16l9 5 9-5" /></svg>
                </span>
                <div>
                  <h3 id="we-sim" className="text-2xl font-semibold tracking-tight">Simulate when this project could operate</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted">
                    The cost of delay is valued over simulated commercial-operation quarters. No validated simulation exists for this project&apos;s current
                    inputs in this session; a Monte Carlo run on the Project screen would be reused automatically.
                  </p>
                  {sm && (
                    <span className="mt-4 inline-flex items-center gap-2 rounded-full border border-line bg-background/40 px-3 py-1 text-xs text-muted">
                      1 project · {Number(s?.n_paths ?? sm.default_paths).toLocaleString("en-US")} paths · {sm.scenarios.find((x) => x.scenario_id === s?.scenario)?.display_name ?? "default scenario"}
                    </span>
                  )}
                </div>
              </div>
              <div className="grid justify-items-end gap-2">
                <button type="button" disabled={running || !seedOk} onClick={simulate}
                  className="inline-flex items-center gap-2 rounded-xl bg-accent px-6 py-3 text-sm font-semibold text-background shadow-sm transition hover:brightness-110 disabled:opacity-40">
                  {running ? "Simulating…" : <>Run simulation <span aria-hidden="true">→</span></>}
                </button>
                <button type="button" onClick={() => setShowRun((v) => !v)} className="text-xs text-muted underline-offset-2 hover:underline">
                  {showRun ? "Hide settings" : "Choose scenario, seed and paths first"}
                </button>
              </div>
            </div>
            {showRun && <div className="relative mt-5 border-t border-line pt-4">{settingsForm}</div>}
          </section>
        )
      )}
      {runErr && <p className="text-sm text-warn" role="alert">{runErr}</p>}
      {withheld && (
        <p className="rounded-xl bg-warn-bg px-4 py-3 text-sm text-warn" role="status">
          ⚠ {withheld.validation.message} Distributions from a run that failed validation are never shown or valued.
        </p>
      )}

      {/* financial impact */}
      {project && !blocked && run && (
        projectTechnology(project) === "Gas" ? (
          <GasFinancialPanel key={`${run.entry.key}|${project.id}`} result={run.entry.result} project={project}
            assumptions={assumptions} onAssumptionsChange={setAssumptions} />
        ) : (
          <FinancialImpactPanel key={`${run.entry.key}|${project.id}`} result={run.entry.result} project={project}
            assumptions={assumptions} onAssumptionsChange={setAssumptions} />
        )
      )}

      <WorkflowSteps steps={[
        { label: "Queue", state: "done", href: "/queue" },
        { label: "Project", state: "done", href: project?.source === "existing" ? `/projects?queue_id=${encodeURIComponent(project.project.queue_id)}` : "/projects" },
        { label: "Simulation", state: run ? "done" : "todo" },
        { label: "Cost", state: "current" },
      ]} />
    </div>
  );
}

"use client";

// Cost screen (route /cost; /waste-estimator redirects here): financial impact of COD delay.
// One project (?ids=A, ?queue_id=A or a saved My Projects entry) works as before. Ticket 25: two PJM projects
// (?ids=A,B from the Project screen) are shown side by side: a summary table (pricing zone, model COD vs your target
// COD, expected loss), then each project's own simulation and financial panel.
// Each project reuses a validated simulation from this browser session when one exists for exactly its inputs, model
// and simulation version (e.g. from the Project screen's Monte Carlo, which runs two projects in one batch);
// otherwise it runs the existing Simulation V1 here. The financial arithmetic is the existing local research
// prototype (FinancialImpactPanel -> /api/compare/financial: zonal pricing, operating cash-flow PV, expected loss;
// combined-cycle gas uses GasFinancialPanel, local research mode only); nothing here forecasts, and the simulation
// eligibility rules are unchanged.
import Link from "next/link";
import { ArrowRight } from "@/components/ArrowRight";
import { useCallback, useEffect, useState } from "react";
import { DEMO_ASSUMPTIONS } from "../compare/demoProjects";
import { TechIcon } from "../compare/CompareOverview";
import { FinancialImpactPanel, type FinResult } from "../compare/FinancialImpactPanel";
import { GasFinancialPanel } from "../compare/GasFinancialPanel";
import { OperationCard } from "../compare/OperationDistribution";
import { DEFAULT_ASSUMPTIONS, fmtUSD, preSimulationReason, projectTechnology, withPriceDefault, type FinancialAssumptions } from "../compare/financialModel";
import { quarterIndex, quarterLabel } from "../compare/format";
import { toPayload } from "../compare/projectModel";
import { PricingBadge, SourceTag, describe } from "../compare/ProjectSummary";
import { Wave } from "../compare/SimulationPanel";
import { putSimulation, reusableForProject, type Reusable } from "../compare/simulationCache";
import { useEngineMeta } from "../compare/useEngineMeta";
import { useProjectLibrary } from "../compare/useProjectLibrary";
import { WorkflowSteps } from "../compare/WorkflowSteps";
import type { EngineMeta, ProjectInput, SimulationMeta, SimulationResult } from "../compare/types";
import { ProjectFinder } from "../projects/ProjectFinder";
import { existingInput, idsFromUrl } from "../projects/ProjectScreen";
import type { ProjectTag } from "@/lib/queueOverview";

const ASSUMPTIONS_KEY = "pjm-waste-assumptions-v1"; // developer financial inputs per project id (not project data)
const DEMO_ASSUMPTIONS_KEY = "pjm-waste-assumptions-demo-financial-v1";
const LAST_PROJECT_KEY = "pjm-waste-last-project-v1"; // session only: which saved project was open last

// Ticket 25 (from the Ticket 23 long-horizon COD backtest).
const LONG_HORIZON_NOTE = "Model COD dates beyond 3 years are extrapolated from historical PJM timing; backtests show they tend to be early, so the delay loss shown is likely an underestimate.";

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

function blockedReason(project: ProjectInput, tags: Record<string, ProjectTag>) {
  const tag = project.source === "existing" ? tags[project.project.queue_id] : undefined;
  const noForecast = tag ? NO_FORECAST[tag.tag] ?? null : null;
  return { noForecast, blocked: noForecast ?? preSimulationReason(project) };
}

function sourceText(run: Reusable) {
  const src = run.entry.identity.source;
  if (src === "project") return "reused from the Project screen's Monte Carlo run";
  if (src === "pair") return "reused from the Project screen's Monte Carlo run for both projects";
  if (src === "compare") return `reused from an earlier Compare Projects run (${run.batch_size} projects; that page is no longer part of the demo)`;
  return "run here this session";
}

type SimSettings = { scenario: string; seed: string; n_paths: number; horizon_quarters: number };
const defaultSettings = (sm: SimulationMeta): SimSettings =>
  ({ scenario: sm.default_scenario, seed: String(sm.default_seed), n_paths: sm.default_paths, horizon_quarters: sm.max_horizon_quarters });

async function runSimulation(profiles: unknown[], s: SimSettings, meta: EngineMeta, source: "waste_estimator" | "pair") {
  const r = await fetch("/api/compare/simulate", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ profiles, scenario: s.scenario, seed: Number(s.seed), n_paths: s.n_paths, horizon_quarters: s.horizon_quarters }),
  });
  const d = await r.json();
  if (!d.ok) return { error: String(d.error) };
  const entry = putSimulation(sessionStorage, {
    profiles, scenario: s.scenario, seed: Number(s.seed), n_paths: s.n_paths, horizon_quarters: s.horizon_quarters,
    model_version: meta.model_version, simulation_version: meta.simulation!.version, source,
  }, d.result);
  return { result: d.result as SimulationResult, entry };
}

export type CostState = { run: Reusable | null; fin: FinResult | null };

/** Simulation + financial panel for one project. `refresh` re-reads the session cache (after a batch run). */
function CostProject({ project, meta, assumptions, setAssumptions, refresh, onState, compact }: {
  project: ProjectInput; meta: EngineMeta; assumptions: FinancialAssumptions; setAssumptions: (a: FinancialAssumptions) => void;
  refresh: number; onState?: (id: string, s: CostState) => void; compact?: boolean;
}) {
  const sm = meta.simulation;
  const profileJson = JSON.stringify(toPayload(project));

  // --- reusable simulations for exactly this project's inputs ---
  const [tick, setTick] = useState(0);
  const [reusable, setReusable] = useState<Reusable[]>([]);
  const [chosenKey, setChosenKey] = useState<string | null>(null);
  useEffect(() => {
    if (!sm) return;
    const list = reusableForProject(sessionStorage, JSON.parse(profileJson), meta.model_version, sm.version);
    /* eslint-disable react-hooks/set-state-in-effect -- read the session cache when the project or cache changes */
    setReusable(list);
    setChosenKey((k) => (list.some((r) => r.entry.key === k) ? k : list[0]?.entry.key ?? null));
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [profileJson, meta, sm, tick, refresh]);
  const run = reusable.find((r) => r.entry.key === chosenKey) ?? null;

  // --- run the existing simulation for this project alone ---
  const [settings, setSettings] = useState<SimSettings | null>(null);
  const s = settings ?? (sm ? defaultSettings(sm) : null);
  const [showRun, setShowRun] = useState(false);
  const [running, setRunning] = useState(false);
  const [runErr, setRunErr] = useState<string | null>(null);
  const [withheld, setWithheld] = useState<SimulationResult | null>(null);
  const seedOk = !!s && /^\d{1,18}$/.test(s.seed);

  async function simulate() {
    if (!s || !sm) return;
    setRunning(true);
    setRunErr(null);
    setWithheld(null);
    try {
      const out = await runSimulation([JSON.parse(profileJson)], s, meta, "waste_estimator");
      if ("error" in out) setRunErr(out.error ?? "Simulation failed");
      else {
        if (out.result.validation?.status !== "passed") setWithheld(out.result);
        else if (out.entry) {
          setChosenKey(out.entry.key);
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

  // --- report to the two-project summary ---
  const [fin, setFin] = useState<FinResult | null>(null);
  const onFin = useCallback((r: FinResult | null) => setFin(r), []);
  useEffect(() => { onState?.(project.id, { run, fin }); }, [project.id, run, fin, onState]);

  const sp = run?.project;
  const opT = sp?.operation_timing;
  const res = run?.entry.result;
  const chip = "inline-flex items-center rounded-full border border-line px-2.5 py-0.5 text-[11px] text-muted";
  const settingsForm = sm && s && (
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
    <>
      {run && res ? (
        <section aria-label={`Simulation ${project.label}`} className="rounded-2xl border border-accent-line bg-panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex gap-3.5">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent-bg text-accent" aria-hidden="true">✓</span>
              <div>
                <h3 className="text-[15px] font-semibold">COD distribution ready</h3>
                <p className="mt-0.5 text-sm text-muted" role="status">
                  Validated simulation for this project&apos;s current inputs · {sourceText(run)}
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
              <summary className="cursor-pointer text-sm font-medium">Simulated COD distribution <span className="font-normal text-muted">· from this simulation</span></summary>
              <OperationCard p={sp} res={res} referenceCod={assumptions.reference_cod_quarter.trim().toUpperCase() || null} compact />
            </details>
          )}
          <p className="mt-3 font-mono text-[10.5px] text-muted">
            {res.model_version} · {run.entry.identity.simulation_version} · simulation {res.simulation_id}
            {run.batch_size > 1 && " · each project's paths come from its own random stream, so they equal a solo run with the same settings"}
          </p>
        </section>
      ) : (
        <section aria-label={`Simulation ${project.label}`} className={`relative overflow-hidden rounded-2xl border border-accent-line bg-gradient-to-br from-accent-bg via-panel to-panel ${compact ? "p-5" : "p-6 md:p-8"}`}>
          <Wave />
          <div className="relative flex flex-wrap items-center justify-between gap-6">
            <div className="flex max-w-2xl gap-5">
              <span className="grid size-14 shrink-0 place-items-center rounded-full border border-accent-line bg-accent-bg text-accent" aria-hidden="true">
                <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 12 9 5 9-5M3 16l9 5 9-5" /></svg>
              </span>
              <div>
                <h3 className="text-2xl font-semibold tracking-tight">Simulate when this project could operate</h3>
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
                {running ? "Simulating…" : <>Run simulation <ArrowRight /></>}
              </button>
              <button type="button" onClick={() => setShowRun((v) => !v)} className="text-xs text-muted underline-offset-2 hover:underline">
                {showRun ? "Hide settings" : "Choose scenario, seed and paths first"}
              </button>
            </div>
          </div>
          {showRun && <div className="relative mt-5 border-t border-line pt-4">{settingsForm}</div>}
        </section>
      )}
      {runErr && <p className="text-sm text-warn" role="alert">{runErr}</p>}
      {withheld && (
        <p className="rounded-xl bg-warn-bg px-4 py-3 text-sm text-warn" role="status">
          ⚠ {withheld.validation.message} Distributions from a run that failed validation are never shown or valued.
        </p>
      )}

      {/* financial impact */}
      {run && (
        projectTechnology(project) === "Gas" ? (
          <GasFinancialPanel key={`${run.entry.key}|${project.id}`} result={run.entry.result} project={project}
            assumptions={assumptions} onAssumptionsChange={setAssumptions} />
        ) : (
          <FinancialImpactPanel key={`${run.entry.key}|${project.id}`} result={run.entry.result} project={project}
            assumptions={assumptions} onAssumptionsChange={setAssumptions} onResult={onFin} />
        )
      )}
    </>
  );
}

// --- two-project summary ---

function CompareSummary({ projects, states, assumptionsOf, meta }: {
  projects: ProjectInput[]; states: Record<string, CostState>; assumptionsOf: (p: ProjectInput) => FinancialAssumptions; meta: EngineMeta;
}) {
  const cols = projects.map((p) => {
    const st = states[p.id];
    const opT = st?.run?.project.operation_timing;
    const res = st?.run?.entry.result;
    const fin = st?.fin?.status === "ok" ? st.fin : null;
    const pv = fin?.pv_loss?.status === "calculated" ? fin.pv_loss : null;
    const target = assumptionsOf(p).reference_cod_quarter.trim().toUpperCase();
    const targetOk = /^\d{4}Q[1-4]$/.test(target);
    const gas = projectTechnology(p) === "Gas";
    return { p, opT, res, fin, pv, target: targetOk ? target : null, gas };
  });
  const noSim = <span className="text-muted">run the simulation below</span>;
  const noFin = (gas: boolean) => <span className="text-muted">{gas ? "see the gas panel below" : "calculate below"}</span>;
  const rows: { label: string; cell: (c: (typeof cols)[number]) => React.ReactNode }[] = [
    { label: "Project", cell: (c) => <span className="text-xs text-muted">{describe(c.p, meta)}</span> },
    { label: "Pricing zone", cell: (c) => <PricingBadge p={c.p} /> },
    { label: "Model-estimated COD (median of paths reaching COD)", cell: (c) => !c.res ? noSim : c.opT?.shown
      ? <><b className="tabular-nums">{quarterLabel(c.opT.p50)}</b> <span className="text-xs text-muted">80% {quarterLabel(c.opT.p10)} – {quarterLabel(c.opT.p90)}</span></>
      : <span className="text-muted">{c.opT && !c.opT.shown ? c.opT.reason ?? "not shown" : "—"}</span> },
    { label: "Your target COD", cell: (c) => c.target ? <b className="tabular-nums">{quarterLabel(c.target)}</b> : <span className="text-muted">set below</span> },
    { label: "Model COD vs target", cell: (c) => {
      if (!c.target || !c.opT?.shown) return <span className="text-muted">—</span>;
      const d = quarterIndex(c.opT.p50) - quarterIndex(c.target);
      return <b className={`tabular-nums ${d > 0 ? "text-[var(--loss)]" : ""}`}>{d === 0 ? "on target" : `${Math.abs(d)} quarters ${d > 0 ? "late" : "early"}`}</b>;
    } },
    { label: "Annual operating cash flow", cell: (c) => c.fin?.revenue?.status === "calculated" ? <span className="tabular-nums">{fmtUSD(c.fin.revenue.annual_operating_cash_flow)}</span> : noFin(c.gas) },
    { label: "Operating cash-flow PV at target COD", cell: (c) => c.pv ? <span className="tabular-nums">{fmtUSD(c.pv.pv_reference)}</span> : noFin(c.gas) },
    { label: "Expected loss if built", cell: (c) => c.pv
      ? <b className={`text-lg tabular-nums ${c.pv.mean < 0 ? "text-accent" : "text-[var(--loss)]"}`}>{fmtUSD(c.pv.mean)}</b> : noFin(c.gas) },
    { label: "Share of paths reaching COD", cell: (c) => !c.res ? noSim : c.opT?.shown
      ? <span className="tabular-nums">{((c.opT.event_count / c.res.n_paths) * 100).toFixed(1)}% within {c.res.horizon_quarters}q</span> : "—" },
    { label: "Each quarter of delay costs about", cell: (c) => c.pv ? <span className="tabular-nums">{fmtUSD(c.pv.loss_per_quarter_of_delay)}</span> : noFin(c.gas) },
  ];
  return (
    <section aria-labelledby="cost-compare-title" className="rounded-2xl border border-line bg-panel p-5">
      <h3 id="cost-compare-title" className="text-[15px] font-semibold">Side by side</h3>
      <p className="mt-0.5 text-xs text-muted">Each column uses that project&apos;s own simulation and financial assumptions below. Expected loss is over the paths that reach COD within the simulation horizon.</p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted">
            <tr className="border-b border-line">
              <th className="py-2 pr-4 font-medium" />
              {cols.map((c, i) => (
                <th key={c.p.id} className="py-2 pr-4 font-medium">
                  <span className="mr-2 inline-grid size-6 place-items-center rounded-full bg-accent-bg text-xs font-semibold text-accent">{i === 0 ? "A" : "B"}</span>
                  <a href={`#cost-${i === 0 ? "a" : "b"}`} className="text-base font-semibold text-foreground underline-offset-2 hover:underline">{c.p.label}</a>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} className="border-b border-line align-top">
                <th scope="row" className="w-64 py-2 pr-4 text-left text-xs font-normal text-muted">{r.label}</th>
                {cols.map((c) => <td key={c.p.id} className="py-2 pr-4">{r.cell(c)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function WasteEstimatorApp({ tags = {} }: { tags?: Record<string, ProjectTag> }) {
  const { meta, error: metaError } = useEngineMeta();
  const { ready, workspace, projects: saved } = useProjectLibrary();
  const sm = meta?.simulation;

  // --- project selection: ?ids=A or ?ids=A,B (Ticket 25) / ?queue_id=A from the Project screen (transient PJM records,
  // not saved), or ?project=<id> / the last one chosen this session / the first saved project from My Projects ---
  const [projectId, setProjectId] = useState<string | null>(null);
  const [queueId, setQueueId] = useState<string | null>(null);
  const [pairIds, setPairIds] = useState<string[] | null>(null);
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const ids = idsFromUrl(window.location.search);
    const qid = ids[0] ?? null;
    const linked = qid ? `pjm:${qid}` : sp.get("project");
    if (linked) sessionStorage.setItem(LAST_PROJECT_KEY, linked);
    /* eslint-disable react-hooks/set-state-in-effect -- read the deep-link once after mount */
    setPairIds(ids.length === 2 ? ids : null);
    setQueueId(qid ?? sessionStorage.getItem(LAST_PROJECT_KEY)?.replace(/^pjm:/, "") ?? null);
    setProjectId(linked ?? sessionStorage.getItem(LAST_PROJECT_KEY));
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);
  const pjmRecord = queueId && meta ? meta.existing_projects.items.find((e) => e.queue_id === queueId) : undefined;
  const transient: ProjectInput | null = pjmRecord ? existingInput(pjmRecord) : null;
  const projects = transient ? [transient, ...saved.filter((p) => p.id !== transient.id)] : saved;
  const project = projects.find((p) => p.id === projectId) ?? projects[0] ?? null;
  const pair = pairIds && meta
    ? pairIds.map((q) => meta.existing_projects.items.find((e) => e.queue_id === q)).filter((e) => !!e).map((e) => existingInput(e!))
    : null;
  const compareMode = !!pair && pair.length === 2;

  // --- PJM price copy present on this machine? If not, default to "my own price" (Ticket 20) ---
  const [pjmPrices, setPjmPrices] = useState<boolean | null>(null);
  useEffect(() => {
    fetch("/api/compare/financial").then((r) => r.json()).then((d) => setPjmPrices(d.pjm_prices_available !== false)).catch(() => setPjmPrices(true));
  }, []);

  function setUrl(ids: string[] | null, savedId?: string) {
    const u = new URL(window.location.href);
    u.searchParams.delete("queue_id");
    u.searchParams.delete("project");
    u.searchParams.delete("ids");
    if (ids?.length) u.searchParams.set("ids", ids.join(","));
    if (savedId) u.searchParams.set("project", savedId);
    window.history.replaceState(null, "", u);
  }
  function pickPjm(e: { queue_id: string }) {
    const id = `pjm:${e.queue_id}`;
    setPairIds(null);
    setQueueId(e.queue_id);
    setProjectId(id);
    sessionStorage.setItem(LAST_PROJECT_KEY, id);
    setUrl([e.queue_id]);
  }
  function choose(id: string) {
    setProjectId(id);
    sessionStorage.setItem(LAST_PROJECT_KEY, id);
    if (id.startsWith("pjm:")) setUrl([id.slice(4)]);
    else setUrl(null, id);
  }

  // --- developer assumptions, kept per project id ---
  const aKey = workspace?.demo ? DEMO_ASSUMPTIONS_KEY : ASSUMPTIONS_KEY;
  const [byId, setById] = useState<Record<string, FinancialAssumptions>>({});
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restore saved inputs once the workspace is known
    if (workspace) setById(loadAssumptions(aKey));
  }, [workspace, aKey]);
  function assumptionsOf(p: ProjectInput): FinancialAssumptions {
    const base = (byId[p.id] ? withPriceDefault(byId[p.id]) : undefined) ?? (workspace?.demo ? DEMO_ASSUMPTIONS[p.label] : undefined) ?? DEFAULT_ASSUMPTIONS;
    // no local PJM price copy: own price is the default unless the developer explicitly picked the PJM price
    return pjmPrices === false && base.price_basis === "historical_zonal_da" && !base.price_basis_set ? { ...base, price_basis: "user_entered" as const } : base;
  }
  const setAssumptionsFor = (p: ProjectInput) => (a: FinancialAssumptions) => {
    setById((prev) => {
      const next = { ...prev, [p.id]: a };
      try { localStorage.setItem(aKey, JSON.stringify(next)); } catch { /* ignore */ }
      return next;
    });
  };

  // --- two projects: shared batch simulation and per-project summary state ---
  const [refresh, setRefresh] = useState(0);
  const [states, setStates] = useState<Record<string, CostState>>({});
  const reportState = useCallback((id: string, s: CostState) =>
    setStates((prev) => (prev[id]?.run === s.run && prev[id]?.fin === s.fin ? prev : { ...prev, [id]: s })), []);
  const [bothRunning, setBothRunning] = useState(false);
  const [bothErr, setBothErr] = useState<string | null>(null);
  async function simulateBoth(ps: ProjectInput[]) {
    if (!meta || !sm) return;
    setBothRunning(true);
    setBothErr(null);
    try {
      // run here (one batch); "pair" is reserved for the Project screen's two-project Monte Carlo
      const out = await runSimulation(ps.map((p) => toPayload(p)), defaultSettings(sm), meta, "waste_estimator");
      if ("error" in out) setBothErr(out.error ?? "Simulation failed");
      else if (out.result.validation?.status !== "passed") setBothErr(out.result.validation.message);
      setRefresh((t) => t + 1);
    } catch (e) {
      setBothErr(String(e));
    } finally {
      setBothRunning(false);
    }
  }

  if (metaError) return <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">The forecasting engine is not available: {metaError}</p>;
  if (!ready || !meta) return <p className="text-sm text-muted">Loading…</p>;

  // ===== two projects side by side =====
  if (compareMode && pair) {
    const live = pair.filter((p) => !blockedReason(p, tags).blocked);
    const missingRun = live.some((p) => !states[p.id]?.run);
    const anyRun = pair.some((p) => states[p.id]?.run);
    const [pa, pb] = pair;
    return (
      <div className="grid gap-5">
        <section aria-label="Projects" className="relative overflow-hidden rounded-2xl border border-line bg-panel p-5">
          <span className="absolute inset-x-0 top-0 h-0.5 bg-accent" aria-hidden="true" />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted">Comparing the cost of delay for <b className="text-foreground">{pa.label}</b> and <b className="text-foreground">{pb.label}</b>.</p>
            <Link href={`/projects?ids=${pair.map((p) => encodeURIComponent(p.label)).join(",")}`} className="text-xs text-muted underline-offset-2 hover:text-foreground hover:underline">Back to the comparison</Link>
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {pair.map((p, i) => {
              const { noForecast, blocked } = blockedReason(p, tags);
              const other = pair[1 - i];
              return (
                <div key={p.id} className="rounded-xl border border-line p-4">
                  <div className="flex items-start gap-3">
                    <span className="grid size-7 shrink-0 place-items-center rounded-full bg-accent-bg text-sm font-semibold text-accent" aria-hidden="true">{i === 0 ? "A" : "B"}</span>
                    <span className="mt-0.5 text-accent"><TechIcon tech={projectTechnology(p)} /></span>
                    <div className="min-w-0 flex-1">
                      <p className="text-lg font-semibold">{p.label}</p>
                      <p className="text-xs text-muted"><SourceTag p={p} meta={meta} />{describe(p, meta)}</p>
                      <div className="mt-1"><PricingBadge p={p} /></div>
                    </div>
                    <button type="button" onClick={() => pickPjm({ queue_id: other.label })} aria-label={`Remove ${p.label}`}
                      className="rounded-lg border border-line px-2.5 py-1 text-xs text-muted hover:bg-surface hover:text-foreground">Remove ×</button>
                  </div>
                  {blocked && <p className={`mt-3 rounded-lg border px-3 py-2 ${noForecast ? "border-line bg-surface text-sm font-medium" : "border-line text-xs text-muted"}`} role="status">{blocked}</p>}
                </div>
              );
            })}
          </div>
          {live.length > 0 && missingRun && (
            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
              <button type="button" disabled={bothRunning} onClick={() => simulateBoth(live)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-background disabled:opacity-40">
                {bothRunning ? "Simulating…" : <>{live.length === 2 ? "Run the simulation for both" : `Run the simulation for ${live[0].label}`} <ArrowRight /></>}
              </button>
              <span className="text-xs text-muted">{sm ? `${sm.default_paths.toLocaleString("en-US")} paths · ${sm.max_horizon_quarters} quarters · default scenario · one batch; each project keeps its own random stream` : ""}</span>
              {bothErr && <span className="text-sm text-warn" role="alert">{bothErr}</span>}
            </div>
          )}
          {live.length === 2 && (
            <div className="mt-3 flex flex-wrap gap-3 text-xs">
              <button type="button" className="text-muted underline-offset-2 hover:text-foreground hover:underline"
                onClick={() => setAssumptionsFor(pb)({ ...assumptionsOf(pa) })}>Copy {pa.label}&apos;s financial assumptions to {pb.label}</button>
            </div>
          )}
        </section>

        <CompareSummary projects={pair} states={states} assumptionsOf={assumptionsOf} meta={meta} />

        {pair.map((p, i) => {
          const { blocked } = blockedReason(p, tags);
          if (blocked) return null;
          return (
            <section key={p.id} id={`cost-${i === 0 ? "a" : "b"}`} aria-label={`Cost of delay ${p.label}`} className="grid scroll-mt-4 gap-4 border-t border-line pt-5">
              <h3 className="flex items-center gap-2 text-xl font-semibold">
                <span className="grid size-7 place-items-center rounded-full bg-accent-bg text-sm font-semibold text-accent" aria-hidden="true">{i === 0 ? "A" : "B"}</span>
                {p.label}
              </h3>
              <CostProject project={p} meta={meta} assumptions={assumptionsOf(p)} setAssumptions={setAssumptionsFor(p)} refresh={refresh}
                onState={reportState} compact />
            </section>
          );
        })}

        {anyRun && <p className="rounded-xl border border-line bg-surface px-4 py-3 text-sm text-muted" role="note">{LONG_HORIZON_NOTE}</p>}

        <WorkflowSteps steps={[
          { label: "Queue", state: "done", href: "/queue" },
          { label: "Project", state: "done", href: `/projects?ids=${pair.map((p) => encodeURIComponent(p.label)).join(",")}` },
          { label: "Simulation", state: anyRun ? "done" : "todo" },
          { label: "Cost", state: "current" },
        ]} />
      </div>
    );
  }

  // ===== one project (unchanged layout) =====
  if (!projects.length) {
    return (
      <div className="grid gap-3 rounded-2xl border border-dashed border-line bg-panel px-5 py-8">
        <p className="text-sm text-muted">
          Pick a PJM project, or open one on the <Link href="/projects" className="text-accent underline">Project screen</Link> and use &ldquo;Estimate
          cost&rdquo;.
        </p>
        <ProjectFinder meta={meta} tags={tags} onPick={pickPjm} />
      </div>
    );
  }

  const { noForecast, blocked } = project ? blockedReason(project, tags) : { noForecast: null, blocked: null };
  const singleRun = project ? states[project.id]?.run : null;

  return (
    <div className="grid gap-5">
      {workspace?.demo && (
        <p className="rounded-xl border border-dashed border-scen/60 bg-scen-bg px-4 py-2.5 text-sm text-scen" role="note">
          <b>Demonstration set:</b> hypothetical projects and illustrative assumptions, not real PJM projects or prices. Your own saved projects are
          untouched; open <a className="underline" href="/cost">/cost</a> to return to them.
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
                <Link href={`/projects?ids=${encodeURIComponent(project.project.queue_id)}`} className="text-xs text-muted underline-offset-2 hover:text-foreground hover:underline">Back to the project</Link>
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

      {project && !blocked && (
        <CostProject key={project.id} project={project} meta={meta} assumptions={assumptionsOf(project)} setAssumptions={setAssumptionsFor(project)}
          refresh={refresh} onState={reportState} />
      )}

      {project && !blocked && singleRun && <p className="rounded-xl border border-line bg-surface px-4 py-3 text-sm text-muted" role="note">{LONG_HORIZON_NOTE}</p>}

      <WorkflowSteps steps={[
        { label: "Queue", state: "done", href: "/queue" },
        { label: "Project", state: "done", href: project?.source === "existing" ? `/projects?ids=${encodeURIComponent(project.project.queue_id)}` : "/projects" },
        { label: "Simulation", state: singleRun ? "done" : "todo" },
        { label: "Cost", state: "current" },
      ]} />
    </div>
  );
}

"use client";

import Link from "next/link";
import { ArrowRight } from "@/components/ArrowRight";
import { useEffect, useState } from "react";
import { quarterIndex, quarterLabel } from "./format";
import { OutcomeBars, type OutcomeRow } from "@/components/outcomes/OutcomeBars";
import { MilestoneExplorer } from "./MilestoneExplorer";
import { iaBandAvailable, simulatedOutcomeRows } from "./modelDisplay";
import { codEligible, OperationResults } from "./OperationDistribution";
import { latestForProfiles, putSimulation } from "./simulationCache";
import type { SimTiming, SimulatedProject, SimulationMeta, SimulationMode, SimulationResult } from "./types";

// Simulation V1: reproducible quarter-by-quarter paths from the same fitted model as the deterministic comparison.
// Display only. Ranking stays with the deterministic pairwise statuses above; nothing here declares a winner.

const MODE_BAR: Record<SimulationMode, string> = {
  forecast_paths: "bg-model",
  scenario_paths: "bg-scen",
  historical_analog_paths: "bg-bench",
};
const FALLBACK_META: SimulationMeta = {
  version: "pjm_sim_v1", default_scenario: "pjm.long_run@v1", default_seed: 12345, default_paths: 10000,
  path_presets: [1000, 5000, 10000, 50000], max_horizon_quarters: 12, horizon_options: [4, 8, 12],
  scenarios: [
    { scenario_id: "pjm.long_run@v1", display_name: "Long-run processing", environment: "long_run", description: "" },
    { scenario_id: "pjm.recent_processing@v1", display_name: "Recent processing", environment: "recent_processing", description: "" },
    { scenario_id: "pjm.baseline_2015_19@v1", display_name: "2015-19 environment", environment: "baseline_2015_19", description: "" },
  ],
};
const pct = (x: number) => `${(x * 100).toFixed(1)}%`; // per-quarter shares only; cumulative P(IA) uses the engine's capped display
type Shown = Extract<SimTiming, { shown: true }>;

function Histograms({ projects, n }: { projects: SimulatedProject[]; n: number }) {
  const rows = projects.filter((p) => p.simulated && p.ia_timing?.shown) as (SimulatedProject & { ia_timing: Shown })[];
  const [hover, setHover] = useState<{ label: string; q: string; share: number; count: number } | null>(null);
  if (!rows.length) return <p className="text-sm text-muted">No project has simulated IA timing to show (IA already signed, not simulated, or under 5% within the horizon).</p>;
  const all = rows.flatMap((r) => r.ia_timing.histogram.map((h) => quarterIndex(h.quarter)));
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo + 1;
  const ymax = Math.max(...rows.flatMap((r) => r.ia_timing.histogram.map((h) => h.share)), 1e-9);
  const qs = Array.from({ length: span }, (_, i) => lo + i);
  const lab = (i: number) => `${Math.floor(i / 4)} Q${(i % 4) + 1}`;
  return (
    <div className="grid gap-3">
      {rows.map((r) => {
        const byQ = new Map(r.ia_timing.histogram.map((h) => [quarterIndex(h.quarter), h]));
        const [p10, p50, p90] = [r.ia_timing.p10, r.ia_timing.p50, r.ia_timing.p90].map(quarterIndex);
        const mode = r.simulation_mode as SimulationMode;
        return (
          <div key={r.label} className="grid grid-cols-[10rem_minmax(0,1fr)] items-end gap-3">
            <div className="pb-5">
              <p className="truncate text-sm font-medium">{r.label}</p>
              <p className="text-[11px] text-muted">{r.ia_timing.event_count.toLocaleString("en-US")} of {n.toLocaleString("en-US")} paths reach IA</p>
            </div>
            <div>
              <div className="flex h-20 items-end gap-[2px] border-b border-line" role="img"
                aria-label={`${r.label}: simulated IA quarter distribution, 80% of IA paths between ${r.ia_timing.p10} and ${r.ia_timing.p90}, median ${r.ia_timing.p50}`}>
                {qs.map((qi) => {
                  const h = byQ.get(qi);
                  const inRange = qi >= p10 && qi <= p90;
                  return (
                    <div key={qi} className="relative flex h-full flex-1 items-end"
                      onMouseEnter={() => h && setHover({ label: r.label, q: h.quarter, share: h.share, count: h.count })}
                      onMouseLeave={() => setHover(null)}>
                      {h && h.count > 0 && (
                        <span className={`block w-full rounded-t-[4px] ${MODE_BAR[mode]} ${inRange ? "" : "opacity-40"} ${hover?.label === r.label && hover.q === h.quarter ? "outline-2 outline-foreground" : ""}`}
                          style={{ height: `${Math.max((h.share / ymax) * 100, 2)}%` }} />
                      )}
                      {qi === p50 && <span className="absolute -bottom-[7px] left-1/2 size-2 -translate-x-1/2 rotate-45 bg-foreground" title="median" />}
                    </div>
                  );
                })}
              </div>
              <p className="mt-1.5 h-4 text-[11px] text-muted">
                {hover?.label === r.label
                  ? <><b className="text-foreground">{quarterLabel(hover.q)}</b>: {pct(hover.share)} of all paths sign the IA in this quarter ({hover.count.toLocaleString("en-US")} paths)</>
                  : <>80% of IA paths {quarterLabel(r.ia_timing.p10)} – {quarterLabel(r.ia_timing.p90)} (solid bars) · median {quarterLabel(r.ia_timing.p50)} (◆)</>}
              </p>
            </div>
          </div>
        );
      })}
      <div className="grid grid-cols-[10rem_minmax(0,1fr)] gap-3">
        <span className="text-[11px] text-muted">Bar height: share of all paths, same scale for every project</span>
        <div className="flex gap-[2px]">
          {qs.map((qi) => (
            <span key={qi} className="flex-1 text-center font-mono text-[10px] text-muted">{(qi % 4 === 0 || span <= 8) ? lab(qi) : ""}</span>
          ))}
        </div>
      </div>
    </div>
  );
}

// v2 / v2dp: simulated cumulative outcome shares (withdraw before IA / after IA / COD / still waiting), all paths.
function SimulatedOutcomes({ projects, H }: { projects: SimulatedProject[]; H: number }) {
  const rows = projects.filter((p) => p.simulated && p.outcomes);
  if (!rows.length) return null;
  return (
    <div className="grid gap-5">
      {rows.map((p, j) => {
        const data: OutcomeRow[] = simulatedOutcomeRows(p.outcomes!, H).map((h) => ({
          label: `${h!.quarter_index / 4} yr`, sublabel: `by ${quarterLabel(h!.quarter)}`,
          values: { withdraw_pre_ia: h!.withdraw_pre_ia, withdraw_post_ia: h!.withdraw_post_ia, cod: h!.cod, still_waiting: h!.still_waiting },
        }));
        return (
          <div key={p.label}>
            <p className="mb-2 text-sm font-medium">{p.label}</p>
            <OutcomeBars rows={data} kind="pct" total={1} legend={j === 0} />
          </div>
        );
      })}
    </div>
  );
}

// Monte Carlo entry card: the visual transition from the deterministic comparison into simulation.
export function Wave() {
  // decorative dotted wave (pure SVG, no data)
  const dots: { x: number; y: number; o: number }[] = [];
  for (let row = 0; row < 9; row++) {
    for (let col = 0; col < 46; col++) {
      const x = col * 9;
      const y = 70 + Math.sin(col / 6 + row / 2.2) * (18 + row * 3) - row * 6 + Math.cos(col / 11) * 10;
      dots.push({ x, y, o: 0.12 + (row / 9) * 0.35 * (0.4 + 0.6 * Math.sin((col / 46) * Math.PI)) });
    }
  }
  return (
    <svg viewBox="0 0 420 140" className="pointer-events-none absolute top-0 right-0 hidden h-full w-[55%] md:block" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
      {dots.map((d, i) => <circle key={i} cx={d.x} cy={d.y} r="1.1" fill="var(--accent)" opacity={d.o} />)}
    </svg>
  );
}

export function SimulationPanel({ payload, meta, modelVersion, stale, wasteHref, onResult, onRefresh, variant = "compare" }: {
  payload: string; meta?: SimulationMeta; modelVersion?: string; stale: boolean; wasteHref?: string;
  /** "project" (Ticket 20 Project screen): one project, no comparison wording, whole-number P(IA) without the 40%+ cap. */
  variant?: "compare" | "project" | "pair";
  onResult?: (validated: boolean) => void;
  /** Re-run the deterministic comparison for the current projects (Compare owns it); shown when this panel is stale. */
  onRefresh?: () => void;
}) {
  const m = meta ?? FALLBACK_META;
  const [open, setOpen] = useState(false);
  const [scenario, setScenario] = useState(m.default_scenario);
  const [seed, setSeed] = useState(String(m.default_seed));
  const [paths, setPaths] = useState(m.default_paths);
  const [horizon, setHorizon] = useState(m.max_horizon_quarters);
  const [res, setRes] = useState<SimulationResult | null>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [ms, setMs] = useState<number | null>(null);
  const [restored, setRestored] = useState(false);

  // Returning to Compare: reopen the most recent run cached in this session for exactly these profiles, model and
  // simulation version, with its own settings. Nothing is re-simulated.
  useEffect(() => {
    if (!modelVersion || !meta) return;
    const e = latestForProfiles(sessionStorage, JSON.parse(payload), modelVersion, meta.version);
    if (!e) return;
    /* eslint-disable react-hooks/set-state-in-effect -- one-time restore from the session cache */
    setRes(e.result);
    setScenario(e.identity.scenario);
    setSeed(String(e.identity.seed));
    setPaths(e.identity.n_paths);
    setHorizon(e.identity.horizon_quarters);
    setOpen(true);
    setRestored(true);
    onResult?.(e.result.validation?.status === "passed");
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [payload, modelVersion, meta]); // eslint-disable-line react-hooks/exhaustive-deps -- onResult is a notification only

  async function run() {
    setRunning(true);
    setErr(null);
    const t0 = performance.now();
    try {
      const r = await fetch("/api/compare/simulate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profiles: JSON.parse(payload), scenario, seed: Number(seed), n_paths: paths, horizon_quarters: horizon }),
      });
      const d = await r.json();
      if (d.ok) {
        setRes(d.result);
        setRestored(false);
        onResult?.(d.result.validation?.status === "passed");
        // cache for reuse by the Waste Estimator (identity: profiles, scenario, seed, paths, horizon, versions)
        if (modelVersion && meta) {
          putSimulation(sessionStorage, {
            profiles: JSON.parse(payload), scenario, seed: Number(seed), n_paths: paths, horizon_quarters: horizon,
            model_version: modelVersion, simulation_version: meta.version, source: variant,
          }, d.result);
        }
      } else setErr(d.error);
      setMs(performance.now() - t0);
    } catch (e) {
      setErr(String(e));
    } finally {
      setRunning(false);
    }
  }

  if (!open) {
    const n = (JSON.parse(payload) as unknown[]).length;
    return (
      <section className="relative overflow-hidden rounded-2xl border border-accent-line bg-gradient-to-br from-accent-bg via-panel to-panel p-6 md:p-8" aria-labelledby="mc-cta-title">
        <Wave />
        <div className="relative flex flex-wrap items-center justify-between gap-6">
          <div className="flex max-w-2xl gap-5">
            <span className="grid size-14 shrink-0 place-items-center rounded-full border border-accent-line bg-accent-bg text-accent" aria-hidden="true">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 12 9 5 9-5M3 16l9 5 9-5" /></svg>
            </span>
            <div>
              <h3 id="mc-cta-title" className="text-2xl font-semibold tracking-tight">Explore possible timelines</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-muted">
                {variant === "project"
                  ? <>Run a Monte Carlo simulation of how this project could move through interconnection milestones over the next {m.max_horizon_quarters} quarters,
                    drawn from the same model as the outlook above.</>
                  : <>Run a Monte Carlo simulation of how these projects could move through interconnection milestones over the next {m.max_horizon_quarters} quarters,
                    drawn from the same fitted model as the comparison above.</>}
              </p>
              <span className="mt-4 inline-flex items-center gap-2 rounded-full border border-line bg-background/40 px-3 py-1 text-xs text-muted">
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M3 13V8M8 13V3M13 13V6" /></svg>
                {n} project{n === 1 ? "" : "s"} · {m.default_paths.toLocaleString("en-US")} paths · {m.scenarios.find((x) => x.scenario_id === m.default_scenario)?.display_name ?? "default scenario"}
              </span>
            </div>
          </div>
          <div className="grid justify-items-end gap-2">
            <button type="button" disabled={stale || running} onClick={() => { setOpen(true); run(); }}
              className="inline-flex items-center gap-2 rounded-xl bg-accent px-6 py-3 text-sm font-semibold text-background shadow-sm transition hover:brightness-110 disabled:opacity-40">
              Run simulation <ArrowRight />
            </button>
            <button type="button" disabled={stale} onClick={() => setOpen(true)} className="text-xs text-muted underline-offset-2 hover:underline disabled:opacity-40">
              Choose scenario, seed and paths first
            </button>
            {stale && (
              <span className="text-xs text-warn">
                Projects changed since the comparison.{" "}
                {onRefresh && <button type="button" className="font-semibold underline" onClick={onRefresh}>Update comparison</button>}
              </span>
            )}
          </div>
        </div>
      </section>
    );
  }

  const seedOk = /^\d{1,18}$/.test(seed);
  const passed = res?.validation.status === "passed";
  const notSim = res?.projects.filter((p) => !p.simulated) ?? [];
  const sim = res?.projects.filter((p) => p.simulated) ?? [];
  return (
    <section className="w-full rounded-2xl border border-accent-line bg-panel p-5" aria-label="Simulation">
      {stale && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warn/40 bg-warn-bg px-4 py-2.5 text-sm text-warn" role="status">
          <span>
            <b>Out of date:</b> these paths were simulated for the previous project inputs. Update the comparison, then run the simulation again
            for the current inputs.
          </span>
          {onRefresh && (
            <button type="button" onClick={onRefresh} className="rounded-lg border border-warn/50 px-3 py-1 text-xs font-semibold hover:bg-warn/10">Update comparison</button>
          )}
        </div>
      )}
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold">Simulation <span className="font-normal text-muted">· distribution of plausible quarter-by-quarter paths</span></h3>
        <button type="button" className="text-xs text-muted underline" onClick={() => setOpen(false)}>Hide</button>
      </div>
      <p className="mt-1 max-w-3xl text-xs text-muted">
        {variant === "project"
          ? <>Paths are drawn from the same quarterly probabilities as the outlook above, so they add timing detail, not new predictive skill.</>
          : <>Paths are drawn from the same fitted quarterly transition probabilities as the comparison above, so they add timing detail, not new
            predictive skill. Coefficients are fixed (path randomness only);{" "}
            {iaBandAvailable(modelVersion) ? "the IA-date data-sensitivity range stays with the deterministic bands." : `an IA-date sensitivity range is not available for ${modelVersion}.`}
            {" "}Pairwise statuses above are unchanged by simulation.</>}
      </p>

      <div className="mt-3 flex flex-wrap items-end gap-3 text-sm">
        <label className="grid gap-1">
          <span className="text-xs text-muted">Scenario</span>
          <select className="rounded-md border border-line bg-background px-2 py-1.5" value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {m.scenarios.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.display_name}{s.scenario_id === m.default_scenario ? " (default)" : ""}</option>)}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-muted">Seed</span>
          <input className={`w-28 rounded-md border bg-background px-2 py-1.5 font-mono ${seedOk ? "border-line" : "border-warn"}`} value={seed}
            inputMode="numeric" onChange={(e) => setSeed(e.target.value.trim())} aria-invalid={!seedOk} />
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-muted">Paths</span>
          <select className="rounded-md border border-line bg-background px-2 py-1.5" value={paths} onChange={(e) => setPaths(Number(e.target.value))}>
            {m.path_presets.map((p) => <option key={p} value={p}>{p.toLocaleString("en-US")}</option>)}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-muted">Horizon</span>
          <select className="rounded-md border border-line bg-background px-2 py-1.5" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
            {m.horizon_options.map((h) => <option key={h} value={h}>{h} quarters{h === m.max_horizon_quarters ? " (max)" : ""}</option>)}
          </select>
        </label>
        <button type="button" onClick={run} disabled={running || stale || !seedOk}
          className="rounded-md bg-accent px-4 py-1.5 text-sm font-semibold text-background disabled:opacity-40">
          {running ? "Simulating…" : res ? "Re-run simulation" : "Run simulation"}
        </button>
        {err && <span className="text-sm text-warn" role="alert">{err}</span>}
      </div>

      {res && stale && <p className="sr-only">The results below are out of date.</p>}
      {res && (
        <div className={`mt-5 transition-opacity ${stale ? "pointer-events-none opacity-40" : ""}`} aria-hidden={stale || undefined}>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md border border-foreground px-2 py-1 text-sm font-semibold">Scenario: {res.scenario.display_name}</span>
            <span className="font-mono text-[11px] text-muted">{res.scenario.scenario_id} · {res.n_paths.toLocaleString("en-US")} paths · {res.horizon_quarters} quarters · seed {res.seed}</span>
            {restored && <span className="text-[11px] text-muted">· restored from this session (same projects, settings and model)</span>}
          </div>
          <p className={`mt-2 rounded-md px-3 py-2 text-sm ${passed ? "bg-ok-bg text-ok" : "bg-warn-bg text-warn"}`} role="status">
            {passed ? "✓ " : "⚠ "}{res.validation.message}
            {passed && <span className="text-xs"> (every simulated probability within {res.validation.tolerance_mc_se} Monte Carlo standard errors of the deterministic engine)</span>}
          </p>

          {!passed && res.validation.failures.length > 0 && (
            <ul className="mt-2 text-xs text-muted">{res.validation.failures.map((f) => <li key={f}>{f}</li>)}</ul>
          )}

          {passed && (
            <>
              <div className="mt-4"><MilestoneExplorer res={res} /></div>

              {notSim.length > 0 && (
                <p className="mt-2 text-xs text-muted">Not simulated: {notSim.map((p) => `${p.label} (${p.copy})`).join("; ")}</p>
              )}

              <details className="group mt-5 rounded-xl border border-line">
                <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-2.5 text-sm font-medium [&::-webkit-details-marker]:hidden">
                  <span className="text-muted transition group-open:rotate-90" aria-hidden="true">›</span>
                  Detailed analysis <span className="font-normal text-muted">· quarterly IA and COD distributions{sim.some((p) => p.outcomes) ? ", withdrawals" : ""}</span>
                </summary>
                <div className="border-t border-line px-4 pb-4">
              <h4 className="mt-4 text-sm font-semibold">When simulated paths sign the IA</h4>
              <p className="mb-3 text-xs text-muted">Share of all paths whose IA falls in each quarter, on one calendar axis. For planned projects the paths start at the expected queue-entry quarter.</p>
              <Histograms projects={sim} n={res.n_paths} />

              {codEligible(res).length > 0 && (
                <>
                  <h4 className="mt-6 text-sm font-semibold">When simulated paths reach commercial operation (COD)</h4>
                  <p className="mb-2.5 text-xs text-muted">
                    COD probabilities, not IA probabilities. Bands describe all paths; the median and 80% range describe only paths reaching COD within
                    {" "}{res.horizon_quarters} quarters. Projects without eligible COD timing are not listed.
                  </p>
                  <OperationResults res={res} />
                </>
              )}

              {sim.some((p) => p.outcomes) && (
                <>
                  <h4 className="mt-6 text-sm font-semibold">All simulated outcomes, including withdrawals</h4>
                  <p className="mb-2.5 text-xs text-muted">
                    Share of all {res.n_paths.toLocaleString("en-US")} paths that have withdrawn before IA, withdrawn after IA, reached COD, or are still
                    waiting at each horizon ({res.model_version}; simulated, cumulative). Withdrawn and unresolved paths are never counted as completed projects.
                  </p>
                  <SimulatedOutcomes projects={sim} H={res.horizon_quarters} />
                </>
              )}

                </div>
              </details>

              {wasteHref && (
                <p className="mt-6 rounded-lg border border-line px-3 py-2.5 text-sm">
                  <b>Financial impact of COD delay</b> is in the{" "}
                  <Link href={wasteHref} className="text-model underline">{variant === "compare" ? "Waste Estimator" : "Cost screen"}</Link>. This simulation is reused there for
                  {variant === "project" ? " this project" : variant === "pair" ? " both projects" : " any of these projects"} (same scenario, seed, paths and horizon), so it does not need to run again.
                </p>
              )}
            </>
          )}

          <details className="mt-4 text-xs">
            <summary className="cursor-pointer font-medium">Validation and provenance</summary>
            <div className="mt-2 grid gap-2 text-muted">
              {res.projects.filter((p) => p.parity).map((p) => (
                <p key={p.label}>
                  <b className="text-foreground">{p.label}:</b> parity {p.parity!.status} ·{" "}
                  {Object.entries(p.parity!.metrics).map(([k, v]) => `${k} ${v.diff_in_se.toFixed(2)} SE`).join(" · ")}
                </p>
              ))}
              <p>Scenario assumptions: {res.scenario.assumptions.join("; ")}.</p>
              {res.suppressed.length > 0
                ? <p>Never shown: {res.suppressed.join(", ")}.</p>
                : <p>Nothing suppressed by {res.model_version}: withdrawal and horizons up to {res.horizon_quarters} quarters are native outputs of this model.</p>}
              <p className="font-mono text-[10.5px]">
                {res.simulation_version} · {res.model_version} · simulation {res.simulation_id} · output {res.output_sha256.slice(0, 12)}
                {sim[0]?.provenance && ` · ${sim[0].provenance.bit_generator} · numpy ${sim[0].provenance.numpy_version}`}
                {ms != null && ` · ${Math.round(ms)} ms round trip`}
              </p>
            </div>
          </details>
        </div>
      )}
    </section>
  );
}

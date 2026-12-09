"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { quarterLabel, STAGE_LABEL } from "./format";
import { axisTicks, iaCapApplies, iaPct, isV1, pathOutcomes, pathTableOk, sampleOutcomes, validatedHorizon, countsByQuarter, type PathOutcome } from "./modelDisplay";
import { sampleEvents } from "./pathSample";
import type { SimulatedProject, SimulationResult } from "./types";

// Animated mixed-stage Monte Carlo explorer (display only; no new modeling).
//
// Data: each project's NEXT milestone histogram from the validated Simulation V1 result (IA for projects in studies or
// planned, COD for IA-signed projects). Histograms cover ALL simulated paths, so every statistic shown here uses the full
// sample. Lines: LINES_PER_PROJECT paths taken at evenly spaced ranks of the full sample ordered by event quarter (rank
// 0.5/L, 1.5/L, ... of N; paths without the milestone sort last). This is a reproducible systematic sample of the actual
// recorded event quarters, not generated outcomes. Vertical position is decorative only: a line moves into the milestone
// zone in the quarter its path records the milestone; height carries no probability, value or model state.
// Guardrails: a milestone is animated only where the engine shows its timing (ia_timing / operation_timing shown);
// the IA share uses the v1 display cap only for pjm_beta_v1 (native values for v2 / v2dp); COD shares are exact
// simulated path frequencies, shown next to the engine's validated probability bands.
//
// v2 / v2dp: the engine also returns the exact path table (exit type, exit quarter, IA quarter per group of identical
// paths). Lines are then drawn from that table with the same systematic ranks, so the milestone quarters are unchanged,
// and the paths that do not reach the milestone are split into withdrawals (they fall in their withdrawal quarter)
// and unresolved paths (they stay gray). v1 suppresses withdrawal, so v1 rows are drawn exactly as before.

const LINES_PER_PROJECT = 100;
const SPEEDS_SHORT = [0.5, 1, 2] as const;
const SPEEDS_LONG = [0.5, 1, 2, 4] as const;
/** Seconds per quarter at 1x: 0.65 s for the 12-quarter v1 window; longer horizons play proportionally faster
 *  (40 quarters: about 16 s at 1x) so the whole timeline stays watchable. */
const secondsPerQuarter = (H: number) => (H <= 12 ? 0.65 : Math.max(0.3, (0.65 * 24) / H));
const ROW_H = 74;

type Milestone = "ia" | "cod";
type Row = {
  p: SimulatedProject;
  milestone: Milestone;
  shown: boolean;
  reason?: string;
  counts: number[];                       // milestone paths per quarter (1..H), full sample
  wdCounts: number[] | null;              // withdrawals before the milestone per quarter (v2 / v2dp path table), else null
  directCounts: number[] | null;          // IA rows: paths reaching COD directly from studies (no separate IA)
  events: (number | null)[];              // LINES_PER_PROJECT sampled outcome quarters (1-based) or null
  kinds: PathOutcome[];                   // outcome of each sampled line
  withPaths: boolean;                     // drawn from the exact path table (withdrawals distinguished)
  validated: number | null;               // engine's validated horizon for this output, when shorter than the run
  yBase: number[];                        // decorative vertical offsets (0..1)
  yTop: number[];
};

function hashSeed(s: string) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}
function mulberry32(a: number) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function buildRows(res: SimulationResult): Row[] {
  const H = res.horizon_quarters;
  const rows: Row[] = [];
  for (const p of res.projects) {
    if (!p.simulated) continue;
    const milestone: Milestone = p.current_stage === "ia_signed" ? "cod" : "ia";
    const t = milestone === "ia" ? p.ia_timing : p.operation_timing;
    if (milestone === "cod" && !p.operation) continue;       // pre-queue operation is suppressed entirely
    const shown = !!t?.shown;
    const counts = Array.from({ length: H }, (_, k) => (t?.shown ? t.histogram.find((h) => h.quarter_index === k + 1)?.count ?? 0 : 0));
    const rnd = mulberry32(hashSeed(`${res.simulation_id}|${p.label}|${milestone}`));
    // exact path table (v2 / v2dp), used only when its milestone counts equal the engine's histogram exactly
    const groups = shown && pathTableOk(p, res.n_paths) ? pathOutcomes(p.path_table, milestone) : null;
    const withPaths = !!groups && countsByQuarter(groups, "milestone", H).every((c, k) => c === counts[k]);
    let events: (number | null)[] = [];
    let kinds: PathOutcome[] = [];
    if (shown && withPaths) {
      const s = sampleOutcomes(groups!, res.n_paths, LINES_PER_PROJECT);
      events = s.map((x) => x.q);
      kinds = s.map((x) => x.kind);
    } else if (shown) {
      events = sampleEvents(counts, res.n_paths);
      kinds = events.map((e) => (e != null ? "milestone" : "waiting"));
    }
    const order = events.map((_, i) => i).sort(() => rnd() - 0.5);   // decorative interleave of line heights
    const yBase = events.map((_, i) => (order.indexOf(i) + 0.5) / events.length);
    const yTop = events.map(() => rnd());
    rows.push({
      p, milestone, shown, reason: t && !t.shown ? t.reason : undefined, counts,
      wdCounts: withPaths ? countsByQuarter(groups!, "withdrawn", H) : null,
      directCounts: withPaths && milestone === "ia" ? countsByQuarter(groups!, "cod_direct", H) : null,
      events, kinds, withPaths, validated: validatedHorizon(p, milestone, H), yBase, yTop,
    });
  }
  return rows;
}

const easeOutBack = (x: number) => {
  const c1 = 1.25, c3 = c1 + 1;
  return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
};

function cssVar(name: string, fallback: string) {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function hexToRgb(c: string): [number, number, number] {
  const m = c.replace("#", "");
  const v = m.length === 3 ? m.split("").map((x) => x + x).join("") : m;
  const n = parseInt(v.slice(0, 6), 16);
  return Number.isFinite(n) ? [(n >> 16) & 255, (n >> 8) & 255, n & 255] : [128, 128, 128];
}

type Colors = { gray: string; ia: string; cod: string; wd: string; wdPost: string; line: string; fg: string };

function drawRow(ctx: CanvasRenderingContext2D, w: number, row: Row, t: number, H: number, colors: Colors) {
  const h = ROW_H;
  ctx.clearRect(0, 0, w, h);
  const x0 = 4, x1 = w - 4;
  const qx = (q: number) => x0 + (q / H) * (x1 - x0);
  // quarter grid and milestone zone guide (longer horizons: faint quarters, stronger year lines)
  ctx.strokeStyle = colors.line;
  ctx.lineWidth = 1;
  for (let q = 0; q <= H; q++) {
    ctx.globalAlpha = H <= 12 ? 0.5 : q % 4 === 0 ? 0.55 : 0.18;
    const x = Math.round(qx(q)) + 0.5;
    ctx.beginPath(); ctx.moveTo(x, 4); ctx.lineTo(x, h - 4); ctx.stroke();
  }
  ctx.globalAlpha = 1;
  // v1 geometry is unchanged; rows with withdrawal data reserve a bottom band where withdrawn paths settle
  const topLo = 8, topHi = row.withPaths ? 22 : 24, baseLo = row.withPaths ? 32 : 38, baseHi = row.withPaths ? 52 : h - 8;
  const wdLo = 60, wdHi = h - 5;
  const mc = row.milestone === "ia" ? colors.ia : colors.cod;
  const [gr, gg, gb] = hexToRgb(colors.gray);
  const [mr, mg, mb] = hexToRgb(mc);
  const [cr, cg, cb] = hexToRgb(colors.cod);
  const [wr, wg, wb] = hexToRgb(row.milestone === "ia" ? colors.wd : colors.wdPost);   // before vs after IA
  ctx.fillStyle = `rgba(${mr},${mg},${mb},0.06)`;
  ctx.fillRect(x0, topLo - 4, x1 - x0, topHi - topLo + 8);
  if (row.withPaths) {
    ctx.fillStyle = `rgba(${wr},${wg},${wb},0.05)`;
    ctx.fillRect(x0, wdLo - 3, x1 - x0, wdHi - wdLo + 4);
  }
  if (row.validated != null) {   // engine's validated horizon for this output
    const xv = Math.round(qx(row.validated)) + 0.5;
    ctx.save();
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = colors.fg;
    ctx.globalAlpha = 0.35;
    ctx.beginPath(); ctx.moveTo(xv, 2); ctx.lineTo(xv, h - 2); ctx.stroke();
    ctx.restore();
  }

  const xt = qx(Math.max(t, 0.0001));
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, xt, h);
  ctx.clip();
  // draw unreached first, resolved on top
  for (const pass of [0, 1]) {
    row.events.forEach((e, i) => {
      const yb = baseLo + row.yBase[i] * (baseHi - baseLo);
      const kind = row.kinds[i] ?? (e != null ? "milestone" : "waiting");
      const reached = e != null && kind !== "waiting" && t > e - 1;
      if ((pass === 1) !== reached) return;
      ctx.beginPath();
      ctx.moveTo(x0, yb);
      if (!reached) {
        ctx.lineTo(x1, yb);
        ctx.strokeStyle = `rgba(${gr},${gg},${gb},0.2)`;
        ctx.lineWidth = 0.8;
      } else {
        const pr = Math.min(Math.max(t - (e! - 1), 0), 1);
        const rise = easeOutBack(pr);
        const down = kind === "withdrawn";
        // milestone and COD-direct paths rise into the milestone zone; withdrawn paths fall into the bottom band
        const yt = down ? wdLo + row.yTop[i] * (wdHi - wdLo) : topLo + row.yTop[i] * (topHi - topLo);
        const yEnd = yb + (yt - yb) * rise;
        const xa = qx(e! - 1), xb = qx(e!);
        const wq = xb - xa;
        ctx.lineTo(xa, yb);
        ctx.bezierCurveTo(xa + wq * 0.55, yb, xa + wq * 0.45, yEnd, xb, yEnd);
        ctx.lineTo(x1, yEnd);
        const [tr, tg, tb] = down ? [wr, wg, wb] : kind === "cod_direct" ? [cr, cg, cb] : [mr, mg, mb];
        const r = Math.round(gr + (tr - gr) * pr), g = Math.round(gg + (tg - gg) * pr), b = Math.round(gb + (tb - gb) * pr);
        ctx.strokeStyle = `rgba(${r},${g},${b},${down ? 0.2 + 0.2 * pr : 0.22 + 0.28 * pr})`;
        ctx.lineWidth = 0.9;
      }
      ctx.stroke();
    });
  }
  ctx.restore();
  // playhead
  ctx.strokeStyle = colors.fg;
  ctx.globalAlpha = 0.55;
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(Math.round(xt) + 0.5, 2); ctx.lineTo(Math.round(xt) + 0.5, h - 2); ctx.stroke();
  ctx.globalAlpha = 1;
}

function RowCanvas({ row, t, H, colors }: { row: Row; t: number; H: number; colors: Colors }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [w, setW] = useState(600);
  useEffect(() => {
    const el = ref.current?.parentElement;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.max(200, Math.floor(el.clientWidth))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    c.width = w * dpr; c.height = ROW_H * dpr;
    const ctx = c.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawRow(ctx, w, row, t, H, colors);
  }, [w, row, t, H, colors]);
  return <canvas ref={ref} style={{ width: w, height: ROW_H }} className="block" aria-hidden="true" />;
}

function fmtShare(x: number, milestone: Milestone, model: string) {
  return milestone === "ia" ? iaPct(x, model, 1) : `${(x * 100).toFixed(1)}%`;
}
const pct1 = (x: number) => `${(x * 100).toFixed(1)}%`;

export function MilestoneExplorer({ res }: { res: SimulationResult }) {
  const H = res.horizon_quarters;
  const N = res.n_paths;
  const model = res.model_version;
  const v1 = isV1(model);
  const rows = useMemo(() => buildRows(res), [res]);
  const labels = rows[0]?.p.quarter_axis?.labels ?? [];
  const speeds: readonly number[] = H > 12 ? SPEEDS_LONG : SPEEDS_SHORT;
  const spq = secondsPerQuarter(H);
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const axisRef = useRef<HTMLDivElement>(null);
  const [axisW, setAxisW] = useState(600);
  useEffect(() => {
    const el = axisRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setAxisW(Math.floor(el.clientWidth)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const [colors, setColors] = useState<Colors>({ gray: "#8a8a90", ia: "#2a78d6", cod: "#1baf7a", wd: "#b3412a", wdPost: "#d99a2b", line: "#2a2a2e", fg: "#e5e5e5" });
  const anyPaths = rows.some((r) => r.withPaths);

  useEffect(() => {
    const read = () => setColors({
      gray: cssVar("--muted", "#8a8a90"), ia: cssVar("--series-1", "#2a78d6"), cod: cssVar("--series-3", "#1baf7a"),
      wd: cssVar("--o-wdpre", "#b3412a"), wdPost: cssVar("--o-wdpost", "#d99a2b"), line: cssVar("--line", "#2a2a2e"), fg: cssVar("--foreground", "#e5e5e5"),
    });
    read();
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", read);
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    /* eslint-disable react-hooks/set-state-in-effect -- start once per result: autoplay, or jump to the end for reduced motion */
    if (reduce) setT(H);
    else { setT(0); setPlaying(true); }
    /* eslint-enable react-hooks/set-state-in-effect */
    return () => mq.removeEventListener("change", read);
  }, [res.simulation_id, H]);

  useEffect(() => {
    if (!playing) return;
    let last: number | null = null;
    let id = 0;
    const step = (now: number) => {
      const dt = last == null ? 0 : (now - last) / 1000;
      last = now;
      setT((prev) => Math.min(prev + (dt * speed) / spq, H));
      id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [playing, speed, H, spq]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- stop at the end of the timeline
    if (playing && t >= H) setPlaying(false);
  }, [playing, t, H]);

  const done = Math.min(Math.floor(t + 1e-9), H);           // fully elapsed quarters
  const through = done === 0 ? `forecast origin (${quarterLabel(res.forecast_origin)})` : quarterLabel(labels[done - 1] ?? "");
  const groups: { key: Milestone; title: string; sub: string }[] = [
    { key: "ia", title: "In studies → Interconnection Agreement", sub: "lines rise in the quarter a path signs its IA" },
    { key: "cod", title: "IA signed → Commercial operation", sub: "lines rise in the quarter a path reaches COD" },
  ];
  const btn = "rounded-lg border border-line px-3 py-1.5 text-xs font-medium hover:bg-surface disabled:opacity-40";

  if (!rows.length) return null;
  return (
    <section className="rounded-2xl border border-line bg-background/40 p-4" aria-labelledby="mx-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 id="mx-title" className="text-sm font-semibold">Milestone explorer <span className="font-normal text-muted">· {LINES_PER_PROJECT} of {N.toLocaleString("en-US")} paths drawn per project</span></h4>
        <span className="text-[11px] text-muted tabular-nums">Through <b className="text-foreground">{through}</b></span>
      </div>

      {/* controls */}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className={`${btn} min-w-16`} onClick={() => { if (t >= H) setT(0); setPlaying((v) => !v); }} aria-pressed={playing}>
          {playing ? "❚❚ Pause" : "▶ Play"}
        </button>
        <button type="button" className={btn} onClick={() => { setT(0); setPlaying(true); }}>↺ Replay</button>
        {H > 12 && (
          <>
            <button type="button" className={btn} aria-label="Back one year" onClick={() => { setPlaying(false); setT((x) => Math.max(0, Math.ceil(x / 4 - 1e-9) * 4 - 4)); }}>−1 yr</button>
            <button type="button" className={btn} aria-label="Forward one year" onClick={() => { setPlaying(false); setT((x) => Math.min(H, Math.floor(x / 4 + 1e-9) * 4 + 4)); }}>+1 yr</button>
          </>
        )}
        <div role="radiogroup" aria-label="Playback speed" className="inline-flex rounded-lg border border-line p-0.5 text-xs">
          {speeds.map((s) => (
            <button key={s} type="button" role="radio" aria-checked={speed === s} onClick={() => setSpeed(s)}
              className={`rounded-md px-2 py-1 tabular-nums ${speed === s ? "bg-accent-bg font-medium text-foreground" : "text-muted hover:text-foreground"}`}>{s}×</button>
          ))}
        </div>
        <input type="range" min={0} max={H} step={0.01} value={t} aria-label="Timeline position (quarters from the forecast origin)"
          onChange={(e) => { setPlaying(false); setT(Number(e.target.value)); }}
          className="ml-1 h-1.5 min-w-40 flex-1 cursor-pointer accent-[var(--accent)]" />
      </div>

      {/* shared quarterly axis: label frequency follows the measured axis width (no overlapping labels) */}
      <div className="mt-3 grid grid-cols-[8.5rem_minmax(0,1fr)_8.5rem] gap-3">
        <span />
        <div ref={axisRef} className="relative h-4">
          {axisTicks(labels, H, axisW).map(({ i, text }) => (
            <span key={labels[i]} className="absolute -translate-x-1/2 whitespace-nowrap font-mono text-[10px] text-muted"
              style={{ left: `calc(4px + ${((i + 0.5) / H) * 100}% - ${((i + 0.5) / H) * 8}px)` }}>
              {text}
            </span>
          ))}
        </div>
        <span className="text-right text-[10px] text-muted">{anyPaths ? "Resolved so far · all paths" : "Reached so far · all paths"}</span>
      </div>

      {groups.map((g) => {
        const gr = rows.filter((r) => r.milestone === g.key);
        if (!gr.length) return null;
        return (
          <div key={g.key} className="mt-2">
            <p className="text-xs font-semibold">
              <span className={`mr-1.5 inline-block size-2 rounded-full ${g.key === "ia" ? "bg-[var(--series-1)]" : "bg-[var(--series-3)]"}`} aria-hidden="true" />
              {g.title} <span className="font-normal text-muted">· {g.sub}</span>
            </p>
            <div className="mt-1 grid gap-1">
              {gr.map((r) => {
                const sum = (c: number[] | null) => (c ? c.slice(0, done).reduce((a, b) => a + b, 0) : 0);
                const reached = sum(r.counts);
                const withdrawn = sum(r.wdCounts);
                const direct = sum(r.directCounts);
                const unresolved = N - reached - withdrawn - direct;
                // validated model values (deterministic engine), never the simulated shares
                const band = g.key === "ia"
                  ? r.p.ia?.p_ia.map((x) => `${x.years}y ${iaPct(x.deterministic_band.central, model)}`).join(" · ")
                  : r.p.operation?.map((x) => `${x.years}y ${x.deterministic_band}`).join(" · ");
                return (
                  <div key={r.p.label} className="grid grid-cols-[8.5rem_minmax(0,1fr)_8.5rem] items-center gap-3 border-t border-line/60 pt-1">
                    <div className="min-w-0">
                      <p className="truncate text-[13px] font-medium" title={r.p.label}>{r.p.label}</p>
                      <p className="truncate text-[10.5px] text-muted">
                        {STAGE_LABEL[r.p.current_stage] ?? r.p.current_stage}
                        {r.p.simulation_mode && r.p.simulation_mode !== "forecast_paths" && " · scenario paths"}
                      </p>
                    </div>
                    {r.shown ? (
                      <div className="min-w-0" role="img"
                        aria-label={`${r.p.label}: ${reached} of ${N} simulated paths reached ${g.key === "ia" ? "IA" : "COD"} through ${through}`}>
                        <RowCanvas row={r} t={t} H={H} colors={colors} />
                      </div>
                    ) : (
                      <p className="flex h-[74px] items-center rounded-lg border border-dashed border-line px-3 text-xs text-muted">
                        {g.key === "ia" ? "IA" : "COD"} timing not shown: {r.reason ?? "not available"}. No transitions are drawn.
                      </p>
                    )}
                    <div className="text-right">
                      {r.shown ? (
                        <>
                          <p className={`text-base font-semibold tabular-nums ${g.key === "ia" ? "text-[var(--series-1)]" : "text-[var(--series-3)]"}`}>
                            {fmtShare(reached / N, g.key, model)}
                          </p>
                          <p className="text-[10.5px] text-muted tabular-nums">{reached.toLocaleString("en-US")} of {N.toLocaleString("en-US")} paths</p>
                          {r.withPaths && (
                            <p className="text-[10.5px] leading-tight tabular-nums" title="exact counts from the engine's path table at the playhead">
                              <span className={g.key === "ia" ? "text-[var(--o-wdpre)]" : "text-[var(--o-wdpost)]"}>withdrawn {pct1(withdrawn / N)}</span>
                              <span className="text-muted"> · unresolved {pct1(unresolved / N)}</span>
                              {direct > 0 && <span className="block text-[var(--series-3)]">COD without separate IA {pct1(direct / N)}</span>}
                            </p>
                          )}
                        </>
                      ) : <p className="text-xs text-muted">—</p>}
                      {band && <p className="mt-0.5 text-[10px] leading-tight text-muted" title={`validated model probabilities from the deterministic engine (${iaCapApplies(model) ? "IA capped at 40%+" : "IA at native values"}; COD as coarse bands)`}>model {band}</p>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}

      {v1 ? (
        <p className="mt-3 text-[10.5px] leading-relaxed text-muted">
          Each line is one simulated path, drawn at evenly spaced ranks of all {N.toLocaleString("en-US")} paths; it rises in the quarter that path records
          its next milestone (blue: IA, green: COD). Height is visual only and carries no probability or value. Gray means the milestone has not been
          reached within the displayed period, not that the project failed or withdrew. Right column: exact simulated path frequencies (sample statistics;
          IA shown with the engine&apos;s 40%+ display cap); below them, the validated model probabilities from the deterministic engine (COD as coarse bands).
        </p>
      ) : (
        <p className="mt-3 text-[10.5px] leading-relaxed text-muted">
          Each line is one simulated path, drawn at evenly spaced ranks of all {N.toLocaleString("en-US")} paths over {H} quarters; it rises in the quarter
          that path records its next milestone (blue: IA, green: COD){anyPaths && <>, or falls into the lower band in the quarter it withdraws (red: before IA, amber: after IA)</>}.
          {anyPaths ? " Gray lines are unresolved: still waiting at that point, not withdrawn." : " Gray means the milestone has not been reached within the displayed period."}
          {" "}Height is visual only. Right column: exact simulated path frequencies ({model}; IA at native values, no display cap)
          {anyPaths && ", with withdrawals and unresolved paths counted from the engine's exact path table"}; below them, the deterministic engine&apos;s values.
          {rows.some((r) => r.validated != null) && " The dashed line marks the end of the output's validated (backtested) horizon; later quarters are beyond it."}
        </p>
      )}
    </section>
  );
}

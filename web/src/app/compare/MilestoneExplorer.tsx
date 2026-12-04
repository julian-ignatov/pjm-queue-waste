"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { quarterLabel, STAGE_LABEL } from "./format";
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
// the IA share uses the engine's display cap; COD shares are exact simulated path frequencies, shown next to the
// engine's validated probability bands.

const LINES_PER_PROJECT = 100;
const IA_DISPLAY_CAP = 0.4;              // same cap the engine applies to displayed P(IA)
const SPEEDS = [0.5, 1, 2] as const;
const SECONDS_PER_QUARTER = 0.65;        // at 1x
const ROW_H = 74;

type Milestone = "ia" | "cod";
type Row = {
  p: SimulatedProject;
  milestone: Milestone;
  shown: boolean;
  reason?: string;
  counts: number[];                       // per quarter (1..H), full sample
  events: (number | null)[];              // LINES_PER_PROJECT sampled event quarters (1-based) or null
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
    const events = shown ? sampleEvents(counts, res.n_paths) : [];
    const order = events.map((_, i) => i).sort(() => rnd() - 0.5);   // decorative interleave of line heights
    const yBase = events.map((_, i) => (order.indexOf(i) + 0.5) / events.length);
    const yTop = events.map(() => rnd());
    rows.push({ p, milestone, shown, reason: t && !t.shown ? t.reason : undefined, counts, events, yBase, yTop });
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

function drawRow(ctx: CanvasRenderingContext2D, w: number, row: Row, t: number, H: number, colors: { gray: string; ia: string; cod: string; line: string; fg: string }) {
  const h = ROW_H;
  ctx.clearRect(0, 0, w, h);
  const x0 = 4, x1 = w - 4;
  const qx = (q: number) => x0 + (q / H) * (x1 - x0);
  // quarter grid and milestone zone guide
  ctx.strokeStyle = colors.line;
  ctx.lineWidth = 1;
  ctx.globalAlpha = 0.5;
  for (let q = 0; q <= H; q++) {
    const x = Math.round(qx(q)) + 0.5;
    ctx.beginPath(); ctx.moveTo(x, 4); ctx.lineTo(x, h - 4); ctx.stroke();
  }
  ctx.globalAlpha = 1;
  const topLo = 8, topHi = 24, baseLo = 38, baseHi = h - 8;
  const mc = row.milestone === "ia" ? colors.ia : colors.cod;
  const [gr, gg, gb] = hexToRgb(colors.gray);
  const [mr, mg, mb] = hexToRgb(mc);
  ctx.fillStyle = `rgba(${mr},${mg},${mb},0.06)`;
  ctx.fillRect(x0, topLo - 4, x1 - x0, topHi - topLo + 8);

  const xt = qx(Math.max(t, 0.0001));
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, xt, h);
  ctx.clip();
  // draw unreached first, reached on top
  for (const pass of [0, 1]) {
    row.events.forEach((e, i) => {
      const yb = baseLo + row.yBase[i] * (baseHi - baseLo);
      const reached = e != null && t > e - 1;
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
        const yt = topLo + row.yTop[i] * (topHi - topLo);
        const yEnd = yb + (yt - yb) * rise;
        const xa = qx(e! - 1), xb = qx(e!);
        const wq = xb - xa;
        ctx.lineTo(xa, yb);
        ctx.bezierCurveTo(xa + wq * 0.55, yb, xa + wq * 0.45, yEnd, xb, yEnd);
        ctx.lineTo(x1, yEnd);
        const r = Math.round(gr + (mr - gr) * pr), g = Math.round(gg + (mg - gg) * pr), b = Math.round(gb + (mb - gb) * pr);
        ctx.strokeStyle = `rgba(${r},${g},${b},${0.22 + 0.28 * pr})`;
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

function RowCanvas({ row, t, H, colors }: { row: Row; t: number; H: number; colors: { gray: string; ia: string; cod: string; line: string; fg: string } }) {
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

function fmtShare(x: number, milestone: Milestone) {
  if (milestone === "ia" && x >= IA_DISPLAY_CAP) return `${IA_DISPLAY_CAP * 100}%+`;
  return `${(x * 100).toFixed(1)}%`;
}

export function MilestoneExplorer({ res }: { res: SimulationResult }) {
  const H = res.horizon_quarters;
  const N = res.n_paths;
  const rows = useMemo(() => buildRows(res), [res]);
  const labels = rows[0]?.p.quarter_axis?.labels ?? [];
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(1);
  const [colors, setColors] = useState({ gray: "#8a8a90", ia: "#2a78d6", cod: "#1baf7a", line: "#2a2a2e", fg: "#e5e5e5" });

  useEffect(() => {
    const read = () => setColors({
      gray: cssVar("--muted", "#8a8a90"), ia: cssVar("--series-1", "#2a78d6"), cod: cssVar("--series-3", "#1baf7a"),
      line: cssVar("--line", "#2a2a2e"), fg: cssVar("--foreground", "#e5e5e5"),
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
      setT((prev) => Math.min(prev + (dt * speed) / SECONDS_PER_QUARTER, H));
      id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [playing, speed, H]);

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
        <div role="radiogroup" aria-label="Playback speed" className="inline-flex rounded-lg border border-line p-0.5 text-xs">
          {SPEEDS.map((s) => (
            <button key={s} type="button" role="radio" aria-checked={speed === s} onClick={() => setSpeed(s)}
              className={`rounded-md px-2 py-1 tabular-nums ${speed === s ? "bg-accent-bg font-medium text-foreground" : "text-muted hover:text-foreground"}`}>{s}×</button>
          ))}
        </div>
        <input type="range" min={0} max={H} step={0.01} value={t} aria-label="Timeline position (quarters from the forecast origin)"
          onChange={(e) => { setPlaying(false); setT(Number(e.target.value)); }}
          className="ml-1 h-1.5 min-w-40 flex-1 cursor-pointer accent-[var(--accent)]" />
      </div>

      {/* shared quarterly axis */}
      <div className="mt-3 grid grid-cols-[8.5rem_minmax(0,1fr)_8.5rem] gap-3">
        <span />
        <div className="relative h-4">
          {labels.map((l, i) => (
            <span key={l} className="absolute -translate-x-1/2 font-mono text-[10px] text-muted"
              style={{ left: `calc(4px + ${((i + 0.5) / H) * 100}% - ${((i + 0.5) / H) * 8}px)` }}>
              {(i % 2 === 0 || H <= 8) ? l.replace("Q", " Q").slice(2) : ""}
            </span>
          ))}
        </div>
        <span className="text-right text-[10px] text-muted">Reached so far · all paths</span>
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
                const reached = r.counts.slice(0, done).reduce((a, b) => a + b, 0);
                // validated model values (deterministic engine), never the simulated shares
                const band = g.key === "ia"
                  ? r.p.ia?.p_ia.map((x) => `${x.years}y ${x.deterministic_band.central >= IA_DISPLAY_CAP ? `${IA_DISPLAY_CAP * 100}%+` : `${Math.round(x.deterministic_band.central * 100)}%`}`).join(" · ")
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
                            {fmtShare(reached / N, g.key)}
                          </p>
                          <p className="text-[10.5px] text-muted tabular-nums">{reached.toLocaleString("en-US")} of {N.toLocaleString("en-US")} paths</p>
                        </>
                      ) : <p className="text-xs text-muted">—</p>}
                      {band && <p className="mt-0.5 text-[10px] leading-tight text-muted" title="validated model probabilities from the deterministic engine (IA capped at 40%+; COD as coarse bands)">model {band}</p>}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}

      <p className="mt-3 text-[10.5px] leading-relaxed text-muted">
        Each line is one simulated path, drawn at evenly spaced ranks of all {N.toLocaleString("en-US")} paths; it rises in the quarter that path records
        its next milestone (blue: IA, green: COD). Height is visual only and carries no probability or value. Gray means the milestone has not been
        reached within the displayed period, not that the project failed or withdrew. Right column: exact simulated path frequencies (sample statistics;
        IA shown with the engine&apos;s 40%+ display cap); below them, the validated model probabilities from the deterministic engine (COD as coarse bands).
      </p>
    </section>
  );
}

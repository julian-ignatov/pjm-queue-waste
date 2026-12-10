"use client";

// First screen of a comparison: project cards, IA probability by horizon, expected IA timing and the takeaway.
// Display only. Every number is the engine's own value (central, sensitivity range, capped "40%+" display);
// the takeaway is the existing summarize() of backend pairwise statuses. Probabilities at or above the 40%
// display cap are drawn AT the cap and labelled "40%+", never at their uncapped position. The cap is a pjm_beta_v1
// convention: v2 / v2dp values are drawn and labelled at their native value, and where the model has no IA-date
// sensitivity range (v2dp) it reads "Not available" instead of a zero-width range.
import type { ReactNode } from "react";
import { ArrowRight } from "@/components/ArrowRight";
import { BASIS_LABEL, SUPPORT_LABEL, quarterIndex, quarterLabel, summarize } from "./format";
import { iaAxisMax, iaBandAvailable, iaCapApplies, iaPct, iaRangeText } from "./modelDisplay";
import type { CompareResult, ForecastRecord } from "./types";

const CAP = 0.4;
type PIA = { central: number; lo: number; hi: number; capped: boolean };
const modelOf = (r: ForecastRecord) => r.provenance.model_version;
/** Short form of the engine value: v1 "40%+" at or above the display cap, else the rounded central estimate. */
const short = (p: PIA, model: string) => (iaCapApplies(model) && (p.capped || p.central >= CAP) ? "40%+" : iaPct(p.central, model));
const range = (p: PIA, model: string) => iaRangeText(p, model);
export const projColor = (i: number) => `var(--proj-${(i % 5) + 1})`;

const SUPPORT_TONE: Record<string, string> = {
  IN_SUPPORT: "border-accent-line bg-accent-bg text-accent",
  LIMITED_SUPPORT: "border-model/30 bg-model-bg text-model",
  UNPROCESSED_COHORT: "border-scen/40 bg-scen-bg text-scen",
  HISTORICAL_ANALOG_ONLY: "border-bench/40 bg-bench-bg text-bench",
  OUT_OF_SUPPORT: "border-line bg-surface text-muted",
};

function Pill({ className, children }: { className: string; children: ReactNode }) {
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap ${className}`}>{children}</span>;
}

export function Card({ title, children, className = "" }: { title?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-line bg-panel p-5 ${className}`}>
      {title && <h3 className="text-[15px] font-semibold tracking-tight">{title}</h3>}
      {children}
    </section>
  );
}

// --- technology glyphs (simple strokes, inherit currentColor) ---
export function TechIcon({ tech }: { tech: string }) {
  const t = tech.toLowerCase();
  const common = { width: 30, height: 30, viewBox: "0 0 32 32", fill: "none", stroke: "currentColor", strokeWidth: 1.4, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };
  if (t.includes("wind")) {
    return (
      <svg {...common}><path d="M16 14v15M13 29h6" /><circle cx="16" cy="12" r="1.6" /><path d="M16 10.4 15 3.5c2 .2 2.4 4 1 6.9M17.4 12.8l6.4 3c-1 1.7-4.6.3-6.4-1.6M14.6 12.8l-6.3 3.2c-.5-1.9 2.6-4 5-4.3" /></svg>
    );
  }
  if (t.includes("battery") || t.includes("storage")) {
    return <svg {...common}><rect x="6" y="9" width="18" height="14" rx="2" /><path d="M24 13.5h2v5h-2M11 16h6M14 13v6" /></svg>;
  }
  if (t.includes("gas")) {
    return <svg {...common}><path d="M16 4c1 4 6 7 6 13a6 6 0 0 1-12 0c0-3 1.5-4.5 3-6 .3 2 1.2 3 2 3.5C15 11 15 7 16 4Z" /></svg>;
  }
  // solar (also hybrid)
  return (
    <svg {...common}><path d="M5 20 8 8h16l3 12H5ZM6.5 14h19M12 8l-1.5 12M20 8l1.5 12M16 20v5M11 26h10" /></svg>
  );
}

// --- headline per project: only what the engine allows as a headline ---
function headline(r: ForecastRecord): { value: string; label: string; sub?: string; muted?: boolean } {
  const f = r.forecast;
  if (f.basis === "not_available") return { value: "—", label: r.support.level === "OUT_OF_SUPPORT" ? "Outside model support" : "IA probability not applicable", muted: true };
  if (r.project.current_stage === "ia_signed") {
    const op = f.operation?.find((o) => o.years === 3);
    return op ? { value: op.band, label: "Operation within 3 years (coarse band)" } : { value: "IA signed", label: "Operation outlook in Detailed Analysis", muted: true };
  }
  if (f.basis === "forecast" && f.p_ia) {
    const p3 = f.p_ia.find((p) => p.years === 3);
    if (p3) return { value: short(p3, modelOf(r)), label: "IA within 3 years", sub: `IA-date sensitivity range ${range(p3, modelOf(r))}` };
  }
  return { value: BASIS_LABEL[f.basis], label: "No headline probability; scenario values in Detailed Analysis", muted: true };
}

function ProjectCard({ r, i }: { r: ForecastRecord; i: number }) {
  const p = r.project;
  const h = headline(r);
  const where = [p.zone, p.state && `(${p.state})`].filter(Boolean).join(" ");
  return (
    <section className="relative overflow-hidden rounded-2xl border border-line bg-panel p-5">
      <span className="absolute inset-x-0 top-0 h-0.5" style={{ background: projColor(i) }} aria-hidden="true" />
      <div className="flex items-start gap-3.5">
        <span className="mt-0.5 text-muted" style={{ color: projColor(i) }}><TechIcon tech={p.technology} /></span>
        <div className="min-w-0">
          <p className="truncate text-[15px] font-semibold">{p.label}</p>
          <p className="truncate text-xs text-muted">{p.technology} · {p.mw.toLocaleString("en-US")} MW{where ? ` · ${where}` : ""}</p>
        </div>
      </div>
      <p className={`mt-4 font-semibold tracking-tight tabular-nums ${h.muted ? "text-xl text-muted" : "text-4xl"}`}>{h.value}</p>
      <p className="mt-1 text-sm text-muted">{h.label}</p>
      {h.sub && <p className="mt-0.5 text-[11px] text-muted/80">{h.sub}</p>}
      <div className="mt-4 flex flex-wrap gap-1.5">
        <Pill className={SUPPORT_TONE[r.support.level]}>{SUPPORT_LABEL[r.support.level]}</Pill>
        {r.forecast.basis !== "forecast" && r.forecast.basis !== "not_available" && <Pill className="border-line text-muted">{BASIS_LABEL[r.forecast.basis]}</Pill>}
        {p.source !== "user_defined_project" && <Pill className="border-warn/40 bg-warn-bg text-warn">Data as of {r.currency.data_asof}</Pill>}
      </div>
    </section>
  );
}

// --- IA probability by horizon (forecast-basis, not-yet-signed projects only) ---
function IAChart({ recs }: { recs: ForecastRecord[] }) {
  const rows = recs.map((r, i) => ({ r, i })).filter(({ r }) => r.forecast.basis === "forecast" && r.forecast.p_ia && r.project.current_stage !== "ia_signed");
  const skipped = recs.filter((r) => !rows.some((x) => x.r === r));
  if (!rows.length) return <p className="mt-3 text-sm text-muted">No project has a modeled IA probability to chart. See Detailed Analysis.</p>;
  const model = modelOf(rows[0].r);
  const capped = iaCapApplies(model);
  const band = iaBandAvailable(model);
  const top = capped ? 0.5 : iaAxisMax(model, rows.flatMap(({ r }) => r.forecast.p_ia!.map((p) => Math.max(p.central, band ? p.hi : p.central))));
  const grid = capped ? [0, 0.1, 0.2, 0.3, 0.4] : Array.from({ length: Math.round(top / 0.1) + 1 }, (_, k) => Math.round(k * 10) / 100).filter((g) => g <= top + 1e-9);
  const W = 460, H = 250, L = 40, R = 66, T = 14, B = 30;
  const x = (yrs: number) => L + ((yrs - 1) / 2) * (W - L - R);
  const yRaw = (v: number) => T + (1 - v / top) * (H - T - B);
  const y = (v: number) => yRaw(capped ? Math.min(v, CAP) : v); // v1: data never drawn above the display cap
  // end-of-line value labels, pushed apart so close values stay readable
  const endLabels = rows
    .map(({ r, i }) => { const last = r.forecast.p_ia!.reduce((a, b) => (b.years > a.years ? b : a)); return { i, ly: y(last.central), text: short(last, model) }; })
    .sort((a, b) => a.ly - b.ly);
  for (let k = 1; k < endLabels.length; k++) endLabels[k].ly = Math.max(endLabels[k].ly, endLabels[k - 1].ly + 21);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 w-full" role="img"
        aria-label={`Probability of reaching an IA within 1, 2 and 3 years: ${rows.map(({ r }) => `${r.project.label} ${r.forecast.p_ia!.map((p) => (capped ? p.display : short(p, model))).join(", ")}`).join("; ")}`}>
        {grid.map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R + 8} y1={yRaw(g)} y2={yRaw(g)} stroke="var(--line)" strokeDasharray={capped && g === CAP ? "0" : "2 4"} />
            <text x={L - 8} y={yRaw(g) + 3.5} textAnchor="end" fontSize="10.5" fill="var(--muted)">{capped && g === CAP ? "40%+" : `${Math.round(g * 100)}%`}</text>
          </g>
        ))}
        {capped && <rect x={L} y={yRaw(0.5)} width={W - L - R + 8} height={yRaw(CAP) - yRaw(0.5)} fill="var(--surface)" opacity="0.5" />}
        {capped && <text x={L + 4} y={T + 11} fontSize="9.5" fill="var(--muted)">values of 40% or more display as 40%+</text>}
        {[1, 2, 3].map((yr) => <text key={yr} x={x(yr)} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--muted)">{yr} year{yr > 1 ? "s" : ""}</text>)}
        {rows.map(({ r, i }) => {
          const pts = r.forecast.p_ia!.slice().sort((a, b) => a.years - b.years);
          const c = projColor(i);
          return (
            <g key={r.project.label}>
              {band && pts.map((p) => <line key={p.years} x1={x(p.years)} x2={x(p.years)} y1={y(p.lo)} y2={y(p.hi)} stroke={c} strokeOpacity="0.35" strokeWidth="5" strokeLinecap="round" />)}
              <polyline points={pts.map((p) => `${x(p.years)},${y(p.central)}`).join(" ")} fill="none" stroke={c} strokeWidth="2" />
              {pts.map((p) => <circle key={p.years} cx={x(p.years)} cy={y(p.central)} r="4" fill={c} stroke="var(--panel)" strokeWidth="1.5"><title>{capped ? `${r.project.label}: ${p.display} within ${p.years} year${p.years > 1 ? "s" : ""} (sensitivity ${Math.round(p.lo * 100)}–${Math.round(p.hi * 100)}%)`
                : `${r.project.label}: ${short(p, model)} within ${p.years} year${p.years > 1 ? "s" : ""} (IA-date sensitivity ${range(p, model)})`}</title></circle>)}
            </g>
          );
        })}
        {endLabels.map(({ i, ly, text }) => (
          <g key={i} transform={`translate(${x(3) + 12},${ly - 9})`}>
            <rect width="46" height="18" rx="5" fill={projColor(i)} fillOpacity="0.16" stroke={projColor(i)} strokeOpacity="0.5" />
            <text x="23" y="12.5" textAnchor="middle" fontSize="10.5" fontWeight="600" fill={projColor(i)}>{text}</text>
          </g>
        ))}
      </svg>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {rows.map(({ r, i }) => (
          <span key={r.project.label} className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: projColor(i) }} />{r.project.label}</span>
        ))}
        {band ? <span className="inline-flex items-center gap-1.5"><span className="h-2 w-1.5 rounded-full bg-muted/40" />shaded bar: IA-date sensitivity range</span>
          : <span>IA-date sensitivity range: Not available for {model}</span>}
      </div>
      {skipped.length > 0 && (
        <p className="mt-2 text-[11px] text-muted">Not charted: {skipped.map((r) => `${r.project.label} (${r.project.current_stage === "ia_signed" ? "IA signed" : BASIS_LABEL[r.forecast.basis].toLowerCase()})`).join(", ")}.</p>
      )}
    </>
  );
}

// --- expected IA timing (80% range among paths reaching IA within 3 years, central quarter) ---
function TimingCard({ recs }: { recs: ForecastRecord[] }) {
  const shown = recs.map((r) => r.timing.ia).filter((t): t is Extract<typeof t, { shown: true }> => t.shown);
  if (!shown.length) return <p className="mt-3 text-sm text-muted">No project has IA timing to show.</p>;
  const lo = Math.min(...shown.map((t) => quarterIndex(t.p10))) - 1;
  const hi = Math.max(...shown.map((t) => quarterIndex(t.p90))) + 1;
  const at = (q: string) => ((quarterIndex(q) - lo) / (hi - lo)) * 100;
  return (
    <div className="mt-4 grid gap-4">
      {recs.map((r, i) => {
        const t = r.timing.ia;
        const c = projColor(i);
        return (
          <div key={r.project.label} className="grid grid-cols-[minmax(0,6.5rem)_minmax(0,1fr)_minmax(0,7.5rem)] items-center gap-3">
            <span className="text-[13px] leading-tight">{r.project.label}</span>
            {t.shown ? (
              <>
                <span className="relative block h-3" role="img" aria-label={`${r.project.label}: central ${t.p50}, 80% range ${t.p10} to ${t.p90}`}>
                  <span className="absolute inset-x-0 top-[5px] h-0.5 rounded bg-line" />
                  <span className={`absolute top-[3px] h-1.5 rounded-full ${t.basis === "forecast" ? "" : "border border-dashed"}`}
                    style={{ left: `${at(t.p10)}%`, width: `${Math.max(at(t.p90) - at(t.p10), 1)}%`, background: c, opacity: 0.35, borderColor: c }} />
                  <span className="absolute top-0 -ml-1.5 size-3 rounded-full border-2 border-panel" style={{ left: `${at(t.p50)}%`, background: c }} />
                </span>
                <span className="text-right">
                  <span className="block text-sm font-semibold tabular-nums">{quarterLabel(t.p50)}</span>
                  <span className="block text-[11px] text-muted tabular-nums">{quarterLabel(t.p10)} – {quarterLabel(t.p90)}</span>
                </span>
              </>
            ) : (
              <span className="col-span-2 text-xs text-muted">{r.project.current_stage === "ia_signed" ? "IA already signed" : `Not shown${t.reason ? ` (${t.reason})` : ""}`}</span>
            )}
          </div>
        );
      })}
      <p className="text-[11px] text-muted">Dot: central quarter · bar: 80% range among modeled paths reaching IA within 3 years. Not a predicted date.</p>
    </div>
  );
}

export function CompareOverview({ result, stale, onShowDetail }: { result: CompareResult; stale: boolean; onShowDetail: () => void }) {
  const recs = result.projects;
  const summary = summarize(result.pairwise, recs);
  const cols = recs.length <= 3 ? "lg:grid-cols-3" : recs.length === 4 ? "lg:grid-cols-4" : "lg:grid-cols-5";
  return (
    <div className={`grid gap-4 transition-opacity ${stale ? "opacity-50" : ""}`} aria-label="Comparison overview">
      <div className={`grid gap-4 sm:grid-cols-2 ${cols}`}>
        {recs.map((r, i) => <ProjectCard key={r.project.label} r={r} i={i} />)}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)_minmax(0,0.7fr)]">
        <Card title="Probability of reaching an IA"><IAChart recs={recs} /></Card>
        <Card title="Expected IA timing"><TimingCard recs={recs} /></Card>
        <section className="flex flex-col rounded-2xl border border-accent-line bg-accent-bg/60 p-5">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <path d="M12 3v18M7 21h10M4 7h16M6 7l-3 6a3 3 0 0 0 6 0L6 7ZM18 7l-3 6a3 3 0 0 0 6 0l-3-6Z" />
          </svg>
          <h3 className="mt-3 text-[15px] font-semibold">Comparison takeaway</h3>
          <p className="mt-2 text-sm leading-relaxed">{summary.headline}</p>
          <button type="button" onClick={onShowDetail} className="mt-auto inline-flex items-center gap-1 self-start pt-4 text-left text-xs text-accent underline-offset-2 hover:underline">
            See pairwise detail <ArrowRight className="size-3" />
          </button>
        </section>
      </div>
    </div>
  );
}

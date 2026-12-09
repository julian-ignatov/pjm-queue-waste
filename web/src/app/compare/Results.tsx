"use client";

import type { CSSProperties, ReactNode } from "react";
import {
  BASIS_LABEL, BASIS_STYLE, CONFIDENCE_STYLE, DEADLINE_LABEL, FLAG_COPY, PAIR_BADGE, SCENARIOS, SCENARIO_LABEL, STAGE_LABEL,
  SUPPORT_LABEL, flagLabel, pairSentence, peerSentence, quarterIndex, quarterLabel, summarize,
} from "./format";
import { IA_BAND_NOT_AVAILABLE, iaBandAvailable, iaCapApplies, iaValueText, isV1 } from "./modelDisplay";
import { NativeOutcomes } from "./NativeOutcomes";
import type { Band, CompareResult, ForecastRecord } from "./types";

const BAR_MAX = 0.6;   // v1 (values at or above the 40% display cap are drawn at the cap); v2 / v2dp use the full 0-1 range
export const TIMING_REASON: Record<string, string> = {
  signed_undated: "IA executed, date unknown",
  queue_closed: "queue closed (moved to Cycle 1), not forecast",
  "out of support": "outside historical model support",
  "IA already signed": "IA already signed",
};
const SCENARIO_SHORT = { long_run: "Long-run", recent_processing: "Recent", baseline_2015_19: "2015–19" } as const;

function Badge({ children, className }: { children: ReactNode; className: string }) {
  return <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap ${className}`}>{children}</span>;
}

export function BasisBadge({ r }: { r: ForecastRecord }) {
  return (
    <span className={`inline-flex rounded-md border px-2 py-1 font-mono text-[11px] font-semibold tracking-wider uppercase ${BASIS_STYLE[r.forecast.basis]}`}>
      {BASIS_LABEL[r.forecast.basis]}
    </span>
  );
}

function BandBar({ b, label, display, model }: { b: Band; label: string; display: string; model?: string }) {
  const max = isV1(model) ? BAR_MAX : 1;
  const x = (v: number) => `${(Math.min(v, max) / max) * 100}%`;
  const band = iaBandAvailable(model, b);
  return (
    <div className="text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs text-muted">{label}</span>
        <span className="font-semibold whitespace-nowrap tabular-nums">{display}</span>
      </div>
      <span className="relative mt-0.5 block h-4" aria-hidden="true">
        <span className="absolute inset-x-0 top-[7px] h-0.5 rounded bg-surface" />
        {band && <span className="absolute top-[3px] h-2.5 rounded-full border border-model/40 bg-model-bg" style={{ left: x(b.lo), width: `calc(${x(b.hi)} - ${x(b.lo)})` }} />}
        <span className="absolute top-[2px] -ml-1.5 size-3 rounded-full border-2 border-background bg-model" style={{ left: x(b.central) }} />
      </span>
    </div>
  );
}

export function IACell({ r }: { r: ForecastRecord }) {
  const f = r.forecast;
  const model = r.provenance.model_version;
  const noBand = !iaBandAvailable(model);
  if (f.basis === "not_available") {
    const out = r.support.level === "OUT_OF_SUPPORT";
    return (
      <div className="rounded-md bg-surface p-3 text-sm">
        <p className="font-semibold">{out ? "Outside historical model support" : "IA probability not applicable"}</p>
        <p className="mt-1 text-xs text-muted">{out ? r.support.reasons.join(" ") : r.support.copy ?? f.note}</p>
      </div>
    );
  }
  if (r.project.current_stage === "ia_signed") {
    return <p className="text-sm text-muted">IA already signed. See the operation outlook below.</p>;
  }
  if (f.basis === "forecast" && f.p_ia) {
    return (
      <div className="grid gap-1.5">
        {f.p_ia.map((p) => (
          <BandBar key={p.years} b={p} label={`${p.years} yr`} display={iaValueText(p, model)} model={model} />
        ))}
        {noBand && <p className="text-[11px] text-muted">IA-date sensitivity range: {IA_BAND_NOT_AVAILABLE} for {model}</p>}
      </div>
    );
  }
  const envs = isV1(model) ? SCENARIOS : (Object.keys(r.scenarios.values) as (keyof typeof r.scenarios.values)[]);
  // scenario outlook (2021+ entrants) or historical analog (pre-queue): three environments, no headline
  return (
    <div>
      <div className="grid gap-1.5">
        {envs.map((env) => {
          const v = r.scenarios.values[env]?.p_ia_3y;
          return v && typeof v !== "string" ? <BandBar key={env} b={v} label={SCENARIO_SHORT[env] ?? env} display={iaValueText(v, model)} model={model} /> : null;
        })}
      </div>
      <p className="mt-2 text-xs text-muted">
        {f.basis === "historical_analog" ? "Within 3 years of expected queue entry. " : "Within 3 years. "}
        {r.support.copy}
      </p>
    </div>
  );
}

function PairList({ pairs }: { pairs: CompareResult["pairwise"] }) {
  return (
    <ul className="grid gap-1.5">
      {pairs.map((p) => (
        <li key={`${p.a_index}-${p.b_index}`} className="flex flex-wrap items-start gap-2 text-sm">
          <Badge className={`border-transparent ${PAIR_BADGE[p.comparison_status].style}`}>{PAIR_BADGE[p.comparison_status].text}</Badge>
          <span>{pairSentence(p)}</span>
        </li>
      ))}
    </ul>
  );
}

function Row({ label, sub, cells, style }: { label: ReactNode; sub?: string; cells: ReactNode[]; style?: CSSProperties }) {
  return (
    <>
      <div className="border-t border-line py-3 pr-3 text-xs font-medium text-muted" style={style}>
        {label}
        {sub && <span className="mt-0.5 block font-normal">{sub}</span>}
      </div>
      {cells.map((c, i) => (
        <div key={i} className="min-w-0 border-t border-line px-3 py-3 text-sm" style={style}>
          {c}
        </div>
      ))}
    </>
  );
}

function Section({ title, note, n }: { title: string; note?: string; n: number }) {
  return (
    <div className="pt-7 pb-2" style={{ gridColumn: `1 / span ${n + 1}` }}>
      <h3 className="text-base font-semibold">{title}</h3>
      {note && <p className="mt-0.5 max-w-3xl text-xs text-muted">{note}</p>}
    </div>
  );
}

function Wide({ n, children }: { n: number; children: ReactNode }) {
  return <div className="border-t border-line py-3" style={{ gridColumn: `1 / span ${n + 1}` }}>{children}</div>;
}

function differs(recs: ForecastRecord[], get: (r: ForecastRecord) => unknown) {
  return new Set(recs.map((r) => JSON.stringify(get(r)))).size > 1;
}

function Attr({ on, children }: { on: boolean; children: ReactNode }) {
  return <span className={on ? "rounded bg-surface px-1 font-semibold text-foreground" : ""}>{children}</span>;
}

function TimingChart({ recs }: { recs: ForecastRecord[] }) {
  const shown = recs.map((r) => r.timing.ia).filter((t): t is Extract<typeof t, { shown: true }> => t.shown);
  const entries = recs.map((r) => r.project.expected_queue_entry_quarter).filter((q): q is string => !!q);
  if (!shown.length) return <p className="text-sm text-muted">No project has IA timing to show.</p>;
  const lo = Math.min(...shown.map((t) => quarterIndex(t.p10)), ...entries.map(quarterIndex)) - 1;
  const hi = Math.max(...shown.map((t) => quarterIndex(t.p90))) + 1;
  const at = (q: string) => ((quarterIndex(q) - lo) / (hi - lo)) * 100;
  const years: number[] = [];
  for (let y = Math.ceil(lo / 4); (y * 4 - lo) / (hi - lo) <= 0.95; y++) years.push(y);
  return (
    <div className="grid gap-2.5">
      {recs.map((r) => {
        const t = r.timing.ia;
        const entry = r.project.expected_queue_entry_quarter;
        return (
          <div key={r.project.label} className="grid grid-cols-[10rem_minmax(0,1fr)] items-center gap-3">
            <span className="truncate text-sm font-medium">{r.project.label}</span>
            {t.shown ? (
              <div className="relative h-9" role="img" aria-label={`${r.project.label}: ${t.p10} to ${t.p90}, central ${t.p50}`}>
                <span className="absolute inset-x-0 top-[22px] h-px bg-line" />
                {entry && (
                  <span className="absolute top-[14px] h-4 w-px bg-bench" style={{ left: `${at(entry)}%` }} title={`Expected queue entry ${entry}`} />
                )}
                <span className={`absolute top-[17px] h-[11px] rounded-full border ${t.basis === "forecast" ? "border-model/40 bg-model-bg" : "border-dashed border-scen/60 bg-scen-bg"}`}
                  style={{ left: `${at(t.p10)}%`, width: `${at(t.p90) - at(t.p10)}%` }} />
                <span className={`absolute top-[15px] -ml-[7px] size-[14px] rounded-full border-2 border-background ${t.basis === "forecast" ? "bg-model" : "bg-scen"}`} style={{ left: `${at(t.p50)}%` }} />
                <span className="absolute top-0 -translate-x-1/2 text-[11px] whitespace-nowrap text-muted" style={{ left: `${at(t.p10)}%` }}>{quarterLabel(t.p10)}</span>
                <span className="absolute top-0 -translate-x-1/2 text-[11px] font-semibold whitespace-nowrap" style={{ left: `${at(t.p50)}%` }}>{quarterLabel(t.p50)}</span>
                <span className="absolute top-0 -translate-x-1/2 text-[11px] whitespace-nowrap text-muted" style={{ left: `${at(t.p90)}%` }}>{quarterLabel(t.p90)}</span>
              </div>
            ) : (
              <span className="text-sm text-muted">Not shown{t.reason ? `: ${TIMING_REASON[t.reason] ?? t.reason}` : ""}</span>
            )}
          </div>
        );
      })}
      <div className="grid grid-cols-[10rem_minmax(0,1fr)] gap-3">
        <span />
        <div className="relative h-4">
          {years.map((y) => (
            <span key={y} className="absolute font-mono text-[10.5px] text-muted" style={{ left: `${((y * 4 - lo) / (hi - lo)) * 100}%` }}>{y}</span>
          ))}
        </div>
      </div>
    </div>
  );
}

export function Trust({ r }: { r: ForecastRecord }) {
  return (
    <div>
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge className={`border-transparent ${CONFIDENCE_STYLE[r.confidence.overall]}`}>Confidence: {r.confidence.overall.replace("_", " ").toLowerCase()}</Badge>
      </div>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer font-medium text-foreground">Why should I trust this result?</summary>
        <div className="mt-2 grid gap-2 text-muted">
          <p><b className="text-foreground">Support:</b> {SUPPORT_LABEL[r.support.level]}{r.support.reasons.length ? ` — ${r.support.reasons.join(" ")}` : "."}</p>
          {r.confidence.flags.length > 0 && (
            <ul className="grid gap-1">
              {r.confidence.flags.map((f) => (
                <li key={f}><b className="text-foreground">{flagLabel(f)}:</b> {f === "probability_capped" && !iaCapApplies(r.provenance.model_version)
                  ? "At least one IA probability is 40% or higher. The 40%+ display cap was a pjm_beta_v1 convention; this model's value is shown as is."
                  : FLAG_COPY[f] ?? ""}</li>
              ))}
            </ul>
          )}
          <p><b className="text-foreground">How the confidence label was set:</b> {r.confidence.rule_trace.join("; ")}.</p>
          <p><b className="text-foreground">Data:</b> {r.currency.message}</p>
          <p><b className="text-foreground">Queue position:</b> {r.drivers.held_constant.queue_position.note}</p>
          <p className="font-mono text-[10.5px]">{r.provenance.model_version} · output {r.provenance.output_sha256.slice(0, 12)}</p>
        </div>
      </details>
    </div>
  );
}

export function Results({ result, stale, simulation, hideSummary }: { result: CompareResult; stale: boolean; simulation?: ReactNode; hideSummary?: boolean }) {
  const recs = result.projects;
  const n = recs.length;
  const summary = summarize(result.pairwise, recs);
  const model = result.model_version;
  const v1 = isV1(model);
  const scenarioEnvs = v1 ? SCENARIOS : [...new Set(recs.flatMap((r) => Object.keys(r.scenarios.values)))] as (keyof ForecastRecord["scenarios"]["values"])[];
  const native = recs.some((r) => r.outcomes);
  const cols: CSSProperties = { gridTemplateColumns: `10.5rem repeat(${n}, minmax(12rem, 1fr))` };
  return (
    <div className={stale ? "opacity-50" : ""}>
      {!hideSummary && <section className="rounded-xl border border-line p-4" aria-label="Comparison summary">
        <p className="font-mono text-[11px] tracking-widest text-muted uppercase">Summary</p>
        <p className="mt-1 text-lg leading-snug font-semibold">{summary.headline}</p>
        <ul className="mt-1.5 grid gap-0.5 text-xs text-muted">
          {summary.details.map((d) => <li key={d}>{d}</li>)}
        </ul>
      </section>}

      <div className="mt-2 overflow-x-auto">
        <div className="grid min-w-max lg:min-w-0" style={cols}>
          {/* identity */}
          <div />
          {recs.map((r) => (
            <div key={r.project.label} className="px-3 pt-4 pb-3">
              <p className="text-base font-semibold">{r.project.label}</p>
              <p className="mt-0.5 text-xs text-muted">
                {r.project.source === "user_defined_project" ? "Hypothetical project" : `PJM queue record ${r.project.queue_id ?? ""}`}
              </p>
              <div className="mt-2"><BasisBadge r={r} /></div>
              {r.project.source !== "user_defined_project" && (
                <p className="mt-2 rounded bg-warn-bg px-2 py-1 text-[11px] text-warn">Data as of {r.currency.data_asof} · {r.currency.staleness_status}</p>
              )}
            </div>
          ))}
          <Row label="Technology · MW" cells={recs.map((r) => (
            <span key="t"><Attr on={differs(recs, (x) => x.project.tech_group)}>{r.project.technology}</Attr> · <Attr on={differs(recs, (x) => x.project.mw)}>{r.project.mw.toLocaleString("en-US")} MW</Attr></span>
          ))} />
          <Row label="Zone / state" cells={recs.map((r) => <Attr key="z" on={differs(recs, (x) => [x.project.zone, x.project.state])}>{[r.project.zone, r.project.state].filter(Boolean).join(" / ") || "—"}</Attr>)} />
          <Row label="Service · stage" cells={recs.map((r) => (
            <span key="s"><Attr on={differs(recs, (x) => x.project.service_type)}>{r.project.service_type === "unknown" ? "Service unknown" : r.project.service_type}</Attr> · <Attr on={differs(recs, (x) => x.project.current_stage)}>{STAGE_LABEL[r.project.current_stage]}</Attr>
              {r.project.ia_status === "signed_undated" && <span className="block text-xs text-muted">IA executed, date unknown</span>}
              {r.project.current_stage === "pre_queue" ? <span className="block text-xs text-muted">Expected entry {r.project.expected_queue_entry_quarter}</span>
                : r.project.quarters_in_queue != null && <span className="block text-xs text-muted">Entered {r.project.queue_entry_quarter} · {r.project.quarters_in_queue} quarters in queue at {r.currency.forecast_origin}</span>}
            </span>
          ))} />
          <Row label="Support" cells={recs.map((r) => (
            <div key="sup" className="flex flex-wrap gap-1">
              <Badge className="border-line bg-background text-foreground">{SUPPORT_LABEL[r.support.level]}</Badge>
              {r.project.ia_status === "signed_undated" && <Badge className="border-line bg-surface text-muted">IA date unknown: not modelled</Badge>}
            </div>
          ))} />

          {/* IA outlook */}
          <Section n={n} title="Interconnection Agreement outlook" note={v1
            ? "Probability of signing an IA. Bars show the central estimate and the IA-date data-sensitivity range (not statistical confidence). Values of 40% or more display as “40%+”."
            : `Probability of signing an IA (${model}, native values on a 0–100% scale). ${iaBandAvailable(model) ? "Bars show the central estimate and the IA-date data-sensitivity range (not statistical confidence)." : "The IA-date sensitivity range is not available for this model; the dot is the central estimate."}`} />
          <Row label="Chance of reaching IA" sub="within 1, 2, 3 years" cells={recs.map((r) => <IACell key="ia" r={r} />)} />
          <Wide n={n}>
            <p className="mb-2 text-xs font-medium text-muted">How meaningful are the differences?</p>
            <PairList pairs={result.pairwise.filter((p) => ["A_HIGHER", "B_HIGHER", "NOT_DISTINGUISHABLE"].includes(p.comparison_status))} />
            {(() => {
              const rest = result.pairwise.filter((p) => !["A_HIGHER", "B_HIGHER", "NOT_DISTINGUISHABLE"].includes(p.comparison_status));
              if (!rest.length) return null;
              const pairsComparable = rest.length < result.pairwise.length;
              return pairsComparable ? (
                <details className="mt-2">
                  <summary className="cursor-pointer text-xs text-muted">{rest.length} pair{rest.length > 1 ? "s" : ""} not ranked (different basis or not comparable)</summary>
                  <div className="mt-1.5"><PairList pairs={rest} /></div>
                </details>
              ) : <PairList pairs={rest} />;
            })()}
          </Wide>

          {native && (
            <>
              <Section n={n} title="Outcomes over time" note={`${model}: chance of withdrawing before IA, withdrawing after IA, reaching COD, or still waiting, at each horizon. The model's own probabilities (they add to 100%); horizons past the backtested window are flagged.`} />
              <Row label="All outcomes" sub="cumulative, 1–3 years" cells={recs.map((r) => (r.outcomes
                ? <NativeOutcomes key="no" r={r} legend={false} />
                : <span key="no" className="text-muted">—</span>))} />
              <Wide n={n}><OutcomeLegendRow /></Wide>
            </>
          )}

          {/* timing */}
          <Section n={n} title="Expected IA timing" note="Timing among modeled paths reaching IA within 3 years: 80% range with the central quarter. For planned projects the range counts from the expected queue-entry quarter (green tick). Not a predicted date." />
          <Wide n={n}><TimingChart recs={recs} /></Wide>

          {/* scenarios */}
          <Section n={n} title="Scenario robustness" note={v1 ? "The same project under three processing environments. These are scenario conditions, not policy forecasts. Pairwise statuses above use the long-run row."
            : `${model} has a single scenario (its default environment); there are no alternative processing environments to compare.`} />
          {scenarioEnvs.map((env) => (
            <Row key={env} label={SCENARIO_LABEL[env] ?? ((env as string) === "default" ? "Default" : env)} sub={env === "long_run" || (env as string) === "default" ? "default · P(IA within 3 years)" : "P(IA within 3 years)"} cells={recs.map((r) => {
              const v = r.scenarios.values[env];
              if (!v) return <span key={env} className="text-muted">—</span>;
              if (v.p_ia_3y && typeof v.p_ia_3y !== "string") return <b key={env} className="tabular-nums">{iaValueText(v.p_ia_3y, model)}</b>;
              if (typeof v.operation_3y === "string") return <span key={env}><b>{v.operation_3y}</b> <span className="block text-xs text-muted">operation within 3 years (IA signed)</span></span>;
              return <span key={env} className="text-muted">—</span>;
            })} />
          ))}

          {/* peers */}
          <Section n={n} title="Peer context" note="What comparable past projects did. Historical context, not a model probability." />
          <Row label="Historical peers" cells={recs.map((r) => (
            <div key="p">
              <p>{peerSentence(r.peers)}</p>
              {r.peers.status === "shown" && (
                <p className="mt-1 text-xs text-muted">
                  {r.peers.definition} · {r.peers.events.toLocaleString("en-US")} {r.peers.event === "an IA" ? "IAs" : "operations"}
                  {r.peers.fallback_used ? " · technology-only fallback (size group too small)" : ""}
                </p>
              )}
            </div>
          ))} />

          {/* operation */}
          <Section n={n} title="Operation outlook" note={v1 ? "Coarse bands only: operation forecasts are less precise than IA forecasts."
            : "The engine's coarse operation bands; the exact COD probabilities are in “Outcomes over time” above."} />
          <Row label="Reach operation" sub="within 1, 2, 3 years" cells={recs.map((r) => (
            r.forecast.operation ? (
              <div key="o">
                <p className="tabular-nums">{r.forecast.operation.map((o) => o.band).join(" · ")}</p>
                {r.forecast.operation[0]?.basis && <p className="text-xs text-muted">Scenario (long-run)</p>}
                {r.timing.operation.shown && (
                  <p className="mt-1 text-xs text-muted">Timing {quarterLabel(r.timing.operation.p10)} – {quarterLabel(r.timing.operation.p90)}, central {quarterLabel(r.timing.operation.p50)}</p>
                )}
              </div>
            ) : <span key="o" className="text-muted">Not shown</span>
          ))} />

          {/* deadline + confidence */}
          <Section n={n} title="Risks and confidence" />
          <Row label="Deadline exposure" sub="rules-based, not a probability" cells={recs.map((r) => {
            const d = r.drivers.rules_based.deadline;
            return (
              <div key="d">
                <Badge className={d.state === "exposed" ? "border-transparent bg-warn-bg text-warn" : "border-line bg-background text-foreground"}>{DEADLINE_LABEL[d.state]}</Badge>
                <p className="mt-1 text-xs text-muted">{d.basis}</p>
                {d.upcoming.map((u) => <p key={u.when} className="mt-1 text-xs text-muted"><b className="text-foreground">{u.when}:</b> {u.what}</p>)}
              </div>
            );
          })} />
          <Row label="Confidence" cells={recs.map((r) => <Trust key="c" r={r} />)} />
        </div>
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-line pt-4">
        {hideSummary && <p className="w-full text-xs text-muted">{summary.details.join(" ")}</p>}
        {simulation}
        <p className="text-xs text-muted">
          Not compared: {result.excluded_metrics.join(", ")}. Model {result.model_version}, forecast origin {result.forecast_origin}.
        </p>
      </div>
    </div>
  );
}

function OutcomeLegendRow() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted" aria-label="Outcome legend">
      {[["bg-o-wdpre", "Withdraw before IA"], ["bg-o-wdpost", "Withdraw after IA"], ["bg-o-cod", "Reach COD"], ["bg-o-wait", "Still waiting"]].map(([c, l]) => (
        <li key={l} className="flex items-center gap-2"><span className={`inline-block size-3 rounded-[3px] ${c}`} aria-hidden="true" />{l}</li>
      ))}
    </ul>
  );
}

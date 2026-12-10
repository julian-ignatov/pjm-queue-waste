"use client";

import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { NpvByCodChart, PvLossChart, type QuarterRow } from "./FinancialCharts";
import { quarterLabel } from "./format";
import {
  BENCHMARK_YEARS, buildFinancialRequest, fmtUSD, financialReadiness, OPERATING_LIFE_YEARS, pricingProvenance, type FinancialAssumptions,
} from "./financialModel";
import type { ProjectInput, SimulationResult } from "./types";
import { UnvaluedPaths } from "./UnvaluedPaths";

// Financial Impact of COD delay (local research prototype). Display only: the arithmetic runs in
// research/financial_layer/financial_impact. Forecasts and simulation outputs are not changed by anything here.
// Layout: assumptions card -> three headline cards -> per-quarter delay callout -> two chart cards ->
// collapsed detail (value-by-quarter table and research details).
// Used by the Waste Estimator for one saved project and one simulation result; the page owns project selection
// and keeps the developer's assumptions per project.

export type Status = "calculated" | "hypothetical" | "conditional" | "blocked";
const BADGE: Record<Status, string> = {
  calculated: "bg-ok-bg text-ok border-ok/40",
  hypothetical: "bg-scen-bg text-scen border-scen/60 border-dashed",
  conditional: "bg-model-bg text-model border-model/40",
  blocked: "bg-warn-bg text-warn border-warn/40",
};
export const Badge = ({ s }: { s: Status }) => (
  <span className={`ml-1.5 inline-flex rounded border px-1.5 py-px text-[10.5px] font-medium align-middle ${BADGE[s]}`}>{s}</span>
);

/* eslint-disable @typescript-eslint/no-explicit-any */
export type FinResult = Record<string, any>;

export function Stat({ label, value, sub, status }: { label: string; value: string; sub?: string; status: Status }) {
  return (
    <div className="rounded-xl border border-line p-3">
      <p className="text-xs text-muted">{label}<Badge s={status} /></p>
      <p className="mt-1 text-base font-semibold tabular-nums">{value}</p>
      {sub && <p className="mt-0.5 text-[11px] text-muted">{sub}</p>}
    </div>
  );
}

export function Headline({ label, value, sub, tone, stripe, qualifier }: { label: string; value: string; sub: ReactNode; tone?: "loss" | "gain"; stripe: string; qualifier?: string }) {
  const color = tone === "loss" ? "text-[var(--loss)]" : tone === "gain" ? "text-accent" : "";
  return (
    <section className="relative overflow-hidden rounded-2xl border border-line bg-panel p-5">
      <span className="absolute inset-x-0 top-0 h-0.5" style={{ background: stripe }} aria-hidden="true" />
      <p className="text-sm text-muted">{label}</p>
      {qualifier && <span className="mt-1.5 inline-flex rounded-full border border-line px-2 py-0.5 text-[10.5px] text-muted">{qualifier}</span>}
      <p className={`mt-2 text-4xl font-semibold tracking-tight tabular-nums ${color}`}>{value}</p>
      <div className="mt-2 text-xs leading-relaxed text-muted">{sub}</div>
    </section>
  );
}

export function Field({ label, unit, children }: { label: string; unit?: string; children: ReactNode }) {
  return (
    <label className="grid gap-1.5">
      <span className="text-xs text-muted">{label}</span>
      <span className="flex items-center rounded-lg border border-line bg-background focus-within:border-accent">
        {children}
        {unit && <span className="pr-3 text-xs text-muted">{unit}</span>}
      </span>
    </label>
  );
}

export function FinancialImpactPanel({ result, project, assumptions: a, onAssumptionsChange, onResult }: {
  result: SimulationResult; project: ProjectInput; assumptions: FinancialAssumptions; onAssumptionsChange: (a: FinancialAssumptions) => void;
  /** Ticket 25: the Cost screen's two-project summary reads each panel's latest result (null when cleared). */
  onResult?: (r: FinResult | null) => void;
}) {
  const label = project.label;
  const [research, setResearch] = useState(false);
  const [pjmPrices, setPjmPrices] = useState(true);   // is the local validated PJM price copy on this machine?
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [out, setOut] = useState<FinResult | null>(null);
  useEffect(() => { onResult?.(out); }, [out, onResult]);

  useEffect(() => {
    fetch("/api/compare/financial").then((r) => r.json())
      .then((d) => { setResearch(!!d.research_mode); setPjmPrices(d.pjm_prices_available !== false); })
      .catch(() => setResearch(false));
  }, []);

  const sp = result.projects.find((p) => p.label === label);
  const ready = financialReadiness(project, sp);
  const set = (patch: Partial<FinancialAssumptions>) => { onAssumptionsChange({ ...a, ...patch }); setOut(null); };

  async function calculate() {
    if (!sp || !ready.ok) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await fetch("/api/compare/financial", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildFinancialRequest(project, sp, result, a)),
      });
      const d = await r.json();
      setResearch(!!d.research_mode);
      if (d.ok) setOut(d.result);
      else { setErr(d.error); setOut(null); }
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy(false);
    }
  }

  const input = "w-full min-w-0 bg-transparent px-3 py-2 text-sm tabular-nums outline-none";
  const r = out;
  const pv = r?.pv_loss;
  const shown = pv?.status === "calculated";
  const rows: QuarterRow[] = shown ? [...pv.by_quarter].sort((x: QuarterRow, y: QuarterRow) => x.cod_quarter.localeCompare(y.cod_quarter)) : [];
  const lastQ = sp?.quarter_axis?.labels.at(-1);
  const band = r?.censoring?.operation_band;
  const opT = sp?.operation_timing;
  const pjmPrice = a.price_basis === "historical_zonal_da";
  const priceUsed = r?.price?.status === "available" ? r.price : null;
  const priceText = priceUsed
    ? priceUsed.basis === "historical_zonal_da"
      ? `PJM ${priceUsed.zone} day-ahead average, ${priceUsed.years[0]}–${priceUsed.years[1]}`
      : "your own price"
    : null;
  const valuedPaths = opT?.shown ? opT.event_count : null;
  const horizonYears = result.horizon_quarters / 4;
  const horizonText = `${Number.isInteger(horizonYears) ? horizonYears : horizonYears.toFixed(1)}-year`;
  const byText = lastQ ? quarterLabel(lastQ) : "the horizon end";

  // CSV of the table exactly as shown (the calculation's own per-quarter values)
  function downloadCsv() {
    if (!r) return;
    const head = ["cod_quarter", "share_of_valued_paths", "delay_quarters_vs_reference", "operating_cf_pv_at_cod_usd", "pv_loss_vs_reference_usd"];
    const lines = rows.map((q) => [q.cod_quarter, q.conditional_share.toFixed(6), Math.round(q.delay_years * 4), q.npv_at_cod.toFixed(2), q.pv_loss.toFixed(2)].join(","));
    const note = `# ${label}; reference COD ${r.timing.reference_cod}; shares among ${valuedPaths ?? "?"} of ${result.n_paths} paths reaching COD by ${lastQ ?? "horizon end"}; simulation ${result.simulation_id}; illustrative, operating cash flow only (no capex)`;
    const url = URL.createObjectURL(new Blob([[note, head.join(","), ...lines].join("\n") + "\n"], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${label.replace(/[^\w.-]+/g, "_")}_cod_valuation.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="grid gap-4" aria-labelledby="fin-impact-title">
      {/* assumptions */}
      <section className="rounded-2xl border border-line bg-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id="fin-impact-title" className="text-[15px] font-semibold">Your financial assumptions</h3>
          <span className="rounded-full border border-line px-2.5 py-0.5 text-[11px] text-muted">Research estimate · illustrative</span>
        </div>
        <p className="mt-1 text-xs text-muted" role="note">
          Modeled market revenue, not actual or contractual revenue. Excludes PPAs, capacity payments, RECs, tax credits and capex.
        </p>

        {!ready.ok ? (
          <p className="mt-4 rounded-xl border border-line px-4 py-3 text-sm text-muted" role="status">{ready.reason}</p>
        ) : (
          <>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <span className="text-xs text-muted">Electricity price</span>
              <div role="radiogroup" aria-label="Electricity price source" className="inline-flex rounded-lg border border-line p-0.5 text-sm">
                {([["historical_zonal_da", "PJM zonal price"], ["user_entered", "My own price"]] as const).map(([v, l]) => (
                  <button key={v} type="button" role="radio" aria-checked={a.price_basis === v}
                    onClick={() => set({ price_basis: v, price_basis_set: true })}
                    className={`rounded-md px-3 py-1 ${a.price_basis === v ? "bg-accent-bg font-medium text-foreground" : "text-muted hover:text-foreground"}`}>
                    {l}
                  </button>
                ))}
              </div>
              <span className="text-xs text-muted">
                {pjmPrice
                  ? <>PJM day-ahead LMP for <b className="text-foreground">{ready.zoneId}</b>, hour-weighted average {BENCHMARK_YEARS} (validated zonal aggregate pricing node, {pricingProvenance(project)}). Not a forecast or a captured price.</>
                  : "A flat price you choose, applied to every operating year."}
              </span>
            </div>
            {pjmPrice && (!pjmPrices || !research) && (
              <p className="mt-2 text-xs text-warn" role="status">
                {!pjmPrices ? "PJM price data isn't on this machine. Use your own price." : "Historical PJM prices are available only in local research mode. Use your own price."}
              </p>
            )}
            <div className="mt-4 grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
              <Field label="Capacity factor" unit="%">
                <input className={input} inputMode="decimal" value={a.capacity_factor_pct} placeholder="e.g. 22" onChange={(e) => set({ capacity_factor_pct: e.target.value })} />
              </Field>
              {pjmPrice ? (
                <div className="grid gap-1.5">
                  <span className="text-xs text-muted">Price</span>
                  <span className="flex items-center justify-between rounded-lg border border-line bg-surface/50 px-3 py-2 text-sm tabular-nums">
                    {priceUsed?.basis === "historical_zonal_da" ? <b>${priceUsed.value.toFixed(2)}</b> : <span className="text-muted">PJM {ready.zoneId}</span>}
                    <span className="text-xs text-muted">$/MWh</span>
                  </span>
                </div>
              ) : (
                <Field label="Your price" unit="$/MWh">
                  <input className={input} inputMode="decimal" value={a.user_price_per_mwh} placeholder="e.g. 40" aria-label="Your electricity price in dollars per MWh"
                    onChange={(e) => set({ user_price_per_mwh: e.target.value })} />
                </Field>
              )}
              <Field label="Operating margin" unit="%">
                <input className={input} inputMode="decimal" value={a.operating_margin_pct} placeholder="e.g. 60" onChange={(e) => set({ operating_margin_pct: e.target.value })} />
              </Field>
              <Field label="Discount rate" unit="%">
                <input className={input} inputMode="decimal" value={a.discount_rate_pct} placeholder="e.g. 8" onChange={(e) => set({ discount_rate_pct: e.target.value })} />
              </Field>
              <Field label="Your reference COD (assumption)">
                <input className={`${input} font-mono`} value={a.reference_cod_quarter} placeholder="e.g. 2027Q2" onChange={(e) => set({ reference_cod_quarter: e.target.value })} />
              </Field>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button type="button" onClick={calculate} disabled={busy}
                className="rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-background transition hover:brightness-110 disabled:opacity-40">
                {busy ? "Calculating…" : r ? "Recalculate" : "Calculate cost of delay"}
              </button>
              <span className="text-xs text-muted">{OPERATING_LIFE_YEARS}-year operating life (fixed){pjmPrice ? " · flat historical price, no future price changes" : ""}</span>
              {err && <span className="text-sm text-warn" role="alert">{err}</span>}
            </div>
          </>
        )}
        {ready.ok && r?.status === "disabled" && <p className="mt-3 text-sm text-muted">{r.reason}</p>}
      </section>

      {ready.ok && r?.status === "ok" && (
        <div className="grid gap-4" aria-live="polite">
          <div className="grid gap-4 md:grid-cols-3">
            <Headline label="Annual operating cash flow" stripe="var(--accent)"
              value={r.revenue.status === "calculated" ? fmtUSD(r.revenue.annual_operating_cash_flow) : "—"}
              sub={r.revenue.status === "calculated"
                ? `${Math.round(r.generation.annual_mwh).toLocaleString("en-US")} MWh × $${Number(r.price.value).toFixed(2)}/MWh (${priceText}) × ${(r.inputs.operating_margin * 100).toFixed(0)}% margin`
                : r.revenue.reason} />
            <Headline label={`Operating cash-flow PV at reference COD (${quarterLabel(r.timing.reference_cod)})`} stripe="var(--proj-2)"
              value={shown ? fmtUSD(pv.pv_reference) : "—"}
              sub={shown ? `${r.timing.operating_life_years} years of operating cash flow discounted at ${(r.inputs.discount_rate * 100).toFixed(1)}%. Excludes construction costs, financing, taxes and other project cash flows, so it is not a project NPV.` : pv?.reason ?? ""} />
            <Headline label={valuedPaths != null ? "Expected PV loss if built" : "Expected PV loss from delay"}
              qualifier={valuedPaths != null
                ? `${Math.round((valuedPaths / result.n_paths) * 100)}% of simulated futures reach COD within ${result.horizon_quarters} quarters`
                : `Conditional on COD by ${byText}`} stripe="var(--loss)" tone={shown ? (pv.mean < 0 ? "gain" : "loss") : undefined}
              value={shown ? fmtUSD(pv.mean) : "—"}
              sub={shown ? (
                <>
                  Average over the {valuedPaths != null ? <b className="text-foreground">{valuedPaths.toLocaleString("en-US")} of {result.n_paths.toLocaleString("en-US")}</b> : "simulated"} paths
                  {valuedPaths != null && ` (${((valuedPaths / result.n_paths) * 100).toFixed(1)}%)`} that reach COD within the {horizonText} simulation horizon.
                  Paths reaching COD later are not valued, so this is not an unconditional expected loss.
                  {pv.mean < 0 && " Negative: on these paths COD is, on average, earlier than your reference."}
                </>
              ) : "Not available"} />
          </div>
          {shown && sp && <UnvaluedPaths sp={sp} res={result} />}
          {r.revenue.sign_note && <p className="text-xs text-warn">{r.revenue.sign_note}</p>}

          {shown && (
            <>
              <p className="rounded-2xl border border-accent-line bg-accent-bg/60 px-5 py-3.5 text-sm">
                Each quarter of delay past <b>{quarterLabel(r.timing.reference_cod)}</b> costs about{" "}
                <b className="tabular-nums text-[var(--loss)]">{fmtUSD(pv.loss_per_quarter_of_delay)}</b>
                {pv.pv_reference > 0 && <span className="text-muted"> ({((pv.loss_per_quarter_of_delay / pv.pv_reference) * 100).toFixed(1)}% of operating cash-flow PV)</span>}.{" "}
                <a href="#cod-valuation-table" className="text-accent underline-offset-2 hover:underline">Quarter-by-quarter values ↓</a>
              </p>
              <section id="cod-valuation-table" className="scroll-mt-4 rounded-2xl border border-line bg-panel p-5" aria-labelledby="cod-valuation-title">
                <div className="flex flex-wrap items-baseline justify-between gap-3">
                  <div>
                    <h3 id="cod-valuation-title" className="text-[15px] font-semibold">Value by simulated COD quarter</h3>
                    <p className="mt-0.5 text-xs text-muted">
                      Share of valued paths is among the {valuedPaths != null ? `${valuedPaths.toLocaleString("en-US")} paths` : "paths"} that reach COD by {byText}
                      {/* Ticket 21: the exact share (same as the headline); the coarse v1 band said "under 5%" for a 40-quarter run */}
                      {valuedPaths != null ? <> ({((valuedPaths / result.n_paths) * 100).toFixed(1)}% of all paths)</> : band && <> ({band} of all paths)</>}; later paths are not valued.
                    </p>
                  </div>
                  <button type="button" onClick={downloadCsv} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:bg-surface">Download CSV</button>
                </div>
                <div className="mt-3 max-h-[28rem] overflow-auto rounded-xl border border-line">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0 bg-surface text-left text-xs text-muted">
                        <tr>
                          <th className="px-3 py-2 font-medium">COD quarter</th>
                          <th className="px-3 py-2 font-medium">Share of valued paths</th>
                          <th className="px-3 py-2 font-medium">Delay vs reference</th>
                          <th className="px-3 py-2 text-right font-medium">Operating cash-flow PV at this COD</th>
                          <th className="px-3 py-2 text-right font-medium">PV loss vs reference</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((q) => {
                          const isRef = q.cod_quarter === r.timing.reference_cod;
                          const qs = Math.round(q.delay_years * 4);
                          return (
                            <tr key={q.cod_quarter} className={`border-t border-line ${isRef ? "bg-accent-bg font-semibold" : ""}`}>
                              <td className="px-3 py-1.5 font-mono">
                                {quarterLabel(q.cod_quarter)}{isRef && <span className="ml-2 font-sans text-[11px] text-accent">reference</span>}
                              </td>
                              <td className="px-3 py-1.5">
                                <span className="flex items-center gap-2 tabular-nums">
                                  <span className="inline-block h-1.5 rounded-full bg-accent" aria-hidden="true"
                                    style={{ width: `${Math.max(q.conditional_share * 240, 2)}px` }} />
                                  {(q.conditional_share * 100).toFixed(1)}%
                                </span>
                              </td>
                              <td className="px-3 py-1.5 tabular-nums">{qs === 0 ? "—" : `${qs > 0 ? "+" : "−"}${Math.abs(qs)} q`}</td>
                              <td className="px-3 py-1.5 text-right tabular-nums">{fmtUSD(q.npv_at_cod)}</td>
                              <td className={`px-3 py-1.5 text-right tabular-nums ${q.pv_loss > 0 ? "text-[var(--loss)]" : q.pv_loss < 0 ? "text-accent" : ""}`}>
                                {fmtUSD(q.pv_loss)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
              </section>
              <div className="grid gap-4 lg:grid-cols-2">
                <section className="rounded-2xl border border-line bg-panel p-5">
                  <NpvByCodChart rows={rows} referenceQuarter={r.timing.reference_cod} npvReference={pv.pv_reference} />
                </section>
                <section className="rounded-2xl border border-line bg-panel p-5">
                  <PvLossChart rows={rows} referenceQuarter={r.timing.reference_cod} />
                </section>
              </div>
            </>
          )}
          {!shown && pv?.reason && <p className="rounded-xl border border-line px-4 py-3 text-sm text-muted" role="status">{pv.reason}</p>}

          <details className="group rounded-2xl border border-line bg-panel">
            <summary className="flex cursor-pointer list-none items-center gap-3 px-5 py-4 [&::-webkit-details-marker]:hidden">
              <span className="text-lg leading-none text-muted transition group-open:rotate-90" aria-hidden="true">›</span>
              <span className="font-semibold">Detailed analysis</span>
              <span className="hidden truncate text-sm text-muted sm:inline">Conditional loss percentiles, generation and method notes</span>
            </summary>
            <div className="grid gap-5 border-t border-line px-5 py-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {shown && (
                  <>
                    <Stat label="PV loss, 10th percentile (paths reaching COD)" status="conditional" value={fmtUSD(pv.p10)} />
                    <Stat label="PV loss, median (paths reaching COD)" status="conditional" value={fmtUSD(pv.p50)} />
                    <Stat label="PV loss, 90th percentile (paths reaching COD)" status="conditional" value={fmtUSD(pv.p90)} />
                    {pv.censored_lower_bound && <Stat label="Later paths: loss at least" status="conditional"
                      value={fmtUSD(pv.censored_lower_bound.pv_loss_if_cod_at_earliest)}
                      sub={`if COD were ${quarterLabel(pv.censored_lower_bound.earliest_possible_cod)} (a bound)`} />}
                  </>
                )}
                <Stat label="Annual generation" status="calculated" value={`${Math.round(r.generation.annual_mwh).toLocaleString("en-US")} MWh`}
                  sub="MW × 8,760 × capacity factor" />
                {r.revenue.status === "calculated" && <Stat label="Annual market revenue" status="hypothetical"
                  value={fmtUSD(r.revenue.annual_gross_revenue)} sub={priceUsed?.basis === "historical_zonal_da" ? "flat historical zonal price" : "flat hypothetical price"} />}
              </div>
              <ul className="grid gap-1 text-xs text-muted">
                <li>Valuation date: {r.timing.valuation_date}. Both streams discounted to it; COD at the start of its quarter; cash flows at the end of each operating year.</li>
                <li>The simulation ({result.model_version}) follows paths for {result.horizon_quarters} quarters; paths without COD in that window (withdrawn or still unresolved) are excluded (not zero loss, no invented dates).</li>
                <li>Price: {priceUsed?.basis === "historical_zonal_da" ? `${priceUsed.source}; ${priceUsed.definition}; pricing node ${priceUsed.pnode_name} (${priceUsed.pricing_pnode_id}), ${Number(priceUsed.hours).toLocaleString("en-US")} hours. ${priceUsed.label}.` : "your own flat price."} Not modeled: RECs, nodal and real-time prices, the technology&apos;s generation-weighted (captured) price, curtailment, future price changes.</li>
                <li className="font-mono text-[10.5px]">{r.calc_version}{research ? " · local research mode" : ""}</li>
              </ul>
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

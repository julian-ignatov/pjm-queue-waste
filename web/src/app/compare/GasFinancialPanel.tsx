"use client";

import { useEffect, useState } from "react";
import { NpvByCodChart, PvLossChart, type QuarterRow } from "./FinancialCharts";
import { Badge, Field, Headline, Stat } from "./FinancialImpactPanel";
import { quarterLabel } from "./format";
import {
  buildFinancialRequest, DEFAULT_GAS_ESCALATION_PCT, financialReadiness, fmtUSD, GAS_CONFIGURATIONS, GAS_PRICE_SCENARIOS,
  gasCapacityEligibility, LONG_RUN_CAPACITY, projectMw, projectServiceType, type FinancialAssumptions,
} from "./financialModel";
import type { ProjectInput, SimulationResult } from "./types";

// Combined-cycle gas: Financial Impact of COD delay (local research mode only). Display only: the dispatch-based annual
// cash flows and the nominal year-by-year discounting run in research/financial_layer/gas_cashflow (adapter) via
// /api/compare/financial. Same COD distribution, readiness rules and charts as the solar/wind panel.

/* eslint-disable @typescript-eslint/no-explicit-any */
type GasResult = Record<string, any>;

const sel = "w-full min-w-0 bg-transparent px-3 py-2 text-sm outline-none";
const input = "w-full min-w-0 bg-transparent px-3 py-2 text-sm tabular-nums outline-none";

function Select<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string;
}) {
  return (
    <select className={sel} aria-label={label} value={value} onChange={(e) => onChange(e.target.value as T)}>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

function Row({ label, first, base, strong, note, status }: {
  label: string; first: number | null; base: number | null; strong?: boolean; note?: string; status?: "calculated" | "hypothetical";
}) {
  return (
    <tr className={`border-t border-line ${strong ? "bg-surface/60 font-semibold" : ""}`}>
      <td className="px-3 py-2">{label}{status && <Badge s={status} />}{note && <span className="ml-2 text-[11px] font-normal text-muted">{note}</span>}</td>
      <td className="px-3 py-2 text-right tabular-nums">{first == null ? "—" : fmtUSD(first)}</td>
      <td className="px-3 py-2 text-right tabular-nums">{base == null ? "—" : fmtUSD(base)}</td>
    </tr>
  );
}

export function GasFinancialPanel({ result, project, assumptions: a, onAssumptionsChange }: {
  result: SimulationResult; project: ProjectInput; assumptions: FinancialAssumptions; onAssumptionsChange: (a: FinancialAssumptions) => void;
}) {
  const label = project.label;
  const [research, setResearch] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [out, setOut] = useState<GasResult | null>(null);

  useEffect(() => {
    fetch("/api/compare/financial").then((r) => r.json()).then((d) => setResearch(!!d.research_mode)).catch(() => setResearch(false));
  }, []);

  const sp = result.projects.find((p) => p.label === label);
  const ready = financialReadiness(project, sp);
  const set = (patch: Partial<FinancialAssumptions>) => { onAssumptionsChange({ ...a, ...patch }); setOut(null); };
  const conf = a.gas_configuration ?? "";
  const scenario = a.gas_price_scenario ?? "average_2019_2025";
  const longRun = a.gas_long_run_capacity ?? "lr_cp_history";
  const service = projectServiceType(project);
  const elig = gasCapacityEligibility(project, a);
  const mw = projectMw(project);
  const notCC = conf !== "" && conf !== "combined_cycle";

  async function calculate() {
    if (!sp || !ready.ok || conf !== "combined_cycle") return;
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

  const r = out;
  const pv = r?.pv_loss;
  const shown = pv?.status === "calculated";
  const rows: QuarterRow[] = shown ? [...pv.by_quarter].sort((x: QuarterRow, y: QuarterRow) => x.cod_quarter.localeCompare(y.cod_quarter)) : [];
  const opT = sp?.operation_timing;
  const valuedPaths = opT?.shown ? opT.event_count : null;
  const fy = r?.first_operating_year_nominal_usd;
  const bl = r?.baseline_2025usd_per_kw_yr;
  const perYear = (v: number | undefined) => (v == null ? null : v * mw * 1000);
  const cap = r?.capacity;
  const firstYear = r ? Math.floor(r.schedule_reference_cod_usd?.[0]?.period_start ?? 0) : null;

  return (
    <div className="grid gap-4" aria-labelledby="gas-fin-title">
      {/* assumptions */}
      <section className="rounded-2xl border border-line bg-panel p-5">
        <h3 id="gas-fin-title" className="text-[15px] font-semibold">Assumptions · Combined-Cycle Gas</h3>

        {!ready.ok ? (
          <p className="mt-4 rounded-xl border border-line px-4 py-3 text-sm text-muted" role="status">{ready.reason}</p>
        ) : research === false ? (
          <p className="mt-4 rounded-xl border border-line px-4 py-3 text-sm text-muted" role="status">
            Gas valuation isn&apos;t available here.
          </p>
        ) : (
          <>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Plant type">
                <select className={sel} aria-label="Gas plant type" value={conf} onChange={(e) => set({ gas_configuration: e.target.value as FinancialAssumptions["gas_configuration"] })}>
                  <option value="">Select plant type…</option>
                  {GAS_CONFIGURATIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </Field>
              <Field label="Price scenario">
                <Select label="Historical price scenario" value={scenario} options={GAS_PRICE_SCENARIOS} onChange={(v) => set({ gas_price_scenario: v })} />
              </Field>
              <Field label="Capacity price after 2028/29">
                <Select label="Long-run capacity revenue" value={longRun} options={LONG_RUN_CAPACITY} onChange={(v) => set({ gas_long_run_capacity: v })} />
              </Field>
              <Field label="Capacity eligibility">
                <select className={sel} aria-label="Capacity eligibility" value={a.gas_capacity_eligibility ?? ""}
                  onChange={(e) => set({ gas_capacity_eligibility: e.target.value as FinancialAssumptions["gas_capacity_eligibility"] })}>
                  <option value="">{service ? `From service type (${service})` : "Choose…"}</option>
                  <option value="capacity_rights">Capacity rights (CIRs)</option>
                  <option value="eris">Energy only (ERIS): no capacity revenue</option>
                </select>
              </Field>
              <Field label="Discount rate" unit="%">
                <input className={input} inputMode="decimal" value={a.discount_rate_pct} placeholder="e.g. 8" onChange={(e) => set({ discount_rate_pct: e.target.value })} />
              </Field>
              <Field label="Target COD">
                <input className={`${input} font-mono`} value={a.reference_cod_quarter} placeholder="e.g. 2029Q1" onChange={(e) => set({ reference_cod_quarter: e.target.value })} />
              </Field>
            </div>
            {notCC && (
              <p className="mt-3 rounded-xl border border-warn/40 bg-warn-bg px-4 py-3 text-sm text-warn" role="status">
                Only combined-cycle plants can be valued.
              </p>
            )}
            {!elig && <p className="mt-3 text-xs text-warn" role="status">Choose capacity eligibility.</p>}
            <details className="mt-3 rounded-xl border border-line px-4 py-2.5">
              <summary className="cursor-pointer text-xs text-muted">More assumptions</summary>
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                <Field label="Annual cash-flow escalation" unit="%">
                  <input className={input} inputMode="decimal" value={a.gas_escalation_pct ?? DEFAULT_GAS_ESCALATION_PCT}
                    onChange={(e) => set({ gas_escalation_pct: e.target.value })} />
                </Field>
              </div>
            </details>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button type="button" onClick={calculate} disabled={busy || conf !== "combined_cycle" || !elig}
                className="rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-background transition hover:brightness-110 disabled:opacity-40">
                {busy ? "Calculating…" : r ? "Recalculate" : "Calculate cost of delay"}
              </button>
              {err && <span className="text-sm text-warn" role="alert">{err}</span>}
            </div>
          </>
        )}
        {ready.ok && r && r.status !== "ok" && <p className="mt-3 rounded-xl border border-line px-4 py-3 text-sm text-muted" role="status">{r.reason}</p>}
      </section>

      {ready.ok && r?.status === "ok" && (
        <div className="grid gap-4" aria-live="polite">
          {r.warnings?.length > 0 && (
            <ul className="rounded-xl bg-warn-bg px-4 py-2.5 text-xs text-warn">{r.warnings.map((w: string) => <li key={w}>⚠ {w}</li>)}</ul>
          )}
          <div className="grid gap-4 md:grid-cols-3">
            <Headline label={`Annual operating cash flow (${firstYear})`} stripe="var(--accent)"
              value={fmtUSD(fy.operating_cash_flow)}
              sub={<>Energy {fmtUSD(fy.energy_margin)} + capacity {fmtUSD(fy.capacity_revenue)} − fixed O&amp;M {fmtUSD(fy.fixed_om)}</>} />
            <Headline label={`Value at target COD (${quarterLabel(r.timing.reference_cod)})`} stripe="var(--proj-2)"
              value={fmtUSD(pv.pv_reference)}
              sub={`${r.timing.operating_life_years} years of operating cash flow at ${(r.inputs.discount_rate * 100).toFixed(1)}%`} />
            <Headline label="Expected loss from delay" stripe="var(--loss)"
              tone={shown ? (pv.mean < 0 ? "gain" : "loss") : undefined} value={shown ? fmtUSD(pv.mean) : "—"}
              sub={shown
                ? valuedPaths != null ? `If the project reaches COD (${Math.round((valuedPaths / result.n_paths) * 100)}% chance)` : "If the project reaches COD"
                : pv?.reason ?? "Not available"} />
          </div>

          {/* components */}
          <section className="rounded-2xl border border-line bg-panel p-5" aria-labelledby="gas-components">
            <h3 id="gas-components" className="text-[15px] font-semibold">Annual Cash-Flow Components</h3>
            <div className="mt-3 overflow-auto rounded-xl border border-line">
              <table className="w-full text-sm">
                <thead className="bg-surface text-left text-xs text-muted">
                  <tr>
                    <th className="px-3 py-2 font-medium">Component</th>
                    <th className="px-3 py-2 text-right font-medium">First year ({firstYear})</th>
                    <th className="px-3 py-2 text-right font-medium">Long run (2025 $)</th>
                  </tr>
                </thead>
                <tbody>
                  <Row label="Electricity revenue" first={fy.energy_revenue} base={perYear(bl.energy_revenue)} />
                  <Row label="− Fuel expense" first={-fy.fuel_expense} base={perYear(-bl.fuel_expense)} />
                  <Row label="− Variable O&M" first={-fy.vom_expense} base={perYear(-bl.vom_expense)} />
                  <Row label="Energy margin" first={fy.energy_margin} base={perYear(bl.energy_contribution_margin)} strong />
                  <Row label="+ Capacity revenue" first={fy.capacity_revenue} base={perYear(bl.long_run_capacity)} />
                  <Row label="− Fixed O&M" first={-fy.fixed_om} base={perYear(-bl.fixed_om)} />
                  <Row label="Annual operating cash flow" first={fy.operating_cash_flow} base={perYear(bl.operating_cash_flow_long_run)} strong />
                </tbody>
              </table>
            </div>
          </section>

          {/* capacity */}
          <section className="rounded-2xl border border-line bg-panel p-5" aria-labelledby="gas-capacity">
            <h3 id="gas-capacity" className="text-[15px] font-semibold">Capacity Revenue</h3>
            {!cap.eligible ? (
              <p className="mt-2 text-sm text-muted">Energy only (ERIS): no capacity revenue.</p>
            ) : (
              <div className="mt-3 grid gap-4 lg:grid-cols-[3fr_2fr]">
                <div className="overflow-auto rounded-xl border border-line">
                  <table className="w-full text-sm">
                    <thead className="bg-surface text-left text-xs text-muted">
                      <tr><th className="px-3 py-2 font-medium">Delivery year</th><th className="whitespace-nowrap px-3 py-2 text-right font-medium">$/MW-day</th>
                        <th className="px-3 py-2 text-right font-medium">Gas CC ELCC</th><th className="whitespace-nowrap px-3 py-2 text-right font-medium">Per MW-year</th></tr>
                    </thead>
                    <tbody>
                      {cap.cleared_delivery_years.map((d: any) => (
                        <tr key={d.delivery_year} className="border-t border-line">
                          <td className="px-3 py-1.5 font-mono">{d.delivery_year}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">${d.price_usd_per_mw_day.toFixed(2)}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">{Math.round(d.elcc * 100)}%</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">{fmtUSD(d.usd_per_kw_yr_nameplate * 1000)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="rounded-xl border border-line bg-surface/40 p-4 text-sm">
                  <p className="text-sm text-muted">From June 2029 (assumed)</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">{fmtUSD(cap.long_run_2025usd_per_kw_yr * 1000)}<span className="text-sm font-normal text-muted"> per MW-year (2025 $)</span></p>
                </div>
              </div>
            )}
          </section>

          {shown && (
            <>
              <p className="rounded-2xl border border-accent-line bg-accent-bg/60 px-5 py-3.5 text-sm">
                Each quarter of delay past <b>{quarterLabel(r.timing.reference_cod)}</b> costs about{" "}
                <b className="tabular-nums text-[var(--loss)]">{fmtUSD(pv.loss_per_quarter_of_delay)}</b>.
              </p>
              <div className="grid gap-4 lg:grid-cols-2">
                <section className="rounded-2xl border border-line bg-panel p-5">
                  <NpvByCodChart rows={rows} referenceQuarter={r.timing.reference_cod} npvReference={pv.pv_reference} />
                </section>
                <section className="rounded-2xl border border-line bg-panel p-5">
                  <PvLossChart rows={rows} referenceQuarter={r.timing.reference_cod} />
                </section>
              </div>
              <details className="group rounded-2xl border border-line bg-panel p-5">
                <summary className="cursor-pointer font-semibold">Quarter by quarter</summary>
                <div className="mt-3 max-h-[28rem] overflow-auto rounded-xl border border-line">
                  <table className="w-full text-sm">
                    <thead className="sticky top-0 bg-surface text-left text-xs text-muted">
                      <tr><th className="px-3 py-2 font-medium">COD quarter</th><th className="px-3 py-2 font-medium">Likelihood</th>
                        <th className="px-3 py-2 font-medium">Delay</th><th className="px-3 py-2 text-right font-medium">Value at this COD</th>
                        <th className="px-3 py-2 text-right font-medium">Loss vs target</th></tr>
                    </thead>
                    <tbody>
                      {rows.map((q) => {
                        const qs = Math.round(q.delay_years * 4);
                        const isRef = q.cod_quarter === r.timing.reference_cod;
                        return (
                          <tr key={q.cod_quarter} className={`border-t border-line ${isRef ? "bg-accent-bg font-semibold" : ""}`}>
                            <td className="px-3 py-1.5 font-mono">{quarterLabel(q.cod_quarter)}{isRef && <span className="ml-2 font-sans text-[11px] text-accent">target</span>}</td>
                            <td className="px-3 py-1.5 tabular-nums">{(q.conditional_share * 100).toFixed(1)}%</td>
                            <td className="px-3 py-1.5 tabular-nums">{qs === 0 ? "—" : `${qs > 0 ? "+" : "−"}${Math.abs(qs)} q`}</td>
                            <td className="px-3 py-1.5 text-right tabular-nums">{fmtUSD(q.npv_at_cod)}</td>
                            <td className={`px-3 py-1.5 text-right tabular-nums ${q.pv_loss > 0 ? "text-[var(--loss)]" : q.pv_loss < 0 ? "text-accent" : ""}`}>{fmtUSD(q.pv_loss)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </details>
            </>
          )}

          {/* sensitivities */}
          {r.sensitivities && (
            <section className="rounded-2xl border border-line bg-panel p-5" aria-labelledby="gas-sens">
              <h3 id="gas-sens" className="text-[15px] font-semibold">Sensitivities</h3>
              <div className="mt-3 overflow-auto rounded-xl border border-line">
                <table className="w-full text-sm">
                  <thead className="bg-surface text-left text-xs text-muted">
                    <tr><th className="px-3 py-2 font-medium">Case</th><th className="px-3 py-2 text-right font-medium">Operating cash-flow PV</th>
                      <th className="px-3 py-2 text-right font-medium">Change</th><th className="px-3 py-2 text-right font-medium">Expected PV loss</th></tr>
                  </thead>
                  <tbody>
                    <tr className="border-t border-line bg-surface/60 font-semibold"><td className="px-3 py-1.5">Your assumptions</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{fmtUSD(pv.pv_reference)}</td><td className="px-3 py-1.5 text-right">—</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{shown ? fmtUSD(pv.mean) : "—"}</td></tr>
                    {r.sensitivities.map((s: any) => (
                      <tr key={s.case} className="border-t border-line">
                        <td className="px-3 py-1.5">{s.case}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{fmtUSD(s.pv_reference)}</td>
                        <td className={`px-3 py-1.5 text-right tabular-nums ${s.pv_change < 0 ? "text-[var(--loss)]" : "text-accent"}`}>{s.pv_change > 0 ? "+" : ""}{fmtUSD(s.pv_change)}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{s.mean_loss == null ? "—" : fmtUSD(s.mean_loss)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <details className="group rounded-2xl border border-line bg-panel">
            <summary className="flex cursor-pointer list-none items-center gap-3 px-5 py-4 [&::-webkit-details-marker]:hidden">
              <span className="text-lg leading-none text-muted transition group-open:rotate-90" aria-hidden="true">›</span>
              <span className="font-semibold">Year by year</span>
            </summary>
            <div className="grid gap-5 border-t border-line px-5 py-4">
              {shown && (
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Stat label="Loss, low (10th pct)" value={fmtUSD(pv.p10)} />
                  <Stat label="Loss, median" value={fmtUSD(pv.p50)} />
                  <Stat label="Loss, high (90th pct)" value={fmtUSD(pv.p90)} />
                </div>
              )}
              <div className="max-h-80 overflow-auto rounded-xl border border-line">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-surface text-left text-muted">
                    <tr>{["Year", "Escalation", "Energy margin", "Capacity", "Fixed O&M", "Operating CF", "Discount factor", "PV"].map((h) => <th key={h} className="px-2.5 py-1.5 text-right font-medium first:text-left">{h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {r.schedule_reference_cod_usd.map((y: any) => (
                      <tr key={y.operating_year} className="border-t border-line tabular-nums">
                        <td className="px-2.5 py-1">{y.operating_year} ({Math.floor(y.period_start)})</td>
                        <td className="px-2.5 py-1 text-right">{y.escalation_factor.toFixed(3)}</td>
                        <td className="px-2.5 py-1 text-right">{fmtUSD(y.energy_margin)}</td>
                        <td className="px-2.5 py-1 text-right">{fmtUSD(y.capacity_revenue)}</td>
                        <td className="px-2.5 py-1 text-right">{fmtUSD(y.fixed_om)}</td>
                        <td className="px-2.5 py-1 text-right font-medium">{fmtUSD(y.operating_cash_flow)}</td>
                        <td className="px-2.5 py-1 text-right">{y.discount_factor.toFixed(3)}</td>
                        <td className="px-2.5 py-1 text-right">{fmtUSD(y.pv)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

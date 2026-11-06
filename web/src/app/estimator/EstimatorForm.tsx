"use client";

import { useState, type FormEvent } from "react";
import { Card } from "@/components/Page";
import type { EstimatorRow } from "@/lib/data";
import { CumulativeChart } from "./CumulativeChart";

const TECHS = ["Solar", "Wind", "Storage", "Hybrid", "Gas/fossil", "Other"];
const SERVICES = ["NRIS", "ERIS"];
const STAGES = [
  { value: "in_studies", label: "In studies" },
  { value: "ia_signed", label: "IA signed" },
];
const COD_COLOR = "var(--series-1)";
const WITHDRAW_COLOR = "var(--series-2)";
const WAITING_COLOR = "var(--muted)";

// These labels must match the mw_bin, cohort and stage_age_bin values in the export.
function mwBin(mw: number) {
  if (mw < 50) return "<50";
  return mw < 200 ? "50-199" : "200+";
}

function cohort(year: number) {
  if (year <= 2010) return "<=2010";
  if (year <= 2015) return "2011-15";
  return year <= 2020 ? "2016-20" : "2021+";
}

function ageBin(quarters: number) {
  if (quarters <= 2) return String(quarters);
  if (quarters <= 4) return "3-4";
  if (quarters <= 8) return "5-8";
  if (quarters <= 12) return "9-12";
  return quarters <= 20 ? "13-20" : "21+";
}

const pct = (value: number) => `${(value * 100).toFixed(1)}%`;
const whole = (value: number) => value.toLocaleString("en-US", { maximumFractionDigits: 0 });
const inputClass = "mt-1 w-full rounded-md border border-line bg-background px-3 py-2 text-sm";

function stageLabel(stage: string) {
  return STAGES.find((s) => s.value === stage)?.label ?? stage;
}

function shownRow(row: EstimatorRow) {
  const cohortText = row.scored_as_cohort
    ? `${row.cohort} cohort, scored as ${row.scored_as_cohort}`
    : `${row.cohort} cohort`;
  return `${row.tech}, ${row.mw_bin} MW, ${row.service_type}, ${cohortText}, ${stageLabel(row.stage)}, ${row.stage_age_bin} quarters`;
}

function OutcomeBar({ row }: { row: EstimatorRow }) {
  const parts = [
    { label: "Reach COD", value: row.p_cod_5y_today, color: COD_COLOR },
    { label: "Withdraw", value: row.p_withdraw_5y_today, color: WITHDRAW_COLOR },
    { label: "Still waiting", value: row.p_waiting_5y_today, color: WAITING_COLOR },
  ];
  return (
    <div>
      <div
        role="img"
        aria-label={parts.map((p) => `${p.label} ${pct(p.value)}`).join(", ")}
        className="flex h-6 gap-0.5 overflow-hidden rounded"
      >
        {parts.map((p) => (
          <div key={p.label} style={{ width: `${p.value * 100}%`, background: p.color }} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {parts.map((p) => (
          <li key={p.label} className="flex items-center gap-2">
            <span className="size-2.5 rounded-sm" style={{ background: p.color }} />
            {p.label}: <span className="font-medium tabular-nums">{pct(p.value)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-sm text-muted">
        At historical pace: {pct(row.p_cod_5y_hist)} reach COD, {pct(row.p_withdraw_5y_hist)}{" "}
        withdraw, {pct(row.p_waiting_5y_hist)} still waiting.
      </p>
    </div>
  );
}

function Stat({
  title,
  value,
  hist,
  note,
}: {
  title: string;
  value: string;
  hist?: string;
  note: string;
}) {
  return (
    <Card title={title}>
      <p className="text-2xl font-semibold tabular-nums">{value}</p>
      {hist && <p className="mt-1 text-sm text-muted">Historical pace: {hist}</p>}
      <p className="mt-1 text-xs text-muted">{note}</p>
    </Card>
  );
}

function Result({ row }: { row: EstimatorRow }) {
  return (
    <div className="grid gap-4">
      <p className="text-sm">
        <span className="font-medium">Showing:</span> {shownRow(row)}
      </p>
      <Card title="Outcome odds at 5 years, at today's pace">
        <OutcomeBar row={row} />
        <p className="mt-2 text-sm text-muted">
          Today&apos;s pace uses rates anchored on 2025 and historical pace uses the model&apos;s
          trained rates: recent projects in PJM are completing more slowly than history suggests.
        </p>
      </Card>
      <Card title="Cumulative outcomes by year">
        <CumulativeChart row={row} />
      </Card>
      <div className="grid gap-4 sm:grid-cols-2">
        <Stat
          title="Time lost"
          value={`${row.exp_quarters_lost_today.toFixed(1)} quarters`}
          hist={`${row.exp_quarters_lost_hist.toFixed(1)} quarters`}
          note="Quarters in queue at withdrawal, weighted by the chance of withdrawing over 10 years"
        />
        <Stat
          title="MW-years wasted"
          value={whole(row.exp_mw_years_wasted_today)}
          hist={whole(row.exp_mw_years_wasted_hist)}
          note={`Uses this bin's median size, ${whole(row.mw)} MW`}
        />
        <Stat
          title="Study quarters wasted"
          value={row.exp_study_quarters_today.toFixed(1)}
          hist={row.exp_study_quarters_hist.toFixed(1)}
          note={
            row.prior_studies_is_cohort_median
              ? `Assumes ${whole(row.prior_studies_quarters)} quarters in studies before signing, the cohort median`
              : "Quarters in studies on paths ending in withdrawal, weighted by their chance"
          }
        />
        <Stat title="Money" value="Coming soon" note="Needs the deposit schedule" />
      </div>
      <Card title="Risk flags">
        {row.risk_flags.length ? (
          <ul className="grid gap-2 text-sm">
            {row.risk_flags.map((flag) => (
              <li key={flag}>{flag}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">No strong withdrawal signals for this profile.</p>
        )}
      </Card>
    </div>
  );
}

type Lookup = { row: EstimatorRow | null };

export function EstimatorForm({ rows }: { rows: EstimatorRow[] }) {
  const [result, setResult] = useState<Lookup | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const mw = mwBin(Number(form.get("mw")));
    const coh = cohort(Number(form.get("entryYear")));
    const age = ageBin(Number(form.get("quartersInStage")));
    const row =
      rows.find(
        (r) =>
          r.tech === form.get("tech") &&
          r.service_type === form.get("service") &&
          r.stage === form.get("stage") &&
          r.mw_bin === mw &&
          r.cohort === coh &&
          r.stage_age_bin === age,
      ) ?? null;
    setResult({ row });
  }

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <form onSubmit={handleSubmit} className="grid gap-4 rounded-lg border border-line p-4">
        <label className="text-sm font-medium">
          Technology
          <select name="tech" required className={inputClass}>
            {TECHS.map((tech) => (
              <option key={tech}>{tech}</option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Capacity (MW)
          <input
            name="mw"
            type="number"
            min="0.1"
            step="any"
            required
            defaultValue={100}
            className={inputClass}
          />
        </label>
        <label className="text-sm font-medium">
          Service type
          <select name="service" required className={inputClass}>
            {SERVICES.map((service) => (
              <option key={service}>{service}</option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Entry year
          <input
            name="entryYear"
            type="number"
            min="1997"
            max="2026"
            step="1"
            required
            defaultValue={2018}
            className={inputClass}
          />
        </label>
        <label className="text-sm font-medium">
          Current stage
          <select name="stage" required className={inputClass}>
            {STAGES.map((stage) => (
              <option key={stage.value} value={stage.value}>
                {stage.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Quarters in current stage
          <input
            name="quartersInStage"
            type="number"
            min="1"
            step="1"
            required
            defaultValue={3}
            className={inputClass}
          />
        </label>
        <button
          type="submit"
          className="justify-self-start rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background"
        >
          Estimate waste
        </button>
      </form>

      <div aria-live="polite">
        {result?.row ? (
          <Result row={result.row} />
        ) : (
          <Card title="Expected outcomes and waste">
            <p className="text-sm text-muted">
              {result
                ? "No matching row in the lookup for this project."
                : "Fill in the form and submit to see the estimate."}
            </p>
          </Card>
        )}
      </div>
    </div>
  );
}

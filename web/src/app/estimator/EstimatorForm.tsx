"use client";

import { useState, type FormEvent } from "react";
import { Card } from "@/components/Page";
import type { EstimatorRow } from "@/lib/data";

const STAGES = ["In studies", "IA signed"];

// Entry quarter is collected but is not a key in estimator_lookup.json.
const ENTRY_QUARTERS = Array.from({ length: 2026 - 2015 + 1 }, (_, i) => 2015 + i).flatMap(
  (year) => [1, 2, 3, 4].map((q) => `${year}Q${q}`),
);

// These labels must match the mw_bin and age_bin values in the export.
function mwBin(mw: number) {
  if (mw < 50) return "<50";
  return mw < 200 ? "50-199" : "200+";
}

function ageBin(quarters: number) {
  if (quarters <= 8) return "0-8";
  return quarters <= 16 ? "9-16" : "17+";
}

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

const inputClass = "mt-1 w-full rounded-md border border-line bg-background px-3 py-2 text-sm";

type Result = { row: EstimatorRow | null; entryQuarter: string };

export function EstimatorForm({ rows }: { rows: EstimatorRow[] }) {
  const [result, setResult] = useState<Result | null>(null);
  const techs = [...new Set(rows.map((row) => row.tech))];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const tech = String(form.get("tech"));
    const stage = String(form.get("stage"));
    const mw = mwBin(Number(form.get("mw")));
    const age = ageBin(Number(form.get("quarters")));
    const row =
      rows.find(
        (r) => r.tech === tech && r.stage === stage && r.mw_bin === mw && r.age_bin === age,
      ) ?? null;
    setResult({ row, entryQuarter: String(form.get("entryQuarter")) });
  }

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <form onSubmit={handleSubmit} className="grid gap-4 rounded-lg border border-line p-4">
        <label className="text-sm font-medium">
          Technology
          <select name="tech" required className={inputClass}>
            {techs.map((tech) => (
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
          Entry quarter
          <select name="entryQuarter" required defaultValue="2020Q1" className={inputClass}>
            {ENTRY_QUARTERS.map((quarter) => (
              <option key={quarter}>{quarter}</option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Current stage
          <select name="stage" required className={inputClass}>
            {STAGES.map((stage) => (
              <option key={stage}>{stage}</option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Quarters in queue
          <input
            name="quarters"
            type="number"
            min="0"
            step="1"
            required
            defaultValue={8}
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

      <div className="grid gap-4" aria-live="polite">
        {result?.row ? (
          <>
            <Card title="Time: expected quarters lost">
              <p className="text-2xl font-semibold">{result.row.exp_quarters_lost}</p>
            </Card>
            <Card title="Money: expected dollars at risk">
              <p className="text-2xl font-semibold">
                {usd.format(result.row.exp_dollars_lo)} – {usd.format(result.row.exp_dollars_hi)}
              </p>
            </Card>
            <Card title="Effort: expected study phases consumed">
              <p className="text-2xl font-semibold">{result.row.exp_study_phases}</p>
            </Card>
            <p className="text-xs text-muted">Entry quarter: {result.entryQuarter}</p>
          </>
        ) : (
          <Card title="Expected waste">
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

"use client";

import { useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "@/components/Page";
import type { Forecast, ForecastMetric, ForecastRow } from "@/lib/data";

const METRICS: { key: ForecastMetric; label: string; color: string }[] = [
  { key: "ias", label: "IAs", color: "var(--series-3)" },
  { key: "withdrawals", label: "Withdrawals", color: "var(--series-2)" },
  { key: "cods", label: "CODs", color: "var(--series-1)" },
];

type Unit = "count" | "gw";
type Point = {
  quarter: string;
  actual?: number;
  forecast?: number;
  baseline?: number;
  band?: [number, number];
};

function value(row: ForecastRow, metric: ForecastMetric, unit: Unit, part = "") {
  const key = `${metric}${unit === "gw" ? "_gw" : ""}${part}` as keyof ForecastRow;
  return row[key] as number;
}

function buildPoints(
  rows: ForecastRow[],
  scenario: ForecastRow[] | null,
  metric: ForecastMetric,
  unit: Unit,
): Point[] {
  const history = rows.filter((r) => r.actual);
  const base = rows.filter((r) => !r.actual);
  const shown = scenario ?? base;
  const points: Point[] = history.map((r) => ({
    quarter: r.quarter,
    actual: value(r, metric, unit),
  }));
  // The forecast line starts at the last actual so the two lines connect.
  const last = points[points.length - 1];
  last.forecast = last.actual;
  if (scenario) last.baseline = last.actual;
  shown.forEach((r, i) => {
    points.push({
      quarter: r.quarter,
      forecast: value(r, metric, unit),
      baseline: scenario ? value(base[i], metric, unit) : undefined,
      band: [value(r, metric, unit, "_lo"), value(r, metric, unit, "_hi")],
    });
  });
  return points;
}

function Toggle<T extends string>({
  options,
  selected,
  onSelect,
}: {
  options: { key: T; label: string }[];
  selected: T;
  onSelect: (key: T) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((option) => (
        <button
          key={option.key}
          type="button"
          aria-pressed={selected === option.key}
          onClick={() => onSelect(option.key)}
          className={`rounded-md border border-line px-3 py-1.5 text-sm ${
            selected === option.key
              ? "bg-foreground font-medium text-background"
              : "hover:bg-surface"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

function format(amount: number, unit: Unit) {
  return unit === "gw" ? `${amount.toFixed(1)} GW` : amount.toFixed(0);
}

function ChartTooltip({
  active,
  payload,
  unit,
  bandLabel,
}: {
  active?: boolean;
  payload?: { payload: Point }[];
  unit: Unit;
  bandLabel: string;
}) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return (
    <div className="rounded-md border border-line bg-background px-3 py-2 text-xs shadow-sm">
      <p className="font-medium">{point.quarter}</p>
      {point.actual !== undefined && (
        <p className="mt-1 text-muted">Actual: {format(point.actual, unit)}</p>
      )}
      {point.band && point.forecast !== undefined && (
        <p className="mt-1 text-muted">Forecast: {format(point.forecast, unit)}</p>
      )}
      {point.band && point.baseline !== undefined && (
        <p className="mt-1 text-muted">Baseline: {format(point.baseline, unit)}</p>
      )}
      {point.band && (
        <p className="mt-1 text-muted">
          {bandLabel}: {format(point.band[0], unit)} to {format(point.band[1], unit)}
        </p>
      )}
    </div>
  );
}

function LegendItem({ color, dash, label }: { color: string; dash?: string; label: string }) {
  return (
    <li className="flex items-center gap-2">
      <svg width="20" height="4" aria-hidden="true">
        <line x1="0" y1="2" x2="20" y2="2" stroke={color} strokeWidth="2" strokeDasharray={dash} />
      </svg>
      {label}
    </li>
  );
}

export function ForecastView({ data }: { data: Forecast }) {
  const [metric, setMetric] = useState<ForecastMetric>("withdrawals");
  const [unit, setUnit] = useState<Unit>("count");
  const [wave, setWave] = useState(false);
  const shockQuarters = Object.keys(data.deadline_wave.series_by_shock_quarter);
  const [shock, setShock] = useState(shockQuarters[0]);

  const scenario = wave ? data.deadline_wave.series_by_shock_quarter[shock] : null;
  const points = buildPoints(data.rows, scenario, metric, unit);
  const shown = scenario ?? data.rows.filter((r) => !r.actual);
  const spec = METRICS.find((m) => m.key === metric)!;
  const sum = (part: string) => shown.reduce((total, r) => total + value(r, metric, unit, part), 0);
  const capitalBand = data.band_label[0].toUpperCase() + data.band_label.slice(1);
  const multiplier = data.deadline_wave.withdraw_odds_multiplier;

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Toggle
          options={METRICS.map((m) => ({ key: m.key, label: m.label }))}
          selected={metric}
          onSelect={setMetric}
        />
        <Toggle
          options={[
            { key: "count" as Unit, label: "Counts" },
            { key: "gw" as Unit, label: "GW" },
          ]}
          selected={unit}
          onSelect={setUnit}
        />
      </div>

      <Card title={`${spec.label} per quarter, ${unit === "gw" ? "GW" : "projects"}`}>
        <p className="mb-3 text-sm">
          2026Q1–2027Q4 total: {format(sum(""), unit)} expected ({capitalBand.toLowerCase()}:{" "}
          {format(sum("_lo"), unit)} to {format(sum("_hi"), unit)})
          {scenario ? `, with a deadline wave in ${shock}` : ""}.
        </p>
        <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          <LegendItem color={spec.color} label="Actual" />
          <LegendItem color={spec.color} dash="5 4" label={scenario ? "Stress case" : "Forecast"} />
          {scenario && <LegendItem color="var(--muted)" dash="2 3" label="Baseline forecast" />}
          <li className="flex items-center gap-2">
            <span
              className="h-2.5 w-5 rounded-sm opacity-20"
              style={{ background: spec.color }}
              aria-hidden="true"
            />
            {capitalBand}
          </li>
        </ul>
        <div className="h-80">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={points} margin={{ top: 4, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--line)" />
              <XAxis
                dataKey="quarter"
                interval={3}
                tickLine={false}
                axisLine={{ stroke: "var(--line)" }}
                tick={{ fill: "var(--muted)", fontSize: 12 }}
              />
              <YAxis
                width={48}
                tickLine={false}
                axisLine={false}
                tick={{ fill: "var(--muted)", fontSize: 12 }}
              />
              <Tooltip
                content={<ChartTooltip unit={unit} bandLabel={capitalBand} />}
                cursor={{ stroke: "var(--line)" }}
              />
              <Area
                dataKey="band"
                stroke="none"
                fill={spec.color}
                fillOpacity={0.15}
                connectNulls={false}
                isAnimationActive={false}
              />
              {scenario && (
                <Line
                  dataKey="baseline"
                  stroke="var(--muted)"
                  strokeWidth={2}
                  strokeDasharray="2 3"
                  dot={false}
                  isAnimationActive={false}
                />
              )}
              <Line
                dataKey="actual"
                stroke={spec.color}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                dataKey="forecast"
                stroke={spec.color}
                strokeWidth={2}
                strokeDasharray="5 4"
                dot={false}
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-muted">Show the data as a table</summary>
          <div className="mt-2 max-w-xl overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead className="text-left text-xs text-muted">
                <tr>
                  <th className="pb-2 font-medium">Quarter</th>
                  <th className="pb-2 pl-3 text-right font-medium">Actual</th>
                  <th className="pb-2 pl-3 text-right font-medium">Forecast</th>
                  <th className="pb-2 pl-3 text-right font-medium">Low</th>
                  <th className="pb-2 pl-3 text-right font-medium">High</th>
                </tr>
              </thead>
              <tbody>
                {points.map((p) => (
                  <tr key={p.quarter} className="border-t border-line">
                    <td className="py-1.5">{p.quarter}</td>
                    <td className="py-1.5 pl-3 text-right">
                      {p.actual === undefined ? "" : format(p.actual, unit)}
                    </td>
                    <td className="py-1.5 pl-3 text-right">
                      {p.band && p.forecast !== undefined ? format(p.forecast, unit) : ""}
                    </td>
                    <td className="py-1.5 pl-3 text-right">{p.band ? format(p.band[0], unit) : ""}</td>
                    <td className="py-1.5 pl-3 text-right">{p.band ? format(p.band[1], unit) : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </Card>

      <Card title="Scenario: deadline wave (stress case)">
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm font-medium">
            <input
              type="checkbox"
              checked={wave}
              onChange={(event) => setWave(event.target.checked)}
            />
            Deadline wave
          </label>
          <label className="flex items-center gap-2 text-sm">
            Shock quarter
            <select
              value={shock}
              onChange={(event) => setShock(event.target.value)}
              disabled={!wave}
              className="rounded-md border border-line bg-background px-2 py-1 text-sm disabled:opacity-50"
            >
              {shockQuarters.map((quarter) => (
                <option key={quarter}>{quarter}</option>
              ))}
            </select>
          </label>
        </div>
        <p className="mt-3 text-sm text-muted">
          In the chosen quarter, withdrawal odds are multiplied by {multiplier.toFixed(2)}×, the 2024
          ratio of observed to predicted withdrawals. This is a stress case, not a prediction: the
          baseline already reflects the 2024–25 withdrawal spike through the 2025 anchor.
        </p>
      </Card>

      <Card title="How to read this forecast">
        <ul className="grid gap-2 text-sm text-muted">
          {data.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

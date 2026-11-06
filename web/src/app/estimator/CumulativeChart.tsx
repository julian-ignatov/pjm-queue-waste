"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { EstimatorRow } from "@/lib/data";

const SERIES = [
  { key: "cod_today", label: "Reach COD, today's pace", color: "var(--series-1)", dash: undefined },
  { key: "withdraw_today", label: "Withdraw, today's pace", color: "var(--series-2)", dash: undefined },
  { key: "cod_hist", label: "Reach COD, historical pace", color: "var(--series-1)", dash: "5 4" },
  { key: "withdraw_hist", label: "Withdraw, historical pace", color: "var(--series-2)", dash: "5 4" },
];

type Point = { year: number } & Record<string, number>;

function ChartTooltip({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return (
    <div className="rounded-md border border-line bg-background px-3 py-2 text-xs shadow-sm">
      <p className="font-medium">Year {point.year}</p>
      {SERIES.map((s) => (
        <p key={s.key} className="mt-1 text-muted">
          {s.label}: {(point[s.key] * 100).toFixed(1)}%
        </p>
      ))}
    </div>
  );
}

export function CumulativeChart({ row }: { row: EstimatorRow }) {
  const data: Point[] = row.cum_by_year_today.map((today, i) => ({
    year: today.year,
    cod_today: today.p_cod,
    withdraw_today: today.p_withdraw,
    cod_hist: row.cum_by_year_hist[i].p_cod,
    withdraw_hist: row.cum_by_year_hist[i].p_withdraw,
  }));
  return (
    <div>
      <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <svg width="20" height="4" aria-hidden="true">
              <line
                x1="0"
                y1="2"
                x2="20"
                y2="2"
                stroke={s.color}
                strokeWidth="2"
                strokeDasharray={s.dash}
              />
            </svg>
            {s.label}
          </li>
        ))}
      </ul>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 4, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis
              dataKey="year"
              type="number"
              domain={[1, 5]}
              ticks={data.map((d) => d.year)}
              tickFormatter={(year) => `Year ${year}`}
              tickLine={false}
              axisLine={{ stroke: "var(--line)" }}
              tick={{ fill: "var(--muted)", fontSize: 12 }}
            />
            <YAxis
              width={44}
              domain={[0, 1]}
              tickFormatter={(value) => `${Math.round(value * 100)}%`}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "var(--muted)", fontSize: 12 }}
            />
            <Tooltip content={<ChartTooltip />} />
            {SERIES.map((s) => (
              <Line
                key={s.key}
                dataKey={s.key}
                name={s.label}
                stroke={s.color}
                strokeWidth={2}
                strokeDasharray={s.dash}
                dot={{ r: 4, fill: s.color, stroke: "var(--background)", strokeWidth: 2 }}
                activeDot={{ r: 5 }}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

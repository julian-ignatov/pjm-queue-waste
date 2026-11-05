"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { RealizedWaste } from "@/lib/data";

type Row = RealizedWaste["by_withdrawal_year"][number];

const SERIES = [
  { key: "in_studies_gw", label: "Withdrew in studies", color: "var(--series-1)" },
  { key: "after_ia_gw", label: "Withdrew after IA", color: "var(--series-2)" },
] as const;

const gw = (value: number) => `${value.toFixed(1)} GW`;

function ChartTooltip({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-md border border-line bg-background px-3 py-2 text-xs shadow-sm">
      <p className="font-medium">{row.year}</p>
      {SERIES.map((s) => (
        <p key={s.key} className="mt-1 flex items-center gap-2 text-muted">
          <span className="size-2 rounded-sm" style={{ background: s.color }} />
          {s.label}: {gw(row[s.key])}
        </p>
      ))}
      <p className="mt-1 text-muted">
        Total: {gw(row.withdrawn_gw)} from {row.n.toLocaleString("en-US")} projects
      </p>
    </div>
  );
}

export function WithdrawnChart({ rows }: { rows: Row[] }) {
  return (
    <div>
      <ul className="mb-3 flex flex-wrap gap-4 text-xs text-muted">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <span className="size-2.5 rounded-sm" style={{ background: s.color }} />
            {s.label}
          </li>
        ))}
      </ul>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis
              dataKey="year"
              tickLine={false}
              axisLine={{ stroke: "var(--line)" }}
              tick={{ fill: "var(--muted)", fontSize: 12 }}
              interval={3}
            />
            <YAxis
              width={56}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "var(--muted)", fontSize: 12 }}
              unit=" GW"
            />
            <Tooltip cursor={{ fill: "var(--surface)" }} content={<ChartTooltip />} />
            {SERIES.map((s, i) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.label}
                stackId="stage"
                fill={s.color}
                stroke="var(--background)"
                strokeWidth={2}
                maxBarSize={24}
                radius={i === SERIES.length - 1 ? [4, 4, 0, 0] : 0}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

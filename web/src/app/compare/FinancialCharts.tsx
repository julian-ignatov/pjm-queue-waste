"use client";

import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { quarterIndex } from "./format";
import { fmtUSD } from "./financialModel";

// Two single-purpose charts for the Financial Impact panel. Display only: every value comes from the
// financial_impact calculation (npv_at_cod, pv_loss per simulated COD quarter). Styling follows the site's
// existing recharts charts (recessive grid, muted axes, series tokens, 2px line, >=8px markers).

export type QuarterRow = { cod_quarter: string; conditional_share: number; delay_years: number; npv_at_cod: number; pv_loss: number };

const AXIS = { fill: "var(--muted)", fontSize: 12 };
// compact axis money: $51M, $4.5M, $800k (tooltips and the table keep full fmtUSD precision)
function axisUSD(v: number) {
  const a = Math.abs(v);
  const sign = v < 0 ? "−" : "";
  const trim = (x: number) => String(+x.toFixed(1));
  if (a >= 1e6) return `${sign}$${trim(a / 1e6)}M`;
  if (a >= 1e3) return `${sign}$${trim(a / 1e3)}k`;
  return `${sign}$${Math.round(a)}`;
}
const qLabel = (i: number) => `${Math.floor(i / 4)} Q${(i % 4) + 1}`;
const short = (i: number) => `Q${(i % 4) + 1} ’${String(Math.floor(i / 4)).slice(2)}`;
const delayText = (d: number) => (d === 0 ? "at reference" : `${d > 0 ? "+" : "−"}${Math.abs(d * 4)} quarter${Math.abs(d * 4) === 1 ? "" : "s"}`);

type Point = QuarterRow & { qi: number };

function Tip({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  const p = payload?.[0]?.payload;
  if (!active || !p) return null;
  return (
    <div className="rounded-md border border-line bg-background px-3 py-2 text-xs shadow-sm">
      <p className="font-medium">COD {qLabel(p.qi)} <span className="font-normal text-muted">({delayText(p.delay_years)})</span></p>
      <p className="mt-1 text-muted">Operating cash-flow PV at this COD: <b className="text-foreground tabular-nums">{fmtUSD(p.npv_at_cod)}</b></p>
      <p className="text-muted">PV loss vs reference: <b className="text-foreground tabular-nums">{fmtUSD(p.pv_loss)}</b></p>
      <p className="text-muted">Share of paths reaching COD: {(p.conditional_share * 100).toFixed(1)}%</p>
    </div>
  );
}

const points = (rows: QuarterRow[]): Point[] =>
  rows.map((r) => ({ ...r, qi: quarterIndex(r.cod_quarter) })).sort((a, b) => a.qi - b.qi);

function xAxisProps(data: Point[], refQi: number) {
  const lo = Math.min(data[0].qi, refQi);
  const hi = Math.max(data[data.length - 1].qi, refQi);
  const ticks = Array.from({ length: hi - lo + 1 }, (_, k) => lo + k);
  return {
    dataKey: "qi", type: "number" as const, domain: [lo - 0.5, hi + 0.5], ticks,
    tickFormatter: short, tickLine: false, axisLine: { stroke: "var(--line)" }, tick: AXIS,
    interval: "preserveStartEnd" as const, minTickGap: 10,
  };
}

export function NpvByCodChart({ rows, referenceQuarter, npvReference }: { rows: QuarterRow[]; referenceQuarter: string; npvReference: number }) {
  const data = points(rows);
  if (!data.length) return null;
  const refQi = quarterIndex(referenceQuarter);
  return (
    <figure>
      <figcaption className="text-sm font-semibold">Operating cash-flow PV by COD quarter</figcaption>
      <p className="text-xs text-muted">Later operation, lower value. ◆ = your reference COD.</p>
      <div className="mt-2 h-56" role="img"
        aria-label={`Operating cash-flow PV falls from ${fmtUSD(data[0].npv_at_cod)} at ${data[0].cod_quarter} to ${fmtUSD(data[data.length - 1].npv_at_cod)} at ${data[data.length - 1].cod_quarter}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 4 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis {...xAxisProps(data, refQi)} />
            <YAxis width={52} tickFormatter={axisUSD} tickLine={false} axisLine={false} tick={AXIS} domain={["auto", "auto"]} />
            <Tooltip content={<Tip />} cursor={{ stroke: "var(--muted)", strokeDasharray: "3 3" }} />
            <ReferenceLine x={refQi} stroke="var(--muted)" strokeDasharray="4 4" />
            <Line dataKey="npv_at_cod" stroke="var(--accent)" strokeWidth={2} isAnimationActive={false}
              dot={{ r: 4, fill: "var(--accent)", stroke: "var(--background)", strokeWidth: 2 }} activeDot={{ r: 5 }} />
            <ReferenceDot x={refQi} y={npvReference} r={6} fill="var(--foreground)" stroke="var(--background)" strokeWidth={2}
              shape={(p: { cx?: number; cy?: number }) => (
                <rect x={(p.cx ?? 0) - 5} y={(p.cy ?? 0) - 5} width={10} height={10} transform={`rotate(45 ${p.cx} ${p.cy})`}
                  fill="var(--foreground)" stroke="var(--background)" strokeWidth={2} />
              )} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function PvLossChart({ rows, referenceQuarter }: { rows: QuarterRow[]; referenceQuarter: string }) {
  const data = points(rows);
  if (!data.length) return null;
  const refQi = quarterIndex(referenceQuarter);
  const hasGain = data.some((d) => d.pv_loss < 0);
  return (
    <figure>
      <figcaption className="text-sm font-semibold">PV loss vs reference COD</figcaption>
      <ul className="flex flex-wrap gap-x-4 text-xs text-muted">
        <li className="flex items-center gap-1.5"><span className="inline-block size-2.5 rounded-[2px] bg-[var(--loss)]" />Loss (later than reference)</li>
        {hasGain && <li className="flex items-center gap-1.5"><span className="inline-block size-2.5 rounded-[2px] bg-[var(--accent)]" />Gain (earlier)</li>}
      </ul>
      <div className="mt-2 h-56" role="img"
        aria-label={`PV loss ranges from ${fmtUSD(Math.min(...data.map((d) => d.pv_loss)))} to ${fmtUSD(Math.max(...data.map((d) => d.pv_loss)))} across simulated COD quarters`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 4 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis {...xAxisProps(data, refQi)} />
            <YAxis width={52} tickFormatter={axisUSD} tickLine={false} axisLine={false} tick={AXIS} />
            <Tooltip content={<Tip />} cursor={{ fill: "var(--surface)" }} />
            <ReferenceLine y={0} stroke="var(--muted)" />
            <Bar dataKey="pv_loss" isAnimationActive={false} maxBarSize={28} radius={[4, 4, 4, 4]}>
              {data.map((d) => <Cell key={d.cod_quarter} fill={d.pv_loss < 0 ? "var(--accent)" : "var(--loss)"} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

"use client";

// Ticket 20: one horizontal stacked bar per horizon (withdraw before IA / withdraw after IA / COD / still waiting).
// Display only: the values come from the engine (per-project outcomes.quarters) or from the Queue aggregates.
import { useState } from "react";

export type OutcomeKey = "withdraw_pre_ia" | "withdraw_post_ia" | "cod" | "still_waiting";
export const OUTCOME_KEYS: OutcomeKey[] = ["withdraw_pre_ia", "withdraw_post_ia", "cod", "still_waiting"];
export const OUTCOME_LABEL: Record<OutcomeKey, string> = {
  withdraw_pre_ia: "Withdraw before IA",
  withdraw_post_ia: "Withdraw after IA",
  cod: "Reach COD",
  still_waiting: "Still waiting",
};
const FILL: Record<OutcomeKey, string> = {
  withdraw_pre_ia: "bg-o-wdpre",
  withdraw_post_ia: "bg-o-wdpost",
  cod: "bg-o-cod",
  still_waiting: "bg-o-wait",
};
// text on the fill: white on the darker fills, foreground on amber / gray
const INK: Record<OutcomeKey, string> = {
  withdraw_pre_ia: "text-white",
  withdraw_post_ia: "text-black/85",
  cod: "text-white",
  still_waiting: "text-foreground",
};

export type OutcomeRow = {
  label: string;              // "1 year"
  sublabel?: string;          // "by 2026Q4"
  values: Record<OutcomeKey, number>;
  detail?: Partial<Record<OutcomeKey, string>>; // e.g. GW, shown in the tooltip and the table
  note?: string;              // short, e.g. "beyond validated horizon"
  noteDetail?: string;        // hover text for the note
};

export function OutcomeLegend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm" aria-label="Legend">
      {OUTCOME_KEYS.map((k) => (
        <li key={k} className="flex items-center gap-2">
          <span className={`inline-block size-3 rounded-[3px] ${FILL[k]}`} aria-hidden="true" />
          {OUTCOME_LABEL[k]}
        </li>
      ))}
    </ul>
  );
}

const FORMAT = {
  count: (v: number) => Math.round(v).toLocaleString("en-US"),
  pct: (v: number) => `${Math.round(v * 100)}%`,
};

export function OutcomeBars({ rows, kind, total, unitWord, legend = true, extra }: {
  rows: OutcomeRow[];
  kind: keyof typeof FORMAT;         // "count" (expected projects) or "pct" (probabilities); plain data so a server page can pass it
  total: number;                     // bar length = total (1 for probabilities, N for counts)
  unitWord?: string;                 // "projects" in the tooltip
  legend?: boolean;                  // false when one shared legend sits above several charts
  extra?: { label: string; values: string[] }; // one more Table view column, a preformatted value per row
}) {
  const format = FORMAT[kind];
  const [hover, setHover] = useState<{ row: number; k: OutcomeKey } | null>(null);
  return (
    <div className="grid gap-4">
      {legend && <OutcomeLegend />}
      {rows.map((r, i) => (
        <div key={r.label} className="grid grid-cols-[6.5rem_minmax(0,1fr)] items-center gap-4">
          <div>
            <p className="text-lg font-semibold leading-tight">{r.label}</p>
            {r.sublabel && <p className="text-xs text-muted">{r.sublabel}</p>}
            {r.note && <p className="text-[11px] text-warn" title={r.noteDetail}>{r.note}</p>}
          </div>
          <div>
            <div className="flex h-11 w-full gap-[2px]" role="img"
              aria-label={`${r.label}: ${OUTCOME_KEYS.map((k) => `${OUTCOME_LABEL[k]} ${format(r.values[k])}`).join(", ")}`}>
              {OUTCOME_KEYS.map((k, j) => {
                const v = Math.max(r.values[k], 0);
                const w = (v / total) * 100;
                if (w <= 0) return null;
                const first = OUTCOME_KEYS.slice(0, j).every((kk) => r.values[kk] <= 0);
                const last = OUTCOME_KEYS.slice(j + 1).every((kk) => r.values[kk] <= 0);
                const on = hover?.row === i && hover.k === k;
                return (
                  <div key={k} style={{ width: `${w}%` }}
                    className={`relative flex min-w-[2px] items-center justify-center overflow-hidden ${FILL[k]} ${first ? "rounded-l-[4px]" : ""} ${last ? "rounded-r-[4px]" : ""} ${on ? "outline-2 outline-foreground" : ""}`}
                    onMouseEnter={() => setHover({ row: i, k })} onMouseLeave={() => setHover(null)}>
                    {w >= 8 && <span className={`px-1 text-sm font-semibold tabular-nums ${INK[k]}`}>{format(v)}</span>}
                  </div>
                );
              })}
            </div>
            <p className="mt-1 h-4 text-xs text-muted">
              {hover?.row === i ? (
                <><b className="text-foreground">{OUTCOME_LABEL[hover.k]}</b>: {format(r.values[hover.k])}{unitWord ? ` ${unitWord}` : ""}
                  {r.detail?.[hover.k] ? ` · ${r.detail[hover.k]}` : ""}</>
              ) : ""}
            </p>
          </div>
        </div>
      ))}
      <details className="text-sm">
        <summary className="cursor-pointer text-xs text-muted">Table view</summary>
        <table className="mt-2 w-full text-sm tabular-nums">
          <thead className="text-left text-xs text-muted">
            <tr className="border-b border-line">
              <th className="py-1 pr-3 font-medium">Horizon</th>
              {OUTCOME_KEYS.map((k) => <th key={k} className="py-1 pr-3 font-medium">{OUTCOME_LABEL[k]}</th>)}
              {extra && <th className="py-1 pr-3 font-medium">{extra.label}</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.label} className="border-b border-line">
                <td className="py-1 pr-3">{r.label}{r.sublabel ? ` (${r.sublabel})` : ""}</td>
                {OUTCOME_KEYS.map((k) => (
                  <td key={k} className="py-1 pr-3">{format(r.values[k])}{r.detail?.[k] ? <span className="text-muted"> · {r.detail[k]}</span> : null}</td>
                ))}
                {extra && <td className="py-1 pr-3">{extra.values[i]}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

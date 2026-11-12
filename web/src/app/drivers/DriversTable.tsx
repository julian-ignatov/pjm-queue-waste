"use client";

import { useState } from "react";
import type { Drivers } from "@/lib/data";

type Row = Drivers["rows"][number];
type Source = "model" | "descriptive";

const VIEWS: { key: Source; label: string }[] = [
  { key: "model", label: "Odds ratios (model)" },
  { key: "descriptive", label: "Withdrawal shares (descriptive)" },
];

const TOP_ROWS = 10;

const th = "px-3 py-2 font-medium whitespace-nowrap";
const td = "px-3 py-2 align-top";

function levelText(row: Row) {
  return row.reference ? `${row.level} vs ${row.reference}` : row.level;
}

function ModelCells({ row }: { row: Row }) {
  return (
    <>
      <td className={td}>{row.stage}</td>
      <td className={td}>
        {row.factor}
        {/ahead in queue/i.test(row.factor) && (
          <span className="ml-2 rounded-full bg-warn-bg px-2 py-0.5 text-xs whitespace-nowrap text-warn">Under review</span>
        )}
      </td>
      <td className={td}>{levelText(row)}</td>
      <td className={`${td} text-right font-medium`}>{row.withdraw_odds_ratio?.toFixed(2)}×</td>
      <td className={`${td} text-right whitespace-nowrap`}>
        {row.ci_lo?.toFixed(2)}–{row.ci_hi?.toFixed(2)}
      </td>
    </>
  );
}

function DescriptiveCells({ row }: { row: Row }) {
  return (
    <>
      <td className={td}>{row.factor}</td>
      <td className={td}>{row.level}</td>
      <td className={`${td} text-right font-medium`}>
        {((row.withdraw_share ?? 0) * 100).toFixed(1)}%
      </td>
      <td className={`${td} text-right`}>{row.n?.toLocaleString("en-US")}</td>
    </>
  );
}

export function DriversTable({ data }: { data: Drivers }) {
  const [source, setSource] = useState<Source>("model");
  const [showAll, setShowAll] = useState(false);
  const sorted = data.rows
    .filter((row) => row.source === source)
    .sort((a, b) => b.effect_size - a.effect_size);
  const rows = showAll ? sorted : sorted.slice(0, TOP_ROWS);
  const isModel = source === "model";

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-2">
        {VIEWS.map((view) => (
          <button
            key={view.key}
            type="button"
            aria-pressed={source === view.key}
            onClick={() => {
              setSource(view.key);
              setShowAll(false);
            }}
            className={`rounded-md border border-line px-3 py-1.5 text-sm ${
              source === view.key ? "bg-foreground font-medium text-background" : "hover:bg-surface"
            }`}
          >
            {view.label}
          </button>
        ))}
      </div>
      <p className="mb-3 text-sm text-muted">
        {isModel
          ? `Quarterly odds of withdrawing rather than staying, from the final model fit on ${data.model.train_window}, before the 2024 reform spike. Intervals are approximate 95% ranges and estimates are shrunk toward 1. Not estimated: ${data.model.not_estimated.join("; ")}.`
          : `Share of PJM projects in each group that have withdrawn (${(data.overall_withdraw_share * 100).toFixed(0)}% overall). Raw shares with no controls. Recent cohorts still have projects in the queue, so their shares can rise.`}
      </p>
      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full min-w-[720px] text-sm">
          <thead className="bg-surface text-left text-xs text-muted">
            <tr>
              {isModel ? (
                <>
                  <th className={th}>Stage</th>
                  <th className={th}>Factor</th>
                  <th className={th}>Level</th>
                  <th className={`${th} text-right`}>Odds ratio</th>
                  <th className={`${th} text-right`}>95% interval</th>
                </>
              ) : (
                <>
                  <th className={th}>Factor</th>
                  <th className={th}>Level</th>
                  <th className={`${th} text-right`}>Withdrew</th>
                  <th className={`${th} text-right`}>Projects</th>
                </>
              )}
              <th className={th}>In plain language</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((row) => (
              <tr key={`${row.stage}-${row.factor}-${row.level}`} className="border-t border-line">
                {isModel ? <ModelCells row={row} /> : <DescriptiveCells row={row} />}
                <td className={`${td} text-muted`}>{row.plain_language}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sorted.length > TOP_ROWS && (
        <button
          type="button"
          onClick={() => setShowAll(!showAll)}
          className="mt-3 rounded-md border border-line px-3 py-1.5 text-sm hover:bg-surface"
        >
          {showAll ? `Show top ${TOP_ROWS}` : `Show all ${sorted.length}`}
        </button>
      )}
    </div>
  );
}

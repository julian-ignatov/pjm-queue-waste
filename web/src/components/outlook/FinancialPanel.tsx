"use client";

import { useState } from "react";
import { CategoryTag } from "@/components/Category";
import { Note, OutlookPanel, PanelSection } from "./Panel";

const SHIFTS = [1, 2, 3];

export function FinancialPanel({ timing }: { timing: { p10: string; central: string; p90: string } }) {
  const [rate, setRate] = useState(8);

  return (
    <OutlookPanel
      step="03 — Financial exposure"
      title="What If Interconnection Timing Shifts COD?"
      question="Delay-related present-value sensitivity · scenario analysis, not a model-estimated loss"
    >
      <PanelSection title="From Forecast Timing to Scenarios">
        <div className="rounded-lg border border-dashed border-line p-3 text-xs text-muted">
          <div className="flex flex-wrap items-center gap-2">
            Forecast IA timing uncertainty <CategoryTag kind="model" />
          </div>
          <div className="mt-1.5 flex justify-between font-mono text-xs text-foreground">
            <span>{timing.p10}</span>
            <span>{timing.central}</span>
            <span>{timing.p90}</span>
          </div>
          <p className="my-1.5 text-center">↓ scenarios, not a prediction</p>
          <div className="flex flex-wrap items-center gap-2">
            What would a 1-, 2- or 3-year COD shift mean for present value? <CategoryTag kind="scen" />
          </div>
        </div>
      </PanelSection>

      <PanelSection title="Assumption" tag={<CategoryTag kind="scen" />}>
        <label className="flex items-center gap-3 rounded-lg bg-scen-bg px-3 py-2.5 text-sm text-scen">
          Discount rate
          <input
            type="range"
            min={4}
            max={12}
            step={0.5}
            value={rate}
            onChange={(e) => setRate(Number(e.target.value))}
            className="min-w-0 flex-1 accent-[var(--scen)]"
          />
          <b className="font-mono tabular-nums">{rate.toFixed(1)}%</b>
        </label>
        <p className="mt-2 font-mono text-xs text-muted">
          Value retained = (1 + r)<sup>−delay years</sup> · default 8% is illustrative
        </p>
      </PanelSection>

      <PanelSection title="Present-Value Sensitivity" tag={<CategoryTag kind="scen" />}>
        <ul className="grid gap-2">
          {SHIFTS.map((years) => {
            const kept = Math.pow(1 + rate / 100, -years);
            return (
              <li key={years} className="rounded-lg border border-dashed border-scen/60 px-3 py-2.5">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-semibold">{years}-year COD shift</span>
                  <span className="text-xl font-semibold tabular-nums">
                    {(kept * 100).toFixed(1)}% <span className="text-xs font-normal text-muted">retained</span>
                  </span>
                </div>
                <p className="text-sm font-medium text-scen">{((1 - kept) * 100).toFixed(1)}% lower present value</p>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded bg-scen-bg">
                  <div className="h-full bg-scen" style={{ width: `${kept * 100}%` }} />
                </div>
              </li>
            );
          })}
        </ul>
        <Note>
          Assumes the same project cash-flow stream is shifted later by the specified amount, the delay passes through to
          COD, and all other project economics stay unchanged.
        </Note>
        <Note>Not a project loss, expected loss or NPV forecast. The forecast does not predict a delay amount.</Note>
      </PanelSection>
    </OutlookPanel>
  );
}

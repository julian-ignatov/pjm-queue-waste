"use client";

// Which simulated paths the cost-of-delay valuation covers, and which it does not. Display only.
// Valued: paths reaching COD within the simulation horizon (the engine's operation_timing histogram, the same input the
// financial calculation receives). Not valued: every other path. For v2 / v2dp the engine's exact path table splits
// those into withdrawals before IA, withdrawals after IA and paths still unresolved at the horizon end; v1 does not
// output withdrawal, so they stay one group. No loss, completion date or value is assigned to any unvalued path.
import { horizonSplit, pathTableOk } from "./modelDisplay";
import type { SimulatedProject, SimulationResult } from "./types";

const pct1 = (x: number) => `${(x * 100).toFixed(1)}%`;
const n0 = (x: number) => x.toLocaleString("en-US");

export function UnvaluedPaths({ sp, res }: { sp: SimulatedProject; res: SimulationResult }) {
  const t = sp.operation_timing;
  if (!t?.shown) return null;
  const N = res.n_paths;
  const H = res.horizon_quarters;
  const valued = t.event_count;
  const split = pathTableOk(sp, N) ? horizonSplit(sp.path_table) : null;
  const consistent = split != null && split.cod === valued;
  return (
    <div className="rounded-xl border border-line bg-panel px-4 py-3 text-sm" role="note" aria-label="Paths covered by the valuation">
      <p className="text-[10.5px] font-medium tracking-wide text-muted uppercase">Paths in this valuation · {res.model_version} · {H}-quarter horizon</p>
      <div className="mt-2 flex flex-wrap gap-x-6 gap-y-1.5 tabular-nums">
        <span><span className="mr-1.5 inline-block size-2.5 rounded-[3px] bg-o-cod align-middle" aria-hidden="true" />
          <b>Valued:</b> {n0(valued)} reach COD within {H} quarters ({pct1(valued / N)})</span>
        {consistent ? (
          <>
            <span><span className="mr-1.5 inline-block size-2.5 rounded-[3px] bg-o-wdpre align-middle" aria-hidden="true" />
              Withdraw before IA: {n0(split.withdraw_pre_ia)} ({pct1(split.withdraw_pre_ia / N)})</span>
            <span><span className="mr-1.5 inline-block size-2.5 rounded-[3px] bg-o-wdpost align-middle" aria-hidden="true" />
              Withdraw after IA: {n0(split.withdraw_post_ia)} ({pct1(split.withdraw_post_ia / N)})</span>
            <span><span className="mr-1.5 inline-block size-2.5 rounded-[3px] bg-o-wait align-middle" aria-hidden="true" />
              Still unresolved at the horizon end: {n0(split.still_waiting)} ({pct1(split.still_waiting / N)})</span>
          </>
        ) : (
          <span><span className="mr-1.5 inline-block size-2.5 rounded-[3px] bg-o-wait align-middle" aria-hidden="true" />
            No COD within {H} quarters: {n0(N - valued)} ({pct1((N - valued) / N)})</span>
        )}
      </div>
      <p className="mt-1.5 text-xs text-muted">
        Only the valued paths enter the dollar figures, so the expected PV loss is conditional on reaching COD within the horizon.
        {consistent
          ? " Withdrawn and unresolved paths are not treated as completed projects: no completion date, revenue or loss is assigned to them."
          : " These paths are excluded, not counted as zero loss, and no completion date is invented for them; this model does not separate withdrawal from unresolved paths."}
      </p>
    </div>
  );
}

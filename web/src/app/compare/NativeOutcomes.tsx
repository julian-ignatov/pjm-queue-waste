"use client";

// Native v2 / v2dp outcome probabilities for one forecast record: withdraw before IA / withdraw after IA / COD / still
// waiting at whole-year horizons, plus the v2dp decision-point and known-status fields. Display only: every value is
// the engine's own `outcomes` block (engine.forecast.outcomes_v2 + engine.v2dp.decorate). Bars reuse the ported
// OutcomeBars component from demo-simplify. v1 records have no outcomes block and render nothing here.
import { OutcomeBars, type OutcomeRow } from "@/components/outcomes/OutcomeBars";
import { quarterLabel } from "./format";
import type { ForecastRecord } from "./types";

const OUTPUT_WORD: Record<string, string> = {
  ia: "IA", withdraw_pre_ia: "withdrawal before IA", withdraw_post_ia: "withdrawal after IA", cod: "COD", still_waiting: "still waiting",
};
const pct = (x: number) => `${Math.round(x * 100)}%`;

export function hasNativeOutcomes(r: ForecastRecord) {
  return !!r.outcomes;
}

export function NativeOutcomes({ r, years = [1, 2, 3], legend = true }: { r: ForecastRecord; years?: number[]; legend?: boolean }) {
  const o = r.outcomes;
  if (!o) return null;
  if (!o.available) {
    return <p className="rounded-md bg-surface p-3 text-sm text-muted">{o.status ?? o.reason ?? "Not forecast by this model."}</p>;
  }
  const qs = o.quarters ?? [];
  const rows: OutcomeRow[] = years
    .map((y) => ({ y, h: qs.find((x) => x.quarter_index === y * 4) }))
    .filter((x): x is { y: number; h: NonNullable<typeof x.h> } => !!x.h)
    .map(({ y, h }) => ({
      label: `${y} year${y > 1 ? "s" : ""}`,
      sublabel: `by ${quarterLabel(h.quarter)}`,
      values: { withdraw_pre_ia: h.withdraw_pre_ia, withdraw_post_ia: h.withdraw_post_ia, cod: h.cod, still_waiting: h.still_waiting },
      note: h.beyond_validated.length ? "beyond validated horizon" : undefined,
      noteDetail: h.beyond_validated.length ? `Beyond the backtested horizon for: ${h.beyond_validated.map((b) => OUTPUT_WORD[b] ?? b).join(", ")}` : undefined,
    }));
  const iaLine = years
    .map((y) => qs.find((x) => x.quarter_index === y * 4))
    .filter((h): h is NonNullable<typeof h> => !!h)
    .map((h) => pct(h.ia));
  return (
    <div className="grid gap-2">
      {rows.length > 0 && <OutcomeBars rows={rows} kind="pct" total={1} legend={legend} />}
      {r.project.current_stage !== "ia_signed" && iaLine.length > 0 && (
        <p className="text-xs text-muted">Chance of signing an IA ({years.slice(0, iaLine.length).map((y) => `${y}y`).join(" / ")}): <b className="text-foreground tabular-nums">{iaLine.join(" / ")}</b></p>
      )}
      {o.next_dp && (
        <p className="text-xs">
          <b>Next decision point:</b> {o.next_dp.name}, {quarterLabel(o.next_dp.quarter)} · chance this project withdraws there{" "}
          <b className="tabular-nums">{pct(o.next_dp.p_withdraw_at_dp)}</b>
        </p>
      )}
      {(o.cycle_group || o.known_status_2026q3) && (
        <p className="text-[11px] text-muted">
          {o.cycle_group && <>Group {o.cycle_group}{o.rri ? " · RRI" : ""}</>}
          {o.known_status_2026q3 && <>{o.cycle_group ? " · " : ""}{o.as_of ? `status ${o.as_of}: ` : ""}{o.known_status_2026q3}</>}
        </p>
      )}
      {o.known_status_note && <p className="text-[11px] text-muted">{o.known_status_note}</p>}
      {o.ia_undated_note && <p className="text-[11px] text-muted">{o.ia_undated_note}</p>}
      {(o.dp_warnings ?? []).map((w) => <p key={w.code} className="text-[11px] text-warn">{w.text}</p>)}
    </div>
  );
}

import { CategoryTag, band, pct } from "@/components/Category";
import type { OutlookExample } from "@/lib/data";
import { Note, OutlookPanel, PanelSection } from "./Panel";

const SCALE = 0.5; // environment bars run 0-50%

export function EnvironmentPanel({ data }: { data: OutlookExample }) {
  return (
    <OutlookPanel
      step="01 — Market & queue drivers"
      title="What Environment Is This Project In?"
      question="Context for the forecast. Not causal effects."
    >
      <PanelSection title="Processing Environment" tag={<CategoryTag kind="model" />}>
        <p className="mb-2 text-xs text-muted">Chance of reaching IA within 3 years under each environment</p>
        <ul className="grid gap-2.5">
          {data.environments.map((env, i) => (
            <li key={env.key} className="grid grid-cols-[7rem_minmax(0,1fr)_3.5rem] items-center gap-3">
              <span className="text-sm">
                <span className={i === 0 ? "font-semibold" : ""}>{env.label}</span>
                <span className="block text-[11px] text-muted">{env.note}</span>
              </span>
              <span className="relative block h-5" aria-hidden="true">
                <span className="absolute inset-x-0 top-[9px] h-0.5 rounded bg-surface" />
                <span
                  className="absolute top-1 h-3 rounded-full border border-model/40 bg-model-bg"
                  style={{ left: `${(env.ia_3y.lo / SCALE) * 100}%`, width: `${((env.ia_3y.hi - env.ia_3y.lo) / SCALE) * 100}%` }}
                />
                <span
                  className={`absolute top-0.5 -ml-2 size-4 rounded-full border-2 border-background ${i === 0 ? "bg-foreground" : "bg-model"}`}
                  style={{ left: `${(env.ia_3y.central / SCALE) * 100}%` }}
                />
              </span>
              <span className="text-right text-sm font-semibold tabular-nums">
                {pct(env.ia_3y.central)}
                <span className="block text-[11px] font-normal text-muted">{band(env.ia_3y)}</span>
              </span>
            </li>
          ))}
        </ul>
        <Note>The same project scored under three processing environments. Scale 0–50%.</Note>
      </PanelSection>

      <PanelSection title="Administrative Deadline Exposure">
        <div className={`rounded-lg p-3 text-sm ${data.deadline.flagged ? "bg-warn-bg text-warn" : "bg-ok-bg text-ok"}`}>
          <p className="font-semibold">{data.deadline.message}</p>
          <p className="mt-1 text-xs">{data.deadline.scope}</p>
        </div>
        <div className="mt-3 flex items-center gap-2 text-xs text-muted">
          Withdrawal in past PJM deadline quarters <CategoryTag kind="bench" />
        </div>
        <ul className="mt-2 grid gap-1.5">
          {data.deadline.history.map((h) => (
            <li key={h.label} className="grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)_2.75rem] items-center gap-2 text-xs text-muted">
              <span>{h.label}</span>
              <span className="h-2 overflow-hidden rounded bg-surface">
                <span className="block h-full bg-bench" style={{ width: `${h.share * 100}%` }} />
              </span>
              <span className="text-right font-mono text-foreground">{pct(h.share)}</span>
            </li>
          ))}
        </ul>
        <Note>Historical examples only. The size of a future wave cannot be forecast from past events.</Note>
      </PanelSection>

      {data.queue_position.sensitive && (
        <PanelSection title="Queue Position">
          <div className="rounded-lg bg-warn-bg p-3 text-sm text-warn">
            <p className="font-semibold">Queue-position sensitivity detected — this driver is still under validation.</p>
            <p className="mt-1 text-xs">
              3-year IA chance: <b>{pct(data.queue_position.ia_3y_reported)}</b> with the reported position vs{" "}
              <b>{pct(data.queue_position.ia_3y_neutral)}</b> at a neutral position. Neither is presented as correct.
            </p>
          </div>
        </PanelSection>
      )}

      <PanelSection title="Peer Context" tag={<CategoryTag kind="bench" />}>
        <p className="text-sm">
          Among {data.peer.group} ({data.peer.n.toLocaleString("en-US")}), <b>{pct(data.peer.reached_ia.central)}</b> (
          {band(data.peer.reached_ia)}) had reached an IA by {data.peer.quarters} quarters.
        </p>
        <Note>Context, not the forecast.</Note>
      </PanelSection>
    </OutlookPanel>
  );
}

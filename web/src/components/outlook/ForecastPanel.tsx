import { CategoryTag, band, pct } from "@/components/Category";
import type { OutlookExample } from "@/lib/data";
import { Note, OutlookPanel, PanelSection } from "./Panel";

const CHART_MAX = 0.6; // IA bars run 0-60% so labels clear the whiskers
const DISPLAY_CAP = 0.4;

function quarterIndex(q: string) {
  const [y, n] = q.split("Q").map(Number);
  return y * 4 + (n - 1);
}

function Tile({ label, value, sub, muted }: { label: string; value: string; sub?: string; muted?: boolean }) {
  return (
    <div className="rounded-lg border border-line px-3 py-2.5">
      <p className="text-xs text-muted">{label}</p>
      <p className={`mt-0.5 text-xl font-semibold tabular-nums ${muted ? "text-muted" : ""}`}>
        {value} {sub && <span className="text-xs font-normal text-muted">({sub})</span>}
      </p>
    </div>
  );
}

export function ForecastPanel({ data }: { data: OutlookExample }) {
  const t = data.ia_timing;
  const start = quarterIndex(t.axis_start);
  const span = quarterIndex(t.axis_end) - start;
  const at = (q: string) => ((quarterIndex(q) - start) / span) * 100;
  const years = Array.from({ length: Math.floor(span / 4) + 1 }, (_, i) => Number(t.axis_start.slice(0, 4)) + i);

  return (
    <OutlookPanel
      step="02 — Project forecast"
      title="What is likely to happen, and when?"
      question="Quarterly competing-risks forecast · PJM calibration · default environment"
    >
      <PanelSection title={`This quarter (${data.next_quarter.quarter})`} tag={<CategoryTag kind="model" />}>
        <div className="grid gap-2 sm:grid-cols-3">
          <Tile label="Reach IA" value={`~${pct(data.next_quarter.ia.central)}`} sub={band(data.next_quarter.ia)} />
          <Tile label="Reach operation" value={data.next_quarter.operation === "under 5%" ? "<5%" : data.next_quarter.operation} />
          <Tile label="No IA or operation" value={`~${pct(data.next_quarter.no_ia_or_operation)}`} muted />
        </div>
        <Note>
          Project-specific withdrawal probability is not shown because historical validation found insufficient
          predictive skill.
        </Note>
      </PanelSection>

      <PanelSection title="Chance of reaching IA" tag={<CategoryTag kind="model" />}>
        <div
          role="img"
          aria-label={data.ia_by_horizon.map((h) => `within ${h.years} year${h.years > 1 ? "s" : ""}: ${pct(h.central)} (${band(h)})`).join("; ")}
          className="grid h-44 grid-cols-3 items-end gap-4 border-b border-line px-2"
        >
          {data.ia_by_horizon.map((h) => {
            const y = (v: number) => `${(v / CHART_MAX) * 100}%`;
            const capped = h.central >= DISPLAY_CAP;
            return (
              <div key={h.years} className="relative h-full">
                <div className="absolute inset-x-[22%] bottom-0 rounded-t bg-model" style={{ height: y(h.central) }} />
                <div className="absolute left-1/2 -ml-px w-0.5 bg-foreground" style={{ bottom: y(h.lo), height: y(h.hi - h.lo) }} />
                <div className="absolute inset-x-[38%] h-0.5 bg-foreground" style={{ bottom: y(h.hi) }} />
                <div className="absolute inset-x-[38%] h-0.5 bg-foreground" style={{ bottom: y(h.lo) }} />
                <div className="absolute inset-x-0 text-center text-base font-semibold" style={{ bottom: `calc(${y(h.hi)} + 6px)` }}>
                  {capped ? "40%+" : pct(h.central)}
                  <span className="block text-[11px] font-normal text-muted">{band(h)}</span>
                </div>
              </div>
            );
          })}
        </div>
        <div className="grid grid-cols-3 gap-4 px-2 pt-1.5 text-center text-xs text-muted">
          {data.ia_by_horizon.map((h) => (
            <span key={h.years}>within {h.years} year{h.years > 1 ? "s" : ""}</span>
          ))}
        </div>
        <Note>Bar = central estimate; whisker = IA-date data sensitivity. Central estimates of 40% or more display as “40%+”.</Note>
      </PanelSection>

      <PanelSection title="Chance of reaching operation" tag={<CategoryTag kind="model" suffix="coarse" />}>
        <div className="grid gap-1.5">
          {data.operation_by_horizon.map((o) => (
            <div key={o.years} className="flex justify-between gap-3 rounded-md border border-line px-3 py-1.5 text-sm">
              {o.years} year{o.years > 1 ? "s" : ""} <b className="font-semibold">{o.coarse}</b>
            </div>
          ))}
        </div>
        <Note>Shown coarsely: operation support is weak for this project.</Note>
      </PanelSection>

      <PanelSection title="IA timing, if it signs" tag={<CategoryTag kind="model" />}>
        <div className="relative mt-1 h-[74px]" role="img" aria-label={`80% range ${t.p10} to ${t.p90}, central quarter ${t.central}`}>
          <div className="absolute inset-x-0 top-[34px] h-0.5 bg-line" />
          <div className="absolute top-[27px] h-4 rounded-full border border-model/40 bg-model-bg" style={{ left: `${at(t.p10)}%`, width: `${at(t.p90) - at(t.p10)}%` }} />
          <div className="absolute top-[22px] -ml-px h-[26px] w-0.5 bg-model" style={{ left: `${at(t.central)}%` }} />
          <div className="absolute top-[17px] -ml-1.5 size-3 rounded-full border-2 border-background bg-model" style={{ left: `${at(t.central)}%` }} />
          <span className="absolute top-0 text-[11.5px] text-muted" style={{ left: `${at(t.p10)}%` }}>{t.p10}</span>
          <span className="absolute top-0 -translate-x-1/2 text-[11.5px] font-semibold" style={{ left: `${at(t.central)}%` }}>Central · {t.central}</span>
          <span className="absolute top-0 -translate-x-1/2 text-[11.5px] text-muted" style={{ left: `${at(t.p90)}%` }}>{t.p90}</span>
          {years.map((yr) => (
            <span key={yr} className="absolute top-[52px] font-mono text-[10.5px] text-muted" style={{ left: `${at(`${yr}Q1`)}%` }}>
              {yr}
            </span>
          ))}
        </div>
        <Note>80% timing range among projects that sign within the forecast horizon. Not a predicted date.</Note>
      </PanelSection>

      <PanelSection title="Peer benchmark" tag={<CategoryTag kind="bench" />}>
        <div className="rounded-lg bg-bench-bg p-3 text-sm">
          <p>
            Among {data.peer.group}, <b>~{pct(data.peer.reached_ia.central)}</b> ({band(data.peer.reached_ia)}) had reached an IA by{" "}
            {data.peer.quarters} quarters.
          </p>
          <p className="mt-1.5">
            Among projects that eventually signed, this project has already waited longer than{" "}
            <b>~{pct(data.peer.waited_longer_than.central)}</b> ({band(data.peer.waited_longer_than)}) of them.
          </p>
        </div>
      </PanelSection>

      <PanelSection title="Confidence flags">
        <ul className="flex flex-wrap gap-1.5">
          {data.flags.map((f) => (
            <li
              key={f.label}
              className={`rounded-full border px-2.5 py-1 text-xs ${f.level === "warn" ? "border-warn/30 bg-warn-bg text-warn" : "border-line bg-surface text-muted"}`}
            >
              {f.label}
            </li>
          ))}
        </ul>
      </PanelSection>
    </OutlookPanel>
  );
}

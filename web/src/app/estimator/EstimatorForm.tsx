"use client";

import { useState, type ReactNode } from "react";
import { Card } from "@/components/Page";
import type { EstimatorTrack, TrackKey, TrackRow } from "@/lib/data";

const TECHS = ["Solar", "Wind", "Storage", "Hybrid", "Gas/fossil", "Other"];
const SERVICES = ["NRIS", "ERIS"];
const TRACKS: { value: TrackKey; label: string }[] = [
  { value: "serial/legacy", label: "Serial / legacy (before AE1)" },
  { value: "TC1", label: "Transition Cycle 1 (AE1–AG1)" },
  { value: "TC2", label: "Transition Cycle 2 (AG2, AH1)" },
  { value: "unclassified", label: "AH2 and later (unclassified)" },
];
const TRACK_SHORT: Record<TrackKey, string> = {
  "serial/legacy": "Serial / legacy",
  TC1: "Transition Cycle 1",
  TC2: "Transition Cycle 2",
  unclassified: "AH2 and later (unclassified)",
};
const HORIZONS = [
  { key: "1y", field: "ia_1y", low: "ia_1y_anchor1y", years: 1 },
  { key: "2y", field: "ia_2y", low: "ia_2y_anchor1y", years: 2 },
  { key: "3y", field: "ia_3y", low: "ia_3y_anchor1y", years: 3 },
] as const;
const inputClass = "mt-1 w-full rounded-md border border-line bg-background px-3 py-2 text-sm";
const labelClass = "text-sm font-medium";

// --- helpers ----------------------------------------------------------------------------------

/** Same rule as research/ia_by_track.py: track from the queue-ID prefix. */
function trackFromQueueId(raw: string, entryYear: number): TrackKey | null {
  const id = raw.trim().toUpperCase();
  if (!id) return null;
  let prefix: string;
  let letters: string;
  const cycle = /^([A-Z]+)(\d?)-/.exec(id);
  if (cycle) {
    prefix = cycle[1] + cycle[2];
    letters = cycle[1];
  } else {
    const legacy = /^([A-Z]+)\d/.exec(id);
    if (!legacy) return null;
    prefix = letters = legacy[1];
  }
  if (["AE1", "AE2", "AF1", "AF2", "AG1"].includes(prefix)) return "TC1";
  if (["AG2", "AH1"].includes(prefix)) return "TC2";
  if (letters.length === 1 || ["AA", "AB", "AC", "AD"].includes(letters)) {
    return entryYear < 2021 ? "serial/legacy" : "unclassified";
  }
  return "unclassified";
}

function mwBin(mw: number) {
  if (mw < 50) return "<50";
  return mw < 200 ? "50-199" : "200+";
}

function cohortFor(track: TrackKey, year: number) {
  if (track === "TC1" || year > 2015) return "2016-20";
  return year <= 2010 ? "<=2010" : "2011-15";
}

function ageBin(quarters: number) {
  if (quarters <= 2) return String(Math.max(1, quarters));
  if (quarters <= 4) return "3-4";
  if (quarters <= 8) return "5-8";
  if (quarters <= 12) return "9-12";
  return quarters <= 20 ? "13-20" : "21+";
}

function pct(value: number) {
  const p = value * 100;
  if (p === 0) return "0%";
  if (p < 0.1) return "<0.1%";
  return p < 10 ? `${p.toFixed(1)}%` : `${Math.round(p)}%`;
}

const pctRange = (lo: number, hi: number) => `${pct(lo).replace("%", "")}–${pct(hi)}`;
const usd = (v: number) => v.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const whole = (v: number) => v.toLocaleString("en-US", { maximumFractionDigits: 0 });

function Note({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-xs text-muted">{children}</p>;
}

function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className={labelClass}>
      {label}
      {children}
      {hint && <span className="mt-1 block text-xs font-normal text-muted">{hint}</span>}
    </label>
  );
}

// --- sections ---------------------------------------------------------------------------------

function TrackCard({ data, track, derived, queueId }: { data: EstimatorTrack; track: TrackKey; derived: boolean; queueId: string }) {
  const anchor = track === "serial/legacy" || track === "TC1" ? data.model.anchors[track] : null;
  return (
    <Card title="Process track">
      <p className="text-lg font-semibold">{TRACK_SHORT[track]}</p>
      <p className="mt-1 text-sm text-muted">
        {derived ? `Derived from queue ID ${queueId.trim().toUpperCase()}.` : "Selected for this profile."}{" "}
        {data.track_rule[track]}.
      </p>
      {anchor && (
        <p className="mt-2 text-sm">
          Anchor used: <span className="font-medium">{anchor.rule}</span> ({anchor.window}, {anchor.ias} IAs
          {anchor.ias_1y !== undefined ? `; ${anchor.ias_1y} in 2025 alone` : ""}).
        </p>
      )}
      <Note>
        {anchor ? `Anchor rule: ${data.model.anchor_rule}. ` : ""}Source of the track groups: {data.track_rule.source}.
      </Note>
    </Card>
  );
}

function WaitingCard({
  data,
  track,
  stage,
  row,
  rate,
}: {
  data: EstimatorTrack;
  track: TrackKey;
  stage: string;
  row: TrackRow | null;
  rate: number;
}) {
  const modelTrack = track === "serial/legacy" || track === "TC1";
  let body: ReactNode;
  if (stage === "ia") {
    body = <p className="text-sm">IA already signed: no IA odds needed.</p>;
  } else if (track === "TC2") {
    body = <p className="text-sm">IA not expected before the TC2 final-agreement window.</p>;
  } else if (track === "unclassified") {
    body = <p className="text-sm">Not yet eligible for an IA in its cycle.</p>;
  } else if (!row) {
    body = <p className="text-sm text-muted">No matching profile in the export.</p>;
  } else {
    const calib = data.model.calibration[track as "serial/legacy" | "TC1"];
    const serial = track === "serial/legacy";
    const range = (h: (typeof HORIZONS)[number]) => {
      const p = row[h.field];
      if (serial) return pctRange(Math.min(row[h.low] ?? p, p), Math.max(row[h.low] ?? p, p));
      return pctRange(Math.min(1, p * calib[h.key].lo_mult), Math.min(1, p * calib[h.key].hi_mult));
    };
    body = (
      <>
        <p className="mb-2 text-xs font-medium text-model">
          {serial
            ? "Legacy queue nearly cleared (0 IAs in 2024, 1 in 2025); range spans both anchors."
            : "Model, shown as a range (calibration varies by year)"}
        </p>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-muted">
              <th className="py-1 font-normal">IA within</th>
              <th className="py-1 font-normal">Chance</th>
              {!serial && <th className="py-1 font-normal">Origins behind the range</th>}
            </tr>
          </thead>
          <tbody>
            {HORIZONS.map((h) => (
              <tr key={h.key} className="border-t border-line">
                <td className="py-1.5">
                  {h.years} year{h.years > 1 ? "s" : ""}
                </td>
                <td className="py-1.5 font-medium tabular-nums">{range(h)}</td>
                {!serial && <td className="py-1.5 tabular-nums text-muted">{calib[h.key].n_origins}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        {row.timing && (
          <p className="mt-3 text-sm">
            80% timing range if it signs: <span className="font-medium">{row.timing.p10}–{row.timing.p90}</span>, central{" "}
            {row.timing.p50}.
          </p>
        )}
        <Note>
          {serial
            ? "Low end: model re-anchored on 2025 alone (1 IA). High end: anchored on 2023–2025 (24 IAs). Timing uses the 2023–2025 anchor. "
            : "Range = model value ÷ the 75th to ÷ the 25th percentile of this track's past calibration ratios (predicted ÷ realized, one per forecast origin). TC1 ranges rest on only 5–6 forecast origins, so treat them as rough. "}
          {data.model.timing_note}.
        </Note>
      </>
    );
  }
  return (
    <Card title="Cost of waiting">
      {body}
      <div className="mt-4 border-t border-line pt-3">
        <p className="text-sm font-medium">Value retained if COD slips</p>
        <ul className="mt-2 grid grid-cols-3 gap-2 text-sm">
          {[1, 2, 3].map((t) => (
            <li key={t} className="rounded-md bg-surface px-2 py-1.5">
              <span className="block text-xs text-muted">
                {t} year{t > 1 ? "s" : ""}
              </span>
              <span className="font-medium tabular-nums">{pct(1 / (1 + rate) ** t)}</span>
            </li>
          ))}
        </ul>
        <Note>
          1 ÷ (1 + r)^t at r = {(rate * 100).toFixed(1)}%: the same cash flows moved later. A financial mechanic, not a
          model output or a valuation.
          {!modelTrack && stage !== "ia" ? " Applies to every track." : ""}
        </Note>
      </div>
    </Card>
  );
}

function FailCard({ data, stage, tech, mw }: { data: EstimatorTrack; stage: string; tech: string; mw: number }) {
  if (stage === "ia") {
    return (
      <Card title="Cost if it fails">
        <p className="text-sm text-muted">
          Not shown for IA-signed projects: the time-to-withdrawal range did not pass the backtest for that stage.
        </p>
      </Card>
    );
  }
  const c = data.cost_if_fails.studies[tech];
  return (
    <Card title="Cost if it fails">
      <p className="text-sm">
        If it withdraws, typically <span className="font-medium">{c.p25_q}–{c.p75_q} quarters</span> from now (median{" "}
        {c.median_q}).
      </p>
      <p className="mt-1 text-sm">
        Capacity held until then: <span className="font-medium">{whole((mw * c.p25_q) / 4)}–{whole((mw * c.p75_q) / 4)} MW-years</span>{" "}
        at {whole(mw)} MW.
      </p>
      <Note>
        {data.cost_if_fails.note} Based on {whole(c.n_withdrawn)} withdrawn projects
        {c.source === "technology" ? ` (${tech})` : " (all technologies; this cell was too small)"}.{" "}
        {data.cost_if_fails.backtest}. MW-years = MW × that range ÷ 4.
      </Note>
    </Card>
  );
}

function EraCard({ data }: { data: EstimatorTrack }) {
  const rows = [
    { key: "1y", label: "1 year" },
    { key: "3y", label: "3 years" },
    { key: "5y", label: "5 years" },
  ] as const;
  return (
    <Card title="Withdrawal by era (all PJM projects in studies)">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-muted">
            <th className="py-1 font-normal">Within</th>
            <th className="py-1 font-normal">Range across eras</th>
            <th className="py-1 font-normal">Average</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const e = data.era.by_horizon[r.key];
            return (
              <tr key={r.key} className="border-t border-line">
                <td className="py-1.5">{r.label}</td>
                <td className="py-1.5 tabular-nums">
                  <span className="font-medium">{pctRange(e.min, e.max)}</span>{" "}
                  <span className="text-xs text-muted">
                    ({e.min_origin} low, {e.max_origin} high)
                  </span>
                </td>
                <td className="py-1.5 tabular-nums">{pct(e.mean)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <Note>
        {data.era.note} Not a forecast for this project: the share has moved by up to 2–3× between eras.
      </Note>
    </Card>
  );
}

function DeadlineCard({ data, track }: { data: EstimatorTrack; track: TrackKey }) {
  const status: Record<TrackKey, string> = {
    "serial/legacy": "No documented transition-cycle decision point for this track.",
    TC1: "Faced the TC1 decision point in 2023Q3.",
    TC2: data.deadline.upcoming.TC2 ?? "TC2 decision points apply.",
    unclassified: "No decision point for this track is documented in the data.",
  };
  return (
    <Card title="Deadline exposure">
      <p className="text-sm">{status[track]}</p>
      {track === "TC2" && <Note>{data.deadline.upcoming_note}</Note>}
      <ul className="mt-3 grid gap-1.5 text-sm">
        {data.deadline.history.map((h) => (
          <li key={h.label} className="flex justify-between gap-3">
            <span>{h.label}</span>
            <span className="font-medium tabular-nums">{pct(h.share)}</span>
          </li>
        ))}
      </ul>
      {data.deadline.notes.map((n) => (
        <Note key={n}>{n}</Note>
      ))}
      <Note>Historical examples only; exposure is flagged by rule and the size of a future wave cannot be forecast.</Note>
    </Card>
  );
}

function MoneyCard({ data, mw, phase, track }: { data: EstimatorTrack; mw: number; phase: string; track: TrackKey }) {
  const m = data.manual_14h;
  const tier = m.study_deposit.find((t) => t.max_mw === null || mw <= t.max_mw) ?? m.study_deposit[m.study_deposit.length - 1];
  const p = m.phases.find((x) => x.key === phase) ?? m.phases[0];
  if (track === "serial/legacy" || track === "TC1") {
    return (
      <Card title="Money at risk on withdrawal">
        <p className="text-sm">
          {track === "serial/legacy"
            ? "Readiness deposits do not apply to legacy-process projects."
            : "TC1 rules: RD1 not at risk through close of Decision Point I, 100% after. TC1 completed November 2025."}
        </p>
      </Card>
    );
  }
  const nonRefundable = tier.usd * m.study_deposit_nonrefundable;
  const rd1 = m.rd1_per_mw * mw;
  const rd1AtRisk = rd1 * p.rd1_at_risk;
  return (
    <Card title="Money at risk on withdrawal (new cycle process)">
      <p className="text-2xl font-semibold tabular-nums">{usd(nonRefundable + rd1AtRisk)}</p>
      <p className="text-sm text-muted">minimum at risk · {p.label}</p>
      <table className="mt-3 w-full text-sm">
        <tbody>
          <tr className="border-t border-line">
            <td className="py-1.5">Study deposit ({whole(mw)} MW tier)</td>
            <td className="py-1.5 text-right tabular-nums">{usd(tier.usd)}</td>
          </tr>
          <tr className="border-t border-line">
            <td className="py-1.5">Non-refundable 10%</td>
            <td className="py-1.5 text-right tabular-nums">{usd(nonRefundable)}</td>
          </tr>
          <tr className="border-t border-line">
            <td className="py-1.5">Readiness Deposit 1 ($4,000 × MW)</td>
            <td className="py-1.5 text-right tabular-nums">{usd(rd1)}</td>
          </tr>
          <tr className="border-t border-line">
            <td className="py-1.5">RD1 at risk in this phase ({pct(p.rd1_at_risk)})</td>
            <td className="py-1.5 text-right tabular-nums">{usd(rd1AtRisk)}</td>
          </tr>
        </tbody>
      </table>
      <Note>
        Applies to the new cycle process only{track === "TC2" ? "; transition-cycle rules may differ" : ""}.
        Study deposit is set by the greater of MFO or CIR MW. Minimum at risk = 10% of the study deposit + RD1 × the at-risk
        share for the phase.
      </Note>
      <Note>
        It rises with network-upgrade cost: RD2 at Decision Point I = max(10% of Phase I network-upgrade cost, RD1) − RD1,
        100% at risk after close of DP II; RD3 at Decision Point II = max(20% of Phase II network-upgrade cost, RD1 + RD2) −
        (RD1 + RD2), 100% at risk. Both can be zero. Network-upgrade costs are not in the data, so they are left out.
      </Note>
      <Note>
        Deposits are refunded on withdrawal if upgrade costs rise 25%+ and more than $10k/MW at DP II, or 35%+ and more than
        $25k/MW at DP III. Forfeited deposits go to a cycle pool for underfunded upgrades and leftovers are refunded pro
        rata, so &quot;at risk&quot; is an upper bound, not a certain loss.
      </Note>
      <Note>Source: {m.source}.</Note>
    </Card>
  );
}

// --- form -------------------------------------------------------------------------------------

export function EstimatorForm({ data }: { data: EstimatorTrack }) {
  const [queueId, setQueueId] = useState("");
  const [chosenTrack, setChosenTrack] = useState<TrackKey>("TC1");
  const [tech, setTech] = useState("Solar");
  const [mw, setMw] = useState(100);
  const [service, setService] = useState("NRIS");
  const [entryYear, setEntryYear] = useState(2019);
  const [stage, setStage] = useState("studies");
  const [quarters, setQuarters] = useState(24);
  const [ratePct, setRatePct] = useState(8);
  const [phase, setPhase] = useState(data.manual_14h.phases[0].key);

  const derived = trackFromQueueId(queueId, entryYear);
  const track = derived ?? chosenTrack;
  const validMw = Number.isFinite(mw) && mw > 0 ? mw : 0;
  const rate = Number.isFinite(ratePct) && ratePct >= 0 ? ratePct / 100 : 0.08;
  const row =
    track === "serial/legacy" || track === "TC1"
      ? (data.rows.find(
          (r) =>
            r.track === track &&
            r.tech === tech &&
            r.mw_bin === mwBin(validMw) &&
            r.service_type === service &&
            r.cohort === cohortFor(track, entryYear) &&
            r.stage_age_bin === ageBin(Math.max(1, Math.round(quarters || 1))),
        ) ?? null)
      : null;

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <form onSubmit={(e) => e.preventDefault()} className="grid gap-4 rounded-lg border border-line p-4">
        <Field label="Queue ID (optional)" hint="A real PJM queue ID sets the track, e.g. AF1-123.">
          <input value={queueId} onChange={(e) => setQueueId(e.target.value)} placeholder="e.g. AF1-123" className={inputClass} />
        </Field>
        {queueId.trim() && !derived && (
          <p className="-mt-2 text-xs text-warn">Could not read a track from that ID; choose one below.</p>
        )}
        <Field label="Process track">
          <select
            value={track}
            disabled={derived !== null}
            onChange={(e) => setChosenTrack(e.target.value as TrackKey)}
            className={`${inputClass} disabled:opacity-70`}
          >
            {TRACKS.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Technology">
          <select value={tech} onChange={(e) => setTech(e.target.value)} className={inputClass}>
            {TECHS.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </Field>
        <Field label="Capacity (MW)" hint="For the deposit, use the greater of MFO or CIR.">
          <input type="number" min="0.1" step="any" value={mw} onChange={(e) => setMw(e.target.valueAsNumber)} className={inputClass} />
        </Field>
        <Field label="Service type">
          <select value={service} onChange={(e) => setService(e.target.value)} className={inputClass}>
            {SERVICES.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field
          label="Entry year"
          hint={track === "TC1" ? "TC1 projects are scored as 2016–20 entrants." : undefined}
        >
          <input
            type="number"
            min="1997"
            max="2025"
            step="1"
            value={entryYear}
            onChange={(e) => setEntryYear(e.target.valueAsNumber)}
            className={inputClass}
          />
        </Field>
        <Field label="Current stage">
          <select value={stage} onChange={(e) => setStage(e.target.value)} className={inputClass}>
            <option value="studies">In studies</option>
            <option value="ia">IA signed</option>
          </select>
        </Field>
        <Field label="Quarters in current stage">
          <input
            type="number"
            min="1"
            step="1"
            value={quarters}
            onChange={(e) => setQuarters(e.target.valueAsNumber)}
            className={inputClass}
          />
        </Field>
        <Field label="Discount rate (%)" hint="Illustrative; default 8%.">
          <input type="number" min="0" step="0.5" value={ratePct} onChange={(e) => setRatePct(e.target.valueAsNumber)} className={inputClass} />
        </Field>
        <Field label="Phase (Manual 14H)">
          <select value={phase} onChange={(e) => setPhase(e.target.value)} className={inputClass}>
            {data.manual_14h.phases.map((p) => (
              <option key={p.key} value={p.key}>
                {p.label}
              </option>
            ))}
          </select>
        </Field>
      </form>

      <div aria-live="polite" className="grid min-w-0 gap-4">
        <TrackCard data={data} track={track} derived={derived !== null} queueId={queueId} />
        <WaitingCard data={data} track={track} stage={stage} row={row} rate={rate} />
        <FailCard data={data} stage={stage} tech={tech} mw={validMw} />
        <MoneyCard data={data} mw={validMw} phase={phase} track={track} />
        <div className="grid gap-4 xl:grid-cols-2">
          <EraCard data={data} />
          <DeadlineCard data={data} track={track} />
        </div>
      </div>
    </div>
  );
}

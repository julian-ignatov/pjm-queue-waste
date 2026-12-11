import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight } from "@/components/ArrowRight";
import type { ReactNode } from "react";
import { ClosedIllustration, ForecastIllustration, OutsideIllustration, QueueIllustration } from "@/components/TileIllustrations";
import { OutcomeBars, OutcomeLegend, type OutcomeRow } from "@/components/outcomes/OutcomeBars";
import { getQueueOverview, type OutcomeHorizon } from "@/lib/queueOverview";

export const metadata: Metadata = { title: "Queue | Queue Outlook" };

// Ticket 20, screen 1 of 3: what the model (pjm_beta_v2dp) expects for PJM's active queue.
// Every number is an aggregate of the engine's per-project outputs (research/export_queue_overview_v2dp.py).

const n0 = (x: number) => Math.round(x).toLocaleString("en-US");
const gw1 = (x: number) => `${x.toFixed(1)} GW`;

function rows(o: OutcomeHorizon[]): OutcomeRow[] {
  return o.map((h) => ({
    label: `${h.years} year${h.years > 1 ? "s" : ""}`,
    sublabel: `by ${h.quarter.replace("Q", " Q")}`,
    values: { withdraw_pre_ia: h.withdraw_pre_ia.n, withdraw_post_ia: h.withdraw_post_ia.n, cod: h.cod.n, still_waiting: h.still_waiting.n },
    detail: { withdraw_pre_ia: gw1(h.withdraw_pre_ia.gw), withdraw_post_ia: gw1(h.withdraw_post_ia.gw), cod: gw1(h.cod.gw), still_waiting: gw1(h.still_waiting.gw) },
  }));
}

/** One compact line: new IAs signed by each horizon (counts; the GW is in the Table view). */
function IALine({ o, allSigned }: { o: OutcomeHorizon[]; allSigned?: boolean }) {
  return (
    <p className="text-xs text-muted">
      <span className="mr-2 inline-block h-0.5 w-4 bg-model align-middle" aria-hidden="true" />
      {allSigned ? "All already hold a signed IA" : (
        <>
          New IAs signed
          {o.map((h) => (
            <span key={h.quarters}> · {h.years}y <span className="text-foreground tabular-nums">{n0(h.ia.n)}</span></span>
          ))}
        </>
      )}
    </p>
  );
}

/** Table view column with the signed-IA count and GW per horizon. */
const iaColumn = (o: OutcomeHorizon[]) => ({ label: "New IAs signed", values: o.map((h) => `${n0(h.ia.n)} · ${gw1(h.ia.gw)}`) });

function Tile({ label, n, gw, sub, tone, art: Art }: { label: string; n: number; gw: number; sub?: string; tone?: "main" | "muted"; art?: (p: { className?: string }) => ReactNode }) {
  return (
    <div className={`relative rounded-2xl border p-5 ${tone === "main" ? "border-accent-line bg-accent-bg" : "border-line bg-panel"}`}>
      {Art && <span className="absolute top-4 right-4 block h-12 w-12"><Art className="h-full w-full" /></span>}
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-4xl font-semibold tracking-tight tabular-nums">{n0(n)}</p>
      <p className="mt-0.5 text-base tabular-nums text-muted">{gw1(gw)}</p>
      {sub && <p className="mt-2 text-xs text-muted">{sub}</p>}
    </div>
  );
}

/** Decorative signpost at a fork, for the next-decision-point card. Purely visual: aria-hidden. */
function SignpostIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true" focusable="false">
      {/* cloud */}
      <g fill="var(--background)" opacity="0.9">
        <circle cx="34" cy="34" r="10" />
        <circle cx="46" cy="29" r="13" />
        <circle cx="59" cy="35" r="9" />
        <rect x="34" y="34" width="25" height="10" rx="5" />
      </g>
      {/* ground and forking paths */}
      <ellipse cx="80" cy="140" rx="62" ry="9" fill="var(--accent-line)" />
      <path d="M80 140 C70 146 44 150 22 150" fill="none" stroke="var(--background)" strokeWidth="5" strokeLinecap="round" />
      <path d="M80 140 C90 146 116 150 138 150" fill="none" stroke="var(--background)" strokeWidth="5" strokeLinecap="round" />
      {/* post */}
      <rect x="76" y="42" width="8" height="99" rx="3" fill="var(--muted)" />
      <circle cx="80" cy="42" r="6" fill="var(--accent)" />
      {/* signs */}
      <path d="M84 52 H134 L146 64 L134 76 H84 Z" fill="var(--accent)" />
      <path d="M94 64 H130" stroke="var(--background)" strokeWidth="3" strokeLinecap="round" />
      <path d="M76 86 H28 L16 98 L28 110 H76 Z" fill="var(--o-wdpost)" />
      <path d="M30 98 H66" stroke="var(--background)" strokeWidth="3" strokeLinecap="round" />
      {/* sun */}
      <circle cx="128" cy="26" r="9" fill="var(--accent-line)" />
    </svg>
  );
}

export default function QueuePage() {
  const d = getQueueOverview();
  if (!d) {
    return (
      <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">
        Queue data not found (web/data/queue_overview_v2dp.json). Build it with{" "}
        <code>model/.venv/bin/python research/export_queue_overview_v2dp.py</code>.
      </p>
    );
  }
  const p = d.population;
  const dp = d.next_dp;
  const dpTotal = dp.reduce((a, e) => ({ exposed: a.exposed + e.exposed, gw: a.gw + e.exposed_gw, wd: a.wd + e.withdrawals, wdgw: a.wdgw + e.withdrawals_gw }), { exposed: 0, gw: 0, wd: 0, wdgw: 0 });
  return (
    <div className="mx-auto grid max-w-[1200px] gap-8">
      <header>
        <h2 className="text-3xl font-semibold tracking-tight">PJM&apos;s active queue</h2>
      </header>

      {/* a) population */}
      <section aria-labelledby="q-pop">
        <h3 id="q-pop" className="sr-only">Population</h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile label="Active in the queue" art={QueueIllustration} n={p.active.n} gw={p.active.gw} sub={`end of ${d.provenance.forecast_origin}`} />
          <Tile label="Forecast" art={ForecastIllustration} n={p.forecast.n} gw={p.forecast.gw} tone="main" sub="the projects on this page" />
          <Tile label="Queue closed" art={ClosedIllustration} n={p.closed_queue.n} gw={p.closed_queue.gw} sub="moved to Cycle 1, not forecast" />
          <Tile label="Outside model support" art={OutsideIllustration} n={p.not_supported.n} gw={p.not_supported.gw} sub="size or time in stage outside the data" />
        </div>
      </section>

      {/* b) expected outcomes */}
      <section aria-labelledby="q-out" className="rounded-2xl border border-line p-6">
        <h3 id="q-out" className="mb-5 text-xl font-semibold">What happens to the {n0(p.forecast.n)} forecast projects</h3>
        <OutcomeBars rows={rows(d.outcomes)} kind="count" total={p.forecast.n} unitWord="projects" extra={iaColumn(d.outcomes)} />
        <div className="mt-4"><IALine o={d.outcomes} /></div>
      </section>

      {/* c) by group, collapsed. Cards in a row share row heights (subgrid: header / bars / IA line), like Compare. */}
      <details className="group rounded-2xl border border-line">
        <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-3 gap-y-1 px-6 py-4">
          <span className="text-lg font-semibold">
            <span className="mr-2 inline-block text-xs text-muted transition-transform group-open:rotate-90" aria-hidden="true">▶</span>
            Breakdown by queue group
          </span>
          <span className="text-sm text-muted">{d.groups.map((g) => g.label).join(", ")}</span>
        </summary>
        <div className="px-6 pb-6">
          <OutcomeLegend />
          <div className="mt-4 grid gap-5 lg:grid-cols-2">
            {d.groups.map((g) => (
              <div key={g.key} className="rounded-2xl border border-line p-5 lg:row-span-3 lg:grid lg:grid-rows-subgrid lg:gap-y-0">
                <div className="mb-4 flex items-baseline justify-between gap-3">
                  <p className="text-lg font-semibold">{g.label}</p>
                  <p className="text-sm text-muted tabular-nums">{n0(g.n)} projects · {gw1(g.gw)}</p>
                </div>
                <OutcomeBars rows={rows(g.outcomes)} kind="count" total={g.n} unitWord="projects" legend={false}
                  extra={g.by_stage.studies ? iaColumn(g.outcomes) : undefined} />
                <div className="mt-3"><IALine o={g.outcomes} allSigned={!g.by_stage.studies} /></div>
              </div>
            ))}
          </div>
        </div>
      </details>

      {/* d) next decision point */}
      {dp.length > 0 && (
        <section aria-labelledby="q-dp" className="rounded-2xl border border-accent-line bg-accent-bg p-6">
          <div className="flex items-center gap-8">
            <SignpostIllustration className="hidden size-44 shrink-0 sm:block" />
            <div className="min-w-0 flex-1">
              <h3 id="q-dp" className="text-xl font-semibold">Next decision point: {dp[0].name}, {dp[0].quarter.replace("Q", " Q")}</h3>
              <div className="mt-4 grid gap-6 sm:grid-cols-2">
                <div>
                  <p className="text-sm text-muted">Projects expected to face it</p>
                  <p className="text-4xl font-semibold tabular-nums">{n0(dpTotal.exposed)}</p>
                  <p className="text-sm text-muted tabular-nums">{gw1(dpTotal.gw)}</p>
                </div>
                <div>
                  <p className="text-sm text-muted">Expected withdrawals there</p>
                  <p className="text-4xl font-semibold tabular-nums">{n0(dpTotal.wd)}</p>
                  <p className="text-sm text-muted tabular-nums">{gw1(dpTotal.wdgw)}</p>
                </div>
              </div>
            </div>
          </div>
        </section>
      )}

      <div className="flex justify-end">
        <Link href="/projects" className="inline-flex items-center gap-1.5 rounded-xl bg-foreground px-5 py-2.5 text-sm font-semibold text-background">
          Look up a project <ArrowRight />
        </Link>
      </div>
    </div>
  );
}

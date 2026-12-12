import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import type { EngineMeta } from "@/app/compare/types";
import { ArrowRight } from "@/components/ArrowRight";
import { CountUp } from "@/components/landing/CountUp";
import { LandingMap } from "@/components/landing/LandingMap";
import { WithdrawnBars } from "@/components/landing/WithdrawnBars";
import { getRealizedWaste } from "@/lib/data";
import { buildLandingMap } from "@/lib/landingMap";
import { callEngine } from "@/lib/pjmEngine";
import { getQueueOverview } from "@/lib/queueOverview";

export const metadata: Metadata = { title: "Queue Outlook · PJM beta" };

// Landing page (display only). The hero map plots every active project from the same list the Project picker uses
// (engine `meta`), tagged from the engine's `project_status` (same split as the Queue page; a project without a status
// is "status unknown", never "queue closed"). Geometry is computed
// on the server (lib/landingMap.ts) at request time; nothing derived from the LBNL project data is stored.

/** Hero map: needs the engine (projects and their status), so it runs at request time inside Suspense. */
async function HeroMap() {
  await connection();
  const meta = await callEngine<EngineMeta>("meta");
  const projects = meta.ok ? meta.result.existing_projects.items : [];
  const map = buildLandingMap(projects, meta.ok ? meta.result.project_status ?? {} : {});
  return (
    <div data-placement={`county ${map.placement.county} · state ${map.placement.state} · zone ${map.placement.zone}`}>
      <LandingMap map={map} />
      {!meta.ok && <p className="mt-2 text-center text-xs text-muted">Project data unavailable (forecasting engine not running).</p>}
    </div>
  );
}

function MapPlaceholder() {
  return <div className="mx-auto aspect-[760/700] w-full max-w-[min(100%,calc((100svh-9.5rem)*1.08))] rounded-2xl bg-surface/50" aria-hidden="true" />;
}

function Stat({ big, unit, sub }: { big: React.ReactNode; unit: string; sub: React.ReactNode }) {
  return (
    <div>
      <p className="text-3xl font-semibold tracking-tight">{big}</p>
      <p className="mt-0.5 text-sm text-muted">
        <span className="text-foreground">{unit}</span> · {sub}
      </p>
    </div>
  );
}

const STEPS = [
  { href: "/queue", title: "Queue", text: "The whole queue's outlook" },
  { href: "/projects", title: "Project", text: "One project's odds and its next decision point" },
  { href: "/cost", title: "Cost", text: "What a delay costs" },
];

export default function LandingPage() {
  const d = getQueueOverview();
  const active = d?.population.active;
  const forecast = d?.population.forecast;
  const waste = getRealizedWaste();
  return (
    <div className="lp mx-auto grid max-w-[1320px] gap-20 pb-12">
      {/* Hero: text left, map right; fits above the fold at 1440 px and at 125% zoom */}
      <section className="grid items-center gap-8 lg:min-h-[calc(100svh-7.5rem)] lg:grid-cols-[minmax(0,28rem)_minmax(0,1fr)] xl:gap-12">
        <div>
          <p className="text-sm font-medium text-accent">PJM interconnection queue · end of 2025</p>
          <h2 className="mt-3 text-5xl font-semibold tracking-tight xl:text-6xl">Queue Outlook</h2>
          <p className="mt-5 text-lg leading-relaxed text-muted">
            <span className="text-foreground">{active ? active.n.toLocaleString("en-US") : "1,259"} projects</span> are waiting to
            connect to the grid that serves 67 million people across 13 states and DC. We forecast what happens to them.
          </p>
          <div className="mt-8 grid grid-cols-3 gap-4 border-t border-line pt-5">
            {active && <Stat big={<CountUp value={active.n} />} unit="active" sub={<><CountUp value={active.gw} decimals={1} /> GW</>} />}
            {forecast && <Stat big={<CountUp value={forecast.n} />} unit="forecast" sub={<><CountUp value={forecast.gw} decimals={1} /> GW</>} />}
            <Stat big={<>13 <span className="text-xl font-medium text-muted">+ DC</span></>} unit="states" sub="67M people" />
          </div>
          <Link
            href="/queue"
            transitionTypes={["landing-exit"]}
            className="mt-9 inline-flex items-center gap-2 rounded-xl bg-foreground px-6 py-3 text-base font-semibold text-background hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            Explore the queue <ArrowRight />
          </Link>
        </div>
        <Suspense fallback={<MapPlaceholder />}>
          <HeroMap />
        </Suspense>
      </section>

      {/* Withdrawn vs built: from data/realized_waste.json (the same file the earlier Queue History page used). The
          deck rounds these as 596 GW withdrew vs 98 GW built (86%); this file gives 595.2 / 96.6 GW (86.0%). */}
      <section aria-labelledby="lp-waste" className="grid gap-8">
        <h3 id="lp-waste" className="text-2xl font-semibold tracking-tight">Most capacity that leaves PJM&apos;s queue never gets built</h3>
        <WithdrawnBars withdrawnGw={waste.total_withdrawn_gw} builtGw={waste.total_built_gw} />
      </section>

      <nav aria-label="What you can do here">
        <ol className="grid gap-3 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.href} className="relative">
              <Link href={s.href} className="group flex h-full items-start gap-4 rounded-2xl border border-line bg-panel p-5 hover:border-accent-line hover:bg-accent-bg">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-accent-bg text-sm font-semibold text-accent group-hover:bg-background">{i + 1}</span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1.5 text-lg font-semibold">
                    {s.title} <ArrowRight className="text-muted transition-transform group-hover:translate-x-0.5" />
                  </span>
                  <span className="mt-0.5 block text-sm text-muted">{s.text}</span>
                </span>
              </Link>
            </li>
          ))}
        </ol>
      </nav>
    </div>
  );
}

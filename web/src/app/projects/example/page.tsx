import type { Metadata } from "next";
import Link from "next/link";
import { CategoryLegend, band, pct } from "@/components/Category";
import { EnvironmentPanel } from "@/components/outlook/EnvironmentPanel";
import { FinancialPanel } from "@/components/outlook/FinancialPanel";
import { ForecastPanel } from "@/components/outlook/ForecastPanel";
import { getOutlookExample } from "@/lib/data";

export const metadata: Metadata = { title: "Validated example outlook | Queue Outlook" };

const STAGE_LABEL = { in_studies: "In studies", ia_signed: "IA signed" } as const;

function Status({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "ok" }) {
  return (
    <div className="rounded-lg border border-line px-3.5 py-2.5">
      <p className="text-[11px] tracking-wider text-muted uppercase">{label}</p>
      <p className={`mt-0.5 text-lg font-semibold whitespace-nowrap tabular-nums ${tone === "ok" ? "text-ok" : ""}`}>
        {value} {sub && <span className="text-xs font-normal text-muted">{sub}</span>}
      </p>
    </div>
  );
}

export default function ExampleOutlookPage() {
  const data = getOutlookExample();
  const p = data.project;
  const ia3 = data.ia_by_horizon.find((h) => h.years === 3);
  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] tracking-widest text-muted uppercase">
        <span><Link href="/projects" className="underline">My Projects</Link> / Validated example outlook · {p.region} calibration · forecast origin {data.as_of}</span>
        <span className="rounded-full border border-line px-2.5 py-0.5">Beta · validated example project</span>
      </div>

      <div className="mb-5 grid items-end gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div>
          <h2 className="text-3xl font-semibold tracking-tight">
            {p.mw} MW {p.technology} — {p.region} / {p.location}
          </h2>
          <p className="mt-1.5 text-muted">
            <b className="text-foreground">{p.service}</b> · {STAGE_LABEL[p.stage]} · <b className="text-foreground">{p.quarters_in_stage} quarters</b> in queue · Default environment: <b className="text-foreground">long-run PJM processing</b>
          </p>
        </div>
        <div className="grid gap-2 sm:grid-cols-3">
          {ia3 && <Status label="IA within 3 years" value={pct(ia3.central)} sub={`(${band(ia3)})`} />}
          <Status label="IA timing, if it signs" value={data.ia_timing.central} sub="central" />
          <Status label="Deadline risk" value={data.deadline.flagged ? "Flagged" : "Not flagged"} tone={data.deadline.flagged ? undefined : "ok"} />
        </div>
      </div>

      <CategoryLegend />

      <div className="mt-5 hidden grid-cols-[1fr_auto_1fr_auto_1fr] items-center gap-3 font-mono text-[11px] tracking-widest text-muted uppercase xl:grid">
        <span>01 · <b className="text-foreground">Environment</b></span>
        <span aria-hidden="true">→</span>
        <span>02 · <b className="text-foreground">Project forecast</b></span>
        <span aria-hidden="true">→</span>
        <span>03 · <b className="text-foreground">Financial sensitivity</b></span>
      </div>

      <div className="mt-3 grid items-stretch gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)_minmax(0,1fr)]">
        <EnvironmentPanel data={data} />
        <ForecastPanel data={data} />
        <FinancialPanel timing={data.ia_timing} />
      </div>

      <div className="mt-5 grid gap-3 rounded-xl border border-line p-4 text-sm text-muted md:grid-cols-[14rem_minmax(0,1fr)]">
        <b className="text-foreground">Deliberately not shown in this beta</b>
        <p>
          Project-specific multi-year withdrawal probability · any 5-year forecast · probability still unresolved ·
          incremental-delay estimate · model-estimated financial loss · backlog-vs-regime attribution · queue position as
          a causal driver · precise operation probability. These did not pass historical validation, or remain under
          review. See Methodology.
        </p>
      </div>
      <p className="mt-3 text-xs text-muted">
        This page shows one hand-validated example project. For your own projects, save them in{" "}
        <Link href="/projects" className="underline">My Projects</Link> and open their forecast there or in Compare Projects.
      </p>
    </>
  );
}

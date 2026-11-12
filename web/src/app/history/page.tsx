import type { Metadata } from "next";
import { BreakdownTable } from "@/components/BreakdownTable";
import { CategoryTag } from "@/components/Category";
import { Card, PageHeader } from "@/components/Page";
import { WithdrawnChart } from "@/components/WithdrawnChart";
import { getRealizedWaste } from "@/lib/data";

const whole = (value: number) => value.toLocaleString("en-US", { maximumFractionDigits: 0 });

function Stat({ title, value, note }: { title: string; value: string; note: string }) {
  return (
    <Card title={title}>
      <p className="text-2xl font-semibold tabular-nums">{value}</p>
      <p className="mt-1 text-xs text-muted">{note}</p>
    </Card>
  );
}

export const metadata: Metadata = { title: "Queue history | Queue Outlook" };

export default function QueueHistoryPage() {
  const data = getRealizedWaste();
  const peak = data.by_withdrawal_year.reduce((a, b) => (b.withdrawn_gw > a.withdrawn_gw ? b : a));
  return (
    <>
      <PageHeader
        title="Queue history"
        description="What has already happened to projects that withdrew from the PJM queue. Historical facts, not forecasts."
        placeholder={data.placeholder}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm text-muted">
        <CategoryTag kind="bench" />
        Time in queue is not the same as delay: these totals include normal processing time, and they say nothing about
        whether a withdrawn project blocked another one.
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Stat
          title="Capacity withdrawn"
          value={`${whole(data.total_withdrawn_gw)} GW`}
          note={`${whole(data.n_withdrawn)} projects, against ${whole(data.total_built_gw)} GW built`}
        />
        <Stat
          title="Capacity-years held by withdrawn projects"
          value={`${whole(data.gw_years_wasted)} GW-years`}
          note="MW × time from queue entry to withdrawal. Queue occupancy, not a measure of harm to other projects"
        />
        <Stat
          title="Median time to withdrawal"
          value={`${data.median_years_to_withdrawal.toFixed(2)} years`}
          note="From queue entry, across withdrawn projects"
        />
        <Stat
          title="Study effort on projects that later withdrew"
          value={`${whole(data.study_quarters_wasted)} project-quarters`}
          note="Quarters withdrawn projects spent in studies"
        />
        <Stat
          title="Withdrew after an IA"
          value={`At least ${whole(data.n_withdrew_after_ia)}`}
          note={`${whole(data.gw_withdrew_after_ia)} GW. Another ${whole(data.n_ia_executed_without_usable_date)} projects (${whole(data.gw_ia_executed_without_usable_date)} GW) are marked IA executed but have no usable IA date, so they count as in studies.`}
        />
      </div>

      <div className="mt-4">
        <Card title="Withdrawn GW by withdrawal year and stage at withdrawal">
          <p className="mb-3 text-sm">
            {peak.year} is the largest year, with {peak.withdrawn_gw.toFixed(1)} GW withdrawn.
          </p>
          <WithdrawnChart rows={data.by_withdrawal_year} />
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-muted">Show the data as a table</summary>
            <div className="mt-2 max-w-xl">
              <BreakdownTable label="Year" rows={data.by_withdrawal_year} name={(r) => r.year} />
            </div>
          </details>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="By stage at withdrawal">
          <BreakdownTable label="Stage" rows={data.by_stage_at_withdrawal} name={(r) => r.stage} />
        </Card>
        <Card title="By entry cohort">
          <BreakdownTable label="Cohort" rows={data.by_cohort} name={(r) => r.cohort} />
        </Card>
        <Card title="By technology">
          <BreakdownTable label="Technology" rows={data.by_tech} name={(r) => r.tech} />
        </Card>
      </div>
    </>
  );
}

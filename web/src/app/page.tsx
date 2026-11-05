import { BreakdownTable } from "@/components/BreakdownTable";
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

export default function OverviewPage() {
  const data = getRealizedWaste();
  const peak = data.by_withdrawal_year.reduce((a, b) => (b.withdrawn_gw > a.withdrawn_gw ? b : a));
  return (
    <>
      <PageHeader
        title="Overview"
        description="Realized waste in PJM: the headline numbers."
        placeholder={data.placeholder}
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Stat
          title="Capacity withdrawn"
          value={`${whole(data.total_withdrawn_gw)} GW`}
          note={`${whole(data.n_withdrawn)} projects, against ${whole(data.total_built_gw)} GW built`}
        />
        <Stat
          title="GW-years wasted"
          value={whole(data.gw_years_wasted)}
          note="MW × time from queue entry to withdrawal"
        />
        <Stat
          title="Median time to withdrawal"
          value={`${data.median_years_to_withdrawal.toFixed(2)} years`}
          note="From queue entry, across withdrawn projects"
        />
        <Stat
          title="Study quarters wasted"
          value={whole(data.study_quarters_wasted)}
          note="Quarters withdrawn projects spent in studies"
        />
        <Stat
          title="Withdrew after an IA"
          value={`At least ${whole(data.n_withdrew_after_ia)}`}
          note={`${whole(data.gw_withdrew_after_ia)} GW. Another ${whole(data.n_ia_executed_without_usable_date)} projects (${whole(data.gw_ia_executed_without_usable_date)} GW) are marked IA executed but have no usable IA date, so they count as in studies.`}
        />
        <Stat
          title="Dollars forfeited"
          value={data.dollars_forfeited_est === null ? "Not estimated yet" : `$${whole(data.dollars_forfeited_est)}`}
          note="Needs the deposit schedule"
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

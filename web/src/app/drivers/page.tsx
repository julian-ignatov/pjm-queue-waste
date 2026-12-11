import type { Metadata } from "next";
import { CategoryTag, band, pct } from "@/components/Category";
import { Card, PageHeader } from "@/components/Page";
import { getDrivers, getOutlookExample } from "@/lib/data";
import { DriversTable } from "./DriversTable";

export const metadata: Metadata = { title: "Drivers & Environment | Queue Outlook" };

export default function DriversPage() {
  const data = getDrivers();
  const outlook = getOutlookExample();
  return (
    <>
      <PageHeader
        title="Drivers & Environment"
        description="The queue environment a project is operating in. Context for the forecast, not causal effects."
        placeholder={data.placeholder}
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Processing Environment">
          <div className="mb-2"><CategoryTag kind="model" /></div>
          <p className="mb-2 text-sm text-muted">
            Example project ({outlook.project.mw} MW {outlook.project.technology.toLowerCase()}): chance of reaching IA within 3 years
          </p>
          <ul className="grid gap-1.5 text-sm">
            {outlook.environments.map((env) => (
              <li key={env.key} className="flex justify-between gap-3">
                <span>
                  {env.label} <span className="text-xs text-muted">{env.note}</span>
                </span>
                <span className="font-medium tabular-nums">
                  {pct(env.ia_3y.central)} <span className="text-xs font-normal text-muted">({band(env.ia_3y)})</span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Administrative Deadlines">
          <div className="mb-2"><CategoryTag kind="bench" /></div>
          <ul className="grid gap-1.5 text-sm">
            {outlook.deadline.history.map((h) => (
              <li key={h.label} className="flex justify-between gap-3">
                <span>{h.label}</span>
                <span className="font-medium tabular-nums">{pct(h.share)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted">
            Share withdrawn in the deadline quarter. Exposure is flagged by rule; the size of a future wave cannot be
            forecast.
          </p>
        </Card>
        <Card title="Peer Progression">
          <div className="mb-2"><CategoryTag kind="bench" /></div>
          <p className="text-sm">
            Among {outlook.peer.group}, {pct(outlook.peer.reached_ia.central)} ({band(outlook.peer.reached_ia)}) had reached an IA
            by {outlook.peer.quarters} quarters.
          </p>
          <p className="mt-2 text-xs text-muted">
            Peer groups use technology × size when there are at least 50 projects and 15 IA events, otherwise technology
            only.
          </p>
        </Card>
      </div>

      <section className="mt-8">
        <h3 className="text-lg font-semibold">Appendix: Associations in the 2005–2020 Training Data</h3>
        <p className="mt-1 mb-4 max-w-3xl text-sm text-muted">
          These are the withdrawal-equation estimates from the forecasting model. They describe associations in the
          training period. Historical validation found that project-level withdrawal does not forecast well, so treat
          them as description, not as drivers you can act on. Queue-position rows (MW and projects ahead) are under
          review and should not be read as a reliable effect.
        </p>
        <DriversTable data={data} />
      </section>
    </>
  );
}

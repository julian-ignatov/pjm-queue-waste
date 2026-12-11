import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { getEstimatorTrack } from "@/lib/data";
import { EstimatorForm } from "./EstimatorForm";

export const metadata: Metadata = { title: "Research: Waste Estimator | Queue Outlook" };

export default function EstimatorPage() {
  const data = getEstimatorTrack();
  return (
    <>
      <PageHeader
        title="Research: Waste Estimator"
        description={`What waiting costs, what failing costs, and the money at risk, by PJM process track. Data as of ${data.data_quarter}.`}
        placeholder={data.placeholder}
      />
      <p className="mb-4 max-w-3xl rounded-lg bg-surface px-3 py-2.5 text-sm">
        Model-based IA odds are available for serial and TC1 projects in studies. For TC2 and new-cycle projects,
        timing follows PJM&apos;s cycle schedule, and this page shows exposure instead. For validated outputs use My Projects and Compare Projects;
        the Waste Estimator (Developer Tools) values COD timing from the validated simulation.
      </p>
      <p className="mb-4 max-w-3xl text-sm text-muted">
        Research view built from a research export ({data.generated_by}), separate from the Project outlook and Queue
        forecast. IA odds come from the nearest of {data.rows.length.toLocaleString("en-US")} representative profiles,
        not your exact project.
      </p>
      <EstimatorForm data={data} />
    </>
  );
}

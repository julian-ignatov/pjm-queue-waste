import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { getEstimatorLookup } from "@/lib/data";
import { EstimatorForm } from "./EstimatorForm";

export const metadata: Metadata = { title: "Research: waste estimator | Queue Outlook" };

export default function EstimatorPage() {
  const { placeholder, rows } = getEstimatorLookup();
  return (
    <>
      <PageHeader
        title="Research: waste estimator"
        description="Expected outcomes and waste for a project profile. Research view, kept for development."
        placeholder={placeholder}
      />
      <div className="mb-4 max-w-3xl rounded-lg bg-warn-bg px-3 py-2.5 text-sm text-warn">
        <p className="font-medium">Not part of the validated beta.</p>
        <p className="mt-1">
          This view shows 5-year outcomes, project-level withdrawal and withdrawal-weighted waste at a pace anchored on
          2025. Historical validation found these outputs unreliable: withdrawal has no out-of-sample skill, 5-year
          forecasts underperform, and 2025 is an unusual deadline year. Use My Projects and Compare Projects for validated outputs; the Waste Estimator (Developer Tools) values COD timing from the validated simulation.
        </p>
      </div>
      <p className="mb-4 max-w-3xl text-sm text-muted">
        The model trained on 2005–2020, and 2021+ entrants are scored as 2016–20. Results come from
        the nearest of {rows.length.toLocaleString("en-US")} representative profiles, not your exact
        project.
      </p>
      <EstimatorForm rows={rows} />
    </>
  );
}

import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { getEstimatorLookup } from "@/lib/data";
import { EstimatorForm } from "./EstimatorForm";

export const metadata: Metadata = { title: "Estimator | PJM Queue Waste" };

export default function EstimatorPage() {
  const { placeholder, rows } = getEstimatorLookup();
  return (
    <>
      <PageHeader
        title="Estimator"
        description="Project waste estimator: enter a project to see its expected outcomes and waste."
        placeholder={placeholder}
      />
      <p className="mb-4 max-w-3xl text-sm text-muted">
        The model trained on 2005–2020, and 2021+ entrants are scored as 2016–20. Results come from
        the nearest of {rows.length.toLocaleString("en-US")} representative profiles, not your exact
        project.
      </p>
      <EstimatorForm rows={rows} />
    </>
  );
}

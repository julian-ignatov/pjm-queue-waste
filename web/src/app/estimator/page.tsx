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
        description="Project waste estimator: enter a project to see its expected waste."
        placeholder={placeholder}
      />
      <EstimatorForm rows={rows} />
    </>
  );
}

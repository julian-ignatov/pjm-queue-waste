import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { getProjectTags } from "@/lib/queueOverview";
import { WasteEstimatorApp } from "../waste-estimator/WasteEstimatorApp";

export const metadata: Metadata = { title: "Cost | Queue Outlook" };

// Ticket 25: the Cost screen (screen 3 of 3). /waste-estimator redirects here. Accepts ?ids=A or ?ids=A,B (from the
// Project screen; at most two PJM queue IDs), ?queue_id= (older links) and saved My Projects entries (?project=).
async function App() {
  await connection(); // project status comes from the engine: read at request time
  return <WasteEstimatorApp tags={await getProjectTags()} />;
}

export default function CostPage() {
  return (
    <div className="mx-auto max-w-[1200px]">
      <h2 className="text-3xl font-semibold tracking-tight">Cost of delay</h2>
      <p className="mt-1.5 mb-6 text-muted">Value lost if a project comes online later than planned.</p>
      <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
        <App />
      </Suspense>
    </div>
  );
}

import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { getProjectTags } from "@/lib/queueOverview";
import { WasteEstimatorApp } from "./WasteEstimatorApp";

export const metadata: Metadata = { title: "Cost | Queue Outlook" };

// Ticket 20, screen 3 of 3 (route kept at /waste-estimator). Accepts ?queue_id= from the Project screen as well as
// saved My Projects entries (?project=).
async function App() {
  await connection(); // project tags are a local, git-ignored file: read at request time
  return <WasteEstimatorApp tags={getProjectTags()} />;
}

export default function WasteEstimatorPage() {
  return (
    <div className="mx-auto max-w-[1200px]">
      <h2 className="text-3xl font-semibold tracking-tight">Cost of Delay</h2>
      <p className="mt-1.5 mb-6 text-muted">Value lost if this project comes online later than planned.</p>
      <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
        <App />
      </Suspense>
    </div>
  );
}

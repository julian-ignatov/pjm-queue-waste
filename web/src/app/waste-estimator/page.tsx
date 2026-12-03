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
    <div className="mx-auto max-w-[1400px]">
      <h2 className="text-3xl font-semibold tracking-tight">Cost of delay</h2>
      <p className="mt-1.5 text-lg">Cost of delay: value lost if this project comes online later than planned.</p>
      <p className="mt-1 mb-6 text-sm text-muted">Withdrawal costs (deposits, time held) are not included yet.</p>
      <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
        <App />
      </Suspense>
    </div>
  );
}

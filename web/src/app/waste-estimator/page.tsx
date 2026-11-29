import type { Metadata } from "next";
import Link from "next/link";
import { WasteEstimatorApp } from "./WasteEstimatorApp";

export const metadata: Metadata = { title: "Waste Estimator | Queue Outlook" };

export default function WasteEstimatorPage() {
  return (
    <div className="mx-auto max-w-[1400px]">
      <nav aria-label="Breadcrumb" className="mb-2 flex items-center gap-2 text-xs text-muted">
        <Link href="/projects" className="hover:text-foreground">Developer Tools</Link>
        <span aria-hidden="true">›</span>
        <span className="text-foreground">Waste Estimator</span>
      </nav>
      <h2 className="text-3xl font-semibold tracking-tight">Cost of delay</h2>
      <p className="mt-1.5 mb-6 text-muted">Annual operating cash flow and present-value erosion across a saved project&apos;s simulated operation dates.</p>
      <WasteEstimatorApp />
    </div>
  );
}

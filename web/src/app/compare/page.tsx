import type { Metadata } from "next";
import Link from "next/link";
import { CompareApp } from "./CompareApp";

export const metadata: Metadata = { title: "Compare projects | Queue Outlook" };

export default function ComparePage() {
  return (
    <div className="mx-auto max-w-[1400px]">
      <nav aria-label="Breadcrumb" className="mb-2 flex items-center gap-2 text-xs text-muted">
        <Link href="/projects" className="hover:text-foreground">Developer Tools</Link>
        <span aria-hidden="true">›</span>
        <span className="text-foreground">Compare Projects</span>
      </nav>
      <h2 className="text-3xl font-semibold tracking-tight">Interconnection outlook</h2>
      <p className="mt-1.5 mb-6 text-muted">Compare milestone probabilities and expected timing across your saved projects.</p>
      <CompareApp />
    </div>
  );
}

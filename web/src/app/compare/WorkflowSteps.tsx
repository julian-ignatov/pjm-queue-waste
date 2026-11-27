"use client";

// Developer workflow steps (My Projects -> Compare Projects -> Simulation -> Waste Estimator), shared by the tool pages.
import Link from "next/link";

export type Step = { label: string; state: "done" | "current" | "todo"; href?: string };

export function WorkflowSteps({ steps }: { steps: Step[] }) {
  return (
    <nav aria-label="Developer workflow" className="flex flex-wrap items-center justify-center gap-x-3 gap-y-2 py-2">
      {steps.map((s, i) => {
        const body = (
          <span className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm ${s.state === "current" ? "border border-accent-line bg-accent-bg font-semibold" : s.state === "done" ? "text-foreground" : "text-muted"}`}
            aria-current={s.state === "current" ? "step" : undefined}>
            <span className={`grid size-5 place-items-center rounded-full text-[11px] ${s.state === "done" ? "bg-accent text-background" : s.state === "current" ? "border border-accent text-accent" : "border border-line"}`} aria-hidden="true">
              {s.state === "done" ? "✓" : i + 1}
            </span>
            {s.label}
          </span>
        );
        return (
          <span key={s.label} className="inline-flex items-center gap-3">
            {i > 0 && <span className={`h-px w-10 ${steps[i - 1].state === "done" ? "bg-accent/60" : "bg-line"}`} aria-hidden="true" />}
            {s.href && s.state !== "current" ? <Link href={s.href} className="rounded-xl hover:bg-surface">{body}</Link> : body}
          </span>
        );
      })}
    </nav>
  );
}

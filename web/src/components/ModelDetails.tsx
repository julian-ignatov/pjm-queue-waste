import type { ReactNode } from "react";

/** Collapsed "Model details" disclosure for provenance (model, data and build versions). Closed by default. */
export function ModelDetails({ children }: { children: ReactNode }) {
  return (
    <details className="group text-xs text-muted">
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 rounded-md px-1.5 py-1 select-none hover:text-foreground [&::-webkit-details-marker]:hidden">
        <span aria-hidden="true" className="inline-block transition-transform group-open:rotate-90">›</span>
        Model details
      </summary>
      <p className="mt-1 px-1.5 font-mono text-[11px] break-words">{children}</p>
    </details>
  );
}

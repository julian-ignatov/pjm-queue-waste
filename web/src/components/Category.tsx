export type CategoryKind = "model" | "bench" | "scen";

const LABELS: Record<CategoryKind, string> = {
  model: "Model output",
  bench: "Historical benchmark",
  scen: "Scenario assumption",
};

const STYLES: Record<CategoryKind, string> = {
  model: "bg-model-bg text-model",
  bench: "bg-bench-bg text-bench",
  scen: "bg-scen-bg text-scen outline outline-1 -outline-offset-1 outline-dashed outline-scen",
};

export function CategoryTag({ kind, suffix }: { kind: CategoryKind; suffix?: string }) {
  return (
    <span
      className={`inline-flex items-center rounded px-1.5 py-0.5 font-mono text-[10.5px] tracking-wide whitespace-nowrap uppercase ${STYLES[kind]}`}
    >
      {LABELS[kind]}
      {suffix ? ` · ${suffix}` : ""}
    </span>
  );
}

export function CategoryLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-line px-4 py-2.5 text-xs text-muted">
      <span className="font-medium text-foreground">How to read the numbers</span>
      <span className="flex items-center gap-1.5">
        <CategoryTag kind="model" /> validated quarterly forecast
      </span>
      <span className="flex items-center gap-1.5">
        <CategoryTag kind="bench" /> what comparable past projects did
      </span>
      <span className="flex items-center gap-1.5">
        <CategoryTag kind="scen" /> illustrative, user-adjustable
      </span>
      <span className="lg:ml-auto">Ranges in brackets = IA-date data sensitivity, not statistical confidence</span>
    </div>
  );
}

/** 0.37 -> "37%", 0.035 -> "3.5%" */
export function pct(value: number) {
  const p = value * 100;
  return `${Number.isInteger(Math.round(p * 10) / 10) ? Math.round(p) : (Math.round(p * 10) / 10).toFixed(1)}%`;
}

export function band(b: { lo: number; hi: number }) {
  return `${Math.round(b.lo * 100)}–${Math.round(b.hi * 100)}%`;
}

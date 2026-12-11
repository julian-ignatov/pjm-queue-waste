"use client";

// "Most capacity that leaves PJM's queue never gets built": withdrawn vs built GW, bars grow once when scrolled into
// view (static with prefers-reduced-motion; the CSS handles that).
import { useEffect, useRef, useState } from "react";

export function WithdrawnBars({ withdrawnGw, builtGw }: { withdrawnGw: number; builtGw: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          setShown(true);
          io.disconnect();
        }
      },
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const share = withdrawnGw / (withdrawnGw + builtGw);
  const max = Math.max(withdrawnGw, builtGw);
  const rows = [
    { label: "Withdrew", gw: withdrawnGw, cls: "bg-o-wdpre" },
    { label: "Built", gw: builtGw, cls: "bg-o-cod" },
  ];
  return (
    <div ref={ref} className="grid items-center gap-8 md:grid-cols-[auto_minmax(0,1fr)]" data-shown={shown}>
      <div className="md:pr-6">
        <p className="text-6xl font-semibold tracking-tight tabular-nums" style={{ color: "var(--o-wdpre-text)" }}>{Math.round(share * 100)}%</p>
        <p className="mt-1 max-w-[16rem] text-sm text-muted">of the capacity that has left the queue withdrew instead of being built</p>
      </div>
      <div className="grid gap-4">
        {rows.map((r, i) => (
          <div key={r.label} className="grid grid-cols-[5.5rem_minmax(0,1fr)] items-center gap-3">
            <span className="text-sm text-muted">{r.label}</span>
            <div className="flex items-center gap-3">
              <div
                className={`lp-bar h-7 rounded-md ${r.cls}`}
                style={{ width: `${(r.gw / max) * 85}%`, transitionDelay: `${i * 150}ms` }}
              />
              <span className="shrink-0 text-base font-semibold tabular-nums">{Math.round(r.gw).toLocaleString("en-US")} GW</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

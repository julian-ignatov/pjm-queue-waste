"use client";

// A number that counts up from 0 once on first render (~800 ms, ease-out). Static with prefers-reduced-motion.
// The server renders the final value, so the number is correct without JS and for screen readers.
import { useEffect, useRef } from "react";

export function CountUp({ value, decimals = 0, suffix = "", ms = 800 }: { value: number; decimals?: number; suffix?: string; ms?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const fmt = (x: number) => x.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
  useEffect(() => {
    const el = ref.current;
    if (!el || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    const t0 = performance.now();
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / ms);
      el.textContent = fmt(value * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(raf);
      el.textContent = fmt(value);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, decimals, suffix, ms]);
  return (
    <span ref={ref} className="tabular-nums">
      {fmt(value)}
    </span>
  );
}

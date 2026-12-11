"use client";

import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

export type GroupTab = { key: string; label: string; content: ReactNode };

/** Shows one group at a time behind a row of tabs (ARIA tabs pattern: arrow keys, Home/End move between tabs). */
export function GroupTabs({ groups, label }: { groups: GroupTab[]; label: string }) {
  const [active, setActive] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const id = useId();

  const wrap = (i: number) => (i + groups.length) % groups.length;
  const select = (i: number, focusTab = false) => {
    setActive(wrap(i));
    if (focusTab) tabs.current[wrap(i)]?.focus();
  };

  const onKeyDown = (e: KeyboardEvent) => {
    const moves: Record<string, number> = { ArrowRight: active + 1, ArrowLeft: active - 1, Home: 0, End: groups.length - 1 };
    if (e.key in moves) {
      e.preventDefault();
      select(moves[e.key], true);
    }
  };

  if (!groups.length) return null;
  const g = groups[active];

  return (
    <div>
      <div role="tablist" aria-label={label} onKeyDown={onKeyDown} className="flex flex-wrap gap-1 rounded-xl border border-line bg-panel p-1">
        {groups.map((t, i) => (
          <button
            key={t.key}
            ref={(el) => {
              tabs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`${id}-tab-${i}`}
            aria-selected={i === active}
            aria-controls={`${id}-panel`}
            tabIndex={i === active ? 0 : -1}
            onClick={() => setActive(i)}
            className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
              i === active ? "bg-accent text-background shadow-sm" : "text-muted hover:bg-surface hover:text-foreground"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-tab-${active}`} tabIndex={0} className="mt-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
        {g.content}
      </div>
      <div className="mt-3 flex items-center justify-between text-sm text-muted">
        <button type="button" onClick={() => select(active - 1)} className="rounded-md px-2 py-1 hover:bg-surface hover:text-foreground">
          ← {groups[wrap(active - 1)].label}
        </button>
        <span className="tabular-nums">
          {active + 1} of {groups.length}
        </span>
        <button type="button" onClick={() => select(active + 1)} className="rounded-md px-2 py-1 hover:bg-surface hover:text-foreground">
          {groups[wrap(active + 1)].label} →
        </button>
      </div>
    </div>
  );
}

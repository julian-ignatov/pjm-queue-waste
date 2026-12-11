"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

type NavLink = { href: string; label: string };
type NavSection = { id: string; title: string; defaultOpen: boolean; links: NavLink[] };

// Ticket 20 (demo-simplify): the nav shows only the three demo screens. The earlier sections are kept below as
// LEGACY_NAV (unused) so restoring them is a one-line change; their pages and routes still exist and show a banner
// (components/LegacyBanner.tsx).
export const NAV: NavSection[] = [
  {
    id: "demo",
    title: "PJM queue · v2dp",
    defaultOpen: true,
    links: [
      { href: "/queue", label: "Queue" },
      { href: "/projects", label: "Project" },
      { href: "/cost", label: "Cost" },
    ],
  },
];

export const LEGACY_NAV: NavSection[] = [
  {
    id: "developer-tools",
    title: "Developer Tools",
    defaultOpen: true,
    links: [
      { href: "/projects", label: "My Projects" },
      { href: "/compare", label: "Compare Projects" },
      { href: "/waste-estimator", label: "Waste Estimator" },
    ],
  },
  {
    id: "context",
    title: "Context",
    defaultOpen: false,
    links: [
      { href: "/drivers", label: "Drivers & Environment" },
      { href: "/forecast", label: "Queue Forecast" },
      { href: "/history", label: "Queue History" },
      { href: "/methodology", label: "Methodology" },
    ],
  },
];

const isActive = (pathname: string, href: string) => pathname === href || pathname.startsWith(`${href}/`);

export function Sidebar() {
  const pathname = usePathname();
  // a section opens by default (Developer Tools) or when it holds the current page; the user can toggle either
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  if (pathname === "/") return null; // the landing page is full width
  return (
    <nav
      aria-label="Main"
      className="flex shrink-0 gap-3 overflow-x-auto border-b border-line p-2 md:w-52 md:flex-col md:border-b-0 md:border-r md:p-4"
    >
      {NAV.map((s) => {
        const holdsActive = s.links.some((l) => isActive(pathname, l.href));
        const open = toggled[s.id] ?? (s.defaultOpen || holdsActive);
        return (
          <div key={s.id} className="flex gap-1 md:flex-col">
            <button
              type="button"
              aria-expanded={open}
              aria-controls={`nav-${s.id}`}
              onClick={() => setToggled((t) => ({ ...t, [s.id]: !open }))}
              className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-left text-[11px] font-medium tracking-wider whitespace-nowrap text-muted uppercase hover:bg-surface"
            >
              <span aria-hidden="true" className={`inline-block text-[9px] transition-transform ${open ? "rotate-90" : ""}`}>▶</span>
              {s.title}
            </button>
            {open && (
              <div id={`nav-${s.id}`} className="flex gap-1 md:flex-col">
                {s.links.map(({ href, label }) => {
                  const active = isActive(pathname, href);
                  return (
                    <Link
                      key={href}
                      href={href}
                      aria-current={active ? "page" : undefined}
                      className={`rounded-md px-3 py-2 text-sm whitespace-nowrap ${
                        active ? "bg-surface font-medium" : "text-muted hover:bg-surface"
                      }`}
                    >
                      {label}
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </nav>
  );
}

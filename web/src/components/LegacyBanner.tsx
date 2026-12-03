"use client";

import { usePathname } from "next/navigation";

// Ticket 20 (demo-simplify): pages removed from the nav but still reachable by URL. They are built on earlier
// models or display rules, so each gets a one-line banner. Remove a path here (and add it back to NAV) to restore it.
export const LEGACY_PATHS = ["/compare", "/forecast", "/drivers", "/projects/example", "/methodology", "/estimator", "/history"];

const isLegacy = (pathname: string) => LEGACY_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));

export function LegacyBanner() {
  const pathname = usePathname();
  if (!isLegacy(pathname)) return null;
  return (
    <p role="note" className="mb-4 rounded-md border border-warn/40 bg-warn-bg px-3 py-2 text-sm text-warn">
      Earlier version, not part of the current demo.
    </p>
  );
}

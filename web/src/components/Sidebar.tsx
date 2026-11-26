"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Project outlook" },
  { href: "/compare", label: "Compare projects" },
  { href: "/drivers", label: "Drivers & environment" },
  { href: "/forecast", label: "Queue forecast" },
  { href: "/history", label: "Queue history" },
  { href: "/methodology", label: "Methodology" },
  { href: "/estimator", label: "Research: waste estimator" },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="Main"
      className="flex shrink-0 gap-1 overflow-x-auto border-b border-line p-2 md:w-52 md:flex-col md:border-b-0 md:border-r md:p-4"
    >
      {links.map(({ href, label }) => {
        const active = pathname === href;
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
    </nav>
  );
}

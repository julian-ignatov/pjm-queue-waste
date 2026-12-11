// Small decorative illustration beside the site title: a transmission tower with a spark. aria-hidden.
export function HeaderIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 36 36" className={className} aria-hidden="true" focusable="false">
      <circle cx="18" cy="18" r="17" fill="var(--accent-bg)" />
      {/* tower */}
      <g fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M11 30 L18 7 L25 30" />
        <path d="M9 13 H27 M11.5 20 H24.5" />
        <path d="M14.6 18.5 L21 26 M21.4 18.5 L15 26" strokeWidth="1.4" />
      </g>
      {/* wires */}
      <path d="M2 16 Q5.5 18 9 13 M27 13 Q30.5 18 34 16" fill="none" stroke="var(--muted)" strokeWidth="1" strokeLinecap="round" />
      {/* spark */}
      <path d="M27.5 2.5 L24 8.5 H27 L25.5 13 L30 6.5 H27 Z" fill="var(--o-wdpost)" />
    </svg>
  );
}

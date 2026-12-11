// Small decorative illustrations for the Queue page's summary tiles. Purely visual (aria-hidden); colors follow
// the theme variables, so they work in light and dark mode.

type Props = { className?: string };
const svg = { viewBox: "0 0 64 64", "aria-hidden": true, focusable: false } as const;

/** Three little projects waiting in line. */
export function QueueIllustration({ className }: Props) {
  const buddy = (cx: number, fill: string) => (
    <g key={cx}>
      <rect x={cx - 7} y="33" width="14" height="19" rx="7" fill={fill} />
      <circle cx={cx} cy="25" r="6.5" fill={fill} />
      <circle cx={cx - 2.2} cy="24.5" r="1.1" fill="var(--background)" />
      <circle cx={cx + 2.2} cy="24.5" r="1.1" fill="var(--background)" />
    </g>
  );
  return (
    <svg {...svg} className={className}>
      <path d="M4 53 H60" stroke="var(--line)" strokeWidth="2.5" strokeLinecap="round" />
      {buddy(48, "var(--o-wait)")}
      {buddy(32, "var(--o-wdpost)")}
      {buddy(16, "var(--accent)")}
    </svg>
  );
}

/** A crystal ball with a sparkle. */
export function ForecastIllustration({ className }: Props) {
  return (
    <svg {...svg} className={className}>
      <path d="M20 46 H44 L48 56 H16 Z" fill="var(--muted)" />
      <circle cx="32" cy="28" r="19" fill="var(--background)" stroke="var(--accent)" strokeWidth="3" />
      <path d="M32 18 L34.5 25.5 L42 28 L34.5 30.5 L32 38 L29.5 30.5 L22 28 L29.5 25.5 Z" fill="var(--accent)" />
      <path d="M40 15 l1 2.5 2.5 1 -2.5 1 -1 2.5 -1 -2.5 -2.5 -1 2.5 -1 Z" fill="var(--o-wdpost)" />
      <path d="M19 24 a14 14 0 0 1 7 -9" fill="none" stroke="var(--accent-line)" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

/** A "closed" sign hanging from a nail. */
export function ClosedIllustration({ className }: Props) {
  return (
    <svg {...svg} className={className}>
      <path d="M14 27 L32 11 L50 27" fill="none" stroke="var(--muted)" strokeWidth="2" strokeLinejoin="round" />
      <circle cx="32" cy="10" r="3" fill="var(--muted)" />
      <rect x="6" y="25" width="52" height="24" rx="6" fill="var(--o-wdpre)" />
      <text x="32" y="41" textAnchor="middle" fill="var(--background)" fontSize="10" fontWeight="700" letterSpacing="1">CLOSED</text>
    </svg>
  );
}

/** A dot that has wandered outside the dashed boundary. */
export function OutsideIllustration({ className }: Props) {
  return (
    <svg {...svg} className={className}>
      <circle cx="27" cy="37" r="19" fill="none" stroke="var(--muted)" strokeWidth="2.5" strokeDasharray="5 4" />
      <circle cx="21" cy="33" r="3.5" fill="var(--accent)" />
      <circle cx="31" cy="42" r="3.5" fill="var(--accent)" />
      <circle cx="32" cy="29" r="3.5" fill="var(--accent)" />
      <circle cx="53" cy="13" r="5" fill="var(--o-wdpost)" />
      <path d="M45 12 l-4 -1 M46 18 l-3 2" stroke="var(--o-wdpost)" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

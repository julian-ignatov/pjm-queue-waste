// Inline arrow for "… →" buttons. A text "→" sits off-center in most fonts; this icon is centered by the button's
// inline-flex items-center. Use with `inline-flex items-center gap-1.5` on the button or link.
export function ArrowRight({ className = "" }: { className?: string }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" className={`shrink-0 ${className}`}>
      <path d="M3 8h10M9 4l4 4-4 4" />
    </svg>
  );
}

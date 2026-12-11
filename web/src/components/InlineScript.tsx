"use client";

/**
 * An inline <script> that runs while the browser parses the server HTML (before first paint) without React's
 * dev warning "Encountered a script tag while rendering React component": on the client the same element is
 * rendered as inert text/plain, and suppressHydrationWarning accepts the type mismatch.
 * Pattern from node_modules/next/dist/docs/01-app/02-guides/preventing-flash-before-hydration.md.
 */
export function InlineScript({ html }: { html: string }) {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

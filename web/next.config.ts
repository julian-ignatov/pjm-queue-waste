import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Off: with it on (the Next 16 default), `next dev` writes .next/dev/logs/next-development.log on every request,
  // and that write triggered a recompile + page refresh, so pages reloaded in a loop (Ticket 20 demo).
  experimental: { mcpServer: false },
  // Navigation reorganisation: keep old and alternative URLs working (temporary redirects; query strings such as
  // ?demo=financial are passed through). "/" was Project Outlook, now My Projects; its validated example lives at
  // /projects/example. (Ticket 25: /estimator and the other earlier pages now redirect to the demo screens; see below.)
  async redirects() {
    return [
      // Ticket 20 (demo-simplify): "/" opens the Queue screen (was My Projects)
      { source: "/", destination: "/queue", permanent: false },
      { source: "/outlook", destination: "/projects", permanent: false },
      { source: "/project-outlook", destination: "/projects", permanent: false },
      { source: "/my-projects", destination: "/projects", permanent: false },
      // Ticket 25: the Cost screen lives at /cost (same page; query strings such as ?ids= / ?queue_id= pass through).
      { source: "/waste", destination: "/cost", permanent: false },
      { source: "/waste-estimator", destination: "/cost", permanent: false },
      // Ticket 25: earlier pages are off the demo path. Their code is kept; remove a line here to bring a page back.
      { source: "/compare", destination: "/projects", permanent: false },
      { source: "/projects/example", destination: "/queue", permanent: false },
      { source: "/drivers", destination: "/queue", permanent: false },
      { source: "/forecast", destination: "/queue", permanent: false },
      { source: "/history", destination: "/queue", permanent: false },
      { source: "/methodology", destination: "/queue", permanent: false },
      { source: "/estimator", destination: "/queue", permanent: false },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;

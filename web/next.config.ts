import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Navigation reorganisation: keep old and alternative URLs working (temporary redirects; query strings such as
  // ?demo=financial are passed through). "/" was Project Outlook, now My Projects; its validated example lives at
  // /projects/example. /estimator stays the legacy research view (not redirected) so its bookmarks keep meaning.
  async redirects() {
    return [
      // Ticket 20 (demo-simplify): "/" opens the Queue screen (was My Projects)
      { source: "/", destination: "/queue", permanent: false },
      { source: "/outlook", destination: "/projects", permanent: false },
      { source: "/project-outlook", destination: "/projects", permanent: false },
      { source: "/my-projects", destination: "/projects", permanent: false },
      { source: "/waste", destination: "/waste-estimator", permanent: false },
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

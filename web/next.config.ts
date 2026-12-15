import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Off: with it on (the Next 16 default), `next dev` writes .next/dev/logs/next-development.log on every request,
  // and that write triggered a recompile + page refresh, so pages reloaded in a loop (Ticket 20 demo).
  experimental: { mcpServer: false },
  // Earlier URLs of the Cost screen (query strings such as ?ids= / ?queue_id= pass through).
  async redirects() {
    return [
      { source: "/waste", destination: "/cost", permanent: false },
      { source: "/waste-estimator", destination: "/cost", permanent: false },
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

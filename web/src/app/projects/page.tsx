import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { getProjectTags } from "@/lib/queueOverview";
import { ProjectScreen } from "./ProjectScreen";

export const metadata: Metadata = { title: "Project | Queue Outlook" };

// Ticket 20, screen 2 of 3. The earlier My Projects view (ProjectsApp: saved projects, hand-entry form) is kept in
// ./ProjectsApp.tsx; render <ProjectsApp /> here to restore it.
async function Screen() {
  await connection(); // project status comes from the engine: read at request time, not baked into a build
  return <ProjectScreen tags={await getProjectTags()} />;
}

export default function ProjectPage() {
  return (
    <div className="mx-auto max-w-[1200px]">
      <h2 className="text-3xl font-semibold tracking-tight">Project</h2>
      <p className="mt-1.5 mb-6 text-muted">Pick a PJM project to see its odds and its next decision point.</p>
      <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
        <Screen />
      </Suspense>
    </div>
  );
}

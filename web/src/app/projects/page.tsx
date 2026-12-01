import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { ProjectsApp } from "./ProjectsApp";

export const metadata: Metadata = { title: "My Projects | Queue Outlook" };

export default function MyProjectsPage() {
  return (
    <>
      <PageHeader
        title="My Projects"
        description="Create and manage your PJM projects once. Saved projects are used by Compare Projects and the Waste Estimator without re-entry."
        placeholder={false}
      />
      <ProjectsApp />
    </>
  );
}

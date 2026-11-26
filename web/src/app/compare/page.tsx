import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { CompareApp } from "./CompareApp";

export const metadata: Metadata = { title: "Compare projects | Queue Outlook" };

export default function ComparePage() {
  return (
    <>
      <PageHeader
        title="Compare projects"
        description="Compare 2–5 PJM projects, planned or already in the queue: which looks stronger, how meaningful the difference is, when each might progress, and how far to trust the comparison."
        placeholder={false}
      />
      <CompareApp />
    </>
  );
}

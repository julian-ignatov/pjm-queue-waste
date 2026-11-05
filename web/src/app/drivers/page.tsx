import type { Metadata } from "next";
import { Card, PageHeader } from "@/components/Page";
import { getDrivers } from "@/lib/data";

export const metadata: Metadata = { title: "Drivers | PJM Queue Waste" };

export default function DriversPage() {
  const { placeholder } = getDrivers();
  return (
    <>
      <PageHeader
        title="Drivers"
        description="Why projects withdraw: risk factors and suggestions."
        placeholder={placeholder}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Card title="Risk factors" />
        <Card title="Suggestions" />
      </div>
    </>
  );
}

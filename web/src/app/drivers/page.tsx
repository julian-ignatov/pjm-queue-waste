import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { getDrivers } from "@/lib/data";
import { DriversTable } from "./DriversTable";

export const metadata: Metadata = { title: "Drivers | PJM Queue Waste" };

export default function DriversPage() {
  const data = getDrivers();
  return (
    <>
      <PageHeader
        title="Drivers"
        description="Why projects withdraw: factors associated with withdrawal, sorted by effect size."
        placeholder={data.placeholder}
      />
      <DriversTable data={data} />
    </>
  );
}

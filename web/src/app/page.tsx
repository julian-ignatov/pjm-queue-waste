import { Card, PageHeader } from "@/components/Page";
import { getRealizedWaste } from "@/lib/data";

export default function OverviewPage() {
  const { placeholder } = getRealizedWaste();
  return (
    <>
      <PageHeader
        title="Overview"
        description="Realized waste in PJM: the headline numbers."
        placeholder={placeholder}
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card title="Capacity withdrawn vs built" />
        <Card title="GW-years wasted" />
        <Card title="Dollars forfeited" />
        <Card title="Study phases wasted" />
        <Card title="By cohort" />
        <Card title="By technology" />
      </div>
    </>
  );
}

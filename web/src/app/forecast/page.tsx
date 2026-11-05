import type { Metadata } from "next";
import { Card, PageHeader } from "@/components/Page";
import { getForecast } from "@/lib/data";

export const metadata: Metadata = { title: "Forecast | PJM Queue Waste" };

export default function ForecastPage() {
  const { placeholder } = getForecast();
  return (
    <>
      <PageHeader
        title="Forecast"
        description="Queue forecast for the next 4–8 quarters, with a scenario toggle."
        placeholder={placeholder}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Card title="Scenario" />
        <Card title="IAs, withdrawals and CODs by quarter" />
      </div>
    </>
  );
}

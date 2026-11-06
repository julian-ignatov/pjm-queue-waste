import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { getForecast } from "@/lib/data";
import { ForecastView } from "./ForecastView";

export const metadata: Metadata = { title: "Forecast | PJM Queue Waste" };

export default function ForecastPage() {
  const data = getForecast();
  return (
    <>
      <PageHeader
        title="Forecast"
        description={`Expected queue outcomes for 2026Q1–2027Q4, starting from the ${data.n_active.toLocaleString("en-US")} projects active at the end of 2025Q4.`}
        placeholder={data.placeholder}
      />
      <ForecastView data={data} />
    </>
  );
}

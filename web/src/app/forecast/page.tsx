import type { Metadata } from "next";
import { PageHeader } from "@/components/Page";
import { getForecast } from "@/lib/data";
import { ForecastView } from "./ForecastView";

export const metadata: Metadata = { title: "Queue forecast | Queue Outlook" };

export default function ForecastPage() {
  const data = getForecast();
  return (
    <>
      <PageHeader
        title="Queue forecast"
        description={`Expected queue-wide outcomes for 2026Q1–2027Q4, starting from the ${data.n_active.toLocaleString("en-US")} projects active at the end of 2025Q4.`}
        placeholder={data.placeholder}
      />
      <p className="mb-4 max-w-3xl rounded-lg bg-warn-bg px-3 py-2 text-sm text-warn">
        Aggregate forecast, under validation. Project-level IA forecasts passed historical validation; queue-wide
        withdrawal and IA counts have not been validated the same way, and withdrawal waves are driven by administrative
        deadlines. Read the deadline-wave case below as a stress scenario.
      </p>
      <ForecastView data={data} />
    </>
  );
}

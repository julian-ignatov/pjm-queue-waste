import type { Metadata } from "next";
import { CategoryTag, pct } from "@/components/Category";
import { Card, PageHeader } from "@/components/Page";
import { getOutlookExample } from "@/lib/data";

export const metadata: Metadata = { title: "Methodology | Queue Outlook" };

const SHOWN = [
  "Next-quarter chance of signing an IA or reaching operation",
  "Chance of reaching IA within 1, 2 and 3 years, with an IA-date sensitivity range",
  "Operation within 1–3 years, in coarse bands only",
  "IA timing as an 80% range of quarters, with a central quarter",
  "Peer progression benchmarks (minimum 50 projects, 15 IA events, 4 quarters in stage)",
  "Environment scenarios: long-run (default), recent processing, 2015–19 baseline",
  "Rules-based deadline-exposure flag, with historical deadline-quarter withdrawal rates",
];

const NOT_SHOWN = [
  ["Project-level withdrawal beyond the next quarter", "No out-of-sample skill; withdrawal timing is driven by administrative deadlines"],
  ["Any 5-year forecast and the chance of still being unresolved", "Negative or no skill in validation"],
  ["Incremental delay and model-estimated financial loss", "The delay measure changes with the training window; held in research"],
  ["Queue position as a driver", "Its estimated effect depends on IA-date handling; under review"],
  ["Splitting delay into backlog vs regime", "Not identifiable with current data"],
];

export default function MethodologyPage() {
  const v = getOutlookExample().validation;
  return (
    <>
      <PageHeader
        title="Methodology"
        description="How the forecast works, how it was validated, and what is deliberately left out."
        placeholder={false}
      />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="The Quarterly Engine">
          <p className="text-sm">
            One project × one quarter → next-quarter probabilities of staying, signing an IA, withdrawing or reaching
            operation → chained into a multi-quarter forecast. Each project starts in studies or with an IA signed;
            only information known at the start of a quarter enters the model.
          </p>
        </Card>
        <Card title="Historical Validation">
          <div className="mb-2"><CategoryTag kind="model" /></div>
          <ul className="grid gap-1.5 text-sm">
            <li>
              <b className="tabular-nums">{v.ia_1y_auc.toFixed(2)}</b> AUC for IA within 1 year, out of sample
            </li>
            <li>
              <b className="tabular-nums">{pct(v.timing_coverage)}</b> of realized IAs fell inside the 80% timing range
            </li>
            <li>
              <b className="tabular-nums">{v.origins}</b> forecast origins, {v.origin_range}, using only information
              available at each origin
            </li>
          </ul>
        </Card>
        <Card title="Missing IA Dates">
          <p className="text-sm">
            Many PJM projects have an executed IA but no usable date. Production uses observed and FERC-recovered dates.
            Ranges in brackets show how results move across plausible imputed IA-date constructions. They are data
            sensitivity, not statistical confidence.
          </p>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Shown in the Beta">
          <ul className="grid list-disc gap-1.5 pl-5 text-sm">
            {SHOWN.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </Card>
        <Card title="Deliberately Not Shown">
          <ul className="grid gap-2 text-sm">
            {NOT_SHOWN.map(([what, why]) => (
              <li key={what}>
                <b className="font-medium">{what}.</b> <span className="text-muted">{why}.</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <div className="mt-4">
      <Card title="Present-Value Sensitivity">
        <div className="mb-2"><CategoryTag kind="scen" /></div>
        <p className="text-sm">
          Value retained = (1 + r)<sup>−delay years</sup>. A financial mechanic, not a valuation: it assumes the same
          cash-flow stream moves later, the delay passes through to COD, and nothing else changes. The discount rate is
          an illustrative input.
        </p>
      </Card>
      </div>
    </>
  );
}

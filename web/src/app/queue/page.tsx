import type { Metadata } from "next";
import Link from "next/link";
import { OutcomeBars, OutcomeLegend, type OutcomeRow } from "@/components/outcomes/OutcomeBars";
import { getQueueOverview, type OutcomeHorizon } from "@/lib/queueOverview";

export const metadata: Metadata = { title: "Queue | Queue Outlook" };

// Ticket 20, screen 1 of 3: what the model (pjm_beta_v2dp) expects for PJM's active queue.
// Every number is an aggregate of the engine's per-project outputs (research/export_queue_overview_v2dp.py).

const n0 = (x: number) => Math.round(x).toLocaleString("en-US");
const gw1 = (x: number) => `${x.toFixed(1)} GW`;
const OUTCOME_WORD: Record<string, string> = { withdraw_pre_ia: "withdrawal before IA", withdraw_post_ia: "withdrawal after IA", cod: "COD", ia: "IA", still_waiting: "still waiting" };

function rows(o: OutcomeHorizon[]): OutcomeRow[] {
  return o.map((h) => ({
    label: `${h.years} year${h.years > 1 ? "s" : ""}`,
    sublabel: `by ${h.quarter.replace("Q", " Q")}`,
    values: { withdraw_pre_ia: h.withdraw_pre_ia.n, withdraw_post_ia: h.withdraw_post_ia.n, cod: h.cod.n, still_waiting: h.still_waiting.n },
    detail: { withdraw_pre_ia: gw1(h.withdraw_pre_ia.gw), withdraw_post_ia: gw1(h.withdraw_post_ia.gw), cod: gw1(h.cod.gw), still_waiting: gw1(h.still_waiting.gw) },
    note: h.beyond_validated.length ? "beyond validated horizon" : undefined,
    noteDetail: h.beyond_validated.length ? `Beyond the backtested horizon for: ${h.beyond_validated.map((b) => OUTCOME_WORD[b] ?? b).join(", ")}` : undefined,
  }));
}

function IALine({ o, allSigned }: { o: OutcomeHorizon[]; allSigned?: boolean }) {
  if (allSigned) {
    return (
      <p className="text-sm">
        <span className="mr-2 inline-block h-0.5 w-4 bg-model align-middle" aria-hidden="true" />
        <b>Signed IA:</b> <span className="text-muted">all of these projects already hold one.</span>
      </p>
    );
  }
  return (
    <p className="text-sm">
      <span className="mr-2 inline-block h-0.5 w-4 bg-model align-middle" aria-hidden="true" />
      <b>Signed IA</b> <span className="text-muted">(new agreements, cumulative):</span>{" "}
      {o.map((h, i) => (
        <span key={h.quarters} className="tabular-nums">
          {i > 0 && <span className="text-muted"> · </span>}
          {h.years}y <b>{n0(h.ia.n)}</b> <span className="text-muted">({gw1(h.ia.gw)})</span>
        </span>
      ))}
    </p>
  );
}

function Tile({ label, n, gw, sub, tone }: { label: string; n: number; gw: number; sub?: string; tone?: "main" | "muted" }) {
  return (
    <div className={`rounded-2xl border p-5 ${tone === "main" ? "border-accent-line bg-accent-bg" : "border-line bg-panel"}`}>
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-4xl font-semibold tracking-tight tabular-nums">{n0(n)}</p>
      <p className="mt-0.5 text-base tabular-nums text-muted">{gw1(gw)}</p>
      {sub && <p className="mt-2 text-xs text-muted">{sub}</p>}
    </div>
  );
}

export default function QueuePage() {
  const d = getQueueOverview();
  if (!d) {
    return (
      <p className="rounded-md bg-warn-bg p-3 text-sm text-warn">
        Queue data not found (web/data/queue_overview_v2dp.json). Build it with{" "}
        <code>model/.venv/bin/python research/export_queue_overview_v2dp.py</code>.
      </p>
    );
  }
  const p = d.population;
  const dp = d.next_dp;
  const dpTotal = dp.reduce((a, e) => ({ exposed: a.exposed + e.exposed, gw: a.gw + e.exposed_gw, wd: a.wd + e.withdrawals, wdgw: a.wdgw + e.withdrawals_gw }), { exposed: 0, gw: 0, wd: 0, wdgw: 0 });
  return (
    <div className="mx-auto grid max-w-[1200px] gap-8">
      <header>
        <h2 className="text-3xl font-semibold tracking-tight">PJM&apos;s active queue</h2>
        <p className="mt-1.5 max-w-3xl text-muted">
          What the model expects for the {n0(p.active.n)} projects active at the end of {d.provenance.forecast_origin.replace("Q", " Q")}. Withdrawals and
          in-service dates are known through 2026 Q3 from PJM&apos;s export.
        </p>
      </header>

      {/* a) population */}
      <section aria-labelledby="q-pop">
        <h3 id="q-pop" className="sr-only">Population</h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile label="Active in the queue" n={p.active.n} gw={p.active.gw} sub={`end of ${d.provenance.forecast_origin}`} />
          <Tile label="Forecast" n={p.forecast.n} gw={p.forecast.gw} tone="main" sub="the projects on this page" />
          <Tile label="Queue closed" n={p.closed_queue.n} gw={p.closed_queue.gw} sub="moved to Cycle 1, not forecast" />
          <Tile label="Outside model support" n={p.not_supported.n} gw={p.not_supported.gw} sub="size or time in stage outside the data" />
        </div>
      </section>

      {/* b) expected outcomes */}
      <section aria-labelledby="q-out" className="rounded-2xl border border-line p-6">
        <h3 id="q-out" className="text-xl font-semibold">What happens to the {n0(p.forecast.n)} forecast projects</h3>
        <p className="mt-1 mb-5 text-sm text-muted">Expected number of projects, counted from the end of {d.provenance.forecast_origin}. Each bar adds up to {n0(p.forecast.n)}.</p>
        <OutcomeBars rows={rows(d.outcomes)} kind="count" total={p.forecast.n} unitWord="projects" />
        <div className="mt-4"><IALine o={d.outcomes} /></div>
      </section>

      {/* c) by group */}
      <section aria-labelledby="q-grp">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h3 id="q-grp" className="text-xl font-semibold">By group</h3>
          <OutcomeLegend />
        </div>
        <div className="mt-4 grid gap-5 lg:grid-cols-2">
          {d.groups.map((g) => (
            <div key={g.key} className="rounded-2xl border border-line p-5">
              <div className="mb-4 flex items-baseline justify-between gap-3">
                <p className="text-lg font-semibold">{g.label}</p>
                <p className="text-sm text-muted tabular-nums">{n0(g.n)} projects · {gw1(g.gw)}</p>
              </div>
              <OutcomeBars rows={rows(g.outcomes)} kind="count" total={g.n} unitWord="projects" legend={false} />
              <div className="mt-3"><IALine o={g.outcomes} allSigned={!g.by_stage.studies} /></div>
            </div>
          ))}
        </div>
      </section>

      {/* d) next decision point */}
      {dp.length > 0 && (
        <section aria-labelledby="q-dp" className="rounded-2xl border border-accent-line bg-accent-bg p-6">
          <h3 id="q-dp" className="text-xl font-semibold">Next decision point: {dp[0].name}, {dp[0].quarter.replace("Q", " Q")}</h3>
          <div className="mt-4 grid gap-6 sm:grid-cols-2">
            <div>
              <p className="text-sm text-muted">Projects expected to face it</p>
              <p className="text-4xl font-semibold tabular-nums">{n0(dpTotal.exposed)}</p>
              <p className="text-sm text-muted tabular-nums">{gw1(dpTotal.gw)}</p>
            </div>
            <div>
              <p className="text-sm text-muted">Expected withdrawals there</p>
              <p className="text-4xl font-semibold tabular-nums">{n0(dpTotal.wd)}</p>
              <p className="text-sm text-muted tabular-nums">{gw1(dpTotal.wdgw)}</p>
            </div>
          </div>
          <ul className="mt-4 grid gap-1 text-sm text-muted">
            {dp.map((e) => (
              <li key={e.cycle_group} className="tabular-nums">
                {e.cycle_group}: {n0(e.exposed)} exposed, {n0(e.withdrawals)} expected withdrawals (decision-point withdrawal share {Math.round(e.withdrawal_share * 100)}%)
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <p className="font-mono text-[11px] text-muted">
          {d.provenance.model_version} · {d.provenance.data_version} · artifact {d.provenance.artifact_manifest_sha256.slice(0, 12)} (built{" "}
          {d.provenance.artifact_built_at.slice(0, 10)}, {d.provenance.artifact_code_commit.slice(0, 7)}) · origin {d.provenance.forecast_origin} · generated{" "}
          {d.provenance.generated_at.slice(0, 10)}
        </p>
        <Link href="/projects" className="rounded-xl bg-foreground px-5 py-2.5 text-sm font-semibold text-background">Look up a project →</Link>
      </footer>
    </div>
  );
}

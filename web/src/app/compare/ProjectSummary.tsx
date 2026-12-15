"use client";

// Shared one-line project description and technology label (used by the Project and Cost screens).
import { STAGE_LABEL } from "./format";
import type { EngineMeta, ProjectInput } from "./types";

export function techLabel(meta: EngineMeta | null, value: string) {
  return meta?.options.technologies.find((t) => t.value === value)?.label ?? value;
}

export function describe(p: ProjectInput, meta: EngineMeta | null) {
  if (p.source === "existing") {
    const e = p.project;
    return `${techLabel(meta, e.technology)} · ${e.mw.toLocaleString("en-US")} MW · ${e.zone} / ${e.state} · entered ${e.queue_entry_quarter}`;
  }
  const f = p.form;
  const where = [f.zone, f.state].filter(Boolean).join(" / ");
  const when = f.current_stage === "pre_queue" ? `entry ${f.expected_queue_entry_quarter}` : `entered ${f.queue_entry_quarter}`;
  return `${techLabel(meta, f.technology)} · ${f.mw} MW · ${f.service_type} · ${where} · ${STAGE_LABEL[f.current_stage]} · ${when}`;
}

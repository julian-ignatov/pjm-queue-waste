// Pure project-input logic for /compare (no React). Keeps two locations apart on purpose:
//   queue zone   (`form.zone` / `project.zone`): the LBNL transmission-owner label the pjm_beta_v1 engine uses
//                 for its support check. Sent to the engine exactly as before.
//   pricing zone (`pricing_pnode_id`): the official PJM aggregate pricing node used ONLY for historical
//                 financial prices. Never sent to the engine, so it cannot change forecasts, support,
//                 comparison statuses or simulation random streams.
import { PRICING_ZONES, QUEUE_ZONE_CROSSWALK, type PricingZone } from "./pricingZones";
import type { ExistingProject, ProjectInput, UserForm } from "./types";

export const EMPTY_FORM: UserForm = {
  technology: "Solar", mw: "", service_type: "NRIS", state: "", zone: "", county: "", queue_id: "",
  current_stage: "pre_queue", expected_queue_entry_quarter: "2027Q1", queue_entry_quarter: "2020Q1", ia_quarter: "",
  ia_date_unknown: false, pricing_pnode_id: "",
};

const BY_PNODE = new Map(PRICING_ZONES.map((z) => [String(z.pnodeId), z]));
const BY_ID = new Map(PRICING_ZONES.map((z) => [z.id, z]));

export function pricingZoneByPnode(pnodeId: string | number | null | undefined): PricingZone | null {
  return pnodeId == null || pnodeId === "" ? null : BY_PNODE.get(String(pnodeId)) ?? null;
}

/** Engine payload. Unchanged field list: the pricing zone is deliberately absent. */
export function toPayload(p: ProjectInput) {
  if (p.source === "existing") return { label: p.label, source: "existing", project_id: p.project.project_id };
  const f = p.form;
  const inQueue = f.current_stage !== "pre_queue";
  return {
    label: p.label,
    source: "user",
    form: {
      technology: f.technology, mw: Number(f.mw), service_type: f.service_type, current_stage: f.current_stage,
      state: f.state || null, zone: f.zone || null, county: f.county || null, queue_id: f.queue_id || null,
      expected_queue_entry_quarter: inQueue ? null : f.expected_queue_entry_quarter,
      queue_entry_quarter: inQueue ? f.queue_entry_quarter : null,
      ia_quarter: f.current_stage === "ia_signed" && !f.ia_date_unknown ? f.ia_quarter : null,
    },
  };
}

export type PricingStatus =
  | { status: "selected"; zone: PricingZone; provenance: "developer_selected" }
  | { status: "from_queue_zone"; zone: PricingZone; provenance: "queue_zone_crosswalk"; queueZone: string }
  | { status: "needs_confirmation"; queueZone: string; note: string }
  | { status: "missing"; suggestion: PricingZone | null }
  | { status: "invalid"; value: string };

/** Queue label -> pricing zone only when the crosswalk says it is the same zone (exact alias). */
export function crosswalkZone(queueZone: string | null | undefined): PricingZone | null {
  const m = queueZone ? QUEUE_ZONE_CROSSWALK[queueZone] : undefined;
  return m && m.status === "exact_alias" ? BY_ID.get(m.zoneId) ?? null : null;
}

export function resolvePricing(p: ProjectInput): PricingStatus {
  const chosen = p.source === "user" ? p.form.pricing_pnode_id : p.pricing_pnode_id;
  if (chosen) {
    const z = pricingZoneByPnode(chosen);
    return z ? { status: "selected", zone: z, provenance: "developer_selected" } : { status: "invalid", value: chosen };
  }
  if (p.source === "user") {
    // Automatic association only when the crosswalk documents the queue zone as the same transmission zone (exact
    // alias); every other label still needs the developer's choice. A developer selection (above) always wins.
    const z = crosswalkZone(p.form.zone);
    return z ? { status: "from_queue_zone", zone: z, provenance: "queue_zone_crosswalk", queueZone: p.form.zone }
      : { status: "missing", suggestion: null };
  }
  // PJM record: keep its source (queue) zone; derive pricing only for an exact alias, else ask.
  const qz = p.project.zone;
  const z = crosswalkZone(qz);
  if (z) return { status: "from_queue_zone", zone: z, provenance: "queue_zone_crosswalk", queueZone: qz };
  const m = QUEUE_ZONE_CROSSWALK[qz];
  return { status: "needs_confirmation", queueZone: qz, note: m && m.status === "confirm_required" ? m.note : "Queue zone has no documented pricing-zone mapping." };
}

/** Financial analysis needs a confirmed pricing zone. The queue forecast never depends on this. */
export function financialEligible(s: PricingStatus): s is Extract<PricingStatus, { zone: PricingZone }> {
  return s.status === "selected" || s.status === "from_queue_zone";
}

export function existingToForm(e: ExistingProject, pricingPnodeId = ""): UserForm {
  return {
    ...EMPTY_FORM, technology: e.technology, mw: String(e.mw), state: e.state, zone: e.zone, county: e.county, queue_id: e.queue_id,
    service_type: "NRIS", current_stage: e.ia_quarter ? "ia_signed" : "studies", queue_entry_quarter: e.queue_entry_quarter,
    ia_quarter: e.ia_quarter ?? "", ia_date_unknown: !e.ia_quarter && e.ia_executed, pricing_pnode_id: pricingPnodeId,
  };
}

/** Form for "Duplicate": keeps the source project's pricing zone (selected or exact-alias derived). */
export function duplicateForm(p: ProjectInput): UserForm {
  if (p.source === "user") return { ...p.form };
  const s = resolvePricing(p);
  return existingToForm(p.project, financialEligible(s) ? String(s.zone.pnodeId) : "");
}

/** Back-compatible restore of projects saved before the pricing field existed (or with stale values). */
export function normalizeProject(p: ProjectInput): ProjectInput {
  if (p.source === "user") {
    const f = { ...EMPTY_FORM, ...p.form };
    f.pricing_pnode_id = typeof f.pricing_pnode_id === "string" || typeof f.pricing_pnode_id === "number" ? String(f.pricing_pnode_id) : "";
    return { ...p, form: f };
  }
  const v = p.pricing_pnode_id;
  return { ...p, pricing_pnode_id: v == null ? undefined : String(v) };
}

export function searchZones(query: string): PricingZone[] {
  const q = query.trim().toLowerCase();
  if (!q) return PRICING_ZONES;
  return PRICING_ZONES.filter((z) =>
    [z.id, z.name, z.utility, z.pnodeName, String(z.pnodeId)].some((v) => v.toLowerCase().includes(q)));
}

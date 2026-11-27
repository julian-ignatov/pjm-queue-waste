// Canonical saved-project library shared by My Projects, Compare Projects and Waste Estimator (pure, no React).
//
// Storage: the SAME localStorage key and value shape /compare has always used ("pjm-compare-projects-v1",
// a ProjectInput[]). Nothing is migrated, renamed or deleted on load: projects saved by the old Compare page load
// exactly as before (normalizeProject) and the key is only written when the developer changes something.
// The library is no longer capped at 5; the 2–5 limit now applies to the Compare selection, which is stored as
// a list of project ids under its own key (it holds no project data, so it cannot compete with the library).
// /...?demo=financial keeps using its own demo keys, so the developer's own list is never read or overwritten.
import { DEMO_PROJECTS, DEMO_STORAGE_KEY, isDemoUrl } from "./demoProjects";
import { duplicateForm, normalizeProject } from "./projectModel";
import type { ProjectInput, UserForm } from "./types";

export const LIBRARY_KEY = "pjm-compare-projects-v1";
export const SELECTION_KEY = "pjm-compare-selection-v1";
export const DEMO_SELECTION_KEY = "pjm-compare-selection-demo-financial-v1";
export const COMPARE_MIN = 2;
export const COMPARE_MAX = 5;

export type KV = { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem(k: string): void };

export type Workspace = { demo: boolean; libraryKey: string; selectionKey: string };

export function workspaceFromSearch(search: string): Workspace {
  return isDemoUrl(search)
    ? { demo: true, libraryKey: DEMO_STORAGE_KEY, selectionKey: DEMO_SELECTION_KEY }
    : { demo: false, libraryKey: LIBRARY_KEY, selectionKey: SELECTION_KEY };
}

/** Keep the demo flag on in-app links so the demonstration set stays separate from the developer's own list. */
export function withWorkspace(href: string, ws: Workspace | null): string {
  if (!ws?.demo) return href;
  return href + (href.includes("?") ? "&" : "?") + "demo=financial";
}

function isProjectInput(x: unknown): x is ProjectInput {
  if (!x || typeof x !== "object") return false;
  const p = x as Record<string, unknown>;
  if (typeof p.label !== "string") return false;
  if (p.source === "user") return !!p.form && typeof p.form === "object";
  if (p.source === "existing") return !!p.project && typeof p.project === "object";
  return false;
}

/**
 * Parse a stored library without changing what is stored. Ids saved by the old Compare page are kept;
 * a missing or repeated id gets a deterministic in-memory id (legacy-<index>) so selections stay stable
 * across pages and reloads without rewriting storage.
 */
export function parseLibrary(raw: string | null): ProjectInput[] {
  let data: unknown;
  try {
    data = JSON.parse(raw ?? "[]");
  } catch {
    return [];
  }
  if (!Array.isArray(data)) return [];
  const seen = new Set<string>();
  const out: ProjectInput[] = [];
  data.forEach((item, i) => {
    if (!isProjectInput(item)) return;
    const p = normalizeProject(item);
    let id = typeof p.id === "string" && p.id ? p.id : `legacy-${i}`;
    if (seen.has(id)) id = `legacy-${i}`;
    seen.add(id);
    out.push({ ...p, id });
  });
  return out;
}

export function loadLibrary(kv: KV, ws: Workspace): ProjectInput[] {
  const raw = kv.getItem(ws.libraryKey);
  const lib = parseLibrary(raw);
  if (!lib.length && ws.demo) return DEMO_PROJECTS.map((p) => ({ ...p }));
  return lib;
}

/** Stored selection (ids) filtered to existing projects, deduplicated, capped at 5. No stored selection = first 5. */
export function parseSelection(raw: string | null, lib: ProjectInput[]): string[] {
  const ids = new Set(lib.map((p) => p.id));
  if (raw == null) return lib.slice(0, COMPARE_MAX).map((p) => p.id);
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return lib.slice(0, COMPARE_MAX).map((p) => p.id);
  }
  if (!Array.isArray(data)) return lib.slice(0, COMPARE_MAX).map((p) => p.id);
  const out: string[] = [];
  for (const x of data) if (typeof x === "string" && ids.has(x) && !out.includes(x) && out.length < COMPARE_MAX) out.push(x);
  return out;
}

export function loadSelection(kv: KV, ws: Workspace, lib: ProjectInput[]): string[] {
  return parseSelection(kv.getItem(ws.selectionKey), lib);
}

export function newProjectId(): string {
  return `prj_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
}

export function uniqueLabel(base: string, taken: string[]): string {
  if (!taken.includes(base)) return base;
  for (let i = 2; ; i++) if (!taken.includes(`${base} (${i})`)) return `${base} (${i})`;
}

// --- mutations (return new arrays; never mutate input) ---

export function upsertUserProject(lib: ProjectInput[], id: string, label: string, form: UserForm): ProjectInput[] {
  const next: ProjectInput = { id, label, source: "user", form };
  return lib.some((p) => p.id === id) ? lib.map((p) => (p.id === id ? next : p)) : [...lib, next];
}

export function addExistingProject(lib: ProjectInput[], id: string, project: Extract<ProjectInput, { source: "existing" }>["project"]): ProjectInput[] {
  return [...lib, { id, label: uniqueLabel(project.queue_id, lib.map((p) => p.label)), source: "existing", project }];
}

export function renameProject(lib: ProjectInput[], id: string, label: string): ProjectInput[] {
  const l = label.trim();
  if (!l || lib.some((p) => p.id !== id && p.label === l)) return lib;
  return lib.map((p) => (p.id === id ? { ...p, label: l } : p));
}

export function setExistingPricing(lib: ProjectInput[], id: string, pnode: string): ProjectInput[] {
  return lib.map((p) => (p.id === id && p.source === "existing" ? { ...p, pricing_pnode_id: pnode || undefined } : p));
}

/** Duplicate = the existing Compare behaviour: an editable hypothetical copy that keeps the pricing zone. */
export function duplicateDraft(lib: ProjectInput[], p: ProjectInput): { label: string; form: UserForm } {
  return { label: uniqueLabel(`${p.label} (copy)`, lib.map((x) => x.label)), form: duplicateForm(p) };
}

export function deleteProject(lib: ProjectInput[], selection: string[], id: string): { lib: ProjectInput[]; selection: string[] } {
  return { lib: lib.filter((p) => p.id !== id), selection: selection.filter((x) => x !== id) };
}

export function toggleSelection(selection: string[], id: string): string[] {
  if (selection.includes(id)) return selection.filter((x) => x !== id);
  return selection.length >= COMPARE_MAX ? selection : [...selection, id];
}

/** Projects in selection order (the order the engine receives them, as in the old Compare list). */
export function selectedProjects(lib: ProjectInput[], selection: string[]): ProjectInput[] {
  const byId = new Map(lib.map((p) => [p.id, p]));
  return selection.map((id) => byId.get(id)).filter((p): p is ProjectInput => !!p);
}

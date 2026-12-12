"use client";

// Ticket 21: the shared project finder for the Project and Cost screens: search box (unchanged matching), a
// "Browse projects" modal, and example chips. Per-project fields come only from the engine meta
// (existing_projects) and the per-project status from the same /meta (project_status); nothing is derived here.
// Demo cleanup: only forecastable projects (the 736 the engine serves an Outcome outlook for) can be picked. The others
// are listed last in the browse modal, grayed out, and the search box says why instead of offering them.
import { useEffect, useMemo, useRef, useState } from "react";
import type { ProjectTag } from "@/lib/queueOverview";
import { techLabel } from "../compare/ProjectSummary";
import type { EngineMeta, ExistingProject } from "../compare/types";

export const SEARCH_PLACEHOLDER = "Search by queue ID, zone, state or county";

export const TAG_LABEL: Record<ProjectTag["tag"], string | null> = {
  forecast: null,
  closed_queue: "Queue closed",
  not_supported: "Outside model support",
  withdrawn_2026q3: "Withdrawn by 2026 Q3",
  in_service_2026q3: "In service by 2026 Q3",
  not_forecast: "Not forecast",
};
const TAG_STYLE: Record<ProjectTag["tag"], string> = {
  forecast: "",
  closed_queue: "border-line bg-surface text-muted",
  not_supported: "border-warn/40 bg-warn-bg text-warn",
  withdrawn_2026q3: "border-o-wdpre/40 bg-surface text-foreground",
  in_service_2026q3: "border-ok/40 bg-ok-bg text-ok",
  not_forecast: "border-line bg-surface text-muted",
};
const TAG_TEXT: Record<ProjectTag["tag"], string> = {
  forecast: "",
  closed_queue: "text-muted",
  not_supported: "text-warn",
  withdrawn_2026q3: "text-(--o-wdpre-text)",
  in_service_2026q3: "text-ok",
  not_forecast: "text-muted",
};

/** Ticket 27: a project with no status row (engine /meta project_status) is "status unknown", never assumed. */
const UNKNOWN = { tag: "Status unknown", why: "its status is unknown" };

export function TagChip({ tag, className = "ml-2" }: { tag?: ProjectTag; className?: string }) {
  if (!tag) return <span className={`${className} inline-flex rounded border border-line px-1.5 py-px text-[11px] font-medium whitespace-nowrap text-muted`}>{UNKNOWN.tag}</span>;
  const label = TAG_LABEL[tag.tag];
  if (!label) return null;
  return <span className={`${className} inline-flex rounded border px-1.5 py-px text-[11px] font-medium whitespace-nowrap ${TAG_STYLE[tag.tag]}`}>{label}</span>;
}

// Forecastable = served by the engine (an Outcome outlook renders), incl. known 2026 Q3 outcomes: the Queue screen's
// forecast set. The rest (queue closed, outside model support) is not forecast. Ticket 27: a missing status means
// "status unknown", which is not forecastable (it used to make every project pickable).
const SERVED = new Set<ProjectTag["tag"]>(["forecast", "withdrawn_2026q3", "in_service_2026q3"]);
export const isForecastable = (t?: ProjectTag) => !!t && SERVED.has(t.tag);

/** Short reason a project is not forecast: tag text in the browse modal, sentence in the search box. */
const NOT_FORECAST: Partial<Record<ProjectTag["tag"], { tag: string; why: string }>> = {
  closed_queue: { tag: "Queue closed", why: "queue closed (moved to Cycle 1)" },
  not_supported: { tag: "Outside model support", why: "outside model support (size or time in stage outside the data)" },
};
const notForecast = (t?: ProjectTag) => (!t ? UNKNOWN : !isForecastable(t) ? NOT_FORECAST[t.tag] ?? { tag: "Not forecast", why: "not forecast" } : null);

/** County for display: null, NaN, "" or the export's "nan" string count as missing (the data is left as is). */
export function countyText(v: unknown): string | null {
  if (v == null || (typeof v === "number" && Number.isNaN(v))) return null;
  const t = String(v).trim();
  return t && t.toLowerCase() !== "nan" ? t : null;
}

/** Same matching as the original search: queue-ID prefix first, then substring in queue ID, zone, state or county. */
function matchProjects(items: ExistingProject[], query: string) {
  const q = query.trim().toLowerCase();
  const exact = items.filter((e) => e.queue_id.toLowerCase().startsWith(q));
  const rest = items.filter((e) => !e.queue_id.toLowerCase().startsWith(q)
    && [e.queue_id, e.zone, e.state, countyText(e.county)].some((v) => String(v ?? "").toLowerCase().includes(q)));
  return [...exact, ...rest];
}

function ProjectSearch({ meta, tags, exclude, onPick }: {
  meta: EngineMeta; tags: Record<string, ProjectTag>; exclude: string[]; onPick: (e: ExistingProject) => void;
}) {
  const [query, setQuery] = useState("");
  const q = query.trim();
  const matches = useMemo(
    () => (q.length < 2 ? [] : matchProjects(meta.existing_projects.items, q)
      .filter((e) => isForecastable(tags[e.queue_id]) && !exclude.includes(e.queue_id)).slice(0, 10)),
    [meta, tags, exclude, q],
  );
  // typed the full ID of a project that cannot be picked: one line saying why, instead of a dead result
  const typed = q.length >= 2 ? meta.existing_projects.items.find((e) => e.queue_id.toLowerCase() === q.toLowerCase()) : undefined;
  const nf = typed && notForecast(tags[typed.queue_id]);
  const message = !typed ? null
    : nf ? `${typed.queue_id} isn’t forecast: ${nf.why}.`
    : exclude.includes(typed.queue_id) ? `${typed.queue_id} is already selected.` : null;
  // only non-forecast (or already selected) projects match: say so instead of showing nothing
  const empty = q.length >= 2 && !message && !matches.length && matchProjects(meta.existing_projects.items, q).length > 0;
  return (
    <div className="relative min-w-0 flex-1">
      <input
        className="w-full rounded-xl border border-line bg-background px-4 py-3 text-base"
        placeholder={SEARCH_PLACEHOLDER}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        aria-label="Search PJM projects"
      />
      {message || empty ? (
        <p className="absolute z-10 mt-1 w-full rounded-xl border border-line bg-background px-4 py-2.5 text-sm text-muted shadow-sm" role="status">
          {message ?? `No forecast projects match “${q}”.`}
        </p>
      ) : matches.length > 0 && (
        <ul className="absolute z-10 mt-1 w-full divide-y divide-line rounded-xl border border-line bg-background shadow-sm">
          {matches.map((e) => (
            <li key={e.project_id}>
              <button type="button" className="w-full px-4 py-2.5 text-left text-sm hover:bg-surface"
                onClick={() => { setQuery(""); onPick(e); }}>
                <b>{e.queue_id}</b>
                <span className="text-muted"> · {techLabel(meta, e.technology)} · {e.mw} MW · {e.zone} / {e.state}</span>
                <TagChip tag={tags[e.queue_id]} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// --- browse modal ---

// Groups: the cycle groups of the forecast set (served = forecast by the engine, incl. known 2026 Q3 outcomes), plus
// the statuses. A project can be in a cycle group and also "Withdrawn by 2026 Q3".
const CYCLE_LABEL: Record<string, string> = { TC1: "TC1", "TC2 non-RRI": "TC2 non-RRI", "TC2 RRI": "TC2 RRI", "non-cycle": "Non-cycle IA holders" };
const GROUPS: { key: string; label: string; test: (t?: ProjectTag) => boolean }[] = [
  ...Object.entries(CYCLE_LABEL).map(([k, label]) => ({ key: k, label, test: (t?: ProjectTag) => !!t && SERVED.has(t.tag) && t.cycle_group === k })),
  { key: "closed_queue", label: "Queue closed", test: (t) => t?.tag === "closed_queue" },
  { key: "not_supported", label: "Outside model support", test: (t) => t?.tag === "not_supported" },
  { key: "withdrawn_2026q3", label: "Withdrawn by 2026 Q3", test: (t) => t?.tag === "withdrawn_2026q3" },
  { key: "in_service_2026q3", label: "In service by 2026 Q3", test: (t) => t?.tag === "in_service_2026q3" },
];
const SIZES: { key: string; label: string; test: (mw: number) => boolean }[] = [
  { key: "lt50", label: "< 50 MW", test: (mw) => mw < 50 },
  { key: "50to200", label: "50–200 MW", test: (mw) => mw >= 50 && mw < 200 },
  { key: "ge200", label: "200+ MW", test: (mw) => mw >= 200 },
];

function groupText(t?: ProjectTag): string {
  if (!t) return "";
  return t.cycle_group && SERVED.has(t.tag) ? CYCLE_LABEL[t.cycle_group] ?? t.cycle_group : "";
}

function ProjectCells({ meta, e }: { meta: EngineMeta; e: ExistingProject }) {
  return (
    <>
      <td className="px-4 py-2">{techLabel(meta, e.technology)}</td>
      <td className="px-4 py-2 text-right tabular-nums">{e.mw.toLocaleString("en-US")}</td>
      <td className="px-4 py-2">{e.state}{countyText(e.county) ? <span className="text-muted"> / {countyText(e.county)}</span> : null}</td>
      <td className="px-4 py-2">{e.zone}</td>
    </>
  );
}

type SortKey = "queue_id" | "group" | "technology" | "mw" | "location" | "zone";

function ProjectBrowser({ meta, tags, exclude, onPick, onClose: closed }: {
  meta: EngineMeta; tags: Record<string, ProjectTag>; exclude: string[]; onPick: (e: ExistingProject) => void; onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  // close the native dialog first so the page is no longer inert and focus can go back to the button
  const onClose = () => { ref.current?.close(); closed(); };
  const searchRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    searchRef.current?.focus();
    const html = document.documentElement;
    const prev = html.style.overflow;
    html.style.overflow = "hidden"; // the page behind does not scroll
    return () => { html.style.overflow = prev; };
  }, []);

  const hasTags = Object.keys(tags).length > 0;
  const items = meta.existing_projects.items;
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("");
  const [tech, setTech] = useState("");
  const [state, setState] = useState("");
  const [size, setSize] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "queue_id", dir: 1 });

  const techs = useMemo(() => [...new Set(items.map((e) => e.technology))].sort((a, b) => techLabel(meta, a).localeCompare(techLabel(meta, b))), [items, meta]);
  const states = useMemo(() => [...new Set(items.map((e) => e.state).filter(Boolean))].sort(), [items]);

  const rows = useMemo(() => {
    const g = GROUPS.find((x) => x.key === group);
    const sz = SIZES.find((x) => x.key === size);
    const base = query.trim() ? matchProjects(items, query) : items;
    const filtered = base.filter((e) => (!g || g.test(tags[e.queue_id])) && (!tech || e.technology === tech)
      && (!state || e.state === state) && (!sz || sz.test(e.mw)));
    const groupRank = (e: ExistingProject) => {
      const t = tags[e.queue_id];
      const i = GROUPS.findIndex((x) => x.test(t));
      return `${String(i < 0 ? 99 : i).padStart(2, "0")}${t && TAG_LABEL[t.tag] ? t.tag : ""}`;
    };
    const val = (e: ExistingProject): string | number => {
      switch (sort.key) {
        case "mw": return e.mw;
        case "group": return groupRank(e);
        case "technology": return techLabel(meta, e.technology);
        case "location": return `${e.state ?? ""} ${countyText(e.county) ?? ""}`;
        case "zone": return e.zone ?? "";
        default: return e.queue_id;
      }
    };
    return [...filtered].sort((a, b) => {
      const x = val(a), y = val(b);
      const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return (c || a.queue_id.localeCompare(b.queue_id)) * sort.dir;
    });
  }, [items, tags, meta, query, group, tech, state, size, sort]);
  // two sections, each keeping the sort and filters: forecastable first, then the not-forecast ones
  const live = rows.filter((e) => isForecastable(tags[e.queue_id]));
  const dead = rows.filter((e) => !isForecastable(tags[e.queue_id]));

  const pick = (e: ExistingProject) => { onPick(e); onClose(); };
  const sel = "rounded-lg border border-line bg-background px-2.5 py-1.5 text-sm";
  const cols: { key: SortKey; label: string; className?: string }[] = [
    { key: "queue_id", label: "Queue ID" },
    ...(hasTags ? [{ key: "group" as const, label: "Group / status" }] : []),
    { key: "technology", label: "Technology" },
    { key: "mw", label: "MW", className: "text-right" },
    { key: "location", label: "State / county" },
    { key: "zone", label: "Zone" },
  ];
  const filtersOn = !!(query || group || tech || state || size);

  return (
    <dialog
      ref={ref}
      aria-labelledby="browse-title"
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === ref.current) onClose(); }}
      className="m-auto flex h-[min(85vh,820px)] w-[min(1100px,calc(100vw-2rem))] max-w-none flex-col overflow-hidden rounded-2xl border border-line bg-background p-0 text-foreground shadow-2xl backdrop:bg-black/60"
    >
      <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-4">
        <h2 id="browse-title" className="text-xl font-semibold">Browse projects</h2>
        <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-lg text-muted hover:bg-surface hover:text-foreground">✕</button>
      </div>
      <div className="grid gap-3 border-b border-line px-5 py-4">
        <input ref={searchRef} className="w-full rounded-xl border border-line bg-background px-4 py-2.5 text-base" placeholder={SEARCH_PLACEHOLDER}
          value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search projects in the list" />
        <div className="flex flex-wrap items-center gap-2">
          {hasTags && (
            <select aria-label="Group" className={sel} value={group} onChange={(e) => setGroup(e.target.value)}>
              <option value="">All groups</option>
              {GROUPS.map((g) => <option key={g.key} value={g.key}>{g.label}</option>)}
            </select>
          )}
          <select aria-label="Technology" className={sel} value={tech} onChange={(e) => setTech(e.target.value)}>
            <option value="">All technologies</option>
            {techs.map((t) => <option key={t} value={t}>{techLabel(meta, t)}</option>)}
          </select>
          <select aria-label="State" className={sel} value={state} onChange={(e) => setState(e.target.value)}>
            <option value="">All states</option>
            {states.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select aria-label="Size" className={sel} value={size} onChange={(e) => setSize(e.target.value)}>
            <option value="">All sizes</option>
            {SIZES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
          {filtersOn && (
            <button type="button" className="px-2 text-xs text-muted underline-offset-2 hover:text-foreground hover:underline"
              onClick={() => { setQuery(""); setGroup(""); setTech(""); setState(""); setSize(""); }}>Clear</button>
          )}
          <span className="ml-auto text-sm text-muted tabular-nums" role="status">
            {hasTags
              ? `${live.length.toLocaleString("en-US")} forecastable · ${dead.length.toLocaleString("en-US")} not forecast`
              : `${rows.length.toLocaleString("en-US")} project${rows.length === 1 ? "" : "s"}`}
          </span>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto overscroll-contain">
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-surface text-left text-xs text-muted">
            <tr>
              {cols.map((c) => {
                const active = sort.key === c.key;
                return (
                  <th key={c.key} scope="col" aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"} className={`px-4 py-2 font-medium ${c.className ?? ""}`}>
                    <button type="button" className={`inline-flex items-center gap-1 hover:text-foreground ${active ? "text-foreground" : ""}`}
                      onClick={() => setSort((s) => ({ key: c.key, dir: s.key === c.key ? (s.dir === 1 ? -1 : 1) : 1 }))}>
                      {c.label}<span aria-hidden="true" className="w-2.5 text-[10px]">{active ? (sort.dir === 1 ? "▲" : "▼") : ""}</span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {live.map((e) => {
              const t = tags[e.queue_id];
              if (exclude.includes(e.queue_id)) {
                return (
                  <tr key={e.project_id} className="text-muted" aria-disabled="true">
                    <td className="px-4 py-2 font-semibold whitespace-nowrap">{e.queue_id}</td>
                    {hasTags && (
                      <td className="px-4 py-2">
                        <span className="inline-flex rounded border border-accent-line bg-accent-bg px-1.5 py-px text-[11px] font-medium text-accent">Selected</span>
                      </td>
                    )}
                    <ProjectCells meta={meta} e={e} />
                  </tr>
                );
              }
              return (
                <tr key={e.project_id} className="cursor-pointer hover:bg-surface" onClick={() => pick(e)}>
                  <td className="px-4 py-2 font-semibold whitespace-nowrap">
                    <button type="button" className="hover:underline" onClick={(ev) => { ev.stopPropagation(); pick(e); }}>{e.queue_id}</button>
                  </td>
                  {hasTags && (
                    <td className="px-4 py-2">
                      <span className="inline-flex flex-wrap items-center gap-1.5">
                        {groupText(t) && <span>{groupText(t)}</span>}
                        <TagChip tag={t} className="" />
                      </span>
                    </td>
                  )}
                  <ProjectCells meta={meta} e={e} />
                </tr>
              );
            })}
          </tbody>
          {dead.length > 0 && (
            <tbody className="divide-y divide-line text-muted">
              <tr>
                <th scope="rowgroup" colSpan={cols.length} className="border-t border-line bg-surface/60 px-4 py-1.5 text-left text-xs font-medium">
                  Not forecast ({dead.length.toLocaleString("en-US")})
                </th>
              </tr>
              {dead.map((e) => (
                <tr key={e.project_id} className="opacity-70" aria-disabled="true">
                  <td className="px-4 py-2 font-semibold whitespace-nowrap">{e.queue_id}</td>
                  <td className="px-4 py-2">
                    <span className="inline-flex rounded border border-line px-1.5 py-px text-[11px] whitespace-nowrap">{notForecast(tags[e.queue_id])?.tag}</span>
                  </td>
                  <ProjectCells meta={meta} e={e} />
                </tr>
              ))}
            </tbody>
          )}
        </table>
        {rows.length === 0 && <p className="px-5 py-8 text-center text-sm text-muted">No projects match these filters.</p>}
      </div>
    </dialog>
  );
}

// --- example chips ---

// Forecastable examples only: TC2 non-RRI in studies, non-cycle with a signed IA, TC2 RRI (nuclear, in studies).
const EXAMPLES = ["AG2-411", "AC2-186", "AH1-695"];
function exampleIds(tags: Record<string, ProjectTag>, has: (q: string) => boolean, exclude: string[]) {
  return EXAMPLES.filter((q) => has(q) && isForecastable(tags[q]) && !exclude.includes(q));
}

function ExampleChips({ ids, tags, onPick }: { ids: string[]; tags: Record<string, ProjectTag>; onPick: (q: string) => void }) {
  if (!ids.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <span className="text-muted">Examples:</span>
      {ids.map((q) => {
        const t = tags[q];
        const label = t ? TAG_LABEL[t.tag] : null;
        return (
          <button key={q} type="button" onClick={() => onPick(q)}
            className="inline-flex items-center gap-1.5 rounded-full border border-line bg-panel px-3 py-1 hover:border-foreground/40 hover:bg-surface">
            <span className="font-semibold">{q}</span>
            {label && <><span className="text-muted" aria-hidden="true">·</span><span className={TAG_TEXT[t!.tag]}>{label}</span></>}
          </button>
        );
      })}
    </div>
  );
}

const NONE: string[] = [];

/** Search box + "Browse projects" + example chips. All three call onPick with the same PJM record. */
export function ProjectFinder({ meta, tags, onPick, examples = true, exclude = NONE }: {
  meta: EngineMeta; tags: Record<string, ProjectTag>; onPick: (e: ExistingProject) => void; examples?: boolean;
  /** Already-selected queue IDs (compare): no chip, not in search results, "Selected" and disabled in the modal. */
  exclude?: string[];
}) {
  const [open, setOpen] = useState(false);
  const btnRef = useRef<HTMLButtonElement>(null);
  const byQid = useMemo(() => new Map(meta.existing_projects.items.map((e) => [e.queue_id, e])), [meta]);
  const ids = useMemo(() => (examples ? exampleIds(tags, (q) => byQid.has(q), exclude) : []), [examples, tags, byQid, exclude]);
  const close = () => { setOpen(false); btnRef.current?.focus(); };
  return (
    <div className="grid gap-2.5">
      <div className="flex w-full max-w-2xl items-stretch gap-2">
        <ProjectSearch meta={meta} tags={tags} exclude={exclude} onPick={onPick} />
        <button ref={btnRef} type="button" onClick={() => setOpen(true)} aria-haspopup="dialog"
          className="shrink-0 rounded-xl border border-line bg-panel px-4 text-sm font-medium whitespace-nowrap hover:bg-surface">
          Browse projects
        </button>
      </div>
      <ExampleChips ids={ids} tags={tags} onPick={(q) => onPick(byQid.get(q)!)} />
      {open && <ProjectBrowser meta={meta} tags={tags} exclude={exclude} onPick={onPick} onClose={close} />}
    </div>
  );
}

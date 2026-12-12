"use client";

// Landing-page hero map. All geometry arrives finished from the server (lib/landingMap.ts); this component only
// draws it and handles hover / click / colour mode. The 1,259 dots are one memoised SVG layer: hover and mode changes
// never re-render them (colour mode is a data attribute on their group, styled in globals.css).
import { useRouter } from "next/navigation";
import { useMemo, useRef, useState, type PointerEvent } from "react";
import type { LandingMap as MapData, MapDot, Status, Tech } from "@/lib/landingMap";

type Mode = "status" | "tech";

const STATUS: { key: Status; label: string }[] = [
  { key: "forecast", label: "Forecast" },
  { key: "closed", label: "Queue closed" },
  { key: "outside", label: "Outside model support" },
  { key: "unknown", label: "Status unknown" },
];
const TECH: { key: Tech; label: string }[] = [
  { key: "solar", label: "Solar" },
  { key: "storage", label: "Storage" },
  { key: "wind", label: "Wind" },
  { key: "gas", label: "Gas" },
  { key: "other", label: "Other" },
];
const STATUS_LABEL: Record<Status, string> = { forecast: "Forecast", closed: "Queue closed", outside: "Outside model support", unknown: "Status unknown" };

const n0 = (x: number) => Math.round(x).toLocaleString("en-US");
const mwText = (mw: number) => `${mw >= 100 ? n0(mw) : +mw.toFixed(1)} MW`;

type At = { x: number; y: number; w: number; h: number };
type Hover = ({ kind: "dot"; i: number } & At) | ({ kind: "state"; abbr: string } & At) | null;

export function LandingMap({ map }: { map: MapData }) {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("status");
  const [hover, setHover] = useState<Hover>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const { width: W, height: H, dots, states } = map;
  const byAbbr = useMemo(() => new Map(states.map((s) => [s.abbr, s])), [states]);

  // Static layers: built once per map, so pointer moves and mode switches do not touch 1,259 elements.
  const stateLayer = useMemo(
    () => (
      <>
        {/* Neighbouring states fade out towards the edges of the frame (radial mask), so the footprint stands alone. */}
        <defs>
          <radialGradient id="lp-fade-g" cx="58%" cy="55%" r="62%">
            <stop offset="55%" stopColor="#fff" />
            <stop offset="100%" stopColor="#000" />
          </radialGradient>
          <mask id="lp-fade" maskUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}>
            <rect width={W} height={H} fill="url(#lp-fade-g)" />
          </mask>
        </defs>
        <g mask="url(#lp-fade)">
          {states.filter((s) => !s.pjm).map((s) => <path key={s.abbr} d={s.d} className="lp-neighbour" />)}
        </g>
        <g>
          {states.filter((s) => s.pjm).map((s) => <path key={s.abbr} d={s.d} data-st={s.abbr} className="lp-state" />)}
        </g>
      </>
    ),
    [states, W, H],
  );
  const dotLayer = useMemo(
    () =>
      dots.map((d, i) => (
        <circle key={d.id} data-i={i} data-id={d.id} data-s={d.status} data-t={d.bucket} cx={d.x} cy={d.y} r={d.r} style={{ animationDelay: `${d.delay}ms` }} />
      )),
    [dots],
  );

  const locate = (e: PointerEvent) => {
    const r = wrap.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width, h: r.height };
  };
  const onMove = (e: PointerEvent<SVGSVGElement>) => {
    const t = e.target as Element;
    const i = t.getAttribute("data-i");
    const st = t.getAttribute("data-st");
    if (i != null) setHover({ kind: "dot", i: +i, ...locate(e) });
    else if (st) setHover({ kind: "state", abbr: st, ...locate(e) });
    else if (hover) setHover(null);
  };
  const onClick = (e: React.MouseEvent<SVGSVGElement>) => {
    const i = (e.target as Element).getAttribute("data-i");
    if (i == null) return;
    const d = dots[+i];
    if (d.status === "forecast") router.push(`/projects?ids=${encodeURIComponent(d.id)}`);
  };

  const dot: MapDot | null = hover?.kind === "dot" ? dots[hover.i] : null;
  const st = hover?.kind === "state" ? byAbbr.get(hover.abbr) : dot ? byAbbr.get(dot.state) : undefined;
  const counts = map.counts;
  const legend = mode === "status"
    ? STATUS.map((s) => ({ key: s.key, label: s.label, n: counts.status[s.key] })).filter((l) => l.key !== "unknown" || l.n > 0)
    : TECH.map((s) => ({ key: s.key, label: s.label, n: counts.tech[s.key] }));

  // Tooltip stays inside the map box: flip left / up when the pointer is past the middle-right / lower part.
  const flipX = hover ? hover.x > hover.w - 250 : false;
  const flipY = hover ? hover.y > hover.h - 120 : false;

  return (
    <div ref={wrap} className="relative mx-auto" style={{ aspectRatio: `${W} / ${H}`, width: `min(100%, calc((100svh - 9.5rem) * ${(W / H).toFixed(4)}))` }}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="lp-map block h-full w-full"
        role="img"
        aria-label={`Map of the PJM footprint with ${n0(dots.length)} active interconnection projects`}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
        onClick={onClick}
      >
        {stateLayer}
        {st && <path d={st.d} className="lp-state-hi" />}
        <g className="lp-dots" data-mode={mode}>{dotLayer}</g>
        {dot && (
          <circle cx={dot.x} cy={dot.y} r={dot.r * 1.45 + 0.5} data-s={dot.status} data-t={dot.bucket} data-mode={mode} className="lp-dot-hi" />
        )}
      </svg>

      {/* Colour-by toggle and legend, top right: over New York / New England, clear of the footprint */}
      <div className="absolute top-0 right-0 grid justify-items-end gap-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="text-muted">Color by</span>
          <div role="group" aria-label="Color dots by" className="inline-flex rounded-lg border border-line bg-background p-0.5">
            {(["status", "tech"] as const).map((m) => (
              <button
                key={m}
                type="button"
                aria-pressed={mode === m}
                onClick={() => setMode(m)}
                className={`rounded-md px-2.5 py-1 font-medium ${mode === m ? "bg-surface text-foreground" : "text-muted hover:text-foreground"}`}
              >
                {m === "status" ? "Queue status" : "Technology"}
              </button>
            ))}
          </div>
        </div>

        <ul className="grid min-w-44 gap-1 rounded-lg border border-line bg-background/85 px-3 py-2 backdrop-blur-sm" data-mode={mode} aria-live="polite">
          {legend.map((l) => (
            <li key={l.key} className="flex items-center gap-2">
              <span aria-hidden="true" className="lp-swatch size-2.5 rounded-full" data-k={l.key} />
              <span>{l.label}</span>
              <span className="ml-auto pl-3 text-muted tabular-nums">{n0(l.n)}</span>
            </li>
          ))}
        </ul>
      </div>

      {hover && (dot || st) && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-10 w-max max-w-[240px] rounded-lg border border-line bg-background px-3 py-2 text-xs shadow-lg"
          style={{
            left: hover.x,
            top: hover.y,
            transform: `translate(${flipX ? "calc(-100% - 12px)" : "12px"}, ${flipY ? "calc(-100% - 12px)" : "12px"})`,
          }}
        >
          {dot ? (
            <>
              <p className="flex items-baseline justify-between gap-3">
                <span className="font-semibold text-foreground">{dot.id}</span>
                <span className="text-muted">{STATUS_LABEL[dot.status]}</span>
              </p>
              <p className="mt-0.5 text-foreground">{dot.tech} · <span className="tabular-nums">{mwText(dot.mw)}</span></p>
              <p className="text-muted">{dot.county ? `${dot.county}, ${dot.state}` : dot.state}</p>
              <p className="mt-1 text-muted">{dot.reason ?? "Click to open its forecast"}</p>
            </>
          ) : st ? (
            <p className="text-foreground">
              <span className="font-semibold">{st.abbr}</span> · {n0(st.n)} project{st.n === 1 ? "" : "s"} · <span className="tabular-nums">{st.gw.toFixed(1)} GW</span>
            </p>
          ) : null}
        </div>
      )}
    </div>
  );
}

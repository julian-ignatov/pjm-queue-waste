// Server-side only: the landing-page map (app/page.tsx). Computes every path and dot position here, so the browser
// receives finished SVG geometry and no TopoJSON. Display only: no model logic.
//
// Inputs, all read at request time (nothing derived from the LBNL project data is written to disk):
//   - us-atlas counties-10m TopoJSON (states + counties, Census cartographic boundaries)
//   - the active-project list the Project picker uses (engine `meta` → existing_projects.items)
//   - the per-project status from the same /meta call (project_status: forecast / closed / unsupported)
import fs from "node:fs";
import path from "node:path";
import { geoBounds, geoCentroid, geoConicConformal, geoPath } from "d3-geo";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import type { ExistingProject } from "@/app/compare/types";
import type { ProjectTag } from "@/lib/queueOverview";

export type Status = "forecast" | "closed" | "outside" | "unknown";
export type Tech = "solar" | "storage" | "wind" | "gas" | "other";

export type MapDot = {
  id: string;
  x: number;
  y: number;
  r: number;
  mw: number;
  tech: string; // as listed in the queue (e.g. "Solar+Battery")
  bucket: Tech;
  state: string;
  county: string | null;
  status: Status;
  reason: string | null; // why it is not forecast; null when forecast
  delay: number; // entrance delay in ms, west to east
};

export type MapState = { abbr: string; name: string; d: string; pjm: boolean; n: number; gw: number; cx: number; cy: number };

export type LandingMap = {
  width: number;
  height: number;
  states: MapState[]; // PJM states (incl. DC) and the neighbours that fall inside the frame
  dots: MapDot[];
  counts: { status: Record<Status, number>; tech: Record<Tech, number> };
  placement: { county: number; state: number; zone: number };
};

/** PJM footprint as shown on the map: 13 states + DC. */
export const PJM_STATES = ["DE", "IL", "IN", "KY", "MD", "MI", "NJ", "NC", "OH", "PA", "TN", "VA", "WV", "DC"];

const FIPS: Record<string, string> = {
  "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL",
  "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME",
  "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
  "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
  "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI",
  "56": "WY", "60": "AS", "66": "GU", "69": "MP", "72": "PR", "78": "VI",
};

const WIDTH = 760;
const PAD = 14;
const R_MIN = 2.5;
const R_MAX = 11;
const SPACING = 3.1; // Vogel-spiral spacing for projects that share a location (px in viewBox units)
const ENTRANCE_MS = 700; // last dot starts this long after the first; each fades over ~300 ms (CSS)

/** Five buckets for "Color by: technology". Hybrids are filed under their lead resource (Solar+Battery → Solar). */
export function techBucket(t: string): Tech {
  const s = t.toLowerCase();
  if (s.startsWith("solar")) return "solar";
  if (s === "battery" || s.includes("storage")) return "storage";
  if (s.includes("wind")) return "wind";
  if (s === "gas") return "gas";
  return "other";
}

// County-name key: "City Of Suffolk" → "suffolk" (VA independent cities), "Dewitt" = "De Witt", "St." = "Saint".
const norm = (s: string) =>
  s.toLowerCase().replace(/&/g, "and").replace(/^city of\s+/, "").replace(/\bsaint\b/g, "st").replace(/[.'’]/g, "")
    .replace(/\b(county|parish)\b/g, "").replace(/\s+/g, "");

const isBlank = (v: unknown) => v == null || ["", "nan", "none", "null"].includes(String(v).trim().toLowerCase());

/** Small stable hash, for per-location spiral rotation. */
function hash(s: string) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return (h >>> 0) / 4294967296;
}

type Geo = {
  states: Feature<Geometry, { name: string }>[];
  counties: Feature<Geometry, { name: string }>[];
};

let geoCache: Geo | null = null;
function loadGeo(): Geo {
  if (geoCache) return geoCache;
  const file = path.join(process.cwd(), "node_modules", "us-atlas", "counties-10m.json");
  const topo = JSON.parse(fs.readFileSync(file, "utf-8")) as Topology<{
    states: GeometryCollection<{ name: string }>;
    counties: GeometryCollection<{ name: string }>;
  }>;
  const states = (feature(topo, topo.objects.states) as FeatureCollection<Geometry, { name: string }>).features;
  const counties = (feature(topo, topo.objects.counties) as FeatureCollection<Geometry, { name: string }>).features;
  geoCache = { states, counties };
  return geoCache;
}

function reasonFor(tag: ProjectTag | undefined): { status: Status; reason: string | null } {
  // Same split as the Queue page: forecast (incl. those whose 2026 Q3 status is already known), queue closed, outside support.
  // The tooltip already names the status, so the reason line only says why.
  // Ticket 27: no status row means "status unknown" (neutral), never "queue closed".
  if (!tag) return { status: "unknown", reason: "Status unknown, so not forecast" };
  if (tag.tag === "closed_queue") return { status: "closed", reason: "Moved to Cycle 1, so not forecast" };
  if (tag.tag === "not_supported") {
    const first = (tag.reason ?? "").split(";")[0].trim();
    return { status: "outside", reason: first ? `${first}, so not forecast` : "Not forecast" };
  }
  if (tag.tag === "not_forecast") return { status: "outside", reason: tag.reason ?? "Not forecast" };
  return { status: "forecast", reason: null };
}

export function buildLandingMap(projects: ExistingProject[], tags: Record<string, ProjectTag>): LandingMap {
  const geo = loadGeo();
  const abbrOf = (f: Feature) => FIPS[String(f.id)] ?? "";
  const pjmFeatures = geo.states.filter((f) => PJM_STATES.includes(abbrOf(f)));
  const fc: FeatureCollection = { type: "FeatureCollection", features: pjmFeatures };

  // Lambert conformal conic centred on the footprint, fitted to the PJM states only.
  const [[lon0, lat0], [lon1, lat1]] = geoBounds(fc);
  const projection = geoConicConformal()
    .parallels([lat0 + (lat1 - lat0) / 6, lat1 - (lat1 - lat0) / 6])
    .rotate([-(lon0 + lon1) / 2, 0])
    .fitWidth(WIDTH - 2 * PAD, fc);
  const pathGen = geoPath(projection);
  const [[bx0, by0], [, by1]] = pathGen.bounds(fc);
  const [tx, ty] = projection.translate();
  projection.translate([tx - bx0 + PAD, ty - by0 + PAD]);
  const height = Math.ceil(by1 - by0 + 2 * PAD);

  // Neighbours: any other state whose projected box overlaps the frame (drawn faintly).
  const inFrame = (f: Feature) => {
    const [[x0, y0], [x1, y1]] = pathGen.bounds(f);
    return x1 > 0 && x0 < WIDTH && y1 > 0 && y0 < height;
  };

  // County centroids, keyed by state + normalised name. First match wins (e.g. VA's Richmond county vs city).
  const countyXY = new Map<string, [number, number]>();
  for (const c of geo.counties) {
    const st = FIPS[String(c.id).slice(0, 2)];
    if (!st || !PJM_STATES.includes(st)) continue;
    const key = `${st}|${norm(c.properties.name)}`;
    if (!countyXY.has(key)) countyXY.set(key, projection(geoCentroid(c)) as [number, number]);
  }
  const stateXY = new Map<string, [number, number]>();
  for (const f of pjmFeatures) stateXY.set(abbrOf(f), pathGen.centroid(f) as [number, number]);

  // Projects with no state: use the most common state among the other projects in the same zone.
  const zoneState = new Map<string, string>();
  {
    const tally = new Map<string, Map<string, number>>();
    for (const p of projects) {
      if (isBlank(p.state)) continue;
      const m = tally.get(p.zone) ?? new Map<string, number>();
      m.set(p.state, (m.get(p.state) ?? 0) + 1);
      tally.set(p.zone, m);
    }
    for (const [z, m] of tally) zoneState.set(z, [...m.entries()].sort((a, b) => b[1] - a[1])[0][0]);
  }

  const maxMw = Math.max(1, ...projects.map((p) => p.mw || 0));
  const radius = (mw: number) => Math.min(R_MAX, R_MIN + (R_MAX - R_MIN) * Math.sqrt(Math.max(0, mw) / maxMw));

  // Group by placement point; within a point, a Vogel spiral (largest first, at the centre) so stacked projects show.
  const placement = { county: 0, state: 0, zone: 0 };
  const groups = new Map<string, { xy: [number, number]; items: { p: ExistingProject; state: string; county: string | null }[] }>();
  for (const p of projects) {
    let state = isBlank(p.state) ? "" : p.state;
    let viaZone = false;
    if (!state) {
      state = zoneState.get(p.zone) ?? "";
      viaZone = true;
    }
    const county = isBlank(p.county) ? null : String(p.county);
    const cxy = county ? countyXY.get(`${state}|${norm(county)}`) : undefined;
    let key: string;
    let xy: [number, number] | undefined;
    if (cxy) {
      key = `c|${state}|${norm(county!)}`;
      xy = cxy;
      placement.county++;
    } else {
      key = `s|${state}`;
      xy = stateXY.get(state);
      if (viaZone) placement.zone++;
      else placement.state++;
    }
    if (!xy) {
      // Not expected (every project is in a PJM state); keep it on the map at the footprint centre rather than drop it.
      key = "s|?";
      xy = [WIDTH / 2, height / 2];
    }
    const g = groups.get(key) ?? { xy, items: [] };
    g.items.push({ p, state, county });
    groups.set(key, g);
  }

  const dots: MapDot[] = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (const [key, g] of groups) {
    const rot = hash(key) * Math.PI * 2;
    // State-level fallbacks spread a little wider so they read as "somewhere in the state", not one county.
    const spacing = key.startsWith("s|") ? SPACING * 1.6 : SPACING;
    g.items.sort((a, b) => b.p.mw - a.p.mw || a.p.queue_id.localeCompare(b.p.queue_id));
    g.items.forEach(({ p, state, county }, i) => {
      const rr = i === 0 ? 0 : spacing * Math.sqrt(i + 0.5);
      const a = rot + i * golden;
      const { status, reason } = reasonFor(tags[p.queue_id]);
      dots.push({
        id: p.queue_id,
        x: +(g.xy[0] + rr * Math.cos(a)).toFixed(1),
        y: +(g.xy[1] + rr * Math.sin(a)).toFixed(1),
        r: +radius(p.mw).toFixed(2),
        mw: p.mw,
        tech: p.technology,
        bucket: techBucket(p.technology),
        state,
        county,
        status,
        reason,
        delay: 0,
      });
    });
  }
  // Big dots first so small ones draw on top and stay hoverable; entrance delay runs west to east.
  dots.sort((a, b) => b.r - a.r || a.id.localeCompare(b.id));
  const xs = dots.map((d) => d.x);
  const xMin = Math.min(...xs);
  const xSpan = Math.max(1, Math.max(...xs) - xMin);
  for (const d of dots) d.delay = Math.round(((d.x - xMin) / xSpan) * ENTRANCE_MS);

  const perState = new Map<string, { n: number; mw: number }>();
  for (const d of dots) {
    const s = perState.get(d.state) ?? { n: 0, mw: 0 };
    s.n++;
    s.mw += d.mw;
    perState.set(d.state, s);
  }

  const states: MapState[] = geo.states
    .filter((f) => PJM_STATES.includes(abbrOf(f)) || inFrame(f))
    .map((f) => {
      const abbr = abbrOf(f);
      const pjm = PJM_STATES.includes(abbr);
      const [cx, cy] = pathGen.centroid(f);
      const s = perState.get(abbr);
      return { abbr, name: f.properties.name, d: pathGen(f) ?? "", pjm, n: s?.n ?? 0, gw: (s?.mw ?? 0) / 1000, cx, cy };
    })
    // neighbours first, PJM on top (so PJM outlines are not hidden under a neighbour's stroke)
    .sort((a, b) => Number(a.pjm) - Number(b.pjm));

  const status: Record<Status, number> = { forecast: 0, closed: 0, outside: 0, unknown: 0 };
  const tech: Record<Tech, number> = { solar: 0, storage: 0, wind: 0, gas: 0, other: 0 };
  for (const d of dots) {
    status[d.status]++;
    tech[d.bucket]++;
  }
  return { width: WIDTH, height, states, dots, counts: { status, tech }, placement };
}

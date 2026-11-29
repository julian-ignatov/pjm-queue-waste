"use client";

import { useEffect, useState } from "react";
import type { EngineMeta } from "./types";

// Engine metadata (model version, options, existing PJM records, simulation settings). Fetched once per browser
// session and shared by the Developer Tools pages, so moving between them does not refetch it.
let pending: Promise<{ meta: EngineMeta | null; error: string | null }> | null = null;

function loadMeta() {
  pending ??= fetch("/api/compare/meta")
    .then((r) => r.json())
    .then((d) => (d.ok ? { meta: d.result as EngineMeta, error: null } : { meta: null, error: String(d.error) }))
    .catch((e) => ({ meta: null, error: String(e) }))
    .then((res) => {
      if (res.error) pending = null; // allow a retry after a failure (e.g. engine service started later)
      return res;
    });
  return pending;
}

export function useEngineMeta() {
  const [state, setState] = useState<{ meta: EngineMeta | null; error: string | null }>({ meta: null, error: null });
  useEffect(() => {
    let live = true;
    loadMeta().then((s) => live && setState(s));
    return () => {
      live = false;
    };
  }, []);
  return state;
}

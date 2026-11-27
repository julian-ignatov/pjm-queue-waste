"use client";

// React access to the canonical project library (see projectLibrary.ts). Every Developer Tools page uses this
// hook, so a project saved, edited, duplicated or deleted on one page is what the others read. Other open tabs
// are kept in sync through the browser's `storage` event. Storage is written only on an explicit change.
import { useCallback, useEffect, useRef, useState } from "react";
import { loadLibrary, loadSelection, workspaceFromSearch, type Workspace } from "./projectLibrary";
import type { ProjectInput } from "./types";

export function useProjectLibrary() {
  const [ws, setWs] = useState<Workspace | null>(null);
  const [projects, setProjects] = useState<ProjectInput[]>([]);
  const [selection, setSelectionState] = useState<string[]>([]);
  const selRef = useRef<string[]>([]);
  useEffect(() => {
    selRef.current = selection;
  }, [selection]);

  useEffect(() => {
    const w = workspaceFromSearch(window.location.search);
    const load = () => {
      const lib = loadLibrary(localStorage, w);
      setProjects(lib);
      setSelectionState(loadSelection(localStorage, w, lib));
    };
    // eslint-disable-next-line react-hooks/set-state-in-effect -- one-time restore from localStorage after mount
    setWs(w);
    load();
    const onStorage = (e: StorageEvent) => {
      if (e.key === null || e.key === w.libraryKey || e.key === w.selectionKey) load();
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const writeSelection = useCallback((next: string[]) => {
    if (!ws) return;
    selRef.current = next;
    setSelectionState(next);
    localStorage.setItem(ws.selectionKey, JSON.stringify(next));
  }, [ws]);

  /** Replace the library; the Compare selection drops ids that no longer exist. */
  const saveProjects = useCallback((next: ProjectInput[], nextSelection?: string[]) => {
    if (!ws) return;
    setProjects(next);
    localStorage.setItem(ws.libraryKey, JSON.stringify(next));
    const ids = new Set(next.map((p) => p.id));
    const sel = nextSelection ?? selRef.current;
    const pruned = sel.filter((id) => ids.has(id));
    if (nextSelection || pruned.length !== selRef.current.length) writeSelection(pruned);
  }, [ws, writeSelection]);

  return { ready: ws !== null, workspace: ws, projects, selection, saveProjects, setSelection: writeSelection };
}

// Systematic path sample for the Milestone explorer (pure; no React).
// Paths are ordered by event quarter (paths without the milestone last); line i takes the path at rank
// floor((i + 0.5) / lines * n). Every drawn line is therefore an actual recorded event quarter from the full sample.

/** Systematic sample of event quarters at evenly spaced ranks of the full sample. */
export function sampleEvents(counts: number[], n: number, lines = 100): (number | null)[] {
  const out: (number | null)[] = [];
  for (let i = 0; i < lines; i++) {
    const rank = Math.floor(((i + 0.5) / lines) * n);       // 0-based rank among n paths sorted by event quarter
    let cum = 0;
    let q: number | null = null;
    for (let k = 0; k < counts.length; k++) {
      cum += counts[k];
      if (rank < cum) { q = k + 1; break; }
    }
    out.push(q);
  }
  return out;
}

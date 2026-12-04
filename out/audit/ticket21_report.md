# Ticket 21: UI fixes and project browser popup

Branch `demo-simplify`, committed locally, not pushed. No model, engine, API or financial-calculation code changed.

## Files changed

| File | Why |
|---|---|
| `web/src/app/projects/ProjectFinder.tsx` (new) | Shared finder for Project and Cost: search box (same matching as before, new short placeholder), "Browse projects" button and modal, example chips (ID and badge in one chip). `TagChip` and the tag labels moved here from `ProjectScreen.tsx`. |
| `web/src/app/projects/ProjectScreen.tsx` | Uses `ProjectFinder` in place of the old picker and the ambiguous example row (A1, A2, B1). |
| `web/src/app/waste-estimator/WasteEstimatorApp.tsx` | Uses `ProjectFinder` in the empty state and in the "Another PJM project" box, so Cost gets the same search, examples and Browse button (A1, A5, B1). |
| `web/src/app/waste-estimator/page.tsx` | Container `max-w-[1400px]` → `max-w-[1200px]`, the same as Queue and Project (A3). New subtitle "Value lost if this project comes online later than planned.", styled like the Project subtitle (A4, A6). The withdrawal-cost line is kept. |
| `web/src/app/compare/FinancialImpactPanel.tsx` | C2 label: "Expected PV loss if built", with a chip "19% of simulated futures reach COD within 40 quarters". A6: the COD-table note showed "(under 5% of all paths)", which contradicted the 19%; it now shows the exact share (see A6). Display only. |
| `out/audit/ticket21_report.md` | This report. |

Screenshots are in `out/audit/ticket21_screens/` and are not committed.

## Part A

- **A1:** The placeholder on both pages is now "Search by queue ID, zone, state or county", from the same component. Measured in Chrome: the text is 301 px and the input's inner width is 458 px at both 1280 and 1920, so it is not cut off.
- **A2:** Each example is one button chip: `AG2-411`, `AC2-186`, `AH2-010 · Queue closed`, `AC1-164 · Not supported`, `AC1-043 · Withdrawn by 2026 Q3`. Clicking a chip selects that project.
- **A3:** The title x position is now the same on all three screens: 232 px at 1280 and 464 px at 1920, with a width of 1,200 px at 1920. Measured with Playwright.
- **A4, A5:** Done (see the table above).

## Part B: browser modal

- **Columns shown:** Queue ID, Group / status, Technology, MW, State / county, Zone. All are sortable by clicking the header (▲/▼). Sources: the engine meta `existing_projects` (queue ID, technology, MW, state, county, zone) and the git-ignored `web/data/project_tags_v2dp.json` (group and status). If the tag file is missing, the Group column and filter are hidden.
- **Left out: Next decision point.** Neither the picker data nor the engine meta has it. It exists only in the per-project forecast response (`outcomes.next_dp`), which would mean one forecast call per row. I did not add it to the tag export.
- **Filters (dropdowns, one row):** Group, Technology, State, and Size (< 50, 50–200, 200+ MW). There is also a search box with the same matching as the main search, a Clear link and a result count.
- **Group definitions:** The four cycle groups count only projects the engine forecasts (tag `forecast`, `withdrawn_2026q3` or `in_service_2026q3`). Their counts match the Queue screen's group cards: TC1 84, TC2 non-RRI 201, TC2 RRI 23, Non-cycle IA holders 428. The status groups are Queue closed 509, Not supported 14 and Withdrawn by 2026 Q3 131. I added "In service by 2026 Q3" (18) so every tag can be filtered. A withdrawn TC2 project appears under both "TC2 non-RRI" and "Withdrawn by 2026 Q3", the same way the Queue screen counts it.
- **Behavior:** The modal is a native `<dialog>` opened with `showModal()`, so no new library. It opens centered over a dimmed backdrop and uses the existing theme tokens, so it follows light and dark mode. Esc, the ✕ button and a backdrop click all close it. Focus goes to the modal's search box on open and back to the Browse button on close. While it is open the page behind is set to `overflow: hidden` and the table scrolls inside the modal with a sticky header. Clicking a row (or its queue ID button) calls the same `onPick` as the search dropdown, then closes the modal.
- **B4:** The existing search dropdown is unchanged: the same matching (`matchProjects`, moved out unchanged), the same 2-character minimum and the same 10 results.

## Part C: cost label check

**C1 finding: (a), the mean is taken only over paths that reach COD within the horizon.**

`research/financial_layer/financial_impact/core.py`:

```python
128 def loss_distribution(cash_flow: float, rate: float, valuation_q: str, reference_q: str,
129                       histogram: list[dict], horizon_quarters: int, last_axis_quarter: str | None) -> dict:
130     """Conditional PV-loss distribution over paths that reach COD within the horizon."""
...
133     for h in histogram:
134         c = int(h.get("count", 0))
...
141         vals.append(loss)
142         wts.append(c)
143     n_cod = sum(wts)
...
149     mean = sum(v * w for v, w in zip(vals, wts)) / n_cod
```

The `histogram` is the simulation's `operation_timing.histogram` (`research/pjm_quarterly/engine/simulate.py:586-589`). It holds one count per quarter, and only for paths that reach COD in quarters 1..H: `"event_count": int(cod_hist.sum())`, `"count": int(cod_hist[k - 1])`. Paths without a COD are not in it. So `n_cod` is 1,911 for AG2-411, and the $7.00M is a weighted mean over those 1,911 paths. It is not an average over all 10,000 with the others counted as 0.

**C2 change (label only):** The headline label is now "Expected PV loss if built", with the chip "19% of simulated futures reach COD within 40 quarters". The share is `round(event_count / n_paths)` and the horizon is the run's `horizon_quarters`. The sub-text "Average over the 1,911 of 10,000 paths (19.1%) …" is unchanged. The old label and qualifier are still used when timing is not shown. The calculation is unchanged.

## Acceptance checks (Playwright, headless Chrome, against the running v2dp demo)

- **Project AG2-411:** Chance of signing an IA is 1y 0% · 2y 65% · 3y 65%. Next decision point: TC2 DP3, 2027 Q1, withdrawal 32%. Unchanged.
- **Cost AG2-411** ($40/MWh own price, CF 22%, margin 60%, rate 8%, reference 2027Q1, default run with 10,000 paths, 40 quarters, seed 12345): Expected PV loss if built is **$7.00M**, "Average over the **1,911 of 10,000** paths (19.1%)". Unchanged.
- **Picking from the modal vs typing:** For AG2-411, AH2-010, AC1-164 and AC1-043, the full `<main>` text after picking from the modal is identical to the text after typing the ID in the search, on both Project and Cost. The URL `?queue_id=` is the same.
- **Modal:** Focus moves into the modal on open. Esc, ✕ and a backdrop click each close it, and focus then returns to "Browse projects". The page behind does not scroll while it is open. Sorting by MW descending puts AG2-072 (700 MW) first among TC2 non-RRI.
- **Page errors:** none.
- **`npm run test:compare`:** pass (8 / 10 / 9 / 7).
- **`tsc --noEmit`:** 0 errors, and `eslint` is clean on the changed folders.
- The Queue page is not touched.

## A6: other visible issues

Fixed (small, display only):

- **Cost subtitle:** it was `text-lg` in the foreground color, unlike Project's muted subtitle. It now uses the same muted style.
- **Cost COD-table note:** it said "Share of valued paths is among the 1,911 paths that reach COD by 2035 Q4 (under 5% of all paths)". "Under 5%" is the Simulation V1 coarse operation band, which is read at the 12-quarter point. It contradicted the 19.1% (1,911 / 10,000) shown in the headline and the timing card. The note now shows the exact share, "(19.1% of all paths)", which is the same number as the headline. It falls back to the band only when the exact count is unavailable.

Not fixed (listed only):

- **Project card styles differ between pages.** The Project page card has the ID at 3xl with a fact grid. The Cost page card has the ID at lg with a tech icon and a one-line description. Making them match is a redesign, not a spacing fix.
- **Quarter formats are mixed on the same screen.** "2025Q4" appears in the Project outlook subtitle, "State as of 2025Q4" and the Cost reference-COD input, while "2025 Q4" is used elsewhere. Changing it touches several strings shared with the legacy screens.
- **"Beyond validated horizon" wraps onto two lines** under the 2- and 3-year labels on Project. It is readable, but the label column is narrow. This lives in the shared `OutcomeBars` component, which Queue also uses, so I left it to avoid changing Queue.
- **Next.js dev badge.** The "N" badge in the bottom-left corner is shown in dev mode (`next dev`) and overlaps the sidebar on short windows. It goes away in a production build. If it should be hidden during the demo, that is a separate `devIndicators: false` change in `next.config.ts`.
- **Light/dark depends on the OS setting** (`prefers-color-scheme`), so the screenshots are light. I checked the modal in dark mode too (`modal_dark_1280_withdrawn.png`).

## Screenshots (`out/audit/ticket21_screens/`, not committed)

- `1280_project_empty.png`, `1920_project_empty.png`: Project empty state
- `1280_cost_empty.png`, `1920_cost_empty.png`: Cost empty state
- `1280_queue.png`, `1920_queue.png`: Queue, for the alignment check
- `modal_unfiltered.png`: modal, all 1,259 projects
- `modal_tc2_nonrri.png`: modal filtered to TC2 non-RRI (201)
- `modal_dark_1280_withdrawn.png`: modal in dark mode, filtered to Withdrawn by 2026 Q3 (131)
- `project_AG2-411.png`, `cost_AG2-411.png`: AG2-411 on Project and Cost

## Notes

- An engine and `next dev` were already running on :8765 and :3000 when I started, so `scripts/demo_v2dp.sh` stopped with "something is already listening". I checked that the running site serves `pjm_beta_v2dp` (`/api/compare/meta`) and tested against it. I did not stop or restart those processes.
- No per-project data was added to any committed file.

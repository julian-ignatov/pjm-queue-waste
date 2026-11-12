# National Interconnection Queue Research — Deliverables

**What Moved the U.S. Interconnection Queue?** · Prepared for Amplytico · Research draft, 22 September 2026

Technology composition of new U.S. transmission interconnection requests, 2019–2025.
Primary data: LBNL / Interconnection.fyi *Queued Up* file through year-end 2025 (19,794 requests). Cost expectations: NREL ATB vintages 2019–2025.

## Read in this order

| # | File | What it is |
|---|---|---|
| 1 | [`What_Moved_the_US_Interconnection_Queue.md`](What_Moved_the_US_Interconnection_Queue.md) | The research report. Twelve sections, executive summary first. |
| 2 | [`Findings_Register.md`](Findings_Register.md) | 21 findings, each with evidence class, exhibit, limitations and confidence. |
| 3 | [`Limitations_and_Outstanding_Data.md`](Limitations_and_Outstanding_Data.md) | 20 open issues ranked by capacity to reverse a finding, with what would resolve each. |
| 4 | [`Technical_Appendix.md`](Technical_Appendix.md) | Grains, join keys, classification, ATB alignment, validation, reproduction steps. |

## Supporting material

| Path | Contents |
|---|---|
| `figures/` | 14 publication-quality exhibits (PNG, 200 dpi) |
| `exhibits/` | 20 machine-readable tables (CSV) underlying every figure |
| `../analysis/` | Audit scripts `A01`–`A19`, exhibit scripts `B00`–`B06` |
| `../analysis/output/` | Raw execution logs for every audit step, plus the corrected LBNL re-import |

## The three headline results

1. **Monthly and annual request counts are governed by administrative filing windows, not demand.** Four of nine markets closed their general application window during 2023–2025 and had not reopened by the data cutoff. ERCOT is the only market with no window at all.
2. **The composition shift is real anyway.** It appears in ERCOT, and standalone storage gained share in all nine markets while solar lost share in eight. Gas is 13% of 2025 requests but 29% of 2025 requested capacity, with median unit size up from 99 MW to 408 MW.
3. **Published cost expectations do not explain it.** The ATB panel cannot identify a cost response in a national panel, and gas — the largest capacity movement — moves the wrong way against its own expected capital cost.

## Two things found in the supplied package

- `national_research/LBNL_raw.rds` imported `mw_2` and `mw_3` as **logical** columns, losing 258,292 MW of reported hybrid component capacity. The source workbook is intact; this study re-imports it correctly. No authoritative dataset was modified.
- **PJM records dated 2025 are not new 2025 applications.** All 388 carry legacy AG2/AH1 queue identifiers and Transition Cycle 2 cluster labels.

## Verification performed

- 19,794 requests reconcile **exactly** with LBNL's published annual totals in all seven years.
- Requested capacity as `mw_1 + mw_2 + mw_3` matches LBNL's published GW to within 0.08 GW per year.
- The ATB panel was independently re-extracted from the seven raw NREL files: **47 of 47** overlapping values match; zero disagreements.
- Every claimed application-window closure was checked against primary ISO/RTO or FERC documentation.

## Scope limits

A request is not a project. Of 2019–2022 requests, 24.3% of gas requests are operational against 4.4% of solar and 2.5% of battery. No causal claim, no forecast, and no regression appears anywhere in this work — see Technical Appendix A.7.2 for why.

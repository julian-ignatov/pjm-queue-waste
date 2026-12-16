# Data attribution

The MIT License in `LICENSE` covers the code only. Each data source below keeps its own license. `data/MANIFEST.csv` lists every data file with its source, license and SHA-256.

| Source | Files | License and terms |
|---|---|---|
| Lawrence Berkeley National Laboratory and GridTracker, *Queued Up: 2026 Edition* (data through 2025), and the earlier editions with data through 2020, 2021, 2022, 2023 and 2024. https://emp.lbl.gov/queues | `data/raw/lbnl/` and every file derived from it (panels, model artifacts, forecasts) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribution: "Interconnection queue data: Lawrence Berkeley National Laboratory and GridTracker, Queued Up: 2026 Edition (CC BY 4.0), modified with IA dates recovered from FERC filings." |
| FERC eLibrary, https://elibrary.ferc.gov | `data/pjm_ia_patch.csv`: IA execution dates collected by hand from public filings (docket and accession number per row); `out/dp/ticket13d_gia_pdf_dates.csv`: agreement dates read from FERC/PJM filings | Public records |
| PJM Interconnection, Serial and Cycle Service Request Status exports. https://www.pjm.com/planning/service-requests | `data/pjm_live/` and the known-status files derived from it | PJM Interconnection's data, included as retrieved in November 2026 |
| U.S. Energy Information Administration (EIA), Forms 860 and 923 | Not included in the repository; used by financial-layer research scripts if downloaded (`data/README.md`) | Public domain |

# Repo cleanup inventory (Ticket 28)

Every file tracked on `main` before the cleanup (after merging `ticket27-deployable`), in one of four classes:

- **KEEP-CORE**: used by the demo, the engine, the model build or their tests.
- **KEEP-RESEARCH**: produces a number, table or figure we report.
- **DELETE**: removed in this cleanup. Everything deleted stays in git history.
- **UNSURE**: kept, with the open question.

"Before" is `main` at `f0ab3d2` (Ticket 27). Web files were classified by an import graph from the live entry points (`layout.tsx`, `/`, `/queue`, `/projects`, `/cost`, the four
`/api/compare/*` routes they call, and the unit tests). Python and data files were checked with `git grep` for imports and
readers before deletion.

| Class | Files |
|---|---|
| KEEP-CORE | 130 |
| KEEP-RESEARCH | 638 |
| DELETE | 46 |
| UNSURE | 2 |
| **Total** | **816** |

## Top-level folders

| Folder | Holds | Class |
|---|---|---|
| `data/` | Data the site and model build read (aggregates, IA patch) | KEEP-CORE / KEEP-RESEARCH |
| `docs/` | Methodology, model decisions, validation, this inventory | KEEP-RESEARCH |
| `model/` | `pjmq` production pipeline (panel, fits, v2 model) | KEEP-CORE |
| `out/` | DP schedule work (Tickets 13a-13h), v2dp build inputs, Ticket 11 inventory, demo walkthrough | KEEP-CORE / KEEP-RESEARCH |
| `research/` | Engine (`pjm_quarterly/engine`), Cost calculation (`financial_layer/financial_impact`) and the research behind the report | KEEP-CORE / KEEP-RESEARCH |
| `scripts/` | Demo launcher | KEEP-CORE |
| `tools/` | Windows v2dp environment setup | KEEP-CORE |
| `web/` | Next.js site (Queue / Project / Cost) | KEEP-CORE |

## UNSURE

Kept; needs a decision.

| Path | Why |
|---|---|
| `data/estimator_lookup.json` | no longer read by anything; still written by model/run.py (pjmq.export_sim) |
| `data/forecast.json` | no longer read by anything; still written by model/run.py (pjmq.export_sim) |
| `research/financial_layer/gas_cashflow/`, `gas_dispatch/`, `gas_spread/` | Gas valuation research. Kept as KEEP-RESEARCH (reported in the `GAS_*.md` notes), but the demo no longer uses it (gas shows "not available") |
| `web/src/app/compare/projectLibrary.ts`, `useProjectLibrary.ts`, `demoProjects.ts` | Still wired into the Cost screen (`?project=` saved projects, `?demo=` workspace), but the My Projects page that created saved projects is gone |
| `web/src/app/compare/` (folder name) | Holds only shared modules for the live screens now (no page). Renaming it touches every import and the test script, so it was left |
| `tools/v2dp_env/installed-v2dp.lock.txt` | A `pip freeze` record of a past install. It still lists scikit-learn, which was removed from `model/requirements.txt` as unused |

## Edits to kept files

- **Web:** `layout.tsx` (no legacy banner), `Sidebar.tsx` (no legacy nav), `next.config.ts` (redirects only for the old Cost URLs `/waste` and `/waste-estimator`), `lib/data.ts` (only `getRealizedWaste`), `lib/pjmEngine.ts` (only the `meta`, `forecast` and `simulate` actions), `projects/page.tsx` and `ProjectScreen.tsx` (comments). 25 exports that nothing used were removed from `src/app/compare/` (gas option lists, old Compare sentence helpers and badges, `codStats`, `pctText`, `bandText`).
- **Python:** `model/requirements.txt` drops scikit-learn (never imported). `engine/v2_tests.py` V10 now requests v2 explicitly and checks the API default against `api.MODEL_VERSION` (it failed on `main` since Ticket 26 made v2dp the default).
- **Scripts and config:** `scripts/demo_v2dp.sh` no longer unsets `AMPLYTICO_LOCAL_RESEARCH` (nothing reads it since Ticket 27). `.gitignore` regrouped and two redundant rules dropped; the ignored and tracked sets are unchanged.
- **Docs:** root `README.md` rewritten for the three-screen tool; `data/README.md`, `research/README.md` and the engine README updated for the removed pages and files; one-line `README.md` added to `docs/`, `out/`, `scripts/`, `tools/` and `web/`.
- **Kept on purpose:** `pjm_beta_v1` and the `PJM_ENGINE_MODEL` switch. The engine suites `engine.fast_tests`, `engine.tests` and `engine.sim_tests` test v1, and `engine.v2_tests` V9 checks v1/v2 separation.

## Every tracked file

Folders kept whole (`research/ercot/`, `research/national/`) are one row each; every other file has its own row.

| Path | Class | Reason |
|---|---|---|
| `.env.example` | KEEP-CORE | template for PJM_API_KEY (lmp_ingest); .env itself is git-ignored |
| `.gitignore` | KEEP-CORE | ignore rules |
| `README.md` | KEEP-CORE | repo entry point |
| `data/README.md` | KEEP-CORE | what each data file is and its terms |
| `data/drivers.json` | KEEP-RESEARCH | withdrawal-equation odds ratios written by model/run.py with realized_waste.json (model/README) |
| `data/estimator_lookup.json` | UNSURE | no longer read by anything; still written by model/run.py (pjmq.export_sim) |
| `data/estimator_track.json` | KEEP-RESEARCH | per-track IA odds and Manual 14H deposits; read by pjm_quarterly/24_ticket12_present_view.py |
| `data/forecast.json` | UNSURE | no longer read by anything; still written by model/run.py (pjmq.export_sim) |
| `data/outlook_example.json` | DELETE | hand-fixed example for the removed Project Outlook page; nothing reads it |
| `data/pjm_ia_patch.csv` | KEEP-CORE | PJM IA date repair (FERC eLibrary); input to the panel build |
| `data/realized_waste.json` | KEEP-CORE | landing page (withdrawn vs built); written by model/run.py |
| `docs/methodology.md` | KEEP-RESEARCH | methodology, model decisions and validation write-ups |
| `docs/model_decisions.md` | KEEP-RESEARCH | methodology, model decisions and validation write-ups |
| `docs/model_validation.md` | KEEP-RESEARCH | methodology, model decisions and validation write-ups |
| `model/README.md` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/__init__.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/build_panel.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/common.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/export.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/export_sim.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/features.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/final_model.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/fitting.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/lbnl.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/model.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/model_v2.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/parity.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/paths.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/qid_map.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/pjmq/simulate.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/requirements.txt` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `model/run.py` | KEEP-CORE | production pipeline pjmq: panel build, fits, v2 model; imported by the engine |
| `out/audit/demo_walkthrough.md` | KEEP-CORE | every number on the three demo screens, with its source |
| `out/audit/ticket20_report.md` | DELETE | UI ticket change log; superseded by demo_walkthrough.md and git history |
| `out/audit/ticket21_report.md` | DELETE | UI ticket change log; superseded by demo_walkthrough.md and git history |
| `out/dp/dp_production.json` | KEEP-CORE | v2dp artifact build input (engine/v2dp.py) |
| `out/dp/dp_schedule.json` | KEEP-CORE | v2dp artifact build input (engine/v2dp.py) |
| `out/dp/population.json` | KEEP-CORE | v2dp artifact build input (engine/v2dp.py) |
| `out/dp/ticket13a.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13b.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13c.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13d.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13d_gia_pdfs.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13f.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13g.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13h.py` | KEEP-RESEARCH | decision-point (DP schedule) work, Tickets 13a-13h |
| `out/dp/ticket13h_dp_warnings.json` | KEEP-CORE | v2dp artifact build input (engine/v2dp.py) |
| `out/inventory/ticket11_inventory.py` | KEEP-RESEARCH | Ticket 11 queue inventory |
| `research/README.md` | KEEP-CORE | research index |
| `research/anchor_by_cohort.py` | DELETE | superseded re-anchoring experiment; no reported result |
| `research/archive/pjm_quarterly_exploration/a1.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/a2.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/a3.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/a4.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/a5.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/a6.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/a7.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/b3_dynamic.py` | KEEP-RESEARCH | incremental delay (G9 evidence; docs/model_decisions.md cites this folder) |
| `research/archive/pjm_quarterly_exploration/b3_out.txt` | KEEP-RESEARCH | recorded output of b3_dynamic.py (G9 evidence) |
| `research/archive/pjm_quarterly_exploration/b4_decomp.py` | KEEP-RESEARCH | cohort delay decomposition (delay research, G9) |
| `research/archive/pjm_quarterly_exploration/c2_product.py` | KEEP-RESEARCH | delay definitions for representative projects (delay research, G9) |
| `research/archive/pjm_quarterly_exploration/c4.py` | KEEP-RESEARCH | processing-delay band and P(IA) ratio across data variants (delay research, G9) |
| `research/archive/pjm_quarterly_exploration/c5.py` | KEEP-RESEARCH | delay sensitivity to queue position (delay research, G9) |
| `research/archive/pjm_quarterly_exploration/i1.py` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/archive/pjm_quarterly_exploration/static_beta_dashboard.html` | DELETE | early anchor/regime exploration (a1-a7), scratch i1.py and the static dashboard prototype; not current methodology, nothing cites them |
| `research/base_rate_backtest.py` | KEEP-RESEARCH | G7 withdrawal base-rate backtest (product rule in model_decisions.md) |
| `research/export_estimator_track.py` | KEEP-RESEARCH | builds data/estimator_track.json |
| `research/export_queue_overview_v2dp.py` | KEEP-CORE | builds web/data/queue_overview_v2dp.json (Queue screen) |
| `research/financial_layer/01_build_eia_panel.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/02_zone_assignment.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/03_pilot_match.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/04_energy_revenue_prototype.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/05_regression_readiness.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/06_eia_pjm_match.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/07_estimation_samples.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/08_solar_s1.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/BUILD_01_REPORT.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/FEASIBILITY_STUDY.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/FINANCIAL_IMPACT_PROTOTYPE.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/FINANCIAL_MODEL_FEASIBILITY.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/GAS_CASHFLOW_MODEL.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/GAS_DISPATCH_VALIDATION.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/GAS_SPREAD_PHASE1.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/GAS_VALUATION_PHASE3_5.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/SOLAR_S1_VALIDATION.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/financial_impact/__init__.py` | KEEP-CORE | Cost screen calculation (/api/compare/financial) |
| `research/financial_layer/financial_impact/__main__.py` | KEEP-CORE | Cost screen calculation (/api/compare/financial) |
| `research/financial_layer/financial_impact/core.py` | KEEP-CORE | Cost screen calculation (/api/compare/financial) |
| `research/financial_layer/financial_impact/price.py` | KEEP-CORE | Cost screen calculation (/api/compare/financial) |
| `research/financial_layer/gas_cashflow/__init__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/__main__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/adapter.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/capacity.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/cashflow.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/energy.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/reference/assumptions_v1.json` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/reference/cpi_u_annual_v1.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/reference/dispatch_spec_v1.json` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/spec.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/valuation.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_cashflow/valuation_example.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/__init__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/__main__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/acquire.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/campd.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/config.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/model.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/qa.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/reference/pilot_plants_v1.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/report.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_dispatch/select.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/__init__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/__main__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/acquire.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/config.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/mapping.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/prices.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/reference/gas_zone_map_v1.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/spread.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/summary.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/gas_spread/validate.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/README.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/__init__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/__main__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/auth.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/client.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/config.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/discovery.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/errors.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/locations.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/panel.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/pipeline.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/reference/pnode_lookup_v1.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/requirements.txt` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/schema.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/storage.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/tests/conftest.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/tests/test_client.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/tests/test_panel.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/tests/test_validation_pipeline.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/lmp_ingest/validate.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/model_specs/financial_model_specs_v1.json` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/outputs/.gitignore` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/README.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/__init__.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/build_lookup.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/prices.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/reference/pricing_zones_v1.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/reference/queue_zone_crosswalk_v1.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/tests/test_pricing.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/pjm_pricing/zonal_benchmark.py` | KEEP-RESEARCH | PJM zonal price benchmark (kept by instruction) |
| `research/financial_layer/reference/SOURCES.md` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/reference/pjm_accreditation_solar_wind.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/reference/pjm_bra_prices.csv` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/tests/test_07_estimation_samples.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/tests/test_08_solar_s1.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/tests/test_financial_impact.py` | KEEP-CORE | tests for the Cost screen calculation |
| `research/financial_layer/tests/test_gas_cashflow.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/tests/test_gas_dispatch.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/tests/test_gas_spread.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/financial_layer/tests/test_gas_valuation.py` | KEEP-RESEARCH | financial layer research: EIA panels, LMP ingest, pricing zones, gas valuation, and their tests |
| `research/ia_by_track.py` | KEEP-RESEARCH | PJM IA by process track (serial / TC1 / TC2), basis of the TC terms |
| `research/ia_track_calibration.py` | KEEP-RESEARCH | per-track IA calibration |
| `research/outputs/anchor_by_cohort.txt` | DELETE | output of the deleted anchor_by_cohort.py |
| `research/outputs/base_rate_backtest.txt` | KEEP-RESEARCH | recorded result of base_rate_backtest.py |
| `research/outputs/export_estimator_track.txt` | KEEP-RESEARCH | log of export_estimator_track.py |
| `research/outputs/ia_by_track.txt` | KEEP-RESEARCH | recorded result of ia_by_track.py |
| `research/outputs/ia_track_calibration.txt` | KEEP-RESEARCH | recorded result of ia_track_calibration.py |
| `research/outputs/waste_components_check.txt` | KEEP-RESEARCH | recorded result of waste_components_check.py |
| `research/pjm_quarterly/00_build_cache.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/01_data_variants.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/02_driver_regime_model.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/03_quarterly_precision.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/04_validation_snapshots.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/05_validation_eval.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/06_validation_environments.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/07_g4_position_stability.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/07_waste_scorecard.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/07b_g6_training_window.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/07c_g6_backtest.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/08_g7_withdrawal.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/09_g8_recalibration.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/10_peer_benchmarks.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/11_region_field_coverage.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/12_waste_scorecard_ticket2.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/13_waste_scorecard_ticket3.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/14_waste_scorecard_ticket4.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/15_waste_scorecard_ticket5.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/16_waste_scorecard_ticket6.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/17_pjm_live_extend.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/18_waste_scorecard_ticket6c.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/19_waste_scorecard_ticket6d.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/20_ticket7_port_check.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/21_ticket7_report.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/22_ticket7b_checks.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/23_ticket7b_report.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/24_ticket12_present_view.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/_paths.py` | KEEP-RESEARCH | quarterly research: data variants, validation, G4-G8, scorecards Tickets 1-7b, live-export extension |
| `research/pjm_quarterly/beta_generator.py` | KEEP-RESEARCH | source of record for the PJM deadline history the engine registry mirrors |
| `research/pjm_quarterly/engine/README.md` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/__init__.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/api.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/artifact.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/common.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/compare_bench.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/export.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/fast_tests.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/fastpath.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/forecast.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/profile.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/registry.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/representative.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/requirements.txt` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/service.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/sim_bench.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/sim_replay.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/sim_tests.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/simulate.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/support.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/tests.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/v2_tests.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/engine/v2dp.py` | KEEP-CORE | forecasting engine, service, v2dp layer, test suites and benchmarks |
| `research/pjm_quarterly/outputs/a7_out.txt` | DELETE | output of the deleted archive a-series scripts |
| `research/pjm_quarterly/outputs/b2_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/c1_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/c2_out.txt` | KEEP-RESEARCH | recorded output of archive/c2_product.py (delay definitions) |
| `research/pjm_quarterly/outputs/engine/.gitignore` | KEEP-CORE | keeps engine artifacts and exports out of git |
| `research/pjm_quarterly/outputs/examples_out.txt` | DELETE | output of the deleted run_examples.py |
| `research/pjm_quarterly/outputs/g4_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/g7_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/g8_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/pjm_live_extend.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/q2_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/q3_out.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_baseline.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_baseline.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_baseline.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket2.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket2.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket2.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket3.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket3.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket3.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket4.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket4.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket4.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket5.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket5.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket5.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6c.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6c.png` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6c.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6d.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/scorecard_ticket6d.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/ticket7_port_check.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/ticket7_report.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/ticket7b_checks.json` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/ticket7b_checks.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/ticket7b_report.txt` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/outputs/warnings_v2.csv` | KEEP-RESEARCH | recorded results the docs cite (validation, G4/G7/G8, scorecards Tickets 1-7b) |
| `research/pjm_quarterly/run_examples.py` | DELETE | scratch driver for beta_generator.py examples |
| `research/waste_components_check.py` | KEEP-RESEARCH | waste-component checks |
| `scripts/demo_v2dp.sh` | KEEP-CORE | demo launcher |
| `tools/v2dp_env/FILES_FROM_JULIAN.md` | KEEP-CORE | Windows setup and check for the v2dp inference environment |
| `tools/v2dp_env/check_env.py` | KEEP-CORE | Windows setup and check for the v2dp inference environment |
| `tools/v2dp_env/installed-v2dp.lock.txt` | KEEP-CORE | Windows setup and check for the v2dp inference environment |
| `tools/v2dp_env/requirements-v2dp.txt` | KEEP-CORE | Windows setup and check for the v2dp inference environment |
| `tools/v2dp_env/setup.ps1` | KEEP-CORE | Windows setup and check for the v2dp inference environment |
| `web/.gitignore` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `web/AGENTS.md` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `web/data/queue_overview_v2dp.json` | KEEP-CORE | Queue screen data (aggregates) |
| `web/eslint.config.mjs` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `web/next.config.ts` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `web/package-lock.json` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `web/package.json` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `web/src/app/api/compare/financial/route.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/api/compare/forecast/route.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/api/compare/meta/route.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/api/compare/outcomes/route.ts` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/api/compare/route.ts` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/api/compare/simulate/route.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/CompareApp.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/compare/CompareOverview.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/FinancialCharts.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/FinancialImpactPanel.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/MilestoneExplorer.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/NativeOutcomes.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/compare/OperationDistribution.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/ProjectForm.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/compare/ProjectSummary.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/Results.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/compare/SimulationPanel.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/UnvaluedPaths.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/compare/WorkflowSteps.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/demoProjects.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/financialModel.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/format.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/modelDisplay.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/compare/pathSample.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/pricingZones.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/projectLibrary.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/projectModel.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/simulationCache.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/tests/financialModel.test.ts` | KEEP-CORE | unit tests (npm run test:compare) |
| `web/src/app/compare/tests/modelDisplay.test.ts` | KEEP-CORE | unit tests (npm run test:compare) |
| `web/src/app/compare/tests/pathSample.test.ts` | KEEP-CORE | unit tests (npm run test:compare) |
| `web/src/app/compare/tests/projectLibrary.test.ts` | KEEP-CORE | unit tests (npm run test:compare) |
| `web/src/app/compare/tests/projectModel.test.ts` | KEEP-CORE | unit tests (npm run test:compare) |
| `web/src/app/compare/tests/simulationCache.test.ts` | KEEP-CORE | unit tests (npm run test:compare) |
| `web/src/app/compare/types.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/useEngineMeta.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/compare/useProjectLibrary.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/cost/page.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/drivers/DriversTable.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/drivers/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/estimator/EstimatorForm.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/estimator/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/favicon.ico` | KEEP-CORE | site icon (Next.js convention) |
| `web/src/app/forecast/ForecastView.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/forecast/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/globals.css` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/history/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/layout.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/methodology/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/page.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/projects/ProjectFinder.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/projects/ProjectForecast.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/projects/ProjectScreen.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/projects/ProjectsApp.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/projects/example/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/app/projects/page.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/queue/page.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/app/waste-estimator/WasteEstimatorApp.tsx` | KEEP-CORE | Cost screen app; moved to web/src/app/cost/CostApp.tsx (export renamed CostApp) |
| `web/src/app/waste-estimator/page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/ArrowRight.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/BreakdownTable.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/Category.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/HeaderIllustration.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/InlineScript.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/LegacyBanner.tsx` | DELETE | banner for the removed legacy pages; removed from layout.tsx |
| `web/src/components/Page.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/Sidebar.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/ThemeToggle.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/TileIllustrations.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/WithdrawnChart.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/landing/CountUp.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/landing/LandingMap.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/landing/WithdrawnBars.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/outcomes/OutcomeBars.tsx` | KEEP-CORE | used by a live screen or API route |
| `web/src/components/outlook/EnvironmentPanel.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/outlook/FinancialPanel.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/outlook/ForecastPanel.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/outlook/Panel.tsx` | DELETE | hidden/redirected page or a component only it used (not reachable from /, /queue, /projects, /cost or the APIs they call) |
| `web/src/components/theme.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/lib/data.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/lib/financialImpact.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/lib/landingMap.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/lib/pjmEngine.ts` | KEEP-CORE | used by a live screen or API route |
| `web/src/lib/queueOverview.ts` | KEEP-CORE | used by a live screen or API route |
| `web/tsconfig.json` | KEEP-CORE | Next.js config, lockfile, lint and TS config |
| `research/ercot/` (366 files) | KEEP-RESEARCH | ERCOT Stage 1 / 2.5 / Confounding Variables study (R) and its reports; kept whole |
| `research/national/` (86 files) | KEEP-RESEARCH | national descriptive study (R) and its reports; kept whole |

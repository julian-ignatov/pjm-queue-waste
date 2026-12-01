# lmp_ingest: PJM Day-Ahead hourly LMP ingestion and validation

**Research only, for the financial layer.**
- It is independent of the queue-forecasting engine. It does not import or write to `research/pjm_quarterly/engine`, `model/pjmq`, the `/compare` page or any existing financial-layer dataset.
- PJM Data Miner terms bar republication by non-members, so no extract is ever committed or published. Every output lives under `data/raw/pjm_lmp/`, which the repo's `data/raw/` rule git-ignores.

Feed: `GET https://api.pjm.com/api/v1/da_hrl_lmps`, the PJM Data Miner 2 API.

## Setup

```powershell
py -m pip install -r research/financial_layer/lmp_ingest/requirements.txt
Copy-Item .env.example .env      # then edit .env and set PJM_API_KEY (or set the env var instead)
```

Key handling:
- **Where the key is read from:** the `PJM_API_KEY` environment variable first, then `<repo>/.env`. `.env*` is git-ignored, and `.env.example` is the only exception.
- **Where it is sent:** only in the `Ocp-Apim-Subscription-Key` header.
- **Where it never appears:** logs, manifests, debug dumps, exception text and `repr`. Persisted request metadata holds query parameters only, and a logging filter redacts the value if it ever reaches a log message.
- **If it is missing:** the run exits with a clear error (exit code 2). A successful test in the PJM portal does not configure the key on this machine.

## Commands (run from `research/financial_layer/`)

| Command | What it does |
|---|---|
| `py -m lmp_ingest check-key` | Confirms a key is configured. The value is never shown |
| `py -m lmp_ingest smoke` | Fetches pnode 1 (PJM-RTO) for Eastern days 2026-11-19..20 and validates the rows. If a git-ignored `<PJM_LMP_DIR>/reference/smoke_reference.json` holds a known hour (e.g. from a manual portal check; PJM prices are never committed), it must match exactly. Nothing is published |
| `py -m lmp_ingest smoke --pnode 51301 --from 2026-11-20 --to 2026-11-20` | Second location (PSEG zone) |
| `py -m lmp_ingest pull --pnodes 1,51301 --from 2026-10-01 --to 2026-10-31` | Incremental validated pull |
| `py -m lmp_ingest plan --pnodes 51301 --from 2013-01-01 --to 2025-12-31 --archive-type ZONE` | Offline request plan and time estimate |
| `py -m lmp_ingest pull --zones --from 2013-01-01 --to 2025-12-31` | Full zonal history: every `type=ZONE` aggregate in the lookup (21 zones, PJM-RTO, MID-ATL/APS), one archive request per month. A zone is requested only from its first day (EKPC from 2013-06-01, OVEC from 2018-11-30). Re-running the same command resumes |
| `py -m lmp_ingest annual` | Offline. Annual and monthly zonal summaries written to `derived/lmp_da_zone_{year,month}_2013_2025.{parquet,csv}` |
| `py -m lmp_ingest audit` | Offline. Final audit: coverage by zone and month, gap classification, integrity checks and checksums against manifests. Writes `derived/audit_2013_2025.json` |
| `py -m lmp_ingest discover-archive --date 2023-06-14` | About 13 small probes of archive behaviour. Writes a report to `discovery/` |
| `py -m lmp_ingest verify-locations` | Checks `reference/pnode_lookup_v1.csv` against the live `pnode` feed |
| `py -m pytest research/financial_layer/lmp_ingest/tests -q` | Mocked tests (no network) |

Flags and tunables:
- `--debug-dump` saves raw responses with no headers and no key.
- `--accept-revisions` lets a PJM revision supersede validated data. The old file is copied to `_superseded/`, never deleted.
- `--refresh` re-fetches units that are already complete.
- Tunables are environment variables listed in `config.py`, for example `PJM_MIN_INTERVAL_S`, `PJM_ROW_COUNT` and `PJM_IDENTITY_TOL`.

## How a pull works

1. **Units.** A pull is split into units of (pnode set, the Eastern operating days inside one calendar month). The days are converted to an explicit **UTC** hour range: UTC is the canonical key, and EPT repeats an hour in November.
2. **Request patterns.** Each unit becomes one or more requests (`pipeline.plan_requests`):
   - **Standard data** (within PJM's rolling 731-day window): `pnode_id=a;b`, `datetime_beginning_utc=…to…`, `sort=datetime_beginning_ept&order=asc`. Per the live feed metadata, only `datetime_beginning_ept`, `pnode_id` and `zone` are sortable; the UTC field can be filtered but not sorted.
   - **Archived data** (older than 731 days): PJM rejects `pnode_id`, `sort` and `order`, and a range must stay inside one UTC calendar year (API Guide §V, rev. 2026-02-10). The request is therefore `type=<ZONE|HUB|…>` plus a UTC range split at year boundaries, and only the requested pnodes are kept locally. This is a by-type pull (about 23 zone aggregates), **never an all-locations pull**.
   - A request never spans the archive cutoff.
3. **Pagination.** Pages use `rowCount` (max 50,000), `startRow` and `links`. The client computes each offset itself and cross-checks it against the `next` link. It fails on:
   - a `totalRows` value that changes mid-pull;
   - a repeated page;
   - an offset that disagrees with the `next` link;
   - a page larger than `rowCount`;
   - a final row count that differs from `totalRows`.
4. **Retries and throttling.**
   - 429, 5xx, timeouts and connection errors are retried with exponential backoff (base 5 s, capped at 120 s), honouring `Retry-After`.
   - 401/403 raise `AuthError` immediately, and other 4xx raise `RequestError` carrying PJM's sanitized message.
   - The throttle spaces every request, retries included, by 12.5 s. PJM's non-member limit is 6 per minute, but a live run at 10.5 s spacing still drew one 429. Members are allowed 600 per minute.
5. **Raw.** Rows are stored exactly as received, all columns as strings.
6. **Staging.** Rows are typed, then deduplicated deterministically:
   - exact duplicate rows are dropped;
   - per (pnode_id, ts_utc) the row with `row_is_current` is kept, falling back to the highest `version_nbr`.
7. **Validation** (`validate.py`) runs **per pnode**. A pnode with any failed `error` check goes to `quarantine/` with its diagnostics and is never published, while the unit's other pnodes still publish (status `partially_validated`). Hourly coverage is expected from each pnode's first day in the lookup.
8. **Publish.** Data goes to `validated/da_hrl_lmps/year=YYYY/month=MM/pnode_<id>.parquet`, where year and month are the **Eastern** operating month, the same calendar as EIA-923. Merges are revision-safe:
   - `created`, `unchanged` or `extended`: new hours only, with an identical overlap;
   - `revised`: only with `--accept-revisions`;
   - otherwise `revision_blocked`, and nothing is written.
9. **Manifest.** Every unit writes `manifests/da_hrl_lmps/<pull_id>.json`, pass or fail. It records:
   - the feed, endpoint and every request's parameters;
   - the date range, pnode IDs and retrieval time;
   - rows reported and received, pages and dedup counts;
   - validation status with every check;
   - the `version_nbr` range and pnode attributes;
   - SHA-256 of the raw, staging and validated files, plus a content hash;
   - `credentials_stored: false`.
10. **Resume.** Re-running the same command skips units whose validated files already have full DST-aware hourly coverage.

## Validated schema (`validated/…/pnode_<id>.parquet`)

| Column | Type | Notes |
|---|---|---|
| `ts_utc` | timestamp[UTC] | **Canonical hour-beginning key** (with `pnode_id`) |
| `ts_ept` | timestamp (naive) | Eastern wall clock parsed from the published EPT. Ambiguous for the repeated November hour, so never a key |
| `ept_date`, `year`, `month` | date, int16, int8 | Eastern operating day, year and month (partition keys) |
| `datetime_beginning_utc`, `datetime_beginning_ept` | string | As published |
| `pnode_id` | Int64 | Identifies the location. Names and `zone` are descriptive only |
| `pnode_name`, `type`, `zone` | string | `zone = PSEG` does **not** mean the PSEG zonal aggregate (thousands of buses carry it) |
| `system_energy_price_da`, `total_lmp_da`, `congestion_price_da`, `marginal_loss_price_da` | Float64 | $/MWh. Negative values are legitimate and kept |
| `row_is_current` | boolean | |
| `version_nbr` | Int32 | |
| `voltage`, `equipment` | string | Carried when returned (null for aggregates) |

## Validation checks

| Check | Severity |
|---|---|
| Schema columns and types | error |
| UTC key present | error |
| EPT == UTC→America/New_York | error |
| Timestamps on the hour | error |
| At most one current row per key | error |
| Unique after dedup | error |
| Returned pnode_ids == requested | error |
| Stable name, type and zone per pnode | error |
| Hourly coverage per Eastern day (23/24/25 by the DST calendar, never forced to 24) | error |
| No rows outside the requested window | error |
| No null LMP components | error |
| **LMP identity** `\|total − (system + congestion + loss)\| ≤ 0.01 $/MWh` | error |
| Every key has a current row | warn |
| Negative prices counted | info |
| Optional reference record | error |

Why the identity tolerance is 0.01 $/MWh: PJM rounds each component to 6 decimals, so honest rounding leaves at most about 2e-6. The portal reference record has a residual of 1e-6. One cent is a loose ceiling that still catches any real component error.

## Locations (`reference/pnode_lookup_v1.csv`)

The table has 35 rows: PJM-RTO, MID-ATL/APS, the 21 transmission-zone aggregates and 12 hubs.
- **Where the IDs come from:** official PJM sources only. These are the LMP Aggregate and Hub Definitions xlsx files ("Updated for September 16, 2026") and the Data Miner 2 `pnode` feed, viewed 2026-11-24. No ID was inferred from a name.
- **Classes:** `location_class` separates system, regional and zonal aggregates, hubs and buses.
- **Zone codes:** `zone_code` uses the same codes as `../02_zone_assignment.py` and the LBNL queue zones.
- **Priority:** zones with ≥ 20 solar or ≥ 5 wind plants in the EIA panel are priority 1.
- **Caveats:**
  - Pnodes 1 and 3 are confirmed only by the pnode feed. Live history shows them continuous since 2004-05-01 and 2004-12-01; the 2017-09 rows are metadata re-issues.
  - EKPC and OVEC aggregates did not exist before 6/1/2013 and 11/30/2018.
  - `da_feed_type_observed` (ZONE or HUB, observed live) is the `type` value the archive pattern filters on. Run zones and hubs as separate pulls (`--archive-type ZONE` or `HUB`).

## Downstream: prepared for, not built

The annual price panel will be built *from validated files only*:
- `lmp_hourly`: the validated rows, priority-1 zones plus PJM-RTO and the Western Hub.
- `lmp_zone_month` and `lmp_zone_year`: simple hourly means per Eastern month and calendar year, which matches EIA-860/923 reporting years. Each carries `hours_observed` and `hours_expected`, so partial periods are visible.
- Technology-captured prices: generation-weighted price = Σ gen·LMP / Σ gen. This needs hourly or monthly generation shapes. EIA-923 gives months, and for many solar plants before 2023 those months are EIA-imputed (see `../BUILD_01_REPORT.md` §7). Captured prices therefore need an explicit shape assumption and must be labelled as estimates.

Two rules for that panel:
- **An annual average LMP is not a plant's realized revenue.** It ignores generation timing, curtailment, nodal basis to the plant's bus, bilateral contracts and hedges, and RT deviations. Any downstream column must say "estimated" and state its price basis.
- Revenue regressions and margins are out of scope here.

## Live verification (2026-11-26)

| Test | Result |
|---|---|
| Smoke, pnode 1, Eastern days 11/19–11/20 | 48 rows, all 16 checks passed. The portal reference record matches exactly (0.0 difference on all four prices) |
| Second location, PSEG 51301, rowCount=10 | 24 rows over 3 pages (startRow 1/11/21). `next` links agreed with the computed offsets |
| Multi-node filter `pnode_id=1;51301` | 48 rows, both nodes, validated and published |
| Response | `items`, `totalRows`, `links`, `searchSpecification`. 14 fields: the 12 expected plus `voltage` and `equipment` (null for aggregates) |
| `type` for aggregates | PJM-RTO, MID-ATL/APS and all zones report `type = ZONE` (and `zone` null); hubs report `HUB` |
| Archive (2023-06-14) | Same endpoint. Confirmed live: `pnode_id` is rejected (with UTC or EPT dates), `sort`/`order` are rejected, a range across a calendar year is rejected. `type=ZONE` works: 552 rows = 23 aggregates × 24 h, all IDs matching the lookup. `type=HUB` gives 288 rows (12 hubs). A full ZONE month = 16,560 rows, so 1 request |
| Archive through the pipeline | One 2023 day for 4 zones: validated and published, with 456 other-zone rows filtered locally |
| `verify-locations` | All 35 lookup rows match the live pnode feed on name and subtype. PJM-RTO has been pnode 1 since 2004-05-01 |
| Rate limit | One 429 at 10.5 s spacing; the backoff recovered it. The default is now 12.5 s |
| Key hygiene | The key was searched for in every written file (raw, staging, manifests, debug dumps): 0 occurrences |

Full-history estimate for 2013–2025, from live `totalRows`:
- **ZONE type** (21 zones plus PJM-RTO and MID-ATL/APS): about 168 requests, about 35 min at 12.5 s, about 2.6 M rows, ≤ 120 MB of Parquet.
- **HUB type:** about the same request count.
- **All locations** (not done, and not needed): about 323 k rows per day, about 1.5 bn rows, about 30,700 requests (≈ 4.4 days at the non-member limit) and ≤ 70 GB.

## Historical dataset 2013–2025 (built 2026-11-26)

| Item | Value |
|---|---|
| Command | `py -m lmp_ingest pull --zones --from 2013-01-01 --to 2025-12-31`, then `annual` and `audit` |
| Locations | 23 aggregates reported by PJM as `type = ZONE`: 21 transmission zones, PJM-RTO and MID-ATL/APS. No hubs or buses |
| Validated hourly rows | 2,565,433 in 3,512 monthly partitions (`validated/da_hrl_lmps/year=*/month=*/pnode_*.parquet`, 192 MB) |
| API requests | 172 across all 2013–2025 manifests, including the pilot and re-runs. 0 retries, 0 HTTP 429 |
| Audit (`derived/audit_2013_2025.json`) | **Passed.** 0 coverage gaps, 0 integrity issues, 0 checksum mismatches. Max LMP-identity residual 1e-6 $/MWh. Every DST day has 23 or 25 hours (13 of each) |
| Legitimate coverage limits | EKPC starts 2013-06-01. OVEC's pnode is effective 2018-11-30, but its first DA price is 2018-12-01 (verified live) |
| Annual panel | `derived/lmp_da_zone_year_2013_2025.{parquet,csv}`: 299 rows = 23 pnodes × 13 years. 292 `complete`, 2 `complete_since_location_began`, 5 `location_not_in_existence` (OVEC 2013–2017) |
| Monthly panel | `derived/lmp_da_zone_month_2013_2025.{parquet,csv}`, for EIA-923 monthly alignment |

Columns in the annual panel:
- Identity: `pnode_id`, `pnode_name`, `zone_code`, `location_class` and `year` (the Eastern calendar year).
- Price statistics: `avg_lmp`, `median_lmp`, `std_lmp`, `min_lmp` and `max_lmp`, plus averages of the system-energy, congestion and loss components.
- Negative prices: `negative_hours` and `negative_share`.
- Coverage: `observed_hours`, `expected_hours`, `coverage_ratio`, `coverage_status`, `location_first_day` and `validation_status`.
- `price_basis` is stated on every row. These are market price statistics, **not plant realized revenue**.

Issues found and fixed during the run:
- **Archive cutoff.** It is Eastern midnight, not UTC midnight. One November 2024 request was rejected as spanning the boundary; the cutoff was corrected and the month re-run.
- **OVEC November 2018.** The quarantine was legitimate: there are no prices before 2018-12-01.
- **Blank text.** PJM publishes `""` and null inconsistently for `zone`, and the two are now treated as equivalent.
- **Audit checksum order.** The audit now orders manifests by retrieval time, so an older manifest can no longer override the checksum of a later extended file.

## Not covered or known limits
- PJM documents the archive cutoff (731 days, on UTC dates) without the exact boundary hour. A request that lands right on the boundary may be rejected as spanning. It is reported as `fetch_failed`, never hidden.
- The guide is inconsistent about the maximum date range (365 or 366 days) and about whether `row_is_current=all` is accepted. The pipeline avoids both: its ranges are at most one month, and it does not filter on `row_is_current`.

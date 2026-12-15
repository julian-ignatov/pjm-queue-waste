# pjm_beta engine (research only, not production)

The canonical PJM project-profile forecasting engine for `pjm_beta_v1`. It reuses the production `model/pjmq` fitting and simulator code unchanged. Fitting happens once, in `artifact.py`. `forecast_project()` only reads the frozen artifact.

Run everything from `research/pjm_quarterly`:

```
py -m engine.artifact        # snapshot + artifact (needs outputs/variants10.pkl, cache.pkl)
py -m engine.export          # active-queue export (JSONL + CSV + manifest)
py -m engine.tests           # parity / reproducibility tests A-H
py -m engine.representative  # representative 11-project set + mixed comparison
py -m engine.service         # persistent localhost engine service for the site (port 8765)
py -m engine.sim_tests       # Simulation V1 validation suite (T, A-J)
py -m engine.sim_replay      # Simulation V1 historical replay at validation origins
py -m engine.sim_bench       # Simulation V1 benchmarks
py -m engine.fast_tests      # fast deterministic path == reference path, bit for bit (R1-R6)
py -m engine.compare_bench   # Compare latency, reference vs fast
```

Artifacts, data snapshots and exports go to `outputs/engine/`. That folder has its own `.gitignore` because its contents are project-level LBNL derivatives. Never commit them.

| Module | Role |
|---|---|
| `common.py` | Paths, quarter helpers, canonical JSON (`dumps`), hashing |
| `profile.py` | `ProjectProfile` (profile_v1), `from_user_form`, `from_lbnl_record`, `derive_state` |
| `support.py` | Support thresholds and classification |
| `registry.py` | Deadline registry `pjm_deadlines_v1`, four-state deadline exposure |
| `artifact.py` | Builds and loads `pjm_beta_v1` (6 fits, shifts, `ref_pos_v1`, peers, thresholds, registry, config, manifest) |
| `forecast.py` | `forecast_project`, `forecast_projects`, `flat_row`, `compare`, `transition_probabilities` |
| `export.py` | `forecast_active_queue` |
| `tests.py`, `representative.py` | Checks and examples |
| `fastpath.py` | Fast deterministic path: NumPy design rows, linear predictor reused across environments, same arithmetic |
| `simulate.py` | Simulation V1: seeded Monte Carlo paths over `transition_probabilities`, parity-gated |
| `api.py` | JSON handlers shared by the service and the stdin/stdout CLI |
| `service.py` | Persistent localhost HTTP service (stdlib), loads the artifact once |
| `sim_tests.py`, `sim_replay.py`, `sim_bench.py` | Simulation validation, historical replay, benchmarks |

## pjm_beta_v2 (Ticket 7)

`pjm_beta_v2` is the final waste-estimator model (`model/pjmq/model_v2.py`): v1 production features plus TC1/TC2 group terms, wave-quarter dummies (fit only) and a storage x entry-2016+ term, trained 2005Q1-2025Q4 without cohort collapse; post-IA withdrawal replaced by observed 2021+ signer hazards. v1 is unchanged and still selectable.

```
py -m engine.artifact --v2   # builds outputs/engine/artifacts/pjm_beta_v2 (needs outputs/warnings_v2.csv from 20_ticket7_port_check.py)
py -m engine.v2_tests        # V1-V10: tables == production, hazards, identity, parity gate at 40 quarters, path consistency, API
```

- Central IA-date variant `base_observed`; the other five variants are a sensitivity band only.
- One scenario, `pjm.v2.default`; horizon up to 40 quarters. v1 scenarios are rejected for v2 and vice versa.
- Every request may pass `model_version`; the API/service default is `pjm_beta_v2dp` since Ticket 26 (`PJM_ENGINE_MODEL=pjm_beta_v2` or `pjm_beta_v1` switches it). The service loads v1, v2 and, when it is the default, v2dp.
- Action `outcomes` (`POST /outcomes`; the site no longer calls it): per quarter cumulative IA, withdraw before IA, withdraw after IA, COD and still waiting; per-output basis, validated horizon, warnings from `warnings_v2.csv`; and the simulated path table (exit type, exit quarter, IA quarter, count). `path_detail: "full"` returns per-path arrays.
- v2 forecast records are `forecast_v2` (forecast_v1 fields plus `outcomes`); v2 simulations add `outcomes` and `path_table`.

## Environment and local artifacts (required)

Install the pinned environment the validation suites passed in: `research/pjm_quarterly/engine/requirements.txt` (Python 3.13.7, pandas 3.0.5, statsmodels 0.15.0, numpy 2.3.4). `model/requirements.txt` pins older versions and is left unchanged; results are confirmed only for the engine pin.

The engine never ships with data. Everything it reads is generated locally from the LBNL workbook and is git-ignored, because it contains project-level LBNL derivatives:

| Step (run from `research/pjm_quarterly`, with `LBNL_XLSX` pointing at `LBNL_Ix_Queue_Data_File_thru2025.xlsx`) | Produces (git-ignored) |
|---|---|
| `py 00_build_cache.py` | `outputs/cache.pkl` (panel, projects, production fit) |
| `py 01_data_variants.py` (slow) | `outputs/variants10.pkl` (IA-date variants) |
| `py -m engine.artifact` | `outputs/engine/artifacts/pjm_beta_v1/` and `outputs/engine/data/` (records snapshot) |
| `py -m engine.export` (optional) | `outputs/engine/exports/` |

The artifact manifest records SHA-256 hashes of both source pickles, so a rebuilt artifact can be checked against the validated one.

## Deployment: the engine is local-only

The site's Project and Cost screens (and the Queue screen's project status) need two things a hosted deployment does not have:

1. **A local Python process.** The web routes call the persistent engine service (`py research/pjm_quarterly/engine/service.py`, `127.0.0.1:8765`), or fall back to spawning `py -m engine.api`. Both need Python with the pinned packages on the same machine as the Next.js server.
2. **Locally generated, git-ignored artifacts** (`outputs/cache.pkl`, `outputs/variants10.pkl`, `outputs/engine/…`). They are LBNL derivatives and are never committed.

The current Vercel deployment cannot provide either dependency automatically. On Vercel the pages load, but `/api/compare/*` return "The forecasting engine is not available". Hosting the engine would need a separately deployed engine service, reachable through `PJM_ENGINE_URL` and holding artifacts whose licence allows it. That is a separate decision.



```python
from engine.profile import from_user_form, from_lbnl_record
from engine.forecast import forecast_projects
out = forecast_projects([profile_1, profile_2, ...], model_version="pjm_beta_v1", forecast_origin="2025Q4")
out["projects"]    # list of forecast_v1 records (full detail)
out["comparison"]  # flat rows: only safe fields + comparison_status
out["pairwise"]    # p_ia_3y pairwise status: A_HIGHER | B_HIGHER | NOT_DISTINGUISHABLE | DIFFERENT_BASIS | NOT_COMPARABLE
```

- Bands that overlap give `NOT_DISTINGUISHABLE` and are never ranked.
- Records on different bases (forecast, scenario_outlook, historical_analog) give `DIFFERENT_BASIS`.
- Never shown: withdrawal, queue position, policy or ERCOT coefficients, NPV, delay loss, 5-year outputs.

## Web adapter (Comparison UI)

`engine/service.py` is a persistent localhost-only HTTP service (standard library, single-threaded). It loads `pjm_beta_v1` and the records snapshot once at startup and keeps them in memory. `web/src/lib/pjmEngine.ts` calls it at `http://127.0.0.1:8765` (override with `PJM_ENGINE_URL` or `PJM_ENGINE_PORT`). If the service is not running, the adapter falls back to spawning `py -m engine.api` for each request and logs a warning. Set `PJM_ENGINE_FALLBACK=off` to get an error instead.

```
py research/pjm_quarterly/engine/service.py      # from the repo root; warm-up takes about 11 s
```

| Service | Site route | Request | Response |
|---|---|---|---|
| `GET /meta` | `GET /api/compare/meta` | — | metadata, form options, existing projects, simulation options |
| `POST /compare` | `POST /api/compare` | `{profiles: [...]}` (2–5) | `forecast_projects()` output plus `a_index`/`b_index` |
| `POST /forecast` | — | `{profile: {...}}` | `forecast_project()` output |
| `POST /simulate` | `POST /api/compare/simulate` | `{profiles, scenario, seed, n_paths, horizon_quarters}` (1–5) | `simulate_projects()` output |
| `GET /health` | — | — | model version, uptime |

- Profile items look like `{label, source: "user", form: {...}}` or `{label, source: "existing", project_id}`.
- Errors come back as `{ok: false, error, index}`, where `index` is the offending profile or null.
- Existing records are scored as of `data_asof` (2025Q4). User-defined in-queue profiles get `state_as_of = data_asof`.
- There is no run cache. Every request recomputes its batch with the fast path, which takes tens of milliseconds and reproduces the original values exactly (see below).

## Fast deterministic path (`engine/fastpath.py`)

The production simulator rebuilt the pandas design matrix 252 times per comparison: 6 variants × 3 environments × 2 stages × 7 age bins, about 55 ms each, whatever the number of projects. The linear predictor does not depend on the environment. The fast path builds each design with NumPy from per-fit templates (column order, levels, collapse maps, scaler and coefficient arrays). It computes the linear predictor once per (variant, stage, age bin) and reuses it for all three environments.

**Exactness.** BLAS results depend on matrix shape and memory layout, so the fast path keeps the original calls exactly: one Fortran-ordered (n × 22) design per age bin, rows in batch order, the same coefficient array. The probability-mass recursion is `pjmq.simulate.simulate` restricted to `p_ia` and `p_cod`, using the production `_probs` and `_age_forward`.

`engine.fast_tests` checks the fast path against the reference bit for bit: design matrices, transition probabilities, every cumulative array, raw full-precision JSON for every case class, a 5-project comparison and the full 1,259-record active queue.

Set `PJM_ENGINE_REFERENCE=1` to force the original path. The production `pjmq` code is unchanged.

## Simulation V1 (`engine/simulate.py`)

This is a stochastic path layer over the same quarterly transition model. It is not a second probability model. The deterministic engine remains the source of truth.

```python
from engine.simulate import simulate_projects
out = simulate_projects(profiles, scenario="pjm.long_run@v1", n_paths=10_000, horizon_quarters=12, seed=12345)
```

**Model inputs**
- One-quarter probabilities come only from `forecast.transition_probabilities`.
- They use the central variant (`base_lag`), the scenario's environment shift and `ref_pos_v1`.
- One table per project, covering stage × age 1..21. Ages from 21 up share one state, as in production.
- Coefficients are fixed, so the simulation covers process uncertainty only. The six IA-date variants stay the deterministic data-sensitivity band.

**Scenarios**
- `pjm.long_run@v1` (default), `pjm.recent_processing@v1` and `pjm.baseline_2015_19@v1`.
- No other scenarios exist.
- The horizon is at most 12 quarters.

**Path state**
- Stage: studies, IA, operation, or withdrawn. Withdrawn is internal only.
- Stage age and quarters in studies.
- Milestones are stored only as `ia_q` and `cod_q` (`int8`, -1 means not reached). No per-quarter history is kept.
- Studies → operation directly is a fitted competing risk. That path records operation and no IA, matching the deterministic `p_ia`.

**Gating** (inherited from `forecast._plan` / `_assemble`)
- In-queue supported projects get `forecast_paths`.
- `UNPROCESSED_COHORT` projects get `scenario_paths`.
- Pre-queue projects get `historical_analog_paths`. Operation is internal only for them.
- `OUT_OF_SUPPORT` and `signed_undated` projects are not simulated.
- IA-stage projects get operation outputs only.
- Timing display gates use the deterministic values: P(IA) ≥ 5% for IA timing, P(operation) ≥ 10% for operation timing.

**Seeds**
- `root = SHA256("amplytico/pjm-sim/v1" | manifest_sha | scenario_id | horizon | seed)`.
- Each project gets its own stream from `SHA256(root | "project" | profile_hash | variant | environment | origin)`. The first 16 bytes key `numpy.random.Philox`.
- Uniforms are `(random_raw >> 11) * 2**-53`, laid out path-major. A run with fewer paths is a prefix of a run with more paths.
- `profile_hash` covers every profile field except the label.

**Validation, applied to every run**
- Probability parity: P(IA) and P(operation) at 1, 2 and 3 years must be within 4 Monte Carlo SE of the deterministic chain.
- Timing parity: the conditional timing CDF must be within the DKW bound at α = 1e-4.
- State invariants.
- If any check fails, the whole run is `withheld` and no distributions are returned.

**Never output:** withdrawal, P(unresolved), 5-year results, numeric operation probabilities (coarse bands only), or a ranking.

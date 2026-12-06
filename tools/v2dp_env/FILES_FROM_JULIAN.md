# Files needed from Julian to run pjm_beta_v2dp locally (inference only)

Nothing here is rebuilt, refit or changed: the engine loads these files as they are and verifies the SHA-256 of
every artifact file against its manifest.

**How to send:** please zip the folders (binary, keeping the folder structure). Don't paste or email them as text,
and don't pass them through git: any line-ending change breaks the hash check. They are project-level LBNL
derivatives, so the folders are git-ignored and must never be committed.

## Required at runtime

1. **The V2DP model:** `research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2dp/`, the whole folder
   (16 files; its `manifest.json` "files" list is authoritative):
   `manifest.json`, `config.json`, `ref_pos_v1.json`, `environment_shifts.json`, `support_thresholds.json`,
   `deadline_registry.json`, `c_hazards.json`, `warnings.json`, `fits_base_observed.pkl`,
   `peers_base_observed_studies.csv`, `peers_base_observed_ia.csv`, `dp_production.json`, `dp_schedule.json`,
   `population.json`, `project_status.csv`, `dp_extras.json`

2. **The V2DP data snapshot:** `research/pjm_quarterly/outputs/engine/data/pjm_v2q_tc1patch_thru2025_v2/`:
   `records.csv`, `manifest.json`.
   This holds the 2025Q4 queue records; the actual queue positions come from `project_status.csv` in the artifact.

3. **The V2 model:** `research/pjm_quarterly/outputs/engine/artifacts/pjm_beta_v2/`, the whole folder (26 files):
   `manifest.json`, `config.json`, `ref_pos_v1.json`, `environment_shifts.json`, `support_thresholds.json`,
   `deadline_registry.json`, `c_hazards.json`, `warnings.json`,
   `fits_{base_lag,base_observed,base_mid,redated_observed,redated_lag,redated_mid}.pkl` (6), and
   `peers_{same 6 variants}_{studies,ia}.csv` (12).
   This is needed because `engine/service.py` preloads every model in `api.MODELS`: with
   `PJM_ENGINE_MODEL=pjm_beta_v2dp` that list is v1, v2 and v2dp. V2DP itself does not read the V2 artifact.

## Requested, for an exact environment match

4. **`pip freeze` from his `model/.venv`.** The repository pins only python 3.9.6, pandas, numpy, statsmodels and
   scipy (`PINNED_V2` in `engine/artifact.py`), plus `model/requirements.txt`. Indirect dependencies (patsy,
   python-dateutil, pytz, tzdata, six, ...) were resolved fresh here; see `installed-v2dp.lock.txt`.
5. **His OS and CPU** (the `model/.venv/bin` paths suggest macOS). Floating-point results can differ slightly
   between BLAS builds (Apple Accelerate vs OpenBLAS on Windows), so bit-identical outputs across machines are not
   guaranteed.
6. **The commit the artifacts were built from** (it is recorded in each manifest's `code_commit`).
   `check_env.py` compares the recorded code hashes with this checkout.

## Not needed (training and build inputs only)

- `out/dp/panel_pjm_v2q.parquet`, `out/dp/projects_pjm_v2q.pkl`: used only to fit the model and to build `records.csv`
- `out/dp/ticket13g_tc1_ia_patch.csv`, `out/dp/ticket13h_ia_undated_patch.csv`: already applied in `records.csv`
- `out/dp/ticket13h_project_status.csv`: copied into the artifact as `project_status.csv`
- `out/dp/ticket13h_dp_warnings.json`, `dp_production.json`, `dp_schedule.json`, `population.json`: already in the
  repository and copied into the artifact
- `research/pjm_quarterly/outputs/variants10.pkl`, `cache.pkl`, `ticket7b_checks.json`, `warnings_v2.csv`, and the
  LBNL workbook: V2 build inputs
- The V2 data snapshot: V2 uses `pjm_lbnl_thru2025_v1`, which is already here, and only when V2 is selected explicitly

## After receiving them

1. Unzip into the paths above.
2. Run `.venv-v2dp\Scripts\python tools\v2dp_env\check_env.py`. It checks the pins, file presence and hashes, and the
   snapshot hash, and reports code drift.
3. Start the `pjm-engine-v2dp` launch config (the engine service on the 3.9.6 venv, port 8765), then
   `web-research-v2dp`. The financial layer stays on the default Python 3.13. Start the engine service first:
   without it, the web app falls back to `py` (3.13), which is the wrong environment for V2DP.

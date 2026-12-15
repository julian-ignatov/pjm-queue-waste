# scripts

| Script | What it does |
|---|---|
| `setup.sh` | One-time setup after a clone: `.venv` from `requirements-lock.txt`, `variants10.pkl` from its `.xz`, `npm ci`, artifact check |
| `run_demo.sh` | Engine + site on the committed artifacts (`ENGINE_PORT`, `WEB_PORT`); `demo_v2dp.sh` is an alias |
| `run_tests.sh` | Every check: web lint / build / types / tests, financial tests, four engine suites, reference checks, data manifest |
| `reproduce.sh` | Full rebuild from the raw data, compared with the commit, then every check (about 25 min) |
| `check_reference.py` | Reference numbers (population, headline, DP shares, parity, Cost cases) vs `docs/reference_outputs.json` |
| `compare_rebuild.py` | Used by `reproduce.sh`: rebuilt files vs the committed ones |
| `data_manifest.py` | Writes or checks `data/MANIFEST.csv` |

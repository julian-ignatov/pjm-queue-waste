"""Write the JSON files the dashboard reads to ../data/.

Stub: every export raises NotImplementedError, so running this cannot overwrite
the placeholder JSON until the real pipeline output is wired in.
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def export_realized_waste() -> dict:
    """Return the contents of realized_waste.json."""
    # TODO: compute from the PJM panel.
    raise NotImplementedError


def export_estimator_lookup() -> dict:
    """Return the contents of estimator_lookup.json."""
    # TODO: compute from the stage model, one row per tech/mw_bin/stage/age_bin.
    raise NotImplementedError


def export_forecast() -> dict:
    """Return the contents of forecast.json."""
    # TODO: compute from the stage model.
    raise NotImplementedError


def export_drivers() -> dict:
    """Return the contents of drivers.json."""
    # TODO: compute from the stage model coefficients.
    raise NotImplementedError


def main() -> None:
    # Build everything first so a failure can't leave a partial set of files.
    payloads = {
        "realized_waste.json": export_realized_waste(),
        "estimator_lookup.json": export_estimator_lookup(),
        "forecast.json": export_forecast(),
        "drivers.json": export_drivers(),
    }
    DATA_DIR.mkdir(exist_ok=True)
    for name, payload in payloads.items():
        (DATA_DIR / name).write_text(json.dumps(payload, indent=2) + "\n")


if __name__ == "__main__":
    main()

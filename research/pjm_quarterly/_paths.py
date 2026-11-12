"""Shared paths for the PJM quarterly research scripts.

Importing this module puts the production model package (model/pjmq) on sys.path,
so research scripts reuse the production fitting and simulation code unchanged.

Inputs:
  LBNL_XLSX   path to the LBNL "Queued Up" workbook (not in Git; see data/README.md).
              Default: data/raw/LBNL_Ix_Queue_Data_File_thru2025.xlsx
Outputs:
  research/pjm_quarterly/outputs/   caches (*.pkl, git-ignored) and text summaries
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL_DIR = ROOT / "model"
OUT = HERE / "outputs"
OUT.mkdir(exist_ok=True)

if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))


def lbnl_xlsx() -> Path:
    p = Path(os.environ.get("LBNL_XLSX", ROOT / "data" / "raw" / "LBNL_Ix_Queue_Data_File_thru2025.xlsx"))
    if not p.exists():
        raise FileNotFoundError(f"LBNL workbook not found at {p}. Download it (see data/README.md) and set LBNL_XLSX.")
    return p

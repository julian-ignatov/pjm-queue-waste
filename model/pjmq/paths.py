"""File paths for the pipeline. The LBNL xlsx path comes from run.py --xlsx."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data"
PJM_IA_PATCH = DATA / "pjm_ia_patch.csv"
LBNL_XLSX = DATA / "raw" / "lbnl" / "LBNL_Ix_Queue_Data_File_thru2025.xlsx"

LBNL_SHEET = "03. Complete Queue Data"

OUT = ROOT / "model" / "out"
PANEL_PJM = OUT / "panel_pjm.parquet"
PROJECTS_PJM = OUT / "projects_pjm.parquet"
FINAL_FIT = OUT / "final_model.pkl"
RUN_REPORT = OUT / "run_report.txt"

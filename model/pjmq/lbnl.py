"""Shared loader for the LBNL "Queued Up" interconnection queue file."""

import pandas as pd

from pjmq import paths


def load_lbnl(path, sheet=paths.LBNL_SHEET):
    # Row 0 of the sheet is a "RETURN TO CONTENTS" link; row 1 is the header.
    return pd.read_excel(path, sheet_name=sheet, header=1)

"""Shared pieces of the quarterly stage models.

Two models, one per state at quarter start (each has its own clock):
  studies rows: stay / withdraw / IA / COD
  IA rows:      stay / withdraw / COD
Train on calendar quarters 2005Q1-2020Q4, test on 2021Q1-2025Q4.
"""

from pjmq.features import collapse_target, make_X


TRAIN = ("2005Q1", "2020Q4")

TEST = ("2021Q1", "2025Q4")

MAX_ABS_COEF = 10

STAGES = {
    "studies": {"codes": [0, 1, 2, 3], "names": ["stay", "withdraw", "ia", "cod"]},
    "ia": {"codes": [0, 1, 3], "names": ["stay", "withdraw", "cod"]},
}

def stage_rows(panel, stage, period):
    lo, hi = period
    m = (panel["stage"] == stage) & (panel["cal_q"] >= lo) & (panel["cal_q"] <= hi)
    return panel[m]



def design(rows, collapse=None):
    return make_X(rows, collapse)


def outcome_index(rows, stage):
    """y as 0..K-1 in the order of STAGES[stage]['names']."""
    codes = STAGES[stage]["codes"]
    return rows["outcome"].map({c: i for i, c in enumerate(codes)}).astype(int)


def _add_collapse(collapse, column):
    group, level, into = collapse_target(column, collapse)
    m = collapse.setdefault(group, {})
    for k, v in m.items():          # keep chains flat: x -> level becomes x -> into
        if v == level:
            m[k] = into
    m[level] = into
    return f"{group} '{level}' -> '{into}'"

"""CAGR computation with turnaround and edge-case flags.

CAGR = ((end / start) ** (1 / n) - 1) * 100.

Edge cases produce a ``None`` value plus a flag so downstream code can explain
why a growth rate is unavailable (see the CAGR edge-case table in the spec).
"""

from __future__ import annotations

import math

import pandas as pd

# Flag constants.
OK = ""
TURNAROUND = "TURNAROUND"            # base < 0, end > 0
DECLINE_TO_LOSS = "DECLINE_TO_LOSS"  # base > 0, end < 0
BOTH_NEGATIVE = "BOTH_NEGATIVE"      # base < 0, end < 0
ZERO_BASE = "ZERO_BASE"              # base == 0
INSUFFICIENT = "INSUFFICIENT"        # not enough history

# Order of severity used when collapsing multiple metric flags into one.
FLAG_PRIORITY = [TURNAROUND, DECLINE_TO_LOSS, BOTH_NEGATIVE, ZERO_BASE, INSUFFICIENT, OK]


def _is_missing(value: object) -> bool:
    """Return True for None / NaN."""
    if value is None:
        return True
    try:
        return math.isnan(float(value))
    except (TypeError, ValueError):
        return True


def calc_cagr(start: float | None, end: float | None, years: int) -> tuple[float | None, str]:
    """Return ``(cagr_pct, flag)`` for a start/end pair over ``years``."""
    if years <= 0 or _is_missing(start) or _is_missing(end):
        return None, INSUFFICIENT
    start = float(start)
    end = float(end)
    if start == 0:
        return None, ZERO_BASE
    if start < 0 and end > 0:
        return None, TURNAROUND
    if start > 0 and end < 0:
        return None, DECLINE_TO_LOSS
    if start < 0 and end < 0:
        return None, BOTH_NEGATIVE
    return ((end / start) ** (1.0 / years) - 1.0) * 100.0, OK


def compute_cagr_series(series: pd.Series, end_year: str, span: int) -> tuple[float | None, str]:
    """CAGR over ``span`` years ending at ``end_year`` from a year-indexed series."""
    s = series.dropna()
    if s.empty or end_year not in s.index:
        return None, INSUFFICIENT
    idx = list(s.index)
    pos = idx.index(end_year)
    if pos - span < 0:
        return None, INSUFFICIENT
    return calc_cagr(float(s.iloc[pos - span]), float(s.iloc[pos]), span)


def worst_flag(flags: list[str]) -> str:
    """Collapse several CAGR flags into the most severe one."""
    for f in FLAG_PRIORITY:
        if f in flags:
            return f
    return OK

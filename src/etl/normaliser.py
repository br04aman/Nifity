"""Field normalisation for ETL.

Two normalisers are provided:

* :func:`normalize_year` — converts the many year label formats found in the
  source files (``Mar-23``, ``Mar 2014``, ``FY24``, ``Dec 2012``, ``2023`` …)
  into a uniform ``YYYY-MM`` string.  ``None`` signals a PARSE_ERROR.
* :func:`normalize_ticker` — strips whitespace and upper-cases an NSE ticker.

The behaviour matches the ETL edge-case reference table in the project document.
"""

from __future__ import annotations

import re

MONTHS: dict[str, int] = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7,
    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

_RE_YEARMONTH = re.compile(r"^(\d{4})-(\d{1,2})$")
_RE_MONTHYEAR = re.compile(r"^([A-Za-z]+)[\s\-/.]+(\d{2,4})$")
_RE_FY = re.compile(r"^FY[\s\-]?(\d{2,4})$", re.IGNORECASE)
_RE_BARE_YEAR = re.compile(r"^(\d{4})$")
_RE_SHORT_MONTHYEAR = re.compile(r"^([A-Za-z]{3,9})(\d{2,4})$")


def _expand_year(tok: str) -> int | None:
    """Expand a 2- or 4-digit year token into a full year."""
    if not tok.isdigit():
        return None
    n = int(tok)
    if len(tok) == 4:
        return n if 1900 <= n <= 2100 else None
    if len(tok) == 2:
        return 1900 + n if n >= 80 else 2000 + n
    return None


def normalize_year(value: object) -> str | None:
    """Return a ``YYYY-MM`` label, or ``None`` on PARSE_ERROR.

    March is assumed for financial-year labels (``FY24`` -> ``2024-03``) and for
    bare integer years.
    """
    if value is None:
        return None
    # Excel may hand back a numeric year.
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value != value:  # NaN
            return None
        n = int(value)
        return f"{n:04d}-03" if 1900 <= n <= 2100 else None

    s = str(value).strip()
    if not s:
        return None

    m = _RE_YEARMONTH.match(s)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        return f"{year:04d}-{month:02d}" if 1 <= month <= 12 else None

    m = _RE_FY.match(s)
    if m:
        y = _expand_year(m.group(1))
        return f"{y:04d}-03" if y else None

    m = _RE_MONTHYEAR.match(s) or _RE_SHORT_MONTHYEAR.match(s)
    if m:
        mon = m.group(1).lower()
        if mon in MONTHS:
            y = _expand_year(m.group(2))
            if y:
                return f"{y:04d}-{MONTHS[mon]:02d}"
        return None

    m = _RE_BARE_YEAR.match(s)
    if m:
        return f"{int(m.group(1)):04d}-03"

    return None


def normalize_ticker(value: object) -> str | None:
    """Return an upper-case, stripped NSE ticker, or ``None`` if invalid."""
    if value is None:
        return None
    if isinstance(value, float) and value != value:  # NaN
        return None
    s = str(value).strip().upper()
    if not s or s in {"NAN", "NONE"}:
        return None
    if not (2 <= len(s) <= 12):
        return None
    return s


def clean_text(value: object) -> str | None:
    """Collapse embedded newlines/whitespace in free-text fields."""
    if value is None:
        return None
    if isinstance(value, float) and value != value:
        return None
    return re.sub(r"\s+", " ", str(value)).strip() or None

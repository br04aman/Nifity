"""Cash-flow intelligence helpers: capital-allocation pattern classification.

The eight (CFO, CFI, CFF) sign combinations are mapped to descriptive labels so
analysts can read corporate strategy at a glance.
"""

from __future__ import annotations

# (cfo_sign, cfi_sign, cff_sign) -> label. Sign is "+" for >= 0 else "-".
CAPITAL_ALLOCATION_PATTERNS: dict[tuple[str, str, str], str] = {
    ("+", "+", "+"): "Cash Accumulator",
    ("+", "+", "-"): "Asset Liquidator",
    ("+", "-", "+"): "Debt-Funded Growth",
    ("+", "-", "-"): "Reinvestor",
    ("-", "+", "+"): "Turnaround Funding",
    ("-", "+", "-"): "Asset-Sale Bridge",
    ("-", "-", "+"): "Distress Financing",
    ("-", "-", "-"): "Cash Burn",
}


def sign(value: float | None) -> str:
    """Return '+' for non-negative (or missing) values, '-' for negative."""
    try:
        return "-" if float(value) < 0 else "+"
    except (TypeError, ValueError):
        return "+"


def classify_pattern(cfo: float | None, cfi: float | None, cff: float | None) -> str:
    """Return the descriptive label for a (CFO, CFI, CFF) triple."""
    key = (sign(cfo), sign(cfi), sign(cff))
    return CAPITAL_ALLOCATION_PATTERNS.get(key, "Unclassified")

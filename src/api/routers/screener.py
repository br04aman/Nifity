"""Screener endpoint: ranked multi-factor screening over the latest KPIs."""

from __future__ import annotations

from fastapi import APIRouter

from src.analytics.screener.engine import run_screener
from src.api import deps
from src.api.schemas import ScreenerRow

router = APIRouter(tags=["screener"])

# Columns returned for each ranked result (subset of the screener universe).
RESULT_COLUMNS: list[str] = [
    "company_id",
    "company_name",
    "broad_sector",
    "composite_score",
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "debt_to_equity",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "pe_ratio",
    "pb_ratio",
    "market_cap_crore",
]


@router.get("/screener", response_model=list[ScreenerRow])
def screen(
    min_roe: float | None = None,
    max_de: float | None = None,
    sector: str | None = None,
    min_cagr: float | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Run the composite screener with optional metric filters and return the ranked list."""
    filters: dict[str, float] = {}
    if min_roe is not None:
        filters["min_roe"] = min_roe
    if max_de is not None:
        filters["max_de"] = max_de
    if min_cagr is not None:
        filters["min_cagr"] = min_cagr
    result = run_screener(
        filters=filters or None,
        sector=sector,
        limit=limit if limit and limit > 0 else None,
    )
    columns = [c for c in RESULT_COLUMNS if c in result.columns]
    return deps.records(result[columns])

"""Report endpoints: tearsheets, valuation history, portfolio stats and documents."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src import common
from src.api import deps
from src.api.schemas import DocumentLink, MarketCapHistory, PortfolioStats

router = APIRouter(tags=["reports"])

TEARSHEET_DIR: Path = common.ROOT / "reports" / "tearsheets"
PORTFOLIO_STATS_CSV: Path = common.ROOT / "output" / "portfolio_stats.csv"
MARKET_CAP_YEARS: tuple[int, int] = (2019, 2024)


@router.get("/companies/{ticker}/tearsheet")
def company_tearsheet(ticker: str) -> FileResponse:
    """Return the generated PDF tearsheet for a company, or 404 when missing."""
    deps.require_company(ticker)
    path = TEARSHEET_DIR / f"{ticker}_tearsheet.pdf"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Tearsheet not found for {ticker}")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/market-cap/{ticker}", response_model=MarketCapHistory)
def market_cap_history(ticker: str) -> dict:
    """Return historical P/E, P/B and EV/EBITDA for a company (2019-2024)."""
    deps.require_company(ticker)
    df = deps.read_sql(
        "SELECT year, market_cap_crore, enterprise_value_crore, pe_ratio, pb_ratio, "
        "ev_ebitda, dividend_yield_pct FROM market_cap "
        "WHERE company_id = ? AND year BETWEEN ? AND ? ORDER BY year",
        (ticker, MARKET_CAP_YEARS[0], MARKET_CAP_YEARS[1]),
    )
    if df.empty:
        raise HTTPException(status_code=404, detail=f"No market-cap data for {ticker}")
    return {"ticker": ticker, "series": deps.records(df)}


def _compute_portfolio_stats() -> list[dict]:
    """Compute P10-P90 for the core KPIs from the latest financial ratios."""
    latest = deps.load_latest_ratios()
    stats: list[dict] = []
    for kpi in deps.PORTFOLIO_KPIS:
        if kpi not in latest.columns:
            continue
        values = pd.to_numeric(latest[kpi], errors="coerce").dropna()
        quantiles = values.quantile([0.10, 0.25, 0.50, 0.75, 0.90]) if not values.empty else {}
        stats.append(
            {
                "metric": kpi,
                "p10": deps.clean_record(quantiles.get(0.10)) if len(quantiles) else None,
                "p25": deps.clean_record(quantiles.get(0.25)) if len(quantiles) else None,
                "p50": deps.clean_record(quantiles.get(0.50)) if len(quantiles) else None,
                "p75": deps.clean_record(quantiles.get(0.75)) if len(quantiles) else None,
                "p90": deps.clean_record(quantiles.get(0.90)) if len(quantiles) else None,
                "mean": deps.clean_record(values.mean()) if not values.empty else None,
                "std": deps.clean_record(values.std()) if not values.empty else None,
            }
        )
    return stats


def _read_portfolio_stats() -> list[dict]:
    """Read and normalise output/portfolio_stats.csv into the response shape."""
    df = pd.read_csv(PORTFOLIO_STATS_CSV)
    df.columns = [str(c).strip().lower() for c in df.columns]
    rename = {"p10": "p10", "p25": "p25", "p50": "p50", "p75": "p75", "p90": "p90"}
    stats: list[dict] = []
    for _, row in df.iterrows():
        stats.append(
            {
                "metric": str(row.get("metric")),
                **{dst: deps.clean_record(row.get(src)) for src, dst in rename.items()},
                "mean": deps.clean_record(row.get("mean")),
                "std": deps.clean_record(row.get("std")),
            }
        )
    return stats


@router.get("/portfolio/stats", response_model=PortfolioStats)
def portfolio_stats() -> dict:
    """Return P10-P90 statistics for the ten core KPIs (CSV-backed when available)."""
    if PORTFOLIO_STATS_CSV.exists():
        stats = _read_portfolio_stats()
        source = "output/portfolio_stats.csv"
    else:
        stats = _compute_portfolio_stats()
        source = "computed"
    return {"source": source, "count": len(stats), "stats": stats}


@router.get("/companies/{ticker}/documents", response_model=list[DocumentLink])
def company_documents(ticker: str) -> list[dict]:
    """Return annual-report document links for a company, ordered by year."""
    deps.require_company(ticker)
    df = deps.read_sql(
        "SELECT Year, Annual_Report FROM documents WHERE company_id = ? ORDER BY Year",
        (ticker,),
    )
    documents = [
        {
            "year": deps.clean_record(row["Year"]),
            "annual_report": None
            if str(row["Annual_Report"]).strip().lower() in {"", "null", "nan", "none"}
            else str(row["Annual_Report"]).strip(),
        }
        for _, row in df.iterrows()
    ]
    return documents

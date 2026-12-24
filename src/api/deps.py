"""Shared database access and latest-ratios helpers for the REST API."""

from __future__ import annotations

import json
import time
from typing import Any

import pandas as pd
from fastapi import HTTPException

from src import common

DB_PATH = common.DB_PATH
START_TIME = time.time()

# financial_ratios columns that must be populated for a row to count as earnings data.
EARNINGS_COLUMNS: tuple[str, ...] = ("sales", "net_profit", "return_on_equity_pct")

# Every table exposed by the health endpoint.
TABLES: list[str] = [
    "companies",
    "sectors",
    "profitandloss",
    "balancesheet",
    "cashflow",
    "analysis",
    "documents",
    "prosandcons",
    "market_cap",
    "stock_prices",
    "peer_groups",
    "financial_ratios",
    "capital_allocation",
    "peer_percentiles",
]

# 10 KPIs reported by the portfolio statistics endpoint.
PORTFOLIO_KPIS: list[str] = [
    "return_on_equity_pct",
    "debt_to_equity",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "return_on_capital_employed_pct",
    "asset_turnover",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "free_cash_flow_cr",
    "cfo_pat_ratio",
]


def read_sql(query: str, params: tuple | None = None, db_path: Any = None) -> pd.DataFrame:
    """Run a SELECT query against the platform database and return a DataFrame."""
    return common.read_sql(query, params=params, db_path=db_path or DB_PATH)


def uptime_seconds() -> float:
    """Return seconds elapsed since the API module was imported."""
    return round(time.time() - START_TIME, 3)


def clean_record(value: Any) -> Any:
    """Convert a pandas/NumPy scalar to a JSON-friendly Python value (NaN -> None)."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        try:
            return value.item()
        except (TypeError, ValueError):
            return value
    return value


def records(df: pd.DataFrame) -> list[dict]:
    """Convert a DataFrame into a list of JSON-safe records (NaN mapped to null)."""
    if df is None or df.empty:
        return []
    return json.loads(df.to_json(orient="records"))


def record(df: pd.DataFrame) -> dict | None:
    """Convert a single-row DataFrame into a JSON-safe dict, or None when empty."""
    rows = records(df)
    return rows[0] if rows else None


def get_company(ticker: str) -> dict | None:
    """Return the companies row for a ticker as a dict, or None when unknown."""
    df = read_sql("SELECT * FROM companies WHERE id = ?", (ticker,))
    if df.empty:
        return None
    return {key: clean_record(value) for key, value in df.iloc[0].items()}


def require_company(ticker: str) -> dict:
    """Return the companies row for a ticker, raising 404 when it is unknown."""
    company = get_company(ticker)
    if company is None:
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}")
    return company


def load_latest_ratios(db_path: Any = None) -> pd.DataFrame:
    """Return one financial_ratios row per company: the latest row with earnings data.

    Sparse trailing stubs (e.g. ``2024-09``) carry no sales/net_profit/ROE and are
    skipped; companies without any complete row fall back to their most recent row.
    """
    fr = read_sql("SELECT * FROM financial_ratios", db_path=db_path)
    if fr.empty:
        return fr
    fr = fr.copy()
    fr["year"] = fr["year"].astype(str)
    complete = fr[fr[list(EARNINGS_COLUMNS)].notna().all(axis=1)]
    latest = complete.sort_values("year").groupby("company_id", as_index=False).tail(1)
    covered = set(latest["company_id"])
    fallback = (
        fr[~fr["company_id"].isin(covered)]
        .sort_values("year")
        .groupby("company_id", as_index=False)
        .tail(1)
    )
    return pd.concat([latest, fallback], ignore_index=True)


def get_company_ratios(ticker: str, year: str | None = None) -> pd.DataFrame:
    """Return ratio rows for a company; the latest earnings row when year is omitted."""
    if year is not None:
        return read_sql(
            "SELECT * FROM financial_ratios WHERE company_id = ? AND year = ?",
            (ticker, year),
        )
    latest = load_latest_ratios()
    return latest[latest["company_id"] == ticker].reset_index(drop=True)


def normalize_from_year(value: str) -> str:
    """Normalise a from-year filter to a sortable ``YYYY-MM`` lower bound."""
    value = str(value).strip()
    return f"{value}-01" if len(value) == 4 else value


def normalize_to_year(value: str) -> str:
    """Normalise a to-year filter to a sortable ``YYYY-MM`` upper bound."""
    value = str(value).strip()
    return f"{value}-12" if len(value) == 4 else value

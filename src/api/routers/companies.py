"""Company endpoints: listing, profile and financial statements."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from src.api import deps
from src.api.schemas import (
    BalanceSheetRow,
    CashFlowRow,
    CompanyListItem,
    CompanyProfile,
    PLRow,
    RatioRow,
)

router = APIRouter(tags=["companies"])


@router.get("/companies", response_model=list[CompanyListItem])
def list_companies(
    sector: str | None = None,
    market_cap_category: str | None = None,
    search: str | None = None,
) -> list[dict]:
    """List companies with their sector classification and optional filters."""
    df = deps.read_sql(
        "SELECT c.id AS id, c.company_name AS company_name, "
        "s.broad_sector AS broad_sector, s.sub_sector AS sub_sector, "
        "s.market_cap_category AS market_cap_category "
        "FROM companies c LEFT JOIN sectors s ON s.company_id = c.id"
    )
    if sector:
        df = df[df["broad_sector"] == sector]
    if market_cap_category:
        df = df[df["market_cap_category"] == market_cap_category]
    if search:
        needle = search.lower()
        mask = df["id"].str.lower().str.contains(needle, na=False) | df[
            "company_name"
        ].str.lower().str.contains(needle, na=False)
        df = df[mask]
    df = df.drop(columns=["market_cap_category"]).sort_values("id").reset_index(drop=True)
    return deps.records(df)


@router.get("/companies/{ticker}", response_model=CompanyProfile)
def company_profile(ticker: str, year: str | None = None) -> dict:
    """Return a company profile with sector, latest KPIs and pros/cons."""
    company = deps.require_company(ticker)
    sector = deps.record(
        deps.read_sql(
            "SELECT broad_sector, sub_sector, market_cap_category, index_weight_pct "
            "FROM sectors WHERE company_id = ?",
            (ticker,),
        )
    )
    ratios = deps.get_company_ratios(ticker, year)
    if year is not None and ratios.empty:
        raise HTTPException(status_code=404, detail=f"No financial data for {ticker} in {year}")
    latest = deps.record(ratios)
    pc = deps.read_sql("SELECT pros, cons FROM prosandcons WHERE company_id = ?", (ticker,))
    pros = [str(v) for v in pc["pros"].dropna().tolist() if str(v).strip() and str(v).lower() != "nan"]
    cons = [str(v) for v in pc["cons"].dropna().tolist() if str(v).strip() and str(v).lower() != "nan"]
    return {
        "id": company["id"],
        "company_name": company.get("company_name"),
        "company_logo": company.get("company_logo"),
        "about_company": company.get("about_company"),
        "website": company.get("website"),
        "nse_profile": company.get("nse_profile"),
        "bse_profile": company.get("bse_profile"),
        "face_value": company.get("face_value"),
        "book_value": company.get("book_value"),
        "roce_percentage": company.get("roce_percentage"),
        "roe_percentage": company.get("roe_percentage"),
        "sector": sector,
        "year": latest["year"] if latest else None,
        "latest_ratios": latest,
        "pros": pros,
        "cons": cons,
    }


def _statement(
    ticker: str, table: str, from_year: str | None, to_year: str | None
) -> list[dict]:
    """Load and year-filter a financial-statement table for one company."""
    deps.require_company(ticker)
    df = deps.read_sql(f"SELECT * FROM {table} WHERE company_id = ?", (ticker,))
    if from_year:
        df = df[df["year"] >= deps.normalize_from_year(from_year)]
    if to_year:
        df = df[df["year"] <= deps.normalize_to_year(to_year)]
    df = df.sort_values("year").reset_index(drop=True)
    return deps.records(df)


@router.get("/companies/{ticker}/pl", response_model=list[PLRow])
def company_pl(
    ticker: str, from_year: str | None = None, to_year: str | None = None
) -> list[dict]:
    """Return profit-and-loss rows for a company, optionally bounded by year."""
    return _statement(ticker, "profitandloss", from_year, to_year)


@router.get("/companies/{ticker}/bs", response_model=list[BalanceSheetRow])
def company_bs(
    ticker: str, from_year: str | None = None, to_year: str | None = None
) -> list[dict]:
    """Return balance-sheet rows for a company, optionally bounded by year."""
    return _statement(ticker, "balancesheet", from_year, to_year)


@router.get("/companies/{ticker}/cashflow", response_model=list[CashFlowRow])
def company_cashflow(
    ticker: str, from_year: str | None = None, to_year: str | None = None
) -> list[dict]:
    """Return cash-flow rows for a company, optionally bounded by year."""
    return _statement(ticker, "cashflow", from_year, to_year)


@router.get("/companies/{ticker}/ratios", response_model=list[RatioRow])
def company_ratios(ticker: str) -> list[dict]:
    """Return every financial-ratios (KPI) row for a company, ordered by year."""
    deps.require_company(ticker)
    df = deps.read_sql(
        "SELECT * FROM financial_ratios WHERE company_id = ?", (ticker,)
    )
    if not df.empty:
        df = df.assign(year=df["year"].astype(str)).sort_values("year").reset_index(drop=True)
    return deps.records(df)

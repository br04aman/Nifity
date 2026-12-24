"""Sector endpoints: sector-level aggregates and member listings."""

from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, HTTPException

from src.api import deps
from src.api.schemas import SectorCompanies, SectorSummary

router = APIRouter(tags=["sectors"])

# KPIs summarised with the sector median.
SECTOR_KPIS: list[str] = [
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "debt_to_equity",
    "interest_coverage",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "free_cash_flow_cr",
    "market_cap_crore",
]


def _sector_frame() -> pd.DataFrame:
    """Return latest KPIs per company joined to sector and latest market cap."""
    latest = deps.load_latest_ratios()
    sector = deps.read_sql("SELECT company_id, broad_sector, sub_sector FROM sectors")
    market_cap = deps.read_sql(
        "SELECT company_id, year, market_cap_crore FROM market_cap"
    )
    market_cap = (
        market_cap.sort_values("year").groupby("company_id", as_index=False).tail(1)
    )[["company_id", "market_cap_crore"]]
    df = latest.merge(sector, on="company_id", how="left")
    return df.merge(market_cap, on="company_id", how="left")


@router.get("/sectors", response_model=list[SectorSummary])
def list_sectors() -> list[dict]:
    """Return every sector with its company count and median KPIs."""
    df = _sector_frame()
    kpis = [k for k in SECTOR_KPIS if k in df.columns]
    results: list[dict] = []
    for sector_name, grp in df.dropna(subset=["broad_sector"]).groupby("broad_sector", sort=True):
        medians = {
            kpi: deps.clean_record(grp[kpi].median()) if grp[kpi].notna().any() else None
            for kpi in kpis
        }
        results.append(
            {
                "broad_sector": str(sector_name),
                "company_count": int(grp["company_id"].nunique()),
                "median_kpis": medians,
            }
        )
    return results


@router.get("/sectors/{sector}/companies", response_model=SectorCompanies)
def sector_companies(sector: str) -> dict:
    """Return companies within a sector with a per-company KPI summary."""
    df = _sector_frame()
    subset = df[df["broad_sector"] == sector]
    if subset.empty:
        raise HTTPException(status_code=404, detail=f"Unknown sector: {sector}")
    names = dict(
        deps.read_sql("SELECT id, company_name FROM companies").itertuples(index=False)
    )
    kpis = [k for k in SECTOR_KPIS if k in subset.columns]
    companies: list[dict] = []
    for _, row in subset.sort_values("company_id").iterrows():
        entry = {
            "company_id": row["company_id"],
            "company_name": names.get(row["company_id"]),
            "sub_sector": deps.clean_record(row.get("sub_sector")),
            "year": deps.clean_record(row.get("year")),
        }
        entry.update({kpi: deps.clean_record(row[kpi]) for kpi in kpis})
        companies.append(entry)
    return {
        "sector": sector,
        "company_count": len(companies),
        "companies": companies,
    }

"""Pydantic response models for the Nifty 100 Financial Intelligence API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class BaseResponse(BaseModel):
    """Base model that ignores undeclared fields and allows nulls."""

    model_config = ConfigDict(extra="ignore")


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
class CompanyListItem(BaseResponse):
    """One row of the company list endpoint."""

    id: str
    company_name: str | None = None
    broad_sector: str | None = None
    sub_sector: str | None = None


class SectorInfo(BaseResponse):
    """Sector classification for a single company."""

    broad_sector: str | None = None
    sub_sector: str | None = None
    market_cap_category: str | None = None
    index_weight_pct: float | None = None


class CompanyProfile(BaseResponse):
    """Full company profile with latest KPIs and pros/cons."""

    id: str
    company_name: str | None = None
    company_logo: str | None = None
    about_company: str | None = None
    website: str | None = None
    nse_profile: str | None = None
    bse_profile: str | None = None
    face_value: float | None = None
    book_value: float | None = None
    roce_percentage: float | None = None
    roe_percentage: float | None = None
    sector: SectorInfo | None = None
    year: str | None = None
    latest_ratios: dict | None = None
    pros: list[str] = []
    cons: list[str] = []


class PLRow(BaseResponse):
    """One profit-and-loss statement row."""

    id: int | None = None
    company_id: str | None = None
    year: str | None = None
    sales: float | None = None
    expenses: float | None = None
    operating_profit: float | None = None
    opm_percentage: float | None = None
    other_income: float | None = None
    interest: float | None = None
    depreciation: float | None = None
    profit_before_tax: float | None = None
    tax_percentage: float | None = None
    net_profit: float | None = None
    eps: float | None = None
    dividend_payout: float | None = None


class BalanceSheetRow(BaseResponse):
    """One balance-sheet row."""

    id: int | None = None
    company_id: str | None = None
    year: str | None = None
    equity_capital: float | None = None
    reserves: float | None = None
    borrowings: float | None = None
    other_liabilities: float | None = None
    total_liabilities: float | None = None
    fixed_assets: float | None = None
    cwip: float | None = None
    investments: float | None = None
    other_asset: float | None = None
    total_assets: float | None = None


class CashFlowRow(BaseResponse):
    """One cash-flow statement row."""

    id: int | None = None
    company_id: str | None = None
    year: str | None = None
    operating_activity: float | None = None
    investing_activity: float | None = None
    financing_activity: float | None = None
    net_cash_flow: float | None = None


class RatioRow(BaseResponse):
    """One full financial-ratios (KPI) row."""

    company_id: str | None = None
    year: str | None = None
    net_profit_margin_pct: float | None = None
    operating_profit_margin_pct: float | None = None
    ebit_margin_pct: float | None = None
    return_on_equity_pct: float | None = None
    return_on_capital_employed_pct: float | None = None
    return_on_assets_pct: float | None = None
    debt_to_equity: float | None = None
    interest_coverage: float | None = None
    net_debt_cr: float | None = None
    net_debt_to_ebitda: float | None = None
    asset_turnover: float | None = None
    fixed_asset_turnover: float | None = None
    working_capital_days: float | None = None
    revenue_cagr_3yr: float | None = None
    revenue_cagr_5yr: float | None = None
    revenue_cagr_10yr: float | None = None
    pat_cagr_3yr: float | None = None
    pat_cagr_5yr: float | None = None
    eps_cagr_5yr: float | None = None
    fcf_cagr_5yr: float | None = None
    free_cash_flow_cr: float | None = None
    cfo_pat_ratio: float | None = None
    capex_intensity_pct: float | None = None
    fcf_conversion_pct: float | None = None
    earnings_per_share: float | None = None
    book_value_per_share: float | None = None
    dividend_payout_ratio_pct: float | None = None
    total_debt_cr: float | None = None
    cash_from_operations_cr: float | None = None
    capex_cr: float | None = None
    sales: float | None = None
    net_profit: float | None = None
    cfo_sign: str | None = None
    cfi_sign: str | None = None
    cff_sign: str | None = None
    capital_allocation_pattern: str | None = None
    cagr_flag: str | None = None


# ---------------------------------------------------------------------------
# Screener
# ---------------------------------------------------------------------------
class ScreenerRow(BaseResponse):
    """One ranked screener result."""

    company_id: str | None = None
    company_name: str | None = None
    broad_sector: str | None = None
    composite_score: float | None = None
    return_on_equity_pct: float | None = None
    return_on_capital_employed_pct: float | None = None
    net_profit_margin_pct: float | None = None
    debt_to_equity: float | None = None
    revenue_cagr_5yr: float | None = None
    pat_cagr_5yr: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    market_cap_crore: float | None = None


# ---------------------------------------------------------------------------
# Sectors
# ---------------------------------------------------------------------------
class SectorSummary(BaseResponse):
    """One sector with company count and median KPIs."""

    broad_sector: str
    company_count: int
    median_kpis: dict[str, float | None] = {}


class SectorCompanies(BaseResponse):
    """Companies within one sector with a KPI summary."""

    sector: str
    company_count: int
    companies: list[dict] = []


# ---------------------------------------------------------------------------
# Peers
# ---------------------------------------------------------------------------
class PeerMember(BaseResponse):
    """One peer-group member with its within-group percentile ranks."""

    company_id: str
    company_name: str | None = None
    percentiles: dict[str, float | None] = {}


class PeerGroup(BaseResponse):
    """A peer group with its members and comparison metrics."""

    group_name: str
    metrics: list[str] = []
    member_count: int
    members: list[PeerMember] = []


class RadarResponse(BaseResponse):
    """Company vs peer-average radar data across eight metrics."""

    ticker: str
    peer_group: str
    axes: list[str] = []
    company: list[float] = []
    peer_avg: list[float] = []


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
class MarketCapPoint(BaseResponse):
    """One year of market-capitalisation valuation multiples."""

    year: int | None = None
    market_cap_crore: float | None = None
    enterprise_value_crore: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    ev_ebitda: float | None = None
    dividend_yield_pct: float | None = None


class MarketCapHistory(BaseResponse):
    """Historical valuation multiples for one company (2019-2024)."""

    ticker: str
    series: list[MarketCapPoint] = []


class PortfolioStat(BaseResponse):
    """P10-P90 distribution for one core KPI."""

    metric: str
    p10: float | None = None
    p25: float | None = None
    p50: float | None = None
    p75: float | None = None
    p90: float | None = None
    mean: float | None = None
    std: float | None = None


class PortfolioStats(BaseResponse):
    """P10-P90 statistics for the ten core KPIs."""

    source: str
    count: int
    stats: list[PortfolioStat] = []


class DocumentLink(BaseResponse):
    """One annual-report document link."""

    year: int | None = None
    annual_report: str | None = None


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
class Health(BaseResponse):
    """Service health with per-table row counts and uptime."""

    status: str
    uptime_seconds: float
    db_path: str
    db_row_counts: dict[str, int] = {}

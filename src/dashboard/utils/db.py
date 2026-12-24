"""Cached data-loading helpers for the Streamlit dashboard.

All access to SQLite goes through :mod:`src.common` (``read_sql`` / ``get_connection``
and the shared ``DB_PATH``); no paths are hard-coded here. Results are wrapped in
``st.cache_data`` so navigating between pages does not re-query the database.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Ensure the project root (the folder containing ``src``) is importable when a
# page is executed directly by Streamlit.
for _parent in Path(__file__).resolve().parents:
    if (_parent / "src" / "common.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from src import common  # noqa: E402  (import after the path bootstrap)

TABLES: tuple[str, ...] = (
    "companies",
    "sectors",
    "profitandloss",
    "balancesheet",
    "cashflow",
    "financial_ratios",
    "market_cap",
    "documents",
    "peer_groups",
    "peer_percentiles",
    "capital_allocation",
    "prosandcons",
)


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialise a DataFrame to UTF-8 CSV bytes for ``st.download_button``."""
    return df.to_csv(index=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Raw table loaders
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_table(name: str) -> pd.DataFrame:
    """Return an entire SQLite table as a DataFrame (cached)."""
    if name not in TABLES:
        raise ValueError(f"unknown table: {name}")
    return common.read_sql(f"SELECT * FROM {name}")


@st.cache_data(show_spinner=False)
def load_companies() -> pd.DataFrame:
    """Company master data, keyed on the NSE ticker (``company_id``)."""
    return common.read_sql(
        "SELECT id AS company_id, company_name, about_company, website, "
        "nse_profile, bse_profile, face_value, book_value, "
        "roce_percentage, roe_percentage FROM companies ORDER BY company_name"
    )


@st.cache_data(show_spinner=False)
def load_sectors() -> pd.DataFrame:
    """Sector classification and index weights per company."""
    return common.read_sql(
        "SELECT company_id, broad_sector, sub_sector, index_weight_pct, "
        "market_cap_category FROM sectors"
    )


@st.cache_data(show_spinner=False)
def load_financial_ratios() -> pd.DataFrame:
    """Full derived financial-ratios table (one row per company-period)."""
    return common.read_sql("SELECT * FROM financial_ratios")


@st.cache_data(show_spinner=False)
def load_profitandloss() -> pd.DataFrame:
    """Profit & Loss history."""
    return common.read_sql("SELECT * FROM profitandloss")


@st.cache_data(show_spinner=False)
def load_balancesheet() -> pd.DataFrame:
    """Balance-sheet history."""
    return common.read_sql("SELECT * FROM balancesheet")


@st.cache_data(show_spinner=False)
def load_cashflow() -> pd.DataFrame:
    """Cash-flow history."""
    return common.read_sql("SELECT * FROM cashflow")


@st.cache_data(show_spinner=False)
def load_market_cap() -> pd.DataFrame:
    """Market-cap and valuation history (2019-2024)."""
    return common.read_sql("SELECT * FROM market_cap")


@st.cache_data(show_spinner=False)
def load_documents() -> pd.DataFrame:
    """Annual-report document links, keyed on (company_id, Year)."""
    return common.read_sql(
        "SELECT company_id, Year, Annual_Report FROM documents ORDER BY company_id, Year"
    )


@st.cache_data(show_spinner=False)
def load_peer_groups() -> pd.DataFrame:
    """Peer-group membership with benchmark flags."""
    return common.read_sql(
        "SELECT company_id, peer_group_name, is_benchmark FROM peer_groups"
    )


@st.cache_data(show_spinner=False)
def load_peer_percentiles() -> pd.DataFrame:
    """Within-group percentile rankings for comparable metrics."""
    return common.read_sql("SELECT * FROM peer_percentiles")


@st.cache_data(show_spinner=False)
def load_capital_allocation() -> pd.DataFrame:
    """Capital-allocation pattern labels per company-period."""
    return common.read_sql("SELECT * FROM capital_allocation")


@st.cache_data(show_spinner=False)
def load_prosandcons() -> pd.DataFrame:
    """Generated pros and cons per company."""
    return common.read_sql("SELECT * FROM prosandcons")


# ---------------------------------------------------------------------------
# Derived / convenience loaders
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_latest_ratios() -> pd.DataFrame:
    """Return the latest usable ratio row per company (one row per company)."""
    fr = load_financial_ratios().copy()
    fr["year"] = fr["year"].astype(str)
    complete = fr[fr["return_on_equity_pct"].notna()]
    latest = complete.sort_values("year").groupby("company_id", as_index=False).tail(1)
    have = set(latest["company_id"])
    fallback = (
        fr[~fr["company_id"].isin(have)]
        .sort_values("year")
        .groupby("company_id", as_index=False)
        .tail(1)
    )
    return pd.concat([latest, fallback], ignore_index=True)


@st.cache_data(show_spinner=False)
def load_latest_market_cap() -> pd.DataFrame:
    """Return the most recent market-cap row per company."""
    mc = load_market_cap().copy()
    mc["year"] = pd.to_numeric(mc["year"], errors="coerce")
    return mc.sort_values("year").groupby("company_id", as_index=False).tail(1)


@st.cache_data(show_spinner=False)
def load_universe() -> pd.DataFrame:
    """One row per company joining names, sector, latest ratios and valuation.

    The universe powers the Overview, Screener and Sector screens.
    """
    ratios = load_latest_ratios().drop(columns=["id"], errors="ignore")
    companies = load_companies()
    sectors = load_sectors()
    market_cap = load_latest_market_cap().drop(columns=["id", "year"], errors="ignore")

    universe = ratios.merge(companies, on="company_id", how="left")
    universe = universe.merge(sectors, on="company_id", how="left")
    universe = universe.merge(market_cap, on="company_id", how="left")
    return universe.reset_index(drop=True)


@st.cache_data(show_spinner=False)
def company_name_map() -> dict[str, str]:
    """Return a ``{company_id: company_name}`` mapping for lightweight labelling."""
    comp = load_companies()
    return dict(zip(comp["company_id"], comp["company_name"]))

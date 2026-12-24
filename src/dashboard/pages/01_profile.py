"""Screen 5.2 - Company Profile.

Search a company by name or ticker and view its profile card, six headline KPI
tiles and ten-year P&L, balance-sheet and cash-flow charts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

for _parent in Path(__file__).resolve().parents:
    if (_parent / "src" / "common.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from src.dashboard.utils import charts, db, theme  # noqa: E402

st.set_page_config(page_title="Company Profile", layout="wide")

HISTORY_YEARS = 10


def _recent_history(df: pd.DataFrame, company_id: str) -> pd.DataFrame:
    """Return the last ``HISTORY_YEARS`` periods for one company, oldest first."""
    sub = df[df["company_id"] == company_id].copy()
    sub["year"] = sub["year"].astype(str)
    return sub.sort_values("year").tail(HISTORY_YEARS)


def _fmt(value: object, suffix: str = "", decimals: int = 1) -> str:
    """Format a numeric value for a stat card, returning '-' when missing."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    if number != number:  # NaN
        return "-"
    return f"{number:.{decimals}f}{suffix}"


def main() -> None:
    """Render the Company Profile screen."""
    theme.apply_theme()
    theme.page_header(
        "Company Profile",
        "One company in depth: profile, headline KPIs and ten-year P&L, "
        "balance-sheet and cash-flow history.",
    )

    companies = db.load_companies()
    if companies.empty:
        st.error("No company data available.")
        return

    options = {
        f"{row.company_id} - {row.company_name}": row.company_id
        for row in companies.itertuples()
    }
    label = st.selectbox("Search by company name or ticker", sorted(options))
    ticker = options[label]

    universe = db.load_universe()
    profile = universe[universe["company_id"] == ticker]
    sectors = db.load_sectors()
    sector_row = sectors[sectors["company_id"] == ticker]
    master = companies[companies["company_id"] == ticker]

    name = master.iloc[0]["company_name"] if not master.empty else ticker
    theme.section(name, f"Ticker {ticker}")
    badges = [theme.badge(f"#{ticker}", "maroon")]
    if not sector_row.empty:
        badges.append(theme.badge(sector_row.iloc[0]["broad_sector"]))
        badges.append(theme.badge(sector_row.iloc[0]["sub_sector"], "teal"))
    st.markdown(" ".join(badges), unsafe_allow_html=True)

    if not master.empty and isinstance(master.iloc[0]["about_company"], str):
        st.write("")
        st.markdown(master.iloc[0]["about_company"])

    if profile.empty:
        st.warning("Financial ratios are not available for this company.")
    else:
        row = profile.iloc[0]
        st.write("")
        theme.stat_cards(
            [
                {"label": "ROE", "value": _fmt(row["return_on_equity_pct"], "%"), "accent": True},
                {"label": "ROCE", "value": _fmt(row["return_on_capital_employed_pct"], "%")},
                {"label": "Net margin", "value": _fmt(row["net_profit_margin_pct"], "%")},
                {"label": "Debt / equity", "value": _fmt(row["debt_to_equity"], "x", 2)},
                {"label": "Revenue CAGR 5yr", "value": _fmt(row["revenue_cagr_5yr"], "%")},
                {"label": "P/E", "value": _fmt(row["pe_ratio"], "x")},
            ]
        )

    st.write("")
    with st.container(border=True):
        pnl = _recent_history(db.load_profitandloss(), ticker)
        if not pnl.empty:
            st.plotly_chart(
                charts.line_chart(
                    pnl,
                    x="year",
                    y=["sales", "operating_profit", "net_profit"],
                    title="Profit & Loss (last 10 periods)",
                ),
                width="stretch",
            )

    st.write("")
    with st.container(border=True):
        bs = _recent_history(db.load_balancesheet(), ticker)
        if not bs.empty:
            bs = bs.assign(equity=bs["equity_capital"].fillna(0) + bs["reserves"].fillna(0))
            st.plotly_chart(
                charts.line_chart(
                    bs,
                    x="year",
                    y=["total_assets", "total_liabilities", "equity", "borrowings"],
                    title="Balance Sheet (last 10 periods)",
                ),
                width="stretch",
            )

    st.write("")
    with st.container(border=True):
        cf = _recent_history(db.load_cashflow(), ticker)
        if not cf.empty:
            st.plotly_chart(
                charts.bar_chart(
                    cf,
                    x="year",
                    y=["operating_activity", "investing_activity", "financing_activity"],
                    title="Cash Flow (last 10 periods)",
                ),
                width="stretch",
            )

    theme.footer()


main()

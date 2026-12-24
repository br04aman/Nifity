"""Screen 5.6 - Sector Analysis.

Choose a sector to view a revenue-versus-ROE bubble chart (bubble size = market
cap) and a sector-median KPI bar chart comparing all sectors.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

for _parent in Path(__file__).resolve().parents:
    if (_parent / "src" / "common.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from src.dashboard.utils import charts, db, theme  # noqa: E402

st.set_page_config(page_title="Sector Analysis", layout="wide")

KPI_OPTIONS: list[str] = [
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "debt_to_equity",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "free_cash_flow_cr",
]


def main() -> None:
    """Render the Sector Analysis screen."""
    theme.apply_theme()
    theme.page_header(
        "Sector Analysis",
        "Sector-level revenue-versus-ROE bubble chart (size = market cap) and "
        "cross-sector median KPIs.",
    )

    universe = db.load_universe()
    if universe.empty:
        st.error("No data available.")
        return

    sectors = sorted(universe["broad_sector"].dropna().unique())
    sector = st.selectbox("Sector", sectors)

    scoped = universe[universe["broad_sector"] == sector].copy()
    med_roe = float(scoped["return_on_equity_pct"].median(skipna=True))
    sect_mcap = float(scoped["market_cap_crore"].sum(skipna=True))
    theme.stat_cards(
        [
            {"label": "Companies", "value": f"{len(scoped)}"},
            {
                "label": "Median ROE",
                "value": f"{med_roe:.1f}%" if med_roe == med_roe else "-",
                "accent": True,
            },
            {"label": "Sector market cap", "value": f"\u20b9{sect_mcap / 100000:.2f}L cr"},
        ]
    )
    st.write("")

    bubbled = scoped.dropna(subset=["sales", "return_on_equity_pct", "market_cap_crore"])
    if bubbled.empty:
        st.warning("No complete revenue / ROE / market-cap data for this sector.")
    else:
        with st.container(border=True):
            st.plotly_chart(
                charts.bubble_chart(
                    bubbled,
                    x="sales",
                    y="return_on_equity_pct",
                    size="market_cap_crore",
                    color="sub_sector",
                    hover_name="company_name",
                    title=f"{sector}: revenue vs ROE (bubble size = market cap)",
                ),
                width="stretch",
            )

    st.write("")
    theme.section("Cross-sector median", "Compare a headline KPI across all sectors.")
    kpi = st.selectbox("Sector-median KPI", KPI_OPTIONS)
    medians = (
        universe.dropna(subset=[kpi])
        .groupby("broad_sector", as_index=False)[kpi]
        .median()
        .sort_values(kpi, ascending=False)
    )
    with st.container(border=True):
        st.plotly_chart(
            charts.bar_chart(
                medians,
                x="broad_sector",
                y=kpi,
                title=f"Sector median - {kpi}",
            ),
            width="stretch",
        )

    theme.footer()


main()

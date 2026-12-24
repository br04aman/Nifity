"""Screen 5.1 - Home / Overview.

Entry page of the Nifty-100 dashboard. Presents portfolio-wide KPIs (average
ROE, median P/E, leverage), a market-health callout and a sector-composition
donut chart, sourced from the ``companies`` and ``financial_ratios`` tables.

Run with::

    streamlit run src/dashboard/app.py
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

st.set_page_config(page_title="Nifty-100 Dashboard", layout="wide")


def _health_callout(avg_roe: float, share_strong: float) -> None:
    """Render a colour-coded market-health callout from two summary metrics."""
    if avg_roe >= 18 and share_strong >= 0.40:
        theme.callout(
            "Market health - strong",
            f"Average ROE {avg_roe:.1f}% with {share_strong:.0%} of companies "
            "above the 15% quality threshold.",
            tone="green",
        )
    elif avg_roe >= 12:
        theme.callout(
            "Market health - stable",
            f"Average ROE {avg_roe:.1f}% with {share_strong:.0%} of companies "
            "above the 15% quality threshold.",
            tone="teal",
        )
    else:
        theme.callout(
            "Market health - caution",
            f"Average ROE {avg_roe:.1f}% with only {share_strong:.0%} of "
            "companies above the 15% quality threshold.",
            tone="maroon",
        )


def main() -> None:
    """Render the Overview screen."""
    theme.apply_theme()
    theme.page_header(
        "Nifty-100 Financial Intelligence",
        "Portfolio overview across the Nifty-100 universe, built from the "
        "companies, sectors and financial-ratios tables.",
    )

    universe = db.load_universe()
    if universe.empty:
        st.error("No data available. Populate the database before running the dashboard.")
        return

    n_companies = int(universe["company_id"].nunique())
    avg_roe = float(universe["return_on_equity_pct"].mean(skipna=True))
    median_pe = float(universe["pe_ratio"].median(skipna=True))
    median_de = float(universe["debt_to_equity"].median(skipna=True))
    n_sectors = int(universe["broad_sector"].nunique())
    share_strong = float((universe["return_on_equity_pct"] > 15).mean())
    total_mcap = float(universe["market_cap_crore"].sum(skipna=True))

    sector_median = (
        universe.dropna(subset=["return_on_equity_pct"])
        .groupby("broad_sector")["return_on_equity_pct"]
        .median()
        .sort_values(ascending=False)
    )
    top_sector = str(sector_median.index[0]) if len(sector_median) else "n/a"
    top_sector_roe = float(sector_median.iloc[0]) if len(sector_median) else float("nan")

    theme.hero_band(
        [
            {"label": "Companies", "value": f"{n_companies}"},
            {"label": "Universe market cap", "value": f"\u20b9{total_mcap / 100000:.1f}L cr"},
            {"label": "Average ROE", "value": f"{avg_roe:.1f}%"},
            {"label": "Median P/E", "value": f"{median_pe:.1f}x"},
        ]
    )

    insight, health = st.columns([2, 1])
    with insight:
        theme.stat_cards(
            [
                {"label": "Sectors", "value": f"{n_sectors}"},
                {"label": "Median D/E", "value": f"{median_de:.2f}x"},
                {"label": "ROE above 15%", "value": f"{share_strong:.0%}", "accent": True},
                {"label": "Top sector (median ROE)", "value": top_sector},
            ]
        )
    with health:
        _health_callout(avg_roe, share_strong)

    st.write("")
    with st.container(border=True):
        theme.section(
            "Sector structure",
            "Company counts and average return on equity across broad sectors.",
        )
        left, right = st.columns(2)
        with left:
            counts = (
                universe["broad_sector"]
                .value_counts(dropna=True)
                .rename_axis("broad_sector")
                .reset_index(name="companies")
            )
            st.plotly_chart(
                charts.donut_chart(
                    counts["broad_sector"],
                    counts["companies"],
                    title="Sector composition (companies)",
                ),
                width="stretch",
            )
        with right:
            sector_roe = (
                universe.dropna(subset=["return_on_equity_pct"])
                .groupby("broad_sector", as_index=False)["return_on_equity_pct"]
                .mean()
                .sort_values("return_on_equity_pct", ascending=False)
            )
            st.plotly_chart(
                charts.bar_chart(
                    sector_roe,
                    x="broad_sector",
                    y="return_on_equity_pct",
                    title="Average ROE by sector",
                ),
                width="stretch",
            )

    st.write("")
    with st.container(border=True):
        theme.section(
            "Leaders and market-cap map",
            "Best ROE performers and the market-cap footprint by sector.",
        )
        left2, right2 = st.columns(2)
        with left2:
            top10 = (
                universe.dropna(subset=["return_on_equity_pct"])
                .nlargest(10, "return_on_equity_pct")
                .sort_values("return_on_equity_pct")
            )
            st.plotly_chart(
                charts.bar_chart(
                    top10,
                    x="company_name",
                    y="return_on_equity_pct",
                    title="Top 10 by return on equity",
                    orientation="h",
                    height=460,
                ),
                width="stretch",
            )
        with right2:
            cap = universe.dropna(subset=["market_cap_crore", "broad_sector"])
            cap = cap[cap["market_cap_crore"] > 0]
            if not cap.empty:
                st.plotly_chart(
                    charts.treemap_chart(
                        cap,
                        path=["broad_sector", "company_name"],
                        values="market_cap_crore",
                        title="Market-cap map by sector",
                        color="broad_sector",
                        height=460,
                    ),
                    width="stretch",
                )

    st.write("")
    best = universe.dropna(subset=["return_on_equity_pct"]).nlargest(1, "return_on_equity_pct")
    largest = universe.dropna(subset=["market_cap_crore"]).nlargest(1, "market_cap_crore")
    c1, c2, c3 = st.columns(3)
    with c1:
        if not best.empty:
            theme.callout(
                "Highest ROE",
                f"{best.iloc[0]['company_name']} leads the index at "
                f"{best.iloc[0]['return_on_equity_pct']:.1f}%.",
                tone="green",
            )
    with c2:
        if not largest.empty:
            theme.callout(
                "Largest by market cap",
                f"{largest.iloc[0]['company_name']} at "
                f"\u20b9{largest.iloc[0]['market_cap_crore'] / 100000:.2f}L cr.",
                tone="navy",
            )
    with c3:
        theme.callout(
            "Strongest sector",
            f"{top_sector} shows the highest median ROE at {top_sector_roe:.1f}%.",
            tone="teal",
        )

    st.write("")
    with st.container(border=True):
        theme.section("Universe snapshot", "All companies ranked by return on equity.")
        preview = universe[
            [
                "company_id",
                "company_name",
                "broad_sector",
                "return_on_equity_pct",
                "net_profit_margin_pct",
                "debt_to_equity",
                "revenue_cagr_5yr",
                "pe_ratio",
            ]
        ].sort_values("return_on_equity_pct", ascending=False, na_position="last")
        st.dataframe(preview, width="stretch", hide_index=True)

    theme.footer()


main()

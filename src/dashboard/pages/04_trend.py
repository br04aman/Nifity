"""Screen 5.5 - Trend Analysis.

Select a company and a headline metric to plot its ten-year trend with the latest
year-on-year change annotated, plus an optional multi-metric overlay.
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

st.set_page_config(page_title="Trend Analysis", layout="wide")

HISTORY_YEARS = 10

METRIC_OPTIONS: list[str] = [
    "sales",
    "net_profit",
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "debt_to_equity",
    "interest_coverage",
    "free_cash_flow_cr",
    "earnings_per_share",
    "book_value_per_share",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "dividend_payout_ratio_pct",
    "total_debt_cr",
    "cash_from_operations_cr",
    "capex_cr",
    "asset_turnover",
]


def _company_history(ratios: pd.DataFrame, company_id: str) -> pd.DataFrame:
    """Return the company's last ``HISTORY_YEARS`` periods, oldest first."""
    sub = ratios[ratios["company_id"] == company_id].copy()
    sub["year"] = sub["year"].astype(str)
    return sub.sort_values("year").tail(HISTORY_YEARS).reset_index(drop=True)


def main() -> None:
    """Render the Trend Analysis screen."""
    theme.apply_theme()
    theme.page_header(
        "Trend Analysis",
        "Ten-year history for any headline metric, with latest year-on-year "
        "change and an optional multi-metric overlay.",
    )

    companies = db.load_companies()
    if companies.empty:
        st.error("No company data available.")
        return

    options = {
        f"{row.company_id} - {row.company_name}": row.company_id
        for row in companies.itertuples()
    }
    label = st.selectbox("Company", sorted(options))
    company_id = options[label]

    ratios = db.load_financial_ratios()
    history = _company_history(ratios, company_id)
    if history.empty:
        st.warning("No ratio history for this company.")
        return

    metric = st.selectbox("Primary metric", METRIC_OPTIONS)
    series = history[["year", metric]].copy()
    series[metric] = pd.to_numeric(series[metric], errors="coerce")
    series = series.dropna(subset=[metric])

    annotations = []
    if len(series) >= 2:
        last = series.iloc[-1]
        prev = series.iloc[-2]
        if pd.notna(prev[metric]) and prev[metric] != 0:
            yoy = (last[metric] - prev[metric]) / abs(prev[metric]) * 100.0
            annotations.append(
                {
                    "x": last["year"],
                    "y": last[metric],
                    "text": f"YoY {yoy:+.1f}%",
                }
            )

    with st.container(border=True):
        st.plotly_chart(
            charts.line_chart(
                series,
                x="year",
                y=metric,
                title=f"{metric} - last {HISTORY_YEARS} periods",
                annotations=annotations,
            ),
            width="stretch",
        )

    yoy_table = series.copy()
    yoy_table["yoy_pct"] = yoy_table[metric].pct_change() * 100.0
    st.write("")
    theme.section("Year-on-year change", "Period-over-period change for the selected metric.")
    with st.container(border=True):
        st.dataframe(yoy_table, width="stretch", hide_index=True)

    st.write("")
    overlay_metrics = st.multiselect(
        "Overlay additional metrics", METRIC_OPTIONS, default=[metric]
    )
    if overlay_metrics:
        with st.container(border=True):
            overlay = history[["year", *overlay_metrics]].copy()
            for column in overlay_metrics:
                overlay[column] = pd.to_numeric(overlay[column], errors="coerce")
            st.plotly_chart(
                charts.line_chart(
                    overlay,
                    x="year",
                    y=overlay_metrics,
                    title="Multi-metric overlay",
                ),
                width="stretch",
            )

    theme.footer()


main()

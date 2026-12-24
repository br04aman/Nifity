"""Screen 5.3 - Financial Screener.

Sidebar sliders for ten headline metrics drive a live-updating results table over
the latest financial ratios; the filtered universe can be downloaded as CSV.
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

from src.dashboard.utils import db, theme  # noqa: E402

st.set_page_config(page_title="Financial Screener", layout="wide")

# (label, column, direction, lower, upper, default, step)
# direction "min" keeps rows >= threshold; "max" keeps rows <= threshold.
FILTERS: list[tuple[str, str, str, float, float, float, float]] = [
    ("Return on equity (%)", "return_on_equity_pct", "min", -50.0, 100.0, -50.0, 1.0),
    ("Return on capital employed (%)", "return_on_capital_employed_pct", "min", -50.0, 100.0, -50.0, 1.0),
    ("Net profit margin (%)", "net_profit_margin_pct", "min", -100.0, 100.0, -100.0, 1.0),
    ("Operating margin (%)", "operating_profit_margin_pct", "min", -100.0, 100.0, -100.0, 1.0),
    ("Debt to equity (x)", "debt_to_equity", "max", 0.0, 10.0, 10.0, 0.1),
    ("Interest coverage (x)", "interest_coverage", "min", 0.0, 100.0, 0.0, 0.5),
    ("Revenue CAGR 5yr (%)", "revenue_cagr_5yr", "min", -50.0, 100.0, -50.0, 1.0),
    ("PAT CAGR 5yr (%)", "pat_cagr_5yr", "min", -50.0, 150.0, -50.0, 1.0),
    ("FCF CAGR 5yr (%)", "fcf_cagr_5yr", "min", -50.0, 150.0, -50.0, 1.0),
    ("P/E (x)", "pe_ratio", "max", 0.0, 200.0, 200.0, 1.0),
]

DISPLAY_COLUMNS: list[str] = [
    "company_id",
    "company_name",
    "broad_sector",
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "debt_to_equity",
    "interest_coverage",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "free_cash_flow_cr",
    "pe_ratio",
    "market_cap_crore",
]


def _apply_filters(universe: pd.DataFrame, spec: dict[str, dict]) -> pd.DataFrame:
    """Filter the universe by the ``{column: {min|max: value}}`` active filters."""
    out = universe
    for column, bound in spec.items():
        values = pd.to_numeric(out[column], errors="coerce")
        if "min" in bound:
            out = out[values >= bound["min"]]
            values = values.loc[out.index]
        if "max" in bound:
            out = out[values <= bound["max"]]
    return out


def main() -> None:
    """Render the Financial Screener screen."""
    theme.apply_theme()
    theme.page_header(
        "Financial Screener",
        "Drag the sidebar sliders to narrow the universe on ten headline "
        "metrics; the results table updates live and exports to CSV.",
    )

    universe = db.load_universe()
    if universe.empty:
        st.error("No data available.")
        return

    active: dict[str, dict] = {}
    st.sidebar.header("Screening filters")
    for label, column, direction, low, high, default, step in FILTERS:
        value = st.sidebar.slider(label, low, high, default, step)
        if direction == "min" and value > low:
            active[column] = {"min": value}
        elif direction == "max" and value < high:
            active[column] = {"max": value}

    result = _apply_filters(universe, active)
    result = result.sort_values("return_on_equity_pct", ascending=False, na_position="last")

    n_total = int(universe["company_id"].nunique())
    st.markdown(
        theme.badge(f"{len(result)} of {n_total} companies match", "maroon"),
        unsafe_allow_html=True,
    )
    st.write("")
    columns = [c for c in DISPLAY_COLUMNS if c in result.columns]
    with st.container(border=True):
        st.dataframe(result[columns], width="stretch", hide_index=True)

    st.write("")
    st.download_button(
        "Download results as CSV",
        data=db.to_csv_bytes(result[columns]),
        file_name="screener_results.csv",
        mime="text/csv",
    )

    theme.footer()


main()

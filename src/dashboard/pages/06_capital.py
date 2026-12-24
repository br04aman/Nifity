"""Screen 5.7 - Capital Allocation Map.

Treemap of the Nifty-100 companies grouped by their latest capital-allocation
pattern, followed by a drill-down table for the selected pattern.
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

st.set_page_config(page_title="Capital Allocation Map", layout="wide")


def _latest_patterns() -> pd.DataFrame:
    """Return each company's latest capital-allocation label with context fields."""
    cap = db.load_capital_allocation().copy()
    cap["year"] = cap["year"].astype(str)
    latest = cap.sort_values("year").groupby("company_id", as_index=False).tail(1)

    universe = db.load_universe()[
        [
            "company_id",
            "company_name",
            "broad_sector",
            "return_on_equity_pct",
            "market_cap_crore",
        ]
    ]
    merged = latest.merge(universe, on="company_id", how="left")
    merged["company_name"] = merged["company_name"].fillna(merged["company_id"])
    merged["broad_sector"] = merged["broad_sector"].fillna("Unclassified")
    merged["companies"] = 1.0
    return merged


def main() -> None:
    """Render the Capital Allocation Map screen."""
    theme.apply_theme()
    theme.page_header(
        "Capital Allocation Map",
        "Every company classified by its latest cash-flow capital-allocation "
        "pattern, with a drill-down table.",
    )

    df = _latest_patterns()
    if df.empty:
        st.error("No capital-allocation data available.")
        return

    with st.container(border=True):
        st.plotly_chart(
            charts.treemap_chart(
                df,
                path=["pattern_label", "broad_sector", "company_name"],
                values="companies",
                title="Capital allocation patterns (latest per company)",
                color="pattern_label",
            ),
            width="stretch",
        )

    st.write("")
    theme.section("Drill-down", "Companies classified under the selected pattern.")
    patterns = sorted(df["pattern_label"].dropna().unique())
    pattern = st.selectbox("Capital-allocation pattern", patterns)
    drill = df[df["pattern_label"] == pattern][
        [
            "company_id",
            "company_name",
            "broad_sector",
            "year",
            "return_on_equity_pct",
            "market_cap_crore",
        ]
    ].sort_values("market_cap_crore", ascending=False, na_position="last")
    st.markdown(
        theme.badge(f"{len(drill)} companies in pattern", "maroon"),
        unsafe_allow_html=True,
    )
    st.write("")
    with st.container(border=True):
        st.dataframe(drill, width="stretch", hide_index=True)

    theme.footer()


main()

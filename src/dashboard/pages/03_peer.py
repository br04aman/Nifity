"""Screen 5.4 - Peer Comparison.

Select a peer group to view an eight-axis radar chart (selected company versus the
peer-group average) and a side-by-side metric table, with a year toggle.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

for _parent in Path(__file__).resolve().parents:
    if (_parent / "src" / "common.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from src.dashboard.utils import charts, db, theme  # noqa: E402

st.set_page_config(page_title="Peer Comparison", layout="wide")

# (column, axis label) for the eight-axis radar.
RADAR_METRICS: list[tuple[str, str]] = [
    ("return_on_equity_pct", "ROE"),
    ("return_on_capital_employed_pct", "ROCE"),
    ("net_profit_margin_pct", "Net margin"),
    ("debt_to_equity", "D/E"),
    ("free_cash_flow_cr", "FCF"),
    ("pat_cagr_5yr", "PAT CAGR 5yr"),
    ("revenue_cagr_5yr", "Revenue CAGR 5yr"),
    ("eps_cagr_5yr", "EPS CAGR 5yr"),
]

# Metrics where a lower value ranks better; their percentile is inverted.
INVERTED_METRICS: set[str] = {"debt_to_equity", "net_debt_to_ebitda"}

TABLE_METRICS: list[str] = [col for col, _ in RADAR_METRICS]


def _percentiles(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Percentile rank (0-1) of a series, optionally inverted."""
    s = pd.to_numeric(values, errors="coerce").astype(float)
    out = pd.Series(np.nan, index=s.index, dtype=float)
    n = int(s.notna().sum())
    if n == 0:
        return out
    if n == 1:
        out[s.notna()] = 0.5
        return out
    rank = s.rank(method="average", ascending=True)
    pr = (rank - 1.0) / (n - 1.0)
    return (1.0 - pr) if not higher_is_better else pr


def main() -> None:
    """Render the Peer Comparison screen."""
    theme.apply_theme()
    theme.page_header(
        "Peer Comparison",
        "Rank a company against its peer group across eight axes, on a "
        "percentile radar and a side-by-side metric table.",
    )

    groups = db.load_peer_groups()
    if groups.empty:
        st.error("No peer-group data available.")
        return

    group_name = st.selectbox("Peer group", sorted(groups["peer_group_name"].unique()))
    members = groups[groups["peer_group_name"] == group_name]

    ratios = db.load_financial_ratios().copy()
    ratios["year"] = ratios["year"].astype(str)
    member_ratios = ratios[ratios["company_id"].isin(members["company_id"])]

    years = sorted(member_ratios["year"].unique(), reverse=True)
    if not years:
        st.warning("No financial ratios recorded for this peer group.")
        return
    year = st.selectbox("Year", years)

    scoped = member_ratios[member_ratios["year"] == year].copy()
    names = db.company_name_map()
    scoped["company_name"] = scoped["company_id"].map(names)
    scoped = scoped.drop_duplicates(subset=["company_id"]).reset_index(drop=True)

    company_id = st.selectbox(
        "Company",
        sorted(scoped["company_id"].unique()),
        format_func=lambda c: f"{c} - {names.get(c, c)}",
    )

    percentiles = {
        column: _percentiles(scoped[column], column not in INVERTED_METRICS)
        for column, _ in RADAR_METRICS
    }
    selected = scoped.loc[scoped["company_id"] == company_id]
    if selected.empty:
        st.warning("Selected company has no data for this year.")
        return
    idx = selected.index[0]
    radar_values = [
        (float(percentiles[c].loc[idx]) * 100.0) if pd.notna(percentiles[c].loc[idx]) else 0.0
        for c, _ in RADAR_METRICS
    ]
    peer_avg = [
        (float(percentiles[c].mean()) * 100.0) if pd.notna(percentiles[c].mean()) else 0.0
        for c, _ in RADAR_METRICS
    ]

    benchmark = members[members["is_benchmark"] == 1]
    if not benchmark.empty:
        bname = names.get(benchmark.iloc[0]["company_id"], benchmark.iloc[0]["company_id"])
        theme.callout(
            "Peer benchmark",
            f"{bname} is the benchmark company for {group_name} in {year}.",
            tone="maroon",
        )
        st.write("")

    with st.container(border=True):
        st.plotly_chart(
            charts.radar_chart(
                [label for _, label in RADAR_METRICS],
                {names.get(company_id, company_id): radar_values, "Peer average": peer_avg},
                title=f"{names.get(company_id, company_id)} vs {group_name} ({year})",
            ),
            width="stretch",
        )

    st.write("")
    theme.section(
        f"Side-by-side metrics ({year})",
        "Percentile-ranked metrics for every member of the peer group.",
    )
    table = scoped[["company_id", "company_name", *TABLE_METRICS]].copy()
    table = table.merge(
        members[["company_id", "is_benchmark"]], on="company_id", how="left"
    )
    table["is_benchmark"] = table["is_benchmark"].fillna(0).astype(int)
    with st.container(border=True):
        st.dataframe(table, width="stretch", hide_index=True)

    theme.footer()


main()

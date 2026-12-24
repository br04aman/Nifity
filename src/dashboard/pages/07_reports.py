"""Screen 5.8 - Annual Reports.

Select a company and a year to open its annual-report PDF, with a status badge
showing whether the report is available or missing.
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

st.set_page_config(page_title="Annual Reports", layout="wide")

_MISSING = {"", "null", "nan", "none"}


def _is_link(value: object) -> bool:
    """Return True when a document value looks like a usable URL."""
    return isinstance(value, str) and value.strip().lower().startswith("http")


def main() -> None:
    """Render the Annual Reports screen."""
    theme.apply_theme()
    theme.page_header(
        "Annual Reports",
        "Open a company's annual-report filing for any year and check "
        "availability status across the index.",
    )

    documents = db.load_documents()
    if documents.empty:
        st.error("No document records available.")
        return

    companies = db.load_companies()
    names = db.company_name_map()

    total = len(documents)
    missing_total = int(
        documents["Annual_Report"]
        .map(lambda v: str(v).strip().lower() in _MISSING or v is None)
        .sum()
    )
    theme.stat_cards(
        [
            {"label": "Reports indexed", "value": f"{total}"},
            {"label": "Reports available", "value": f"{total - missing_total}"},
            {"label": "Reports missing", "value": f"{missing_total}", "accent": True},
        ]
    )
    st.write("")
    options = {
        f"{row.company_id} - {row.company_name}": row.company_id
        for row in companies.itertuples()
    }
    label = st.selectbox("Company", sorted(options))
    company_id = options[label]

    docs = (
        documents[documents["company_id"] == company_id]
        .sort_values("Year", ascending=False)
        .reset_index(drop=True)
    )
    if docs.empty:
        st.warning("No annual-report records for this company.")
        return

    year = st.selectbox("Year", docs["Year"].tolist())
    row = docs[docs["Year"] == year].iloc[0]
    report = row["Annual_Report"]

    theme.section(f"{names.get(company_id, company_id)} - {year}")
    if _is_link(report):
        st.link_button("Open annual report PDF", str(report).strip())
        st.caption(str(report).strip())
    else:
        st.error("Annual report missing for this year.")

    st.write("")
    theme.section("Report availability by year", "Filing status for the selected company.")
    status = docs.copy()
    status["status"] = status["Annual_Report"].map(
        lambda v: "Available" if _is_link(v) else "Missing"
    )
    with st.container(border=True):
        st.dataframe(
            status[["Year", "status", "Annual_Report"]],
            width="stretch",
            hide_index=True,
        )

    theme.footer()


main()

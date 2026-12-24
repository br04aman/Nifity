"""Screener output report — formatted PDF of the 6 preset screens (Module 8.4).

Run as a module to regenerate the screener report::

    python -m src.reports.screener_report

Output: ``reports/screener_report_<YYYYMMDD>.pdf``
"""

from __future__ import annotations

import pandas as pd
from reportlab.platypus import PageBreak, Paragraph, Spacer

from src import common
from src.reports import _common as C

logger = common.get_logger(__name__)

PREFERRED = [
    ("company_id", "Ticker"),
    ("company_name", "Company"),
    ("broad_sector", "Sector"),
    ("return_on_equity_pct", "ROE %"),
    ("return_on_capital_employed_pct", "ROCE %"),
    ("debt_to_equity", "D/E"),
    ("revenue_cagr_5yr", "Rev5 %"),
    ("pat_cagr_5yr", "PAT5 %"),
    ("composite_score", "Score"),
]
TOP_N = 25


def _table_for(df: pd.DataFrame) -> object:
    cols = [(c, label) for c, label in PREFERRED if c in df.columns]
    if "composite_score" in df.columns:
        df = df.sort_values("composite_score", ascending=False)
    df = df.head(TOP_N)
    header = [label for _, label in cols]
    rows = []
    for _, r in df.iterrows():
        row = []
        for c, _ in cols:
            v = r.get(c)
            if c == "company_name":
                row.append(str(v)[:26])
            elif c == "broad_sector":
                row.append(str(v)[:18])
            elif isinstance(v, float):
                row.append(C.num(v, 2 if "score" in c else 1))
            else:
                row.append(str(v))
        rows.append(row)
    width = 178 * C.mm / max(len(header), 1)
    return C.data_table(header, rows, widths=[width] * len(header))


def build(path=None) -> None:
    src = path or C.SCREENER_XLSX
    if not src.exists():
        logger.error("Screener output not found at %s — run the screener first", src)
        return
    xl = pd.ExcelFile(src)
    story = [C.banner("Investment Screener Report", f"Generated {C.date.today().isoformat()} | source: {src.name}")]
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "Results of the six preset screening strategies, ranked by composite score "
        "(50/30/20 profitability / cash-flow / growth weighting). Top 25 per screen.",
        C.S_BODY,
    ))
    story.append(PageBreak())

    for i, sheet in enumerate(xl.sheet_names):
        df = xl.parse(sheet)
        if df.empty:
            continue
        story.append(Paragraph(sheet.replace("_", " ").title(), C.S_H1))
        story.append(Paragraph(f"{len(df)} companies matched.", C.S_SMALL))
        story.append(Spacer(1, 4))
        story.append(_table_for(df))
        if i < len(xl.sheet_names) - 1:
            story.append(PageBreak())

    out = C.OUT_ROOT / f"screener_report_{C.today()}.pdf"
    doc = C.make_doc(out, "Investment Screener Report")
    doc.build(story, onFirstPage=C.footer, onLaterPages=C.footer)
    logger.info("Screener report written to %s", out)


def main() -> None:
    build()


if __name__ == "__main__":
    main()

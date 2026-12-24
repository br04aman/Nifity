"""Sector report generator — one PDF per broad sector (Module 8.3).

Run as a module to (re)generate all sector reports::

    python -m src.reports.sector_report

Output: ``reports/sector/<SECTOR>_report_<YYYYMMDD>.pdf``
"""

from __future__ import annotations

import re

import pandas as pd
from reportlab.lib import colors
from reportlab.platypus import Paragraph, Spacer

from src import common
from src.reports import _common as C

logger = common.get_logger(__name__)

KPI_COLS = [
    ("return_on_equity_pct", "ROE %"),
    ("return_on_capital_employed_pct", "ROCE %"),
    ("net_profit_margin_pct", "NPM %"),
    ("debt_to_equity", "D/E"),
    ("revenue_cagr_5yr", "Rev CAGR 5y %"),
    ("pat_cagr_5yr", "PAT CAGR 5y %"),
]


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")


def build_sector(sector: str, df: pd.DataFrame, mc: pd.DataFrame) -> None:
    """Write one sector report PDF."""
    story = []
    story.append(C.banner(f"{sector} Sector Report", f"{len(df)} companies | Generated {C.date.today().isoformat()}"))
    story.append(Spacer(1, 8))

    # Sector median KPI table.
    med_rows = []
    for col, label in KPI_COLS:
        med_rows.append([label, C.num(df[col].median(), 1)])
    story.append(Paragraph("Sector Median KPIs", C.S_H1))
    story.append(C.data_table(["Metric", "Median"], med_rows, widths=[60 * C.mm, 40 * C.mm]))
    story.append(Spacer(1, 10))

    # Company table sorted by ROE, best/worst highlighted.
    df = df.sort_values("return_on_equity_pct", ascending=False).reset_index(drop=True)
    header = ["Ticker", "Company", "ROE %", "ROCE %", "NPM %", "D/E", "Rev 5y %", "PAT 5y %", "Mkt Cap (Cr)"]
    mcmap = mc.set_index("company_id")["market_cap_crore"].to_dict() if not mc.empty else {}
    rows = []
    for _, r in df.iterrows():
        rows.append([
            r["company_id"],
            str(r.get("company_name", ""))[:26],
            C.num(r.get("return_on_equity_pct"), 1),
            C.num(r.get("return_on_capital_employed_pct"), 1),
            C.num(r.get("net_profit_margin_pct"), 1),
            C.num(r.get("debt_to_equity"), 2),
            C.num(r.get("revenue_cagr_5yr"), 1),
            C.num(r.get("pat_cagr_5yr"), 1),
            C.num(mcmap.get(r["company_id"]), 0),
        ])
    highlight = {}
    if len(rows) >= 1:
        highlight[1] = colors.HexColor("#D9F2DE")
    if len(rows) >= 2:
        highlight[len(rows)] = colors.HexColor("#F7D9D9")
    widths = [18 * C.mm, 38 * C.mm, 15 * C.mm, 16 * C.mm, 14 * C.mm, 13 * C.mm, 17 * C.mm, 17 * C.mm, 22 * C.mm]
    story.append(Paragraph("Companies in Sector (ranked by ROE; best green, worst red)", C.S_H1))
    story.append(C.data_table(header, rows, widths=widths, highlight_rows=highlight))

    out = C.SECTOR_DIR / f"{_slug(sector)}_report_{C.today()}.pdf"
    doc = C.make_doc(out, f"{sector} Sector Report")
    doc.build(story, onFirstPage=C.footer, onLaterPages=C.footer)


def main() -> None:
    uni = C.universe()
    latest = C.latest_ratios_full()
    mc = C.latest_market_cap()
    merged = uni.merge(latest, on="company_id", how="inner")
    C.SECTOR_DIR.mkdir(parents=True, exist_ok=True)

    count = 0
    for sector, df in merged.groupby("broad_sector"):
        if not sector:
            continue
        try:
            build_sector(str(sector), df.copy(), mc)
            count += 1
        except Exception as exc:  # pragma: no cover
            logger.error("Sector report failed for %s: %s", sector, exc)
    logger.info("Generated %d sector reports in %s", count, C.SECTOR_DIR)


if __name__ == "__main__":
    main()

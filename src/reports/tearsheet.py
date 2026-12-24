"""Company tearsheet generator — two-page PDF per company (Module 8.1).

Run as a module to (re)generate all 92 tearsheets::

    python -m src.reports.tearsheet

Output: ``reports/tearsheets/<TICKER>_tearsheet.pdf``
"""

from __future__ import annotations

import pandas as pd
from reportlab.lib import colors
from reportlab.platypus import PageBreak, Paragraph, Spacer, Table, TableStyle

from src import common
from src.reports import _common as C

logger = common.get_logger(__name__)

# CFO/CFI/CFF sign pattern -> plain-English capital-allocation description.
PATTERN_DESC = {
    "+--": "Reinvestor — funds operations growth from internal cash (healthy).",
    "+-+": "Growth funded by external capital — investing heavily while raising finance.",
    "++-": "Deleveraging — selling assets / releasing capital to repay debt.",
    "+++": "Cash accumulator — cash generated across all three activities.",
    "-,-,+": "Distress signal — operations burn cash funded by financing.",
    "---": "Severe distress — cash burn across all activities.",
    "-+-": "Asset sales used to repay debt — restructuring.",
    "-++": "Financing and asset sales fund an operating shortfall.",
}


def _pros_cons_map() -> dict[str, tuple[list[str], list[str]]]:
    """company_id -> (pros, cons) read from the NLP generator output."""
    path = common.ROOT / "output" / "pros_cons_generated.csv"
    if not path.exists():
        return {}
    df = pd.read_csv(path)
    out: dict[str, tuple[list[str], list[str]]] = {}
    for cid, g in df.groupby("company_id"):
        pros = g.loc[g["type"] == "pro", "text"].dropna().tolist()[:4]
        cons = g.loc[g["type"] == "con", "text"].dropna().tolist()[:4]
        out[str(cid)] = (pros, cons)
    return out


def _company_frames(tkr: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    pl = C.read_sql(
        "SELECT year, sales, net_profit, operating_profit, eps FROM profitandloss "
        "WHERE company_id=? ORDER BY year",
        (tkr,),
    )
    bs = C.read_sql(
        "SELECT year, fixed_assets, cwip, investments, other_asset, total_assets, "
        "equity_capital, reserves, borrowings, total_liabilities FROM balancesheet "
        "WHERE company_id=? ORDER BY year",
        (tkr,),
    )
    cf = C.read_sql(
        "SELECT year, operating_activity, investing_activity, financing_activity, net_cash_flow "
        "FROM cashflow WHERE company_id=? ORDER BY year",
        (tkr,),
    )
    ratios = C.read_sql(
        "SELECT year, return_on_equity_pct, return_on_capital_employed_pct FROM financial_ratios "
        "WHERE company_id=? ORDER BY year",
        (tkr,),
    )
    return pl, bs, cf, ratios


def _sign_pattern(latest_row: pd.Series) -> str:
    signs = []
    for col in ("cfo_sign", "cfi_sign", "cff_sign"):
        val = str(latest_row.get(col, "") or "").strip()
        signs.append(val[:1] if val[:1] in {"+", "-"} else "?")
    return "".join(signs)


def build_tearsheet(tkr: str, meta: pd.Series, latest: pd.Series, pros_cons: dict) -> None:
    """Write one 2-page tearsheet PDF for ``tkr``."""
    pl, bs, cf, ratios = _company_frames(tkr)
    story = []

    sector = meta.get("broad_sector") or "Unclassified"
    sub = meta.get("sub_sector") or ""
    story.append(C.banner(f"{meta.get('company_name', tkr)} ({tkr})", f"{sector} | {sub} | Latest period: {latest.get('year', 'n/a')}"))
    story.append(Spacer(1, 6))

    about = str(meta.get("about_company") or "").strip()
    if about:
        story.append(Paragraph(about[:520] + ("..." if len(about) > 520 else ""), C.S_SMALL))
        story.append(Spacer(1, 6))

    tiles = [
        ("ROE", C.pct(latest.get("return_on_equity_pct"))),
        ("ROCE", C.pct(latest.get("return_on_capital_employed_pct"))),
        ("Net Profit Margin", C.pct(latest.get("net_profit_margin_pct"))),
        ("Debt / Equity", C.xmul(latest.get("debt_to_equity"))),
        ("Revenue CAGR 5y", C.pct(latest.get("revenue_cagr_5yr"))),
        ("PAT CAGR 5y", C.pct(latest.get("pat_cagr_5yr"))),
    ]
    story.append(C.kpi_tiles(tiles, cols=3))
    story.append(Spacer(1, 8))

    # Page 1 charts: revenue/profit bars + ROE/ROCE trend.
    try:
        charts = Table(
            [[C.bar_revenue_profit(pl, 86), C.line_roe_roce(ratios, 86)]],
            colWidths=[90 * C.mm, 90 * C.mm],
        )
        charts.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(charts)
    except Exception as exc:  # pragma: no cover - chart is optional
        logger.warning("Tearsheet chart failed for %s: %s", tkr, exc)

    radar = C.RADAR_DIR / f"{tkr}_radar.png"
    if radar.exists():
        try:
            from reportlab.platypus import Image

            story.append(Spacer(1, 10))
            story.append(Paragraph("Peer Radar", C.S_H2))
            story.append(Image(str(radar), width=100 * C.mm, height=100 * C.mm))
        except Exception as exc:  # pragma: no cover
            logger.warning("Radar embed failed for %s: %s", tkr, exc)

    story.append(PageBreak())

    # Page 2: balance sheet composition + cash flow + capital pattern + pros/cons.
    story.append(C.banner(f"{tkr} — Financial Strength", sector))
    story.append(Spacer(1, 6))
    story.append(Paragraph("Balance Sheet Composition", C.S_H2))
    try:
        story.append(C.stacked_balance_sheet(bs, 175))
    except Exception as exc:  # pragma: no cover
        logger.warning("BS chart failed for %s: %s", tkr, exc)
    story.append(Spacer(1, 6))
    story.append(Paragraph("Cash Flow Statement", C.S_H2))
    try:
        story.append(C.bar_cashflow(cf, 175))
    except Exception as exc:  # pragma: no cover
        logger.warning("CF chart failed for %s: %s", tkr, exc)
    story.append(Spacer(1, 8))

    pattern = str(latest.get("capital_allocation_pattern") or "n/a")
    sign_pat = _sign_pattern(latest)
    desc = PATTERN_DESC.get(sign_pat, "")
    story.append(Paragraph("Capital Allocation", C.S_H2))
    story.append(Paragraph(f"<b>Pattern:</b> {pattern} &nbsp; <b>Signs (CFO/CFI/CFF):</b> {sign_pat}. {desc}", C.S_BODY))
    story.append(Spacer(1, 6))

    pros, cons = pros_cons.get(tkr, ([], []))
    if pros or cons:
        rows = []
        for i in range(max(len(pros), len(cons))):
            rows.append([
                pros[i] if i < len(pros) else "",
                cons[i] if i < len(cons) else "",
            ])
        tbl = C.data_table(["Positives", "Risks"], rows, widths=[90 * C.mm, 90 * C.mm])
        story.append(Paragraph("Qualitative Insights", C.S_H2))
        story.append(tbl)

    out = C.TEARSHEET_DIR / f"{tkr}_tearsheet.pdf"
    doc = C.make_doc(out, f"{tkr} Tearsheet")
    doc.build(story, onFirstPage=C.footer, onLaterPages=C.footer)


def main() -> None:
    meta_all = C.universe().set_index("company_id")
    latest_all = C.latest_ratios_full().set_index("company_id")
    pros_cons = _pros_cons_map()
    C.TEARSHEET_DIR.mkdir(parents=True, exist_ok=True)

    count = 0
    for tkr in meta_all.index:
        if tkr not in latest_all.index:
            logger.warning("No KPI row for %s — skipped", tkr)
            continue
        try:
            build_tearsheet(tkr, meta_all.loc[tkr], latest_all.loc[tkr], pros_cons)
            count += 1
        except Exception as exc:  # pragma: no cover
            logger.error("Tearsheet failed for %s: %s", tkr, exc)
    logger.info("Generated %d tearsheets in %s", count, C.TEARSHEET_DIR)


if __name__ == "__main__":
    main()

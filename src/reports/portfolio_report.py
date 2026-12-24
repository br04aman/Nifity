"""Portfolio summary generator — all 92 companies in one PDF (Module 8.2).

Run as a module to regenerate the portfolio summary::

    python -m src.reports.portfolio_report

Output: ``reports/portfolio/portfolio_summary_<YYYYMMDD>.pdf``
"""

from __future__ import annotations

import pandas as pd
from reportlab.platypus import PageBreak, Paragraph, Spacer

from src import common
from src.reports import _common as C

logger = common.get_logger(__name__)


def _cover(uni: pd.DataFrame, latest: pd.DataFrame, mc: pd.DataFrame) -> list:
    story = [C.banner("Nifty 100 — Portfolio Summary", f"Generated {C.date.today().isoformat()} | {len(uni)} companies")]
    story.append(Spacer(1, 10))
    try:
        med_pe = C.num(mc["pe_ratio"].median(), 1)
    except Exception:
        med_pe = "n/a"
    tiles = [
        ("Companies", str(len(uni))),
        ("Avg ROE", C.pct(latest["return_on_equity_pct"].mean())),
        ("Avg ROCE", C.pct(latest["return_on_capital_employed_pct"].mean())),
        ("Median P/E", med_pe),
        ("Sectors", str(uni["broad_sector"].nunique())),
        ("Debt-free", str(int((latest["debt_to_equity"].fillna(9) <= 0.0001).sum()))),
    ]
    story.append(C.kpi_tiles(tiles, cols=3))
    story.append(Spacer(1, 12))
    story.append(Paragraph("This document summarises all 92 constituents of the Nifty 100 universe. "
                           "The summary table is followed by a one-page brief for every company.", C.S_BODY))
    story.append(PageBreak())
    return story


def build(uni: pd.DataFrame, latest: pd.DataFrame, mc: pd.DataFrame, ratios_hist: dict) -> None:
    story = _cover(uni, latest, mc)

    # ----- Full summary table over all 92 companies -----
    lmap = latest.set_index("company_id")
    story.append(Paragraph("Universe Summary", C.S_H1))
    header = ["Ticker", "Company", "Sector", "ROE %", "ROCE %", "NPM %", "D/E", "RevCAGR5 %", "Trend"]
    rows = []
    for _, r in uni.iterrows():
        cid = r["company_id"]
        if cid not in lmap.index:
            continue
        lr = lmap.loc[cid]
        arrow = C.trend_arrow(ratios_hist.get(cid, pd.Series(dtype=float)))
        rows.append([
            cid,
            str(r.get("company_name", ""))[:24],
            str(r.get("broad_sector", ""))[:18],
            C.num(lr.get("return_on_equity_pct"), 1),
            C.num(lr.get("return_on_capital_employed_pct"), 1),
            C.num(lr.get("net_profit_margin_pct"), 1),
            C.num(lr.get("debt_to_equity"), 2),
            C.num(lr.get("revenue_cagr_5yr"), 1),
            arrow,
        ])
    widths = [16 * C.mm, 40 * C.mm, 30 * C.mm, 15 * C.mm, 16 * C.mm, 14 * C.mm, 12 * C.mm, 18 * C.mm, 12 * C.mm]
    story.append(C.data_table(header, rows, widths=widths))
    story.append(PageBreak())

    # ----- One page per company -----
    for _, r in uni.iterrows():
        cid = r["company_id"]
        if cid not in lmap.index:
            continue
        lr = lmap.loc[cid]
        story.append(C.banner(f"{r.get('company_name', cid)} ({cid})",
                              f"{r.get('broad_sector', '')} | {r.get('sub_sector', '')} | {lr.get('year', '')}"))
        story.append(Spacer(1, 8))
        tiles = [
            ("ROE", C.pct(lr.get("return_on_equity_pct"))),
            ("ROCE", C.pct(lr.get("return_on_capital_employed_pct"))),
            ("NPM", C.pct(lr.get("net_profit_margin_pct"))),
            ("D/E", C.xmul(lr.get("debt_to_equity"))),
            ("Rev CAGR 5y", C.pct(lr.get("revenue_cagr_5yr"))),
            ("PAT CAGR 5y", C.pct(lr.get("pat_cagr_5yr"))),
        ]
        story.append(C.kpi_tiles(tiles, cols=3))
        story.append(Spacer(1, 10))
        arrow = C.trend_arrow(ratios_hist.get(cid, pd.Series(dtype=float)))
        story.append(Paragraph(
            f"<b>ROE 3-year trend:</b> {arrow} &nbsp;&nbsp; "
            f"<b>Capital allocation:</b> {lr.get('capital_allocation_pattern', 'n/a')} &nbsp;&nbsp; "
            f"<b>FCF:</b> {C.num(lr.get('free_cash_flow_cr'), 0)} Cr &nbsp;&nbsp; "
            f"<b>Dividend payout:</b> {C.pct(lr.get('dividend_payout_ratio_pct'))}",
            C.S_BODY,
        ))
        story.append(PageBreak())

    out = C.PORTFOLIO_DIR / f"portfolio_summary_{C.today()}.pdf"
    doc = C.make_doc(out, "Nifty 100 Portfolio Summary")
    doc.build(story, onFirstPage=C.footer, onLaterPages=C.footer)


def main() -> None:
    uni = C.universe()
    latest = C.latest_ratios_full()
    mc = C.latest_market_cap()
    hist = C.read_sql("SELECT company_id, year, return_on_equity_pct FROM financial_ratios ORDER BY year")
    ratios_hist = {
        cid: g["return_on_equity_pct"] for cid, g in hist.groupby("company_id")
    }
    C.PORTFOLIO_DIR.mkdir(parents=True, exist_ok=True)
    build(uni, latest, mc, ratios_hist)
    logger.info("Portfolio summary written to %s", C.PORTFOLIO_DIR)


if __name__ == "__main__":
    main()

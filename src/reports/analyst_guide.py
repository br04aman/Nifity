"""Analyst guide generator (deliverable D-22 / acceptance criterion AC-20).

Builds ``docs/analyst_guide.pdf`` — a 10–15 page handbook covering the
financial screener, the Streamlit dashboard, the KPI reference, the PDF
report suite and the REST API.

Run as a module::

    python -m src.reports.analyst_guide
"""

from __future__ import annotations

from reportlab.platypus import PageBreak, Paragraph, Spacer

from src import common
from src.reports import _common as C

OUTFILE = common.ROOT / "docs" / "analyst_guide.pdf"

# ---------------------------------------------------------------------------
# Reference content
# ---------------------------------------------------------------------------
KPI_ROWS = [
    ["Net Profit Margin", "Profitability", "net_profit / sales x 100", "&gt;10% good; &gt;20% excellent"],
    ["Operating Profit Margin", "Profitability", "operating_profit / sales x 100", "&gt;15% good; &gt;25% excellent"],
    ["EBIT Margin", "Profitability", "(operating_profit - depreciation) / sales x 100", "&gt;12% preferred"],
    ["Return on Equity (ROE)", "Returns", "net_profit / (equity + reserves) x 100", "&gt;15% good; &gt;20% excellent"],
    ["Return on Capital Employed (ROCE)", "Returns", "EBIT / (equity + reserves + borrowings) x 100", "&gt;15% good; &gt;25% excellent"],
    ["Return on Assets (ROA)", "Returns", "net_profit / total_assets x 100", "&gt;5% good; &gt;10% excellent"],
    ["Debt-to-Equity (D/E)", "Leverage", "borrowings / (equity + reserves)", "&lt;1.0 healthy; &lt;0.5 conservative"],
    ["Interest Coverage (ICR)", "Leverage", "(op_profit + other_income) / interest", "&gt;3x safe; &gt;5x strong"],
    ["Net Debt", "Leverage", "borrowings - investments - cash", "&lt;0 = net cash positive"],
    ["Net Debt / EBITDA", "Leverage", "net_debt / operating_profit", "&lt;2x healthy; &gt;4x stressed"],
    ["Asset Turnover", "Efficiency", "sales / total_assets", "&gt;1x efficient; &gt;2x asset-light"],
    ["Fixed Asset Turnover", "Efficiency", "sales / fixed_assets", "&gt;3x good"],
    ["Working Capital Days", "Efficiency", "(other_asset - other_liabilities) / sales x 365", "lower is better; &gt;180 slow"],
    ["Revenue CAGR (3yr)", "Growth", "(sales_t / sales_t-3)^(1/3) - 1", "&gt;10% healthy; &gt;20% fast"],
    ["Revenue CAGR (5yr)", "Growth", "(sales_t / sales_t-5)^(1/5) - 1", "&gt;12% healthy; &gt;25% strong"],
    ["PAT CAGR (3yr)", "Growth", "(pat_t / pat_t-3)^(1/3) - 1", "&gt;15% healthy; &gt;25% strong"],
    ["PAT CAGR (5yr)", "Growth", "(pat_t / pat_t-5)^(1/5) - 1", "&gt;15% healthy; &gt;30% excellent"],
    ["EPS CAGR (5yr)", "Growth", "(eps_t / eps_t-5)^(1/5) - 1", "&gt;12% healthy"],
    ["Free Cash Flow (FCF)", "Cash Quality", "operating_activity + investing_activity", "&gt;0 generating cash"],
    ["CFO / PAT Ratio", "Cash Quality", "operating_activity / net_profit", "&gt;1.0 high quality; &lt;0.5 accrual risk"],
    ["CapEx Intensity", "Cash Quality", "abs(investing_activity) / sales x 100", "&lt;3% asset-light; &gt;8% capital intensive"],
    ["FCF Conversion", "Cash Quality", "FCF / operating_profit x 100", "&gt;60% efficient; &lt;30% heavy"],
    ["FCF Yield", "Valuation", "FCF / market_cap_crore x 100", "higher is better"],
    ["Price / Earnings (P/E)", "Valuation", "market_cap / net_profit", "sector-relative"],
    ["Price / Book (P/B)", "Valuation", "market_cap / (equity + reserves)", "sector-relative"],
    ["EV / EBITDA", "Valuation", "(market_cap + net_debt) / operating_profit", "&lt;10x attractive"],
    ["Dividend Yield", "Valuation", "dividend / market_cap x 100", "&gt;1% income"],
    ["Dividend Payout", "Valuation", "dividend / net_profit x 100", "&lt;80% sustainable"],
]

PRESET_ROWS = [
    ["Quality Compounder", "ROE &gt; 15%, D/E &lt; 1.0, FCF &gt; 0, Revenue CAGR 5yr &gt; 10%", "Composite score"],
    ["Value Pick", "P/E &lt; 20, P/B &lt; 3.0, D/E &lt; 2.0, Dividend Yield &gt; 1%", "FCF yield"],
    ["Growth Accelerator", "PAT CAGR 5yr &gt; 20%, Revenue CAGR 5yr &gt; 15%, D/E &lt; 2.0", "PAT CAGR 5yr"],
    ["Dividend Champion", "Dividend Yield &gt; 2%, Payout &lt; 80%, FCF &gt; 0", "Dividend yield"],
    ["Debt-Free Blue Chip", "D/E = 0, ROE &gt; 12%, Revenue &gt; 5,000 Cr", "ROE"],
    ["Turnaround Watch", "Revenue CAGR 3yr &gt; 10%, FCF &gt; 0", "Revenue CAGR 3yr"],
]

WEIGHT_ROWS = [
    ["Profitability", "35%", "ROE (15%), ROCE (10%), NPM (10%)"],
    ["Cash Quality", "30%", "FCF CAGR 5yr (15%), CFO/PAT (10%), FCF &gt; 0 flag (5%)"],
    ["Growth", "20%", "Revenue CAGR 5yr (10%), PAT CAGR 5yr (10%)"],
    ["Leverage", "15%", "D/E score (10%), ICR score (5%)"],
]

SCREEN_ROWS = [
    ["5.1", "Home / Overview", "app.py", "Portfolio KPIs, market-health banner, sector donut", "-"],
    ["5.2", "Company Profile", "01_profile.py", "Full P&L, BS, CF and KPI history for one ticker", "Tearsheet PDF"],
    ["5.3", "Financial Screener", "02_screener.py", "Ten metric sliders + preset screeners, live table", "CSV / Excel"],
    ["5.4", "Peer Comparison", "03_peer.py", "Percentile ranking vs peer group, radar overlay", "PNG / Excel"],
    ["5.5", "Trend Analysis", "04_trend.py", "Multi-metric time-series overlay (up to 3 metrics)", "CSV"],
    ["5.6", "Sector Analysis", "05_sector.py", "Sector bubble chart and KPI table", "PNG"],
    ["5.7", "Capital Allocation", "06_capital.py", "CFO/CFI/CFF pattern map by year", "CSV"],
    ["5.8", "Annual Reports", "07_reports.py", "Annual-report link and availability status", "-"],
]

API_ROWS = [
    ["GET /api/v1/companies", "List companies with sector classification"],
    ["GET /api/v1/companies/{ticker}", "Company profile"],
    ["GET /api/v1/companies/{ticker}/pl", "Profit and loss history"],
    ["GET /api/v1/companies/{ticker}/bs", "Balance sheet history"],
    ["GET /api/v1/companies/{ticker}/cashflow", "Cash-flow history"],
    ["GET /api/v1/companies/{ticker}/ratios", "Computed KPI history"],
    ["GET /api/v1/screener", "Filter by min/max KPI thresholds"],
    ["GET /api/v1/peers/{group_name}", "Peer group members and percentiles"],
    ["GET /api/v1/companies/{ticker}/peers/compare", "Company vs peer averages"],
    ["GET /api/v1/sectors", "List broad sectors"],
    ["GET /api/v1/sectors/{sector}/companies", "Companies in a sector"],
    ["GET /api/v1/companies/{ticker}/tearsheet", "Tearsheet metadata / link"],
    ["GET /api/v1/market-cap/{ticker}", "Market-capitalisation history"],
    ["GET /api/v1/portfolio/stats", "Portfolio-wide statistics"],
    ["GET /api/v1/companies/{ticker}/documents", "Annual-report documents"],
    ["GET /api/v1/health", "Health check with per-table row counts"],
]


def _p(text: str, style=None):
    return Paragraph(text, style or C.S_BODY)


def _bullets(items: list[str]):
    return [_p("&bull;&nbsp;&nbsp;" + t) for t in items]


def _live_facts() -> dict:
    """Small set of live coverage facts used on the data-model page."""
    try:
        n_companies = int(C.read_sql("SELECT COUNT(*) AS c FROM companies").iloc[0, 0])
        n_sectors = int(C.read_sql("SELECT COUNT(DISTINCT broad_sector) AS c FROM sectors").iloc[0, 0])
        yr = C.read_sql("SELECT MIN(year) AS a, MAX(year) AS b FROM profitandloss").iloc[0]
        return {"n_companies": n_companies, "n_sectors": n_sectors, "y0": yr["a"], "y1": yr["b"]}
    except Exception:  # pragma: no cover - guide still renders without a DB
        return {"n_companies": 92, "n_sectors": 10, "y0": "2014-03", "y1": "2024-03"}


def _cover() -> list:
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Spacer as _S

    big = ParagraphStyle("coverBig", fontName=C.FONT_B, fontSize=30, leading=36, textColor=C.NAVY)
    sub = ParagraphStyle("coverSub", fontName=C.FONT, fontSize=15, leading=20, textColor=C.MAROON)
    meta = ParagraphStyle("coverMeta", fontName=C.FONT, fontSize=10.5, leading=16, textColor=C.GREY)
    return [
        _S(1, 60 * mm),
        _p("Analyst Guide", big),
        _p("Nifty 100 Financial Intelligence Platform", sub),
        _S(1, 10 * mm),
        C.banner("Financial Screener &amp; Dashboard Handbook", "Version 1.0  |  Internal use only"),
        _S(1, 12 * mm),
        _p(f"Universe: {_live_facts()['n_companies']} Nifty-100 companies", meta),
        _p("Document: analyst_guide.pdf", meta),
        _p("Classification: Confidential - Data Analytics Division", meta),
        PageBreak(),
    ]


def _toc() -> list:
    items = [
        "1. Introduction and Platform Overview",
        "2. Data Model and Universe Coverage",
        "3. KPI Reference",
        "4. Screener Guide - Presets and Composite Score",
        "5. Screener Guide - Custom Screens and Exports",
        "6. Dashboard Navigation",
        "7. Analytical Report Suite",
        "8. REST API Quick Reference",
        "9. Data Quality, Troubleshooting and Glossary",
    ]
    story = [_p("Table of Contents", C.S_TITLE), Spacer(1, 8)]
    for it in items:
        story.append(_p(it))
    story.append(PageBreak())
    return story


def _intro() -> list:
    story = [_p("1. Introduction and Platform Overview", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p(
            "The Nifty 100 Financial Intelligence Platform turns four years of public "
            "filings for the Nifty-100 universe into a single, queryable analytics stack. "
            "An ETL layer normalises and validates the source workbooks, a ratio engine "
            "derives the KPIs, and a set of analytical and presentation layers (screener, "
            "peer comparison, valuation, cash-flow intelligence, NLP, clustering, dashboard, "
            "PDF reports and a REST API) expose the results to analysts and downstream systems."
        ),
        Spacer(1, 6),
        _p("The platform is organised into eleven modules:", C.S_H2),
    ]
    story += _bullets([
        "<b>Module 1 - ETL</b>: load, normalise and validate the twelve source workbooks into SQLite.",
        "<b>Module 2 - KPI Ratio Engine</b>: compute 14 ratio columns across the full history.",
        "<b>Module 3 - Screener</b>: six preset screeners plus a custom filter builder.",
        "<b>Module 4 - Peer Comparison</b>: percentile ranking across eleven peer groups.",
        "<b>Module 5 - Streamlit Dashboard</b>: eight interactive screens.",
        "<b>Module 6 - Valuation</b>: P/E, P/B, EV/EBITDA with warning flags.",
        "<b>Module 7 - Cash-Flow Intelligence</b>: CFO quality, FCF CAGR and distress alerts.",
        "<b>Module 8 - PDF Reports</b>: tearsheets, sector, portfolio and screener reports.",
        "<b>Module 9 - NLP</b>: rule-triggered pros and cons with a confidence score.",
        "<b>Module 10 - Clustering</b>: five company archetypes via KMeans.",
        "<b>Module 11 - REST API</b>: sixteen endpoints plus an exported OpenAPI schema.",
    ])
    story += [
        Spacer(1, 8),
        _p("How to run the pipeline", C.S_H2),
        _p("Every stage is exposed as a Make target so the whole pipeline can be rebuilt:"),
        Spacer(1, 4),
        C.data_table(
            ["Command", "Action"],
            [
                ["make load", "Load and validate source workbooks into data/nifty100.db"],
                ["make ratios", "Recompute the financial_ratios table"],
                ["make screener", "Run the six preset screeners to output/screener_output.xlsx"],
                ["make peer", "Rebuild peer percentiles and radar charts"],
                ["make report", "Regenerate all PDF reports"],
                ["make api", "Serve the FastAPI application with uvicorn"],
                ["make dashboard", "Launch the Streamlit dashboard"],
            ],
            widths=[45 * C.mm, 135 * C.mm],
        ),
        PageBreak(),
    ]
    return story


def _data_model() -> list:
    f = _live_facts()
    story = [_p("2. Data Model and Universe Coverage", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p(
            f"The platform stores everything in a single SQLite database, data/nifty100.db. "
            f"The companies table holds {f['n_companies']} Nifty-100 constituents across "
            f"{f['n_sectors']} broad sectors; the time-series tables span {f['y0']} to {f['y1']}."
        ),
        Spacer(1, 6),
        _p("Core tables", C.S_H2),
        C.data_table(
            ["Table", "Contents"],
            [
                ["companies", "Ticker PK, name, description, source ratios"],
                ["profitandloss", "Revenue, operating profit, net profit by year"],
                ["balancesheet", "Assets, liabilities, equity by year"],
                ["cashflow", "CFO, CFI, CFF by year"],
                ["financial_ratios", "14 computed KPI columns per company-year"],
                ["sectors", "Broad sector, sub-sector, index weight"],
                ["market_cap", "Market capitalisation history"],
                ["peer_groups / peer_percentiles", "Peer membership and score percentiles"],
                ["documents / analysis / prosandcons", "Annual reports, parsed highlights, NLP output"],
                ["capital_allocation", "CFO/CFI/CFF pattern label per company-year"],
            ],
            widths=[62 * C.mm, 118 * C.mm],
        ),
        Spacer(1, 8),
        _p("Reading the data", C.S_H2),
        _p(
            "All analytical code goes through src/common.py, which resolves paths and exposes "
            "read_sql() for parameter-free DataFrame queries. Reports and the dashboard reuse "
            "the same helpers so a single definition of a metric is shared everywhere."
        ),
        PageBreak(),
    ]
    return story


def _kpi_reference() -> list:
    story = [_p("3. KPI Reference", C.S_TITLE), Spacer(1, 6)]
    story.append(
        _p(
            "The ratio engine derives the metrics below from the normalised statements. "
            "Edge cases (zero denominators, negative equity, missing history) return a null "
            "value plus a warning flag rather than a misleading number."
        )
    )
    story.append(Spacer(1, 6))
    story.append(C.data_table(["KPI", "Category", "Formula", "Benchmark"], KPI_ROWS,
                              widths=[40 * C.mm, 26 * C.mm, 66 * C.mm, 48 * C.mm]))
    story.append(PageBreak())
    return story


def _screener_presets() -> list:
    story = [_p("4. Screener Guide - Presets and Composite Score", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p(
            "The screener is driven entirely by config/screener_config.yaml, so analysts can "
            "adjust thresholds without touching code. Six presets ship out of the box."
        ),
        Spacer(1, 6),
        _p("Preset screeners", C.S_H2),
        C.data_table(["Preset", "Filter criteria", "Ranked by"], PRESET_ROWS,
                     widths=[40 * C.mm, 106 * C.mm, 34 * C.mm]),
        Spacer(1, 10),
        _p("Composite score", C.S_H2),
        _p(
            "Each metric is winsorised at P10-P90 and scaled to 0-100, then combined into a "
            "single composite score. The four dimensions are weighted as follows."
        ),
        Spacer(1, 4),
        C.data_table(["Dimension", "Weight", "Inputs"], WEIGHT_ROWS, widths=[36 * C.mm, 20 * C.mm, 124 * C.mm]),
        Spacer(1, 8),
        _p(
            "The leverage dimension uses piecewise-linear control points: D/E of 0 maps to 100 "
            "and 5 maps to 0; ICR above 10 maps to 100 and below 1.5 maps to 0. A CAGR flagged "
            "as a turnaround scores zero rather than a negative value."
        ),
        PageBreak(),
    ]
    return story


def _screener_custom() -> list:
    story = [_p("5. Screener Guide - Custom Screens and Exports", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p("Running a preset", C.S_H2),
        _p(
            "Run make screener (or python -m src.analytics.screener) to evaluate all presets. "
            "Results are written to output/screener_output.xlsx with one sheet per preset plus "
            "a composite sheet covering the full universe."
        ),
        Spacer(1, 6),
        _p("From the dashboard", C.S_H2),
    ]
    story += _bullets([
        "Open the Financial Screener screen (5.3).",
        "Choose a preset from the sidebar, or move the ten metric sliders to build a custom screen.",
        "Set max D/E and minimum ROE to reproduce the quality screen (ROE &gt; 15, D/E &lt; 1).",
        "Click <b>Download CSV</b> to export the filtered table with correct headers.",
    ])
    story += [
        Spacer(1, 8),
        _p("Adding a new preset", C.S_H2),
        _p(
            "Append a block to presets in config/screener_config.yaml with a label, description, "
            "filters mapping metric names to min/max thresholds, and a rank_by field. The engine "
            "validates thresholds against the 15 supported filter metrics on load and rejects "
            "unknown metric names."
        ),
        Spacer(1, 8),
        _p("Interpreting results", C.S_H2),
        C.data_table(
            ["Column", "Meaning"],
            [
                ["composite_score", "0-100 blended rank across profitability, cash, growth and leverage"],
                ["rank", "Position within the preset result set (1 = best)"],
                ["Sector median", "Contextual benchmark shown alongside each row"],
            ],
            widths=[50 * C.mm, 130 * C.mm],
        ),
        PageBreak(),
    ]
    return story


def _dashboard() -> list:
    story = [_p("6. Dashboard Navigation", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p(
            "The dashboard is a Streamlit application rooted at src/dashboard/app.py. Launch it "
            "with make dashboard, then browse to http://localhost:8501. The eight screens are "
            "listed on the left navigation pane."
        ),
        Spacer(1, 6),
        C.data_table(["#", "Screen", "Source", "Purpose", "Export"], SCREEN_ROWS,
                     widths=[10 * C.mm, 30 * C.mm, 26 * C.mm, 90 * C.mm, 24 * C.mm]),
        Spacer(1, 10),
        _p("Typical workflow", C.S_H2),
    ]
    story += _bullets([
        "Start on <b>Home</b> to read the portfolio health banner and sector composition.",
        "Use <b>Financial Screener</b> to shortlist candidates, then export the CSV.",
        "Open <b>Company Profile</b> for a full statement history and a downloadable tearsheet.",
        "Compare the shortlist on <b>Peer Comparison</b> and <b>Trend Analysis</b>.",
        "Use <b>Sector Analysis</b> and <b>Capital Allocation</b> to validate context.",
        "Open <b>Annual Reports</b> to jump to the source filing.",
    ])
    story.append(PageBreak())
    return story


def _reports() -> list:
    story = [_p("7. Analytical Report Suite", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p(
            "Four report generators live under src/reports/. All share a common styling module "
            "(Times family, navy #17365D and maroon #8F1118) so the output is consistent."
        ),
        Spacer(1, 6),
        C.data_table(
            ["Report", "Generator", "Output"],
            [
                ["Company tearsheet", "src/reports/tearsheet.py", "reports/tearsheets/&lt;TICKER&gt;_tearsheet.pdf (2 pages each)"],
                ["Sector report", "src/reports/sector_report.py", "reports/sector/&lt;SECTOR&gt;_report_&lt;DATE&gt;.pdf"],
                ["Portfolio summary", "src/reports/portfolio_report.py", "reports/portfolio/portfolio_summary_&lt;DATE&gt;.pdf"],
                ["Screener report", "src/reports/screener_report.py", "reports/screener_report_&lt;DATE&gt;.pdf"],
            ],
            widths=[36 * C.mm, 52 * C.mm, 92 * C.mm],
        ),
        Spacer(1, 8),
        _p("Tearsheet anatomy", C.S_H2),
        _p(
            "Page one shows the company banner, a short business description, six headline KPI "
            "tiles, a revenue/profit bar chart and an ROE/ROCE trend line. Page two carries the "
            "balance-sheet composition, the cash-flow chart, the capital-allocation pattern, the "
            "generated pros and cons, and a peer radar chart."
        ),
        Spacer(1, 6),
        _p("Regenerating reports", C.S_H2),
        _p("Run make report to rebuild every PDF from the current database state."),
        PageBreak(),
    ]
    return story


def _api() -> list:
    story = [_p("8. REST API Quick Reference", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p(
            "The FastAPI application (src/api/main.py) exposes sixteen read-only endpoints under "
            "/api/v1. Launch with make api; interactive docs are served at /docs and the schema "
            "is exported to docs/openapi.json."
        ),
        Spacer(1, 6),
        C.data_table(["Endpoint", "Description"], API_ROWS, widths=[78 * C.mm, 102 * C.mm]),
        Spacer(1, 8),
        _p("Example", C.S_H2),
        _p(
            "curl http://localhost:8000/api/v1/health returns HTTP 200 with per-table row counts "
            "for all ten core tables. Filter the screener with query parameters such as "
            "?min_roe=15&amp;max_de=1."
        ),
        PageBreak(),
    ]
    return story


def _dq() -> list:
    story = [_p("9. Data Quality, Troubleshooting and Glossary", C.S_TITLE), Spacer(1, 6)]
    story += [
        _p("Data-quality rules", C.S_H2),
        _p(
            "Sixteen validation rules run at load time and write their findings to "
            "output/validation_failures.csv. CRITICAL failures block a row; WARNING and INFO "
            "findings are recorded for review. Every row carries rule_id, severity, company_id, "
            "year, field and issue."
        ),
        Spacer(1, 6),
        _p("Troubleshooting", C.S_H2),
        C.data_table(
            ["Symptom", "Resolution"],
            [
                ["Dashboard shows no data", "Populate data/nifty100.db (make load) before launching."],
                ["A KPI reads n/a", "The denominator was zero or history was too short; check the edge-case flag."],
                ["Screener returns nothing", "Loosen the metric sliders or pick a different preset."],
                ["Report charts look empty", "Confirm the company has rows in profitandloss / cashflow."],
            ],
            widths=[54 * C.mm, 126 * C.mm],
        ),
        Spacer(1, 8),
        _p("Glossary", C.S_H2),
        C.data_table(
            ["Term", "Definition"],
            [
                ["CAGR", "Compound annual growth rate over a fixed number of years."],
                ["Turnaround", "Flag raised when the base period is negative and the end period is positive."],
                ["Composite score", "Blended 0-100 ranking across profitability, cash, growth and leverage."],
                ["Pattern (capital allocation)", "Sign combination of CFO, CFI and CFF for a company-year."],
                ["Cluster", "One of five KMeans archetypes assigned to each company."],
            ],
            widths=[46 * C.mm, 134 * C.mm],
        ),
        Spacer(1, 10),
        _p("End of guide.", C.S_SMALL),
    ]
    return story


def build() -> None:
    """Assemble and write the analyst guide PDF."""
    story: list = []
    story += _cover()
    story += _toc()
    story += _intro()
    story += _data_model()
    story += _kpi_reference()
    story += _screener_presets()
    story += _screener_custom()
    story += _dashboard()
    story += _reports()
    story += _api()
    story += _dq()

    doc = C.make_doc(OUTFILE, "Analyst Guide - Nifty 100 Financial Intelligence Platform")
    doc.build(story, onFirstPage=C.footer, onLaterPages=C.footer)


def main() -> None:
    build()
    print(f"Wrote {OUTFILE}")


if __name__ == "__main__":
    main()

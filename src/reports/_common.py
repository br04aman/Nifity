"""Shared helpers for the PDF report generator (Module 8).

Centralises styling (Times family, Navy #17365D / Maroon #8F1118), database
access, number formatting and matplotlib chart rendering so the four report
modules stay small and consistent.
"""

from __future__ import annotations

import io
from datetime import date

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Flowable, Image, Paragraph, SimpleDocTemplate, Table, TableStyle

from src import common

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
OUT_ROOT = common.ROOT / "reports"
TEARSHEET_DIR = OUT_ROOT / "tearsheets"
SECTOR_DIR = OUT_ROOT / "sector"
PORTFOLIO_DIR = OUT_ROOT / "portfolio"
RADAR_DIR = OUT_ROOT / "radar_charts"
SCREENER_XLSX = common.ROOT / "output" / "screener_output.xlsx"

# ---------------------------------------------------------------------------
# Palette & typography
# ---------------------------------------------------------------------------
NAVY = colors.HexColor("#17365D")
MAROON = colors.HexColor("#8F1118")
LIGHT = colors.HexColor("#EAEFF5")
LIGHT2 = colors.HexColor("#F5F7FA")
GREY = colors.HexColor("#5A5A5A")
GREEN = colors.HexColor("#1E7B34")
RED = colors.HexColor("#B22222")

FONT = "Times-Roman"
FONT_B = "Times-Bold"
FONT_I = "Times-Italic"

S_TITLE = ParagraphStyle("title", fontName=FONT_B, fontSize=22, leading=26, textColor=NAVY)
S_H1 = ParagraphStyle("h1", fontName=FONT_B, fontSize=14, leading=17, textColor=NAVY, spaceBefore=6, spaceAfter=4)
S_H2 = ParagraphStyle("h2", fontName=FONT_B, fontSize=11.5, leading=14, textColor=MAROON, spaceBefore=4, spaceAfter=3)
S_BODY = ParagraphStyle("body", fontName=FONT, fontSize=10, leading=13, textColor=colors.black)
S_SMALL = ParagraphStyle("small", fontName=FONT, fontSize=8.5, leading=11, textColor=GREY)
S_CELL = ParagraphStyle("cell", fontName=FONT, fontSize=8.5, leading=10.5)
S_CELLB = ParagraphStyle("cellb", fontName=FONT_B, fontSize=8.5, leading=10.5)
S_TILE_LABEL = ParagraphStyle("tileL", fontName=FONT_B, fontSize=8, leading=9.5, textColor=NAVY)
S_TILE_VALUE = ParagraphStyle("tileV", fontName=FONT_B, fontSize=13, leading=15, textColor=colors.black)

CHART_PALETTE = ["#17365D", "#8F1118", "#2E75B6", "#C55A11", "#548235", "#7030A0"]


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def read_sql(query: str, params: tuple | None = None) -> pd.DataFrame:
    """Run a SELECT against the platform database."""
    return common.read_sql(query, params)


def universe() -> pd.DataFrame:
    """All 92 companies joined with their sector classification."""
    return read_sql(
        """
        SELECT c.id AS company_id, c.company_name, c.about_company,
               s.broad_sector, s.sub_sector, s.market_cap_category, s.index_weight_pct
        FROM companies c
        LEFT JOIN sectors s ON s.company_id = c.id
        ORDER BY c.id
        """
    )


def latest_ratios() -> pd.DataFrame:
    """Latest complete KPI row (non-null ROE) per company."""
    return read_sql(
        """
        SELECT fr.*
        FROM financial_ratios fr
        JOIN (
            SELECT company_id, MAX(year) AS y
            FROM financial_ratios
            WHERE return_on_equity_pct IS NOT NULL
            GROUP BY company_id
        ) m ON fr.company_id = m.company_id AND fr.year = m.y
        """
    )


def latest_ratios_any() -> pd.DataFrame:
    """Latest KPI row per company regardless of completeness (fallback)."""
    return read_sql(
        """
        SELECT fr.*
        FROM financial_ratios fr
        JOIN (
            SELECT company_id, MAX(year) AS y FROM financial_ratios GROUP BY company_id
        ) m ON fr.company_id = m.company_id AND fr.year = m.y
        """
    )


def latest_ratios_full() -> pd.DataFrame:
    """Latest KPI row per company, preferring a complete (non-null ROE) row."""
    complete = latest_ratios()
    any_row = latest_ratios_any()
    combined = pd.concat([complete, any_row], ignore_index=True)
    return combined.drop_duplicates(subset="company_id", keep="first")


def latest_market_cap() -> pd.DataFrame:
    """Latest market-cap row per company."""
    return read_sql(
        """
        SELECT mc.*
        FROM market_cap mc
        JOIN (
            SELECT company_id, MAX(year) AS y FROM market_cap GROUP BY company_id
        ) m ON mc.company_id = m.company_id AND mc.year = m.y
        """
    )


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def num(value: object, nd: int = 1, suffix: str = "") -> str:
    """Format a number, or ``n/a`` when missing."""
    if value is None or (isinstance(value, float) and value != value) or pd.isna(value):
        return "n/a"
    try:
        return f"{float(value):,.{nd}f}{suffix}"
    except (TypeError, ValueError):
        return str(value)


def pct(value: object, nd: int = 1) -> str:
    return num(value, nd, "%")


def xmul(value: object, nd: int = 2) -> str:
    return num(value, nd, "x")


def trend_arrow(series: pd.Series) -> str:
    """Return an up/down/flat arrow comparing the last value to three periods back."""
    vals = series.dropna()
    if len(vals) < 2:
        return "->"
    latest = vals.iloc[-1]
    base = vals.iloc[-min(4, len(vals))]
    if base == 0:
        return "->"
    change = (latest - base) / abs(base)
    if change > 0.03:
        return "^"
    if change < -0.03:
        return "v"
    return "->"


def today() -> str:
    return date.today().strftime("%Y%m%d")


# ---------------------------------------------------------------------------
# ReportLab helpers
# ---------------------------------------------------------------------------
def make_doc(path, title: str) -> SimpleDocTemplate:
    """Create a page-numbered A4 document, creating parent folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        title=title,
        author="Nifty 100 Financial Intelligence Platform",
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    doc._report_title = title  # consumed by the footer callback
    return doc


def footer(canvas, doc) -> None:
    """Draw the running footer on every page."""
    canvas.saveState()
    canvas.setStrokeColor(NAVY)
    canvas.setLineWidth(0.6)
    canvas.line(15 * mm, 12 * mm, A4[0] - 15 * mm, 12 * mm)
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(GREY)
    canvas.drawString(15 * mm, 8 * mm, getattr(doc, "_report_title", ""))
    canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def banner(title: str, subtitle: str = "") -> Table:
    """A navy header band used at the top of report pages."""
    cell = [Paragraph(f"<b>{title}</b>", ParagraphStyle("b1", fontName=FONT_B, fontSize=15, leading=18, textColor=colors.white))]
    if subtitle:
        cell.append(Paragraph(subtitle, ParagraphStyle("b2", fontName=FONT_I, fontSize=9, leading=12, textColor=colors.white)))
    tbl = Table([[cell]], colWidths=[180 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def kpi_tiles(pairs: list[tuple[str, str]], cols: int = 3) -> Table:
    """Render KPI tiles (label over value) as a grid table."""
    cells = [
        [
            Paragraph(str(label), S_TILE_LABEL),
            Paragraph(str(value), S_TILE_VALUE),
        ]
        for label, value in pairs
    ]
    rows = []
    for i in range(0, len(cells), cols):
        chunk = cells[i : i + cols]
        while len(chunk) < cols:
            chunk.append([Paragraph("", S_TILE_LABEL), Paragraph("", S_TILE_VALUE)])
        rows.append(chunk)
    tbl = Table(rows, colWidths=[180 * mm / cols] * cols)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT2),
                ("BOX", (0, 0), (-1, -1), 0.4, LIGHT),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, LIGHT),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def data_table(header: list[str], rows: list[list], widths=None, highlight_rows: dict | None = None) -> Table:
    """Standard data table with a navy header row."""
    body = [[Paragraph(f"<b>{h}</b>", S_CELLB) for h in header]]
    for r in rows:
        body.append([c if isinstance(c, Flowable) else Paragraph(str(c), S_CELL) for c in r])
    if widths is None:
        widths = [180 * mm / len(header)] * len(header)
    tbl = Table(body, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT2]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for idx, color in (highlight_rows or {}).items():
        style.append(("BACKGROUND", (0, idx), (-1, idx), color))
    tbl.setStyle(TableStyle(style))
    return tbl


# ---------------------------------------------------------------------------
# Chart helpers (matplotlib -> reportlab Image)
# ---------------------------------------------------------------------------
def _image_from_fig(fig, width_mm: float = 175) -> Image:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    w = width_mm * mm
    iw, ih = ImageReader(buf).getSize()
    return Image(buf, width=w, height=w * ih / iw)


def _style_axes(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=7)
    ax.grid(axis="y", color="#DDDDDD", linewidth=0.6)


def bar_revenue_profit(pl: pd.DataFrame, width_mm: float = 87) -> Image:
    """Grouped bar chart of revenue and net profit over the last 10 periods."""
    d = pl.dropna(subset=["year"]).tail(10)
    fig, ax = plt.subplots(figsize=(4.6, 2.6))
    x = range(len(d))
    ax.bar([i - 0.2 for i in x], d["sales"], width=0.4, label="Revenue", color=CHART_PALETTE[0])
    ax.bar([i + 0.2 for i in x], d["net_profit"], width=0.4, label="Net Profit", color=CHART_PALETTE[1])
    ax.set_xticks(list(x))
    ax.set_xticklabels(d["year"].tolist(), rotation=45, ha="right")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.legend(fontsize=7, frameon=False)
    ax.set_title("Revenue & Net Profit (Cr)", fontsize=8.5, color="#17365D")
    _style_axes(ax)
    return _image_from_fig(fig, width_mm)


def line_roe_roce(ratios: pd.DataFrame, width_mm: float = 87) -> Image:
    """ROE / ROCE trend line."""
    d = ratios.dropna(subset=["year"]).tail(12)
    fig, ax = plt.subplots(figsize=(4.6, 2.6))
    x = range(len(d))
    ax.plot(list(x), d["return_on_equity_pct"], marker="o", ms=3, color=CHART_PALETTE[0], label="ROE %")
    ax.plot(list(x), d["return_on_capital_employed_pct"], marker="s", ms=3, color=CHART_PALETTE[1], label="ROCE %")
    ax.set_xticks(list(x))
    ax.set_xticklabels(d["year"].tolist(), rotation=45, ha="right")
    ax.legend(fontsize=7, frameon=False)
    ax.set_title("ROE / ROCE Trend (%)", fontsize=8.5, color="#17365D")
    _style_axes(ax)
    return _image_from_fig(fig, width_mm)


def bar_cashflow(cf: pd.DataFrame, width_mm: float = 175) -> Image:
    """CFO / CFI / CFF grouped bars."""
    d = cf.dropna(subset=["year"]).tail(10)
    fig, ax = plt.subplots(figsize=(9.5, 2.6))
    x = range(len(d))
    ax.bar([i - 0.25 for i in x], d["operating_activity"], width=0.25, label="CFO", color=CHART_PALETTE[0])
    ax.bar(list(x), d["investing_activity"], width=0.25, label="CFI", color=CHART_PALETTE[2])
    ax.bar([i + 0.25 for i in x], d["financing_activity"], width=0.25, label="CFF", color=CHART_PALETTE[1])
    ax.axhline(0, color="#444444", linewidth=0.6)
    ax.set_xticks(list(x))
    ax.set_xticklabels(d["year"].tolist(), rotation=45, ha="right")
    ax.legend(fontsize=7, frameon=False, ncol=3)
    ax.set_title("Cash Flow (Cr)", fontsize=8.5, color="#17365D")
    _style_axes(ax)
    return _image_from_fig(fig, width_mm)


def stacked_balance_sheet(bs: pd.DataFrame, width_mm: float = 175) -> Image:
    """Stacked bars of asset-side balance sheet composition."""
    d = bs.dropna(subset=["year"]).tail(10)
    fig, ax = plt.subplots(figsize=(9.5, 2.8))
    x = range(len(d))
    comps = [
        ("fixed_assets", "Fixed Assets", 0),
        ("cwip", "CWIP", 2),
        ("investments", "Investments", 4),
        ("other_asset", "Other Assets", 3),
    ]
    bottom = [0.0] * len(d)
    for col, label, ci in comps:
        vals = d[col].fillna(0).tolist()
        ax.bar(list(x), vals, bottom=bottom, width=0.6, label=label, color=CHART_PALETTE[ci])
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_xticks(list(x))
    ax.set_xticklabels(d["year"].tolist(), rotation=45, ha="right")
    ax.legend(fontsize=7, frameon=False, ncol=4)
    ax.set_title("Balance Sheet Composition (Cr)", fontsize=8.5, color="#17365D")
    _style_axes(ax)
    return _image_from_fig(fig, width_mm)

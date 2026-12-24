"""Module 7 - Cash Flow Intelligence.

Per-company cash-flow quality diagnostics built from the ``cashflow``,
``financial_ratios`` and ``balancesheet`` tables: earnings quality, capital
intensity, free-cash-flow CAGR/conversion, deleveraging and distress detection.
Exports the Excel scorecard and the distress alert CSV.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from src import common
from src.analytics import cagr as cagr_mod
from src.analytics.cashflow_kpis import classify_pattern
from src.analytics.valuation import _load_sectors

logger = common.get_logger(__name__)

# Output column order for output/cashflow_intelligence.xlsx.
SCORECARD_COLUMNS = [
    "company_id", "company_name", "broad_sector", "cfo_quality_score", "cfo_quality_label",
    "capex_intensity_pct", "capex_category", "fcf_cagr_5yr", "fcf_cagr_10yr",
    "fcf_conversion_pct", "fcf_conversion_tier", "deleveraging", "distress_signal",
    "capital_allocation_pattern",
]

DISTRESS_FILL = "FFC7CE"


def _load_timeseries(db_path=None) -> pd.DataFrame:
    """Assemble a per-(company, year) fact table from the cash-flow sources."""
    cf = common.read_sql(
        "SELECT company_id, year, operating_activity, investing_activity, financing_activity "
        "FROM cashflow", db_path=db_path,
    )
    bs = common.read_sql(
        "SELECT company_id, year, borrowings FROM balancesheet", db_path=db_path,
    )
    fr = common.read_sql(
        "SELECT company_id, year, net_profit, sales, free_cash_flow_cr, cfo_pat_ratio, "
        "capex_intensity_pct, fcf_conversion_pct, capital_allocation_pattern "
        "FROM financial_ratios", db_path=db_path,
    )
    ts = fr.merge(cf, on=["company_id", "year"], how="outer")
    ts = ts.merge(bs, on=["company_id", "year"], how="outer")
    # Drop spurious trailing rows that carry no P&L or cash-flow data.
    ts = ts[~(ts["operating_activity"].isna() & ts["free_cash_flow_cr"].isna()
              & ts["net_profit"].isna())]
    ts["fcf"] = (pd.to_numeric(ts["operating_activity"], errors="coerce")
                 + pd.to_numeric(ts["investing_activity"], errors="coerce"))
    ts["fcf"] = ts["fcf"].fillna(ts["free_cash_flow_cr"])
    return ts


def _quality_label(score: float) -> str:
    """Label an earnings-quality score from the 5-year average CFO/PAT ratio."""
    if pd.isna(score):
        return "Neutral"
    if score > 1.0:
        return "High Quality Earnings"
    if score < 0.5:
        return "Accrual Risk"
    return "Neutral"


def _capex_category(value: float) -> str:
    """Label capital intensity from the 5-year average CapEx/sales percentage."""
    if pd.isna(value):
        return "Moderate"
    if value < 3.0:
        return "Asset-Light"
    if value > 8.0:
        return "Capital Intensive"
    return "Moderate"


def _conversion_tier(value: float) -> str:
    """Label free-cash-flow conversion from the 5-year average percentage."""
    if pd.isna(value):
        return "Moderate"
    if value > 60.0:
        return "Efficient"
    if value < 30.0:
        return "CapEx-Heavy"
    return "Moderate"


def compute_cashflow_intelligence(db_path=None) -> pd.DataFrame:
    """Compute the per-company cash-flow scorecard and return it."""
    ts = _load_timeseries(db_path)
    companies = common.read_sql(
        "SELECT id AS company_id, company_name FROM companies", db_path=db_path
    )
    sectors = _load_sectors(db_path)

    rows: list[dict] = []
    for cid, grp in ts.groupby("company_id", sort=False):
        g = grp.sort_values("year")
        last5 = g.tail(5)
        latest = g.iloc[-1]
        prev = g.iloc[-2] if len(g) > 1 else None

        cfo_score = pd.to_numeric(last5["cfo_pat_ratio"], errors="coerce").mean()
        capex = pd.to_numeric(last5["capex_intensity_pct"], errors="coerce").mean()
        conversion = pd.to_numeric(last5["fcf_conversion_pct"], errors="coerce").mean()

        series = g.dropna(subset=["fcf"]).set_index("year")["fcf"].sort_index()
        end_year = str(latest["year"])
        fcf_5, _ = cagr_mod.compute_cagr_series(series, end_year, 5)
        fcf_10, _ = cagr_mod.compute_cagr_series(series, end_year, 10)

        cff = latest["financing_activity"]
        borrow_now = latest["borrowings"]
        borrow_prev = prev["borrowings"] if prev is not None else np.nan
        deleveraging = bool(
            pd.notna(cff) and cff < 0 and pd.notna(borrow_now) and pd.notna(borrow_prev)
            and borrow_now < borrow_prev
        )
        distress = bool(
            pd.notna(latest["operating_activity"]) and latest["operating_activity"] < 0
            and pd.notna(cff) and cff > 0
        )

        pattern = latest.get("capital_allocation_pattern")
        if pd.isna(pattern) or not pattern:
            pattern = classify_pattern(
                latest["operating_activity"], latest["investing_activity"], cff
            )

        rows.append({
            "company_id": cid,
            "cfo_quality_score": cfo_score,
            "cfo_quality_label": _quality_label(cfo_score),
            "capex_intensity_pct": capex,
            "capex_category": _capex_category(capex),
            "fcf_cagr_5yr": fcf_5,
            "fcf_cagr_10yr": fcf_10,
            "fcf_conversion_pct": conversion,
            "fcf_conversion_tier": _conversion_tier(conversion),
            "deleveraging": deleveraging,
            "distress_signal": distress,
            "capital_allocation_pattern": pattern,
            "latest_year": end_year,
            "operating_activity": latest["operating_activity"],
            "financing_activity": cff,
            "net_profit": latest["net_profit"],
            "cfo_pat_ratio": latest["cfo_pat_ratio"],
        })

    df = pd.DataFrame(rows)
    df = (companies.merge(sectors, on="company_id", how="left")
          .merge(df, on="company_id", how="left"))
    df["broad_sector"] = df["broad_sector"].fillna("Unclassified")
    return df


def _write_scorecard(df: pd.DataFrame, path: Path) -> None:
    """Write the cash-flow scorecard to Excel with styling and a coloured distress column."""
    out = df[SCORECARD_COLUMNS].copy()
    for col in out.select_dtypes(include=[np.number]).columns:
        out[col] = out[col].round(2)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out.to_excel(writer, index=False, sheet_name="cashflow_intelligence")

    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = load_workbook(path)
    ws = wb.active
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"

    idx = out.columns.get_loc("distress_signal") + 1
    for row in range(2, ws.max_row + 1):
        cell = ws.cell(row=row, column=idx)
        if cell.value in (True, "True", 1):
            cell.fill = PatternFill("solid", fgColor=DISTRESS_FILL)
    wb.save(path)


def _write_distress(df: pd.DataFrame, path: Path) -> int:
    """Write companies flagged with a distress signal plus supporting columns to CSV."""
    alerts = df[df["distress_signal"]].copy()
    alerts = alerts.rename(columns={"latest_year": "year"})
    alerts = alerts[["company_id", "year", "operating_activity", "financing_activity",
                     "net_profit", "cfo_pat_ratio"]]
    alerts.to_csv(path, index=False)
    return len(alerts)


def build_cashflow_intelligence(db_path=None) -> dict:
    """Build the cash-flow scorecard and export the Excel and distress alert CSV."""
    df = compute_cashflow_intelligence(db_path)

    output_dir = common.ROOT / "output"
    output_dir.mkdir(exist_ok=True)

    _write_scorecard(df, output_dir / "cashflow_intelligence.xlsx")
    distress_count = _write_distress(df, output_dir / "distress_alerts.csv")

    logger.info("cashflow scorecard companies=%d | distress=%d | %s",
                len(df), distress_count, dt.datetime.now().isoformat(timespec="seconds"))
    return {"scorecard": df[SCORECARD_COLUMNS], "distress_count": distress_count}


if __name__ == "__main__":
    build_cashflow_intelligence()

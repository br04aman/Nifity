"""Module 6 - Valuation & Market Data.

Builds a per-company valuation snapshot from the latest ``financial_ratios``
and ``market_cap`` rows, derives 5-year median multiples, sector medians and a
relative-valuation badge, and exports the Excel summary, the flag CSV and two
diagnostic charts.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import common

logger = common.get_logger(__name__)

# Output column order for output/valuation_summary.xlsx.
SUMMARY_COLUMNS = [
    "company_id", "company_name", "broad_sector", "market_cap_crore", "pe_ratio",
    "pb_ratio", "ev_ebitda", "dividend_yield_pct", "pe_5yr_median", "pb_5yr_median",
    "ev_ebitda_5yr_median", "sector_pe_median", "fcf_yield", "dividend_yield_rank",
    "valuation_badge", "ev_ebitda_flag",
]

# Badge -> fill colour used when styling the Excel summary.
BADGE_FILLS = {
    "Caution": "FFC7CE",
    "Discount": "C6EFCE",
    "Fair": "FFEB9C",
}
EV_FLAG_FILLS = {"Rich EV": "FFD8A8"}


def _load_sectors(db_path=None) -> pd.DataFrame:
    """Load sector mapping, recovering ``broad_sector`` from the source file if the DB copy is empty."""
    df = common.read_sql(
        "SELECT company_id, broad_sector, sub_sector FROM sectors", db_path=db_path
    )
    if df["broad_sector"].isna().all():
        try:
            src = common.read_source("sectors")
            keep = [c for c in ["company_id", "broad_sector", "sub_sector"] if c in src.columns]
            df = src[keep].copy()
            logger.info("sectors.broad_sector empty in DB; recovered from source file")
        except Exception as exc:  # pragma: no cover - source unavailable
            logger.warning("Could not recover sector labels from source: %s", exc)
    return df


def _load_inputs(db_path=None) -> dict[str, pd.DataFrame]:
    """Load the raw frames required for the valuation snapshot."""
    companies = common.read_sql(
        "SELECT id AS company_id, company_name FROM companies", db_path=db_path
    )
    fr = common.read_sql(
        "SELECT company_id, year, sales, net_profit, free_cash_flow_cr, return_on_equity_pct "
        "FROM financial_ratios", db_path=db_path,
    )
    mc = common.read_sql(
        "SELECT company_id, year, market_cap_crore, enterprise_value_crore, pe_ratio, "
        "pb_ratio, ev_ebitda, dividend_yield_pct FROM market_cap", db_path=db_path,
    )
    return {"companies": companies, "financial_ratios": fr, "market_cap": mc,
            "sectors": _load_sectors(db_path)}


def _badge(pe: float, sector_pe: float) -> str:
    """Return the P/E valuation badge relative to the sector median."""
    if pd.isna(pe) or pd.isna(sector_pe):
        return "Fair"
    if pe > sector_pe * 1.5:
        return "Caution"
    if pe < sector_pe * 0.7:
        return "Discount"
    return "Fair"


def compute_valuation(db_path=None, data: dict[str, pd.DataFrame] | None = None) -> pd.DataFrame:
    """Compute the per-company valuation snapshot and return it (unrounded)."""
    data = data or _load_inputs(db_path)
    mc = data["market_cap"]

    latest_mc = (mc.sort_values("year").groupby("company_id", sort=False).tail(1)
                 .drop(columns=["year"]))
    med_5yr = (mc.sort_values(["company_id", "year"]).groupby("company_id", sort=False)
               .tail(5).groupby("company_id")[["pe_ratio", "pb_ratio", "ev_ebitda"]]
               .median().rename(columns={"pe_ratio": "pe_5yr_median",
                                         "pb_ratio": "pb_5yr_median",
                                         "ev_ebitda": "ev_ebitda_5yr_median"}).reset_index())

    latest_fr = (data["financial_ratios"]
                 .loc[lambda d: d["sales"].notna() | d["net_profit"].notna()]
                 .sort_values("year").groupby("company_id", sort=False)
                 .tail(1)[["company_id", "free_cash_flow_cr", "return_on_equity_pct"]])

    df = (data["companies"]
          .merge(data["sectors"], on="company_id", how="left")
          .merge(latest_mc, on="company_id", how="left")
          .merge(latest_fr, on="company_id", how="left")
          .merge(med_5yr, on="company_id", how="left"))

    df["fcf_yield"] = (pd.to_numeric(df["free_cash_flow_cr"], errors="coerce")
                       / pd.to_numeric(df["market_cap_crore"], errors="coerce").where(
                           lambda s: s != 0) * 100.0)

    sector_med = (df.groupby("broad_sector")[["pe_ratio", "pb_ratio", "ev_ebitda"]]
                  .median().add_suffix("_sector_median"))
    df = df.merge(sector_med, left_on="broad_sector", right_index=True, how="left")
    df = df.rename(columns={"pe_ratio_sector_median": "sector_pe_median"})

    df["valuation_badge"] = [_badge(p, s) for p, s in zip(df["pe_ratio"], df["sector_pe_median"])]
    df["ev_ebitda_flag"] = np.where(
        df["ev_ebitda"] > df["ev_ebitda_sector_median"] * 1.2, "Rich EV", ""
    )
    df["dividend_yield_rank"] = (
        df["dividend_yield_pct"].rank(ascending=False, method="min").astype("Int64")
    )
    df["broad_sector"] = df["broad_sector"].fillna("Unclassified")
    return df


def _write_summary(df: pd.DataFrame, path: Path) -> None:
    """Write the valuation summary to Excel with styling (bold header, freeze, coloured badges)."""
    out = df.copy()
    for col in df.select_dtypes(include=[np.number]).columns:
        out[col] = out[col].round(2)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out.to_excel(writer, index=False, sheet_name="valuation_summary")

    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = load_workbook(path)
    ws = wb.active
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"

    def _colour(col_name: str, mapping: dict[str, str]) -> None:
        idx = out.columns.get_loc(col_name) + 1
        for row in range(2, ws.max_row + 1):
            value = ws.cell(row=row, column=idx).value
            fill = mapping.get(value)
            if fill:
                ws.cell(row=row, column=idx).fill = PatternFill("solid", fgColor=fill)

    _colour("valuation_badge", BADGE_FILLS)
    _colour("ev_ebitda_flag", EV_FLAG_FILLS)
    wb.save(path)


def _write_flags(df: pd.DataFrame, path: Path) -> int:
    """Write companies with a Caution/Discount badge plus rationale text to CSV."""
    flagged = df[df["valuation_badge"].isin(["Caution", "Discount"])].copy()
    rationale = []
    for row in flagged.itertuples(index=False):
        note = (f"P/E {row.pe_ratio:.1f} vs sector median {row.sector_pe_median:.1f} "
                f"-> {row.valuation_badge}")
        if row.ev_ebitda_flag == "Rich EV":
            note += "; EV/EBITDA rich vs sector"
        rationale.append(note)
    flagged = flagged[["company_id", "company_name", "broad_sector", "pe_ratio",
                       "sector_pe_median", "ev_ebitda", "ev_ebitda_flag", "valuation_badge"]]
    flagged["rationale"] = rationale
    flagged.to_csv(path, index=False)
    return len(flagged)


def _scatter_pb_roe(df: pd.DataFrame, path: Path) -> None:
    """Render the P/B vs ROE bubble scatter chart coloured by broad sector."""
    plot = df.dropna(subset=["pb_ratio", "return_on_equity_pct", "market_cap_crore"])
    sectors = sorted(plot["broad_sector"].unique())
    cmap = plt.get_cmap("tab20")
    colours = {sec: cmap(i % 20) for i, sec in enumerate(sectors)}
    size = plot["market_cap_crore"]
    sizes = 30 + (size / size.max()) * 900

    fig, ax = plt.subplots(figsize=(12, 7))
    for sec in sectors:
        sub = plot[plot["broad_sector"] == sec]
        ax.scatter(sub["pb_ratio"].clip(upper=sub["pb_ratio"].quantile(0.98)),
                   sub["return_on_equity_pct"], s=sizes.loc[sub.index],
                   color=colours[sec], alpha=0.65, edgecolors="white", linewidths=0.5,
                   label=sec)
    ax.set_xlabel("P/B ratio")
    ax.set_ylabel("ROE (%)")
    ax.set_title("Valuation: P/B vs ROE (bubble size = market cap)")
    ax.axhline(0, color="grey", linewidth=0.6, linestyle="--")
    ax.legend(title="Broad sector", fontsize=8, loc="best", frameon=True)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _pe_trend(mc: pd.DataFrame, path: Path) -> None:
    """Render the 2019-2024 P/E trend line chart for all companies."""
    trend = mc[(mc["year"] >= 2019) & (mc["year"] <= 2024)]
    pivot = trend.pivot_table(index="year", columns="company_id", values="pe_ratio")
    pivot = pivot.clip(upper=pivot.stack().quantile(0.95) if not pivot.stack().empty else None)

    fig, ax = plt.subplots(figsize=(12, 7))
    for cid in pivot.columns:
        ax.plot(pivot.index, pivot[cid], color="steelblue", alpha=0.25, linewidth=0.8)
    median = pivot.median(axis=1)
    ax.plot(median.index, median.values, color="crimson", linewidth=2.4, label="Nifty-100 median P/E")
    ax.set_xlabel("Year")
    ax.set_ylabel("P/E ratio")
    ax.set_title("P/E Trend (2019-2024) - all companies vs index median")
    ax.set_xticks(sorted(pivot.index.astype(int)))
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def build_valuation(db_path=None) -> dict:
    """Build the valuation snapshot and export the Excel, CSV and chart artefacts."""
    data = _load_inputs(db_path)
    df = compute_valuation(db_path, data)

    output_dir = common.ROOT / "output"
    reports_dir = common.ROOT / "reports"
    output_dir.mkdir(exist_ok=True)
    reports_dir.mkdir(exist_ok=True)

    summary_path = output_dir / "valuation_summary.xlsx"
    _write_summary(df[SUMMARY_COLUMNS], summary_path)
    flag_count = _write_flags(df, output_dir / "valuation_flags.csv")
    _scatter_pb_roe(df, reports_dir / "valuation_pb_roe_scatter.png")
    _pe_trend(data["market_cap"], reports_dir / "valuation_pe_trend.png")

    logger.info("valuation companies=%d | flags=%d | generated %s",
                len(df), flag_count, dt.datetime.now().isoformat(timespec="seconds"))
    return {"summary": df[SUMMARY_COLUMNS], "flag_count": flag_count}


if __name__ == "__main__":
    build_valuation()

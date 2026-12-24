"""Financial Ratio Engine (Module 2).

Computes 50+ KPIs for every company-year combination from the core P&L, balance
sheet and cash-flow tables and persists them to the ``financial_ratios`` and
``capital_allocation`` tables plus ``output/capital_allocation.csv`` and
``output/ratio_edge_cases.log``.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from src import common
from src.analytics import cagr as cagr_mod
from src.analytics.cashflow_kpis import classify_pattern, sign

logger = common.get_logger(__name__)

# KPI -> (source metric, span in years) used for CAGR computation.
CAGR_SPECS: dict[str, tuple[str, int]] = {
    "revenue_cagr_3yr": ("sales", 3),
    "revenue_cagr_5yr": ("sales", 5),
    "revenue_cagr_10yr": ("sales", 10),
    "pat_cagr_3yr": ("net_profit", 3),
    "pat_cagr_5yr": ("net_profit", 5),
    "eps_cagr_5yr": ("eps", 5),
    "fcf_cagr_5yr": ("free_cash_flow_cr", 5),
}

FINANCIAL_RATIO_COLUMNS = [
    "company_id", "year", "net_profit_margin_pct", "operating_profit_margin_pct",
    "ebit_margin_pct", "return_on_equity_pct", "return_on_capital_employed_pct",
    "return_on_assets_pct", "debt_to_equity", "interest_coverage", "net_debt_cr",
    "net_debt_to_ebitda", "asset_turnover", "fixed_asset_turnover",
    "working_capital_days", "revenue_cagr_3yr", "revenue_cagr_5yr",
    "revenue_cagr_10yr", "pat_cagr_3yr", "pat_cagr_5yr", "eps_cagr_5yr",
    "fcf_cagr_5yr", "free_cash_flow_cr", "cfo_pat_ratio", "capex_intensity_pct",
    "fcf_conversion_pct", "earnings_per_share", "book_value_per_share",
    "dividend_payout_ratio_pct", "total_debt_cr", "cash_from_operations_cr",
    "capex_cr", "sales", "net_profit", "cfo_sign", "cfi_sign", "cff_sign",
    "capital_allocation_pattern", "cagr_flag",
]


def _safe_div(num: pd.Series, den: pd.Series) -> pd.Series:
    """Element-wise division; returns NaN where denominator is 0 or missing."""
    num = pd.to_numeric(num, errors="coerce").astype(float)
    den = pd.to_numeric(den, errors="coerce").astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        res = num / den
    res = res.replace([np.inf, -np.inf], np.nan)
    return res.where(den != 0)


def _load_timeseries(db_path=None) -> pd.DataFrame:
    """Assemble a per-(company, year) fact table across the three core tables."""
    pl = common.read_sql(
        "SELECT company_id, year, sales, operating_profit, depreciation, other_income, "
        "interest, net_profit, eps, dividend_payout FROM profitandloss", db_path=db_path,
    )
    bs = common.read_sql(
        "SELECT company_id, year, equity_capital, reserves, borrowings, investments, "
        "fixed_assets, other_asset, other_liabilities, total_assets FROM balancesheet",
        db_path=db_path,
    )
    cf = common.read_sql(
        "SELECT company_id, year, operating_activity, investing_activity, financing_activity "
        "FROM cashflow", db_path=db_path,
    )
    comp = common.read_sql("SELECT id AS company_id, face_value FROM companies", db_path=db_path)

    ts = pl.merge(bs, on=["company_id", "year"], how="outer")
    ts = ts.merge(cf, on=["company_id", "year"], how="outer")
    ts = ts.merge(comp, on="company_id", how="left")
    return ts


def _compute_cagrs(ts: pd.DataFrame, log_rows: list[str]) -> pd.DataFrame:
    """Compute every CAGR column, keyed back onto the fact table."""
    results = {col: pd.Series(index=ts.index, dtype=float) for col in CAGR_SPECS}
    flags = pd.Series(index=ts.index, dtype=object)

    for cid, grp in ts.groupby("company_id", sort=False):
        g = grp.sort_values("year")
        series_cache: dict[str, pd.Series] = {}
        for col, (metric, span) in CAGR_SPECS.items():
            if metric not in g.columns:
                continue
            s = g.dropna(subset=[metric]).set_index("year")[metric].sort_index()
            series_cache[col] = s
            for idx, yr in zip(g.index, g["year"]):
                val, flag = cagr_mod.compute_cagr_series(s, str(yr), span)
                results[col].loc[idx] = val
                if flag != cagr_mod.OK and flag != cagr_mod.INSUFFICIENT:
                    log_rows.append(f"{cid}|{yr}|{col}|CAGR_{flag}")
                # Track the worst flag per row.
                prev = flags.loc[idx]
                if prev is None or (flag in cagr_mod.FLAG_PRIORITY
                                    and cagr_mod.FLAG_PRIORITY.index(flag)
                                    < cagr_mod.FLAG_PRIORITY.index(prev if isinstance(prev, str) else cagr_mod.OK)):
                    flags.loc[idx] = flag
    for col in CAGR_SPECS:
        ts[col] = results[col]
    ts["cagr_flag"] = flags.fillna(cagr_mod.OK)
    return ts


def compute_ratios(db_path=None) -> pd.DataFrame:
    """Compute all KPIs and return the financial-ratios DataFrame (not persisted)."""
    ts = _load_timeseries(db_path)
    log_rows: list[str] = []

    equity = pd.to_numeric(ts["equity_capital"], errors="coerce").fillna(0) + \
        pd.to_numeric(ts["reserves"], errors="coerce").fillna(0)
    borrowings = pd.to_numeric(ts["borrowings"], errors="coerce")
    sales = pd.to_numeric(ts["sales"], errors="coerce")
    net_profit = pd.to_numeric(ts["net_profit"], errors="coerce")
    op_profit = pd.to_numeric(ts["operating_profit"], errors="coerce")
    depreciation = pd.to_numeric(ts["depreciation"], errors="coerce")
    other_income = pd.to_numeric(ts["other_income"], errors="coerce")
    interest = pd.to_numeric(ts["interest"], errors="coerce")
    total_assets = pd.to_numeric(ts["total_assets"], errors="coerce")
    fixed_assets = pd.to_numeric(ts["fixed_assets"], errors="coerce")
    investments = pd.to_numeric(ts["investments"], errors="coerce")
    face_value = pd.to_numeric(ts["face_value"], errors="coerce")

    ebit = op_profit - depreciation
    cfo = pd.to_numeric(ts["operating_activity"], errors="coerce")
    cfi = pd.to_numeric(ts["investing_activity"], errors="coerce")
    cff = pd.to_numeric(ts["financing_activity"], errors="coerce")
    fcf = cfo + cfi

    ts["free_cash_flow_cr"] = fcf

    out = pd.DataFrame({"company_id": ts["company_id"], "year": ts["year"]})
    out["net_profit_margin_pct"] = _safe_div(net_profit, sales) * 100
    out["operating_profit_margin_pct"] = _safe_div(op_profit, sales) * 100
    out["ebit_margin_pct"] = _safe_div(ebit, sales) * 100
    out["return_on_equity_pct"] = _safe_div(net_profit, equity.where(equity > 0)) * 100
    out["return_on_capital_employed_pct"] = _safe_div(ebit, (equity + borrowings).where((equity + borrowings) > 0)) * 100
    out["return_on_assets_pct"] = _safe_div(net_profit, total_assets) * 100
    out["debt_to_equity"] = _safe_div(borrowings.fillna(0), equity.where(equity > 0)).fillna(
        pd.Series(np.where(borrowings.fillna(0) == 0, 0.0, np.nan), index=ts.index))
    out["interest_coverage"] = _safe_div(
        (op_profit + other_income), interest.where(interest != 0))
    net_debt = borrowings - investments
    out["net_debt_cr"] = net_debt
    out["net_debt_to_ebitda"] = _safe_div(net_debt, op_profit.where(op_profit > 0))
    out["asset_turnover"] = _safe_div(sales, total_assets)
    out["fixed_asset_turnover"] = _safe_div(sales, fixed_assets)
    out["working_capital_days"] = _safe_div(
        (pd.to_numeric(ts["other_asset"], errors="coerce")
         - pd.to_numeric(ts["other_liabilities"], errors="coerce")), sales) * 365
    out["free_cash_flow_cr"] = fcf
    out["cfo_pat_ratio"] = _safe_div(cfo, net_profit)
    out["capex_intensity_pct"] = _safe_div(cfi.abs(), sales) * 100
    out["fcf_conversion_pct"] = _safe_div(fcf, op_profit) * 100
    out["earnings_per_share"] = pd.to_numeric(ts["eps"], errors="coerce")
    shares = _safe_div(pd.to_numeric(ts["equity_capital"], errors="coerce"), face_value)
    out["book_value_per_share"] = _safe_div(equity, shares)
    out["dividend_payout_ratio_pct"] = pd.to_numeric(ts["dividend_payout"], errors="coerce")
    out["total_debt_cr"] = borrowings
    out["cash_from_operations_cr"] = cfo
    out["capex_cr"] = cfi.abs()
    out["sales"] = sales
    out["net_profit"] = net_profit

    # Capital-allocation signs and pattern.
    out["cfo_sign"] = cfo.map(sign)
    out["cfi_sign"] = cfi.map(sign)
    out["cff_sign"] = cff.map(sign)
    out["capital_allocation_pattern"] = [
        classify_pattern(a, b, c) for a, b, c in zip(cfo, cfi, cff)
    ]

    # CAGRs (need the fcf column added to ts).
    ts = _compute_cagrs(ts, log_rows)
    for col in CAGR_SPECS:
        out[col] = ts[col].values
    out["cagr_flag"] = ts["cagr_flag"].values

    # --- edge-case logging ------------------------------------------------
    for row in ts.itertuples(index=False):
        if pd.notna(row.sales) and row.sales == 0:
            log_rows.append(f"{row.company_id}|{row.year}|net_profit_margin_pct|DIV_BY_ZERO(sales=0)")
        if pd.notna(row.equity_capital) and pd.notna(row.reserves) and (row.equity_capital + row.reserves) <= 0:
            log_rows.append(f"{row.company_id}|{row.year}|return_on_equity_pct|NEGATIVE_OR_ZERO_EQUITY")
        if pd.notna(row.interest) and row.interest == 0:
            log_rows.append(f"{row.company_id}|{row.year}|interest_coverage|DEBT_FREE")
        if (pd.isna(row.borrowings) or row.borrowings == 0):
            log_rows.append(f"{row.company_id}|{row.year}|debt_to_equity|DEBT_FREE(0)")

    out.attrs["edge_cases"] = sorted(set(log_rows))
    return out


def build_ratios(db_path=None) -> dict:
    """Compute KPIs, persist them, and write the CSV + edge-case log."""
    out = compute_ratios(db_path)
    edge_cases = out.attrs.get("edge_cases", [])

    conn = common.get_connection(db_path)
    try:
        conn.execute("DELETE FROM financial_ratios")
        conn.execute("DELETE FROM capital_allocation")
        out[FINANCIAL_RATIO_COLUMNS].to_sql("financial_ratios", conn, if_exists="append", index=False)
        ca = out[["company_id", "year", "cfo_sign", "cfi_sign", "cff_sign",
                  "capital_allocation_pattern"]].rename(
            columns={"capital_allocation_pattern": "pattern_label"})
        ca.to_sql("capital_allocation", conn, if_exists="append", index=False)
        conn.commit()
    finally:
        conn.close()

    outdir = common.ROOT / "output"
    outdir.mkdir(exist_ok=True)
    ca.to_csv(outdir / "capital_allocation.csv", index=False)
    (outdir / "ratio_edge_cases.log").write_text(
        f"# ratio_edge_cases.log  generated {dt.datetime.now().isoformat(timespec='seconds')}\n"
        + "\n".join(edge_cases) + "\n", encoding="utf-8")

    logger.info("financial_ratios rows=%d | capital_allocation rows=%d | edge cases=%d",
                len(out), len(ca), len(edge_cases))
    return {"ratios": out, "capital_allocation": ca, "edge_cases": edge_cases}


if __name__ == "__main__":
    build_ratios()

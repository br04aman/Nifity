"""ETL loader — reads the 12 source Excel files, normalises, validates and
loads them into the SQLite database, and writes the load-audit and DQ files.
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import pandas as pd

from src import common
from src.etl import validator
from src.etl.normaliser import clean_text, normalize_ticker, normalize_year

logger = common.get_logger(__name__)

# DB column order per table (used to project/select the right columns).
TABLE_COLUMNS: dict[str, list[str]] = {
    "companies": ["id", "company_logo", "company_name", "chart_link", "about_company",
                  "website", "nse_profile", "bse_profile", "face_value", "book_value",
                  "roce_percentage", "roe_percentage"],
    "profitandloss": ["id", "company_id", "year", "sales", "expenses", "operating_profit",
                      "opm_percentage", "other_income", "interest", "depreciation",
                      "profit_before_tax", "tax_percentage", "net_profit", "eps", "dividend_payout"],
    "balancesheet": ["id", "company_id", "year", "equity_capital", "reserves", "borrowings",
                     "other_liabilities", "total_liabilities", "fixed_assets", "cwip",
                     "investments", "other_asset", "total_assets"],
    "cashflow": ["id", "company_id", "year", "operating_activity", "investing_activity",
                 "financing_activity", "net_cash_flow"],
    "analysis": ["id", "company_id", "compounded_sales_growth", "compounded_profit_growth",
                 "stock_price_cagr", "roe"],
    "documents": ["id", "company_id", "Year", "Annual_Report"],
    "prosandcons": ["id", "company_id", "pros", "cons"],
    "sectors": ["id", "company_id", "broad_sector", "sub_sector", "index_weight_pct",
                "market_cap_category"],
    "market_cap": ["id", "company_id", "year", "market_cap_crore", "enterprise_value_crore",
                   "pe_ratio", "pb_ratio", "ev_ebitda", "dividend_yield_pct"],
    "stock_prices": ["id", "company_id", "date", "open_price", "high_price", "low_price",
                     "close_price", "volume", "adjusted_close"],
    "peer_groups": ["id", "peer_group_name", "company_id", "is_benchmark"],
    "financial_ratios_source": ["id", "company_id", "year", "net_profit_margin_pct",
                                "operating_profit_margin_pct", "return_on_equity_pct",
                                "debt_to_equity", "interest_coverage", "asset_turnover",
                                "free_cash_flow_cr", "capex_cr", "earnings_per_share",
                                "book_value_per_share", "dividend_payout_ratio_pct",
                                "total_debt_cr", "cash_from_operations_cr"],
}

YEAR_TABLES = {"profitandloss", "balancesheet", "cashflow", "financial_ratios_source"}

# Table name -> logical source file name (differs only for the reference table).
SOURCE_FOR = {"financial_ratios_source": "financial_ratios"}
NUMERIC_TABLES = {
    "profitandloss", "balancesheet", "cashflow", "sectors", "market_cap",
    "stock_prices", "financial_ratios_source",
}
# Text columns that must never be coerced to numeric.
TEXT_COLUMNS = {"broad_sector", "sub_sector", "market_cap_category"}


def _normalise(name: str, df: pd.DataFrame, parse_failures: list[dict]) -> pd.DataFrame:
    """Normalise tickers and year labels for one dataset."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    if name == "companies":
        df["id"] = df["id"].map(normalize_ticker)
        for c in ("company_name", "about_company"):
            if c in df.columns:
                df[c] = df[c].map(clean_text)
        df = df[df["id"].notna()]
        return df

    # All other tables carry a company_id (or id for companies).
    df["company_id"] = df["company_id"].map(normalize_ticker)

    if name in YEAR_TABLES and "year" in df.columns:
        raw = df["year"]
        df["year"] = raw.map(normalize_year)
        bad = df[df["year"].isna()]
        for _, r in bad.iterrows():
            parse_failures.append({
                "table": name, "company_id": r.get("company_id"),
                "raw_value": str(r.get("year")), "issue": "year PARSE_ERROR",
            })
        df = df[df["year"].notna()]

    if name == "documents" and "Year" in df.columns:
        df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
        df = df[df["Year"].notna()]
        df["Year"] = df["Year"].astype(int)

    if name == "market_cap" and "year" in df.columns:
        df["year"] = pd.to_numeric(df["year"], errors="coerce")
        df = df[df["year"].notna()]
        df["year"] = df["year"].astype(int)

    if name == "peer_groups":
        df["is_benchmark"] = df["is_benchmark"].astype(bool).astype(int)

    if name in NUMERIC_TABLES:
        for c in TABLE_COLUMNS[name]:
            if c in ("id", "company_id", "year", "date") or c in TEXT_COLUMNS:
                continue
            df[c] = pd.to_numeric(df[c], errors="coerce")

    return df


def _dedupe(name: str, df: pd.DataFrame, fails: list[dict]) -> pd.DataFrame:
    """Remove duplicate rows keeping the last occurrence (DQ-02)."""
    key = {"time": ["company_id", "year"]}
    if name in ("profitandloss", "balancesheet", "cashflow", "financial_ratios_source"):
        fails.extend(validator.rule_02_annual_pk(name, df))
        df = df.drop_duplicates(subset=["company_id", "year"], keep="last")
    elif name == "market_cap":
        df = df.drop_duplicates(subset=["company_id", "year"], keep="last")
    elif name == "stock_prices":
        df = df.drop_duplicates(subset=["company_id", "date"], keep="last")
    elif name == "documents":
        df = df.drop_duplicates(subset=["company_id", "Year"], keep="last")
    elif name in ("sectors", "analysis"):
        df = df.drop_duplicates(subset=["company_id"], keep="last")
    return df


def build_database(db_path: Path | str | None = None, check_urls: bool = False) -> dict:
    """Read, normalise, validate and load all 12 source files.

    Returns a dict with ``audit`` (DataFrame), ``failures`` (DataFrame),
    ``parse_failures`` (DataFrame) and ``tables`` (dict of DataFrames).
    """
    db_path = db_path or common.DB_PATH
    conn = common.get_connection(db_path)
    schema_sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    # Foreign keys must be off while parent tables are dropped, and on for inserts.
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.executescript(schema_sql)
    conn.execute("PRAGMA foreign_keys = ON")

    failures: list[dict] = []
    parse_failures: list[dict] = []
    audit_rows: list[dict] = []
    tables: dict[str, pd.DataFrame] = {}

    logger.info("Reading %d source files from %s", len(common.DATASETS), common.DATA_DIR)

    # --- companies first (parent) -----------------------------------------
    companies = _normalise("companies", common.read_source("companies"), parse_failures)
    failures.extend(validator.rule_01_company_pk(companies))
    companies = companies.drop_duplicates(subset=["id"], keep="first")
    valid_ids = set(companies["id"])
    tables["companies"] = companies

    order = ["profitandloss", "balancesheet", "cashflow", "analysis", "documents",
             "prosandcons", "sectors", "market_cap", "stock_prices", "peer_groups",
             "financial_ratios_source"]

    for name in order:
        raw = common.read_source(SOURCE_FOR.get(name, name))
        rows_in = len(raw)
        t0 = time.perf_counter()
        df = _normalise(name, raw, parse_failures)
        df = _dedupe(name, df, failures)
        # FK filter
        before_fk = len(df)
        failures.extend(validator.rule_03_fk(name, df, valid_ids))
        df = df[df["company_id"].isin(valid_ids)]
        rejected = rows_in - len(df)
        tables[name] = df
        runtime = round(time.perf_counter() - t0, 3)
        audit_rows.append({
            "table": name, "rows_in": rows_in, "rows_out": len(df),
            "rejected": rejected, "fk_dropped": before_fk - len(df),
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"), "runtime_s": runtime,
        })
        logger.info("Loaded %-26s in=%d out=%d rejected=%d", name, rows_in, len(df), rejected)

    audit_rows.insert(0, {
        "table": "companies", "rows_in": len(companies), "rows_out": len(companies),
        "rejected": 0, "fk_dropped": 0,
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"), "runtime_s": 0.0,
    })

    # --- run remaining DQ rules -------------------------------------------
    bank_ids = set(tables["sectors"].loc[
        tables["sectors"]["broad_sector"] == "Financials", "company_id"
    ])

    pl, bs, cf = tables["profitandloss"], tables["balancesheet"], tables["cashflow"]
    failures.extend(validator.rule_04_bs_balance(bs))
    failures.extend(validator.rule_05_opm_crosscheck(pl))
    failures.extend(validator.rule_06_positive_sales(pl, bank_ids))
    failures.extend(validator.rule_07_year_format(pd.concat([pl, bs, cf], ignore_index=True)))
    failures.extend(validator.rule_08_ticker_format(companies, "id"))
    failures.extend(validator.rule_09_net_cash(cf))
    failures.extend(validator.rule_10_fixed_assets(bs))
    failures.extend(validator.rule_11_tax_range(pl))
    failures.extend(validator.rule_12_dividend_cap(pl))
    failures.extend(validator.rule_13_url_validity(tables["documents"], check_network=check_urls))
    failures.extend(validator.rule_14_eps_sign(pl))
    failures.extend(validator.rule_15_bs_balance_strict(bs))
    failures.extend(validator.rule_16_coverage(pl, bs, cf))

    # --- write tables ------------------------------------------------------
    for name, df in tables.items():
        cols = TABLE_COLUMNS[name]
        sub = df.reindex(columns=cols)
        sub.to_sql(name, conn, if_exists="append", index=False)
    conn.commit()
    conn.close()

    audit_df = pd.DataFrame(audit_rows)
    failures_df = pd.DataFrame(failures, columns=["rule_id", "severity", "company_id", "year", "field", "issue"])
    parse_df = pd.DataFrame(parse_failures, columns=["table", "company_id", "raw_value", "issue"])

    out = common.ROOT / "output"
    out.mkdir(exist_ok=True)
    audit_df.to_csv(out / "load_audit.csv", index=False)
    failures_df.to_csv(out / "validation_failures.csv", index=False)
    parse_df.to_csv(out / "parse_failures.csv", index=False)

    logger.info("Wrote %s | DQ failures=%d | parse errors=%d",
                db_path, len(failures_df), len(parse_df))
    return {"audit": audit_df, "failures": failures_df, "parse_failures": parse_df, "tables": tables}


if __name__ == "__main__":
    build_database(check_urls=False)

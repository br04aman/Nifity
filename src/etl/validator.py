"""Data-quality validation — 16 rules applied at ETL load time.

Each rule appends structured failure records:
``{rule_id, company_id, year, field, issue, severity}``.
CRITICAL failures halt or reject; WARNING/INFO failures are logged for review.
"""

from __future__ import annotations

import os
import re
from typing import Any

import pandas as pd

_RE_YEAR = re.compile(r"^\d{4}-\d{2}$")


def _rec(rule_id: str, severity: str, company_id: Any, year: Any, field: str, issue: str) -> dict:
    return {
        "rule_id": rule_id,
        "severity": severity,
        "company_id": company_id if pd.notna(company_id) else None,
        "year": year if pd.notna(year) else None,
        "field": field,
        "issue": issue,
    }


def rule_01_company_pk(companies: pd.DataFrame) -> list[dict]:
    """DQ-01 Company PK uniqueness."""
    fails = []
    dups = companies[companies.duplicated("id", keep=False)]
    for _, r in dups.iterrows():
        fails.append(_rec("DQ-01", "CRITICAL", r["id"], None, "id", "duplicate company ticker"))
    return fails


def rule_02_annual_pk(name: str, df: pd.DataFrame, key=("company_id", "year")) -> list[dict]:
    """DQ-02 No duplicate (company_id, year) pairs in time-series tables."""
    fails = []
    dups = df[df.duplicated(list(key), keep=False)]
    for _, r in dups.iterrows():
        fails.append(
            _rec("DQ-02", "CRITICAL", r[key[0]], r[key[1]], f"{name} PK", "duplicate (company_id, year)")
        )
    return fails


def rule_03_fk(name: str, child: pd.DataFrame, valid_ids: set[str]) -> list[dict]:
    """DQ-03 Foreign-key integrity — child company_id must exist in companies."""
    fails = []
    orphans = child[~child["company_id"].isin(valid_ids)]
    for _, r in orphans.iterrows():
        fails.append(
            _rec("DQ-03", "CRITICAL", r["company_id"], r.get("year"), f"{name}.company_id", "orphan company_id")
        )
    return fails


def rule_04_bs_balance(bs: pd.DataFrame) -> list[dict]:
    """DQ-04 Balance-sheet balance: |assets - liabilities| / assets < 1%."""
    fails = []
    for _, r in bs.iterrows():
        ta, tl = r.get("total_assets"), r.get("total_liabilities")
        if pd.notna(ta) and pd.notna(tl) and ta not in (0, None):
            if abs(ta - tl) / abs(ta) >= 0.01:
                fails.append(_rec("DQ-04", "WARNING", r["company_id"], r["year"], "total_assets",
                                  f"assets={ta} liabilities={tl} differ >1%"))
    return fails


def rule_05_opm_crosscheck(pl: pd.DataFrame) -> list[dict]:
    """DQ-05 OPM cross-check vs operating_profit/sales."""
    fails = []
    for _, r in pl.iterrows():
        sales, op, opm = r.get("sales"), r.get("operating_profit"), r.get("opm_percentage")
        if pd.notna(sales) and sales not in (0, None) and pd.notna(op) and pd.notna(opm):
            computed = op / sales * 100
            if abs(opm - computed) >= 1.0:
                fails.append(_rec("DQ-05", "WARNING", r["company_id"], r["year"], "opm_percentage",
                                  f"source={opm} computed={computed:.2f} diff>1%"))
    return fails


def rule_06_positive_sales(pl: pd.DataFrame, bank_ids: set[str]) -> list[dict]:
    """DQ-06 Sales > 0 for non-bank companies."""
    fails = []
    for _, r in pl.iterrows():
        if r["company_id"] in bank_ids:
            continue
        sales = r.get("sales")
        if pd.isna(sales) or sales <= 0:
            fails.append(_rec("DQ-06", "WARNING", r["company_id"], r["year"], "sales",
                              f"non-positive sales ({sales})"))
    return fails


def rule_07_year_format(df: pd.DataFrame) -> list[dict]:
    """DQ-07 Year format after normalisation (YYYY-MM)."""
    fails = []
    for _, r in df.iterrows():
        y = r.get("year")
        if y is None or not _RE_YEAR.match(str(y)):
            fails.append(_rec("DQ-07", "CRITICAL", r.get("company_id"), y, "year", "unparseable year label"))
    return fails


def rule_08_ticker_format(df: pd.DataFrame, field: str = "company_id") -> list[dict]:
    """DQ-08 Ticker format: stripped, upper, 2-12 chars."""
    fails = []
    for _, r in df.iterrows():
        v = r.get(field)
        if v is None or not isinstance(v, str) or not (2 <= len(v) <= 12) or v != v.strip().upper():
            fails.append(_rec("DQ-08", "CRITICAL", v, None, field, "invalid ticker format"))
    return fails


def rule_09_net_cash(cf: pd.DataFrame, tol: float = 10.0) -> list[dict]:
    """DQ-09 Net cash flow equals CFO+CFI+CFF within tolerance."""
    fails = []
    for _, r in cf.iterrows():
        cfo, cfi, cff, ncf = (
            r.get("operating_activity"), r.get("investing_activity"),
            r.get("financing_activity"), r.get("net_cash_flow"),
        )
        if all(pd.notna(x) for x in (cfo, cfi, cff, ncf)):
            if abs(ncf - (cfo + cfi + cff)) > tol:
                fails.append(_rec("DQ-09", "WARNING", r["company_id"], r["year"], "net_cash_flow",
                                  f"ncf={ncf} != sum={cfo + cfi + cff}"))
    return fails


def rule_10_fixed_assets(bs: pd.DataFrame) -> list[dict]:
    """DQ-10 Non-negative fixed assets."""
    fails = []
    for _, r in bs.iterrows():
        fa = r.get("fixed_assets")
        if pd.notna(fa) and fa < 0:
            fails.append(_rec("DQ-10", "WARNING", r["company_id"], r["year"], "fixed_assets",
                              f"negative fixed_assets ({fa}) coerced to 0"))
    return fails


def rule_11_tax_range(pl: pd.DataFrame) -> list[dict]:
    """DQ-11 Tax rate within [0, 60]."""
    fails = []
    for _, r in pl.iterrows():
        t = r.get("tax_percentage")
        if pd.notna(t) and not (0 <= t <= 60):
            fails.append(_rec("DQ-11", "WARNING", r["company_id"], r["year"], "tax_percentage",
                              f"out-of-range tax rate ({t})"))
    return fails


def rule_12_dividend_cap(pl: pd.DataFrame) -> list[dict]:
    """DQ-12 Dividend payout <= 200%."""
    fails = []
    for _, r in pl.iterrows():
        d = r.get("dividend_payout")
        if pd.notna(d) and d > 200:
            fails.append(_rec("DQ-12", "WARNING", r["company_id"], r["year"], "dividend_payout",
                              f"payout {d}% > 200%"))
    return fails


def rule_13_url_validity(documents: pd.DataFrame, check_network: bool = False) -> list[dict]:
    """DQ-13 Annual-report URL validity.

    With ``check_network`` a HEAD request is issued; otherwise a lightweight
    format check is performed (row is never rejected — URL decay is expected).
    """
    fails = []
    if check_network:
        import concurrent.futures
        import requests

        urls = documents["Annual_Report"].dropna().unique().tolist()

        def _head(u: str) -> tuple[str, int]:
            try:
                return u, requests.head(u, timeout=5, allow_redirects=True).status_code
            except Exception:
                return u, 0

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            status = dict(ex.map(_head, urls))
        for _, r in documents.iterrows():
            u = r.get("Annual_Report")
            if pd.isna(u) or status.get(u, 0) != 200:
                fails.append(_rec("DQ-13", "WARNING", r["company_id"], r.get("Year"), "Annual_Report",
                                  f"URL not 200 ({status.get(u, 'na')})"))
    else:
        for _, r in documents.iterrows():
            u = r.get("Annual_Report")
            if pd.isna(u) or not str(u).startswith("http"):
                fails.append(_rec("DQ-13", "WARNING", r["company_id"], r.get("Year"), "Annual_Report",
                                  "malformed URL"))
    return fails


def rule_14_eps_sign(pl: pd.DataFrame) -> list[dict]:
    """DQ-14 EPS sign consistent with net profit sign."""
    fails = []
    for _, r in pl.iterrows():
        eps, np_ = r.get("eps"), r.get("net_profit")
        if pd.notna(eps) and pd.notna(np_) and np_ > 0 and eps <= 0:
            fails.append(_rec("DQ-14", "WARNING", r["company_id"], r["year"], "eps",
                              f"eps={eps} but net_profit={np_}>0"))
    return fails


def rule_15_bs_balance_strict(bs: pd.DataFrame) -> list[dict]:
    """DQ-15 Informational strict balance counter."""
    fails = []
    for _, r in bs.iterrows():
        ta, tl = r.get("total_assets"), r.get("total_liabilities")
        if pd.notna(ta) and pd.notna(tl) and ta != tl:
            fails.append(_rec("DQ-15", "INFO", r["company_id"], r["year"], "total_assets",
                              "strict assets != liabilities"))
    return fails


def rule_16_coverage(pl: pd.DataFrame, bs: pd.DataFrame, cf: pd.DataFrame, min_years: int = 5) -> list[dict]:
    """DQ-16 Each company has >= min_years of P&L, BS and CF records."""
    counts = {
        "profitandloss": pl.groupby("company_id")["year"].nunique(),
        "balancesheet": bs.groupby("company_id")["year"].nunique(),
        "cashflow": cf.groupby("company_id")["year"].nunique(),
    }
    fails = []
    for table, series in counts.items():
        for cid, n in series.items():
            if n < min_years:
                fails.append(_rec("DQ-16", "WARNING", cid, None, f"{table}.years",
                                  f"only {n} years (< {min_years})"))
    return fails

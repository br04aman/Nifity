"""Parsing and validation of free-text qualitative fields (Module 9).

Three responsibilities:

* ``parse_analysis_text``  - extract ``(period_years, value_pct)`` pairs from the
  ``analysis`` table's free-text CAGR/ROE columns.
* ``cross_validate_cagr``  - compare the parsed text CAGR against the Ratio
  Engine's computed CAGR and flag large divergences.
* ``tag_about_company``    - classify ``companies.about_company`` into a sector
  tag via keyword matching and compare it to ``sectors.broad_sector``.
"""

from __future__ import annotations

import re

import pandas as pd

from src import common

logger = common.get_logger(__name__)

# ``analysis`` text fields that we parse into a long format.
ANALYSIS_FIELDS: dict[str, str] = {
    "compounded_sales_growth": "compounded_sales_growth",
    "compounded_profit_growth": "compounded_profit_growth",
    "stock_price_cagr": "stock_price_cagr",
    "roe": "roe",
}

# Primary pattern: "<n> Year(s): <value>".
_YEARS_RE = re.compile(r"(\d+)\s*Years?:?\s*([\d.\-]+)", re.IGNORECASE)
# Secondary patterns that carry no explicit year span.
_TTM_RE = re.compile(r"\bTTM\b:?\s*([\d.\-]+)", re.IGNORECASE)
_LAST_YEAR_RE = re.compile(r"\bLast\s+Year\b:?\s*([\d.\-]+)", re.IGNORECASE)

# parsed metric_type -> financial_ratios column used for cross-validation.
COMPUTED_MAP: dict[str, str] = {
    "compounded_sales_growth": "revenue_cagr_5yr",
    "compounded_profit_growth": "pat_cagr_5yr",
    "roe": "return_on_equity_pct",
}

DIVERGENCE_THRESHOLD_PCT = 5.0

# Ordered keyword -> sector tag rules. Earlier entries win ties.
TAG_KEYWORDS: list[tuple[str, str]] = [
    ("bank", "Banking"),
    ("financial", "Financials"),
    ("it services", "IT Services"),
    ("information technology", "IT Services"),
    ("software", "Software"),
    ("pharma", "Pharma"),
    ("drug", "Pharma"),
    ("cement", "Cement"),
    ("steel", "Steel"),
    ("power", "Power"),
    ("energy", "Energy"),
    ("insurance", "Insurance"),
    ("telecom", "Telecom"),
    ("retail", "Retail"),
    ("fmcg", "FMCG"),
    ("auto", "Auto"),
]


def _extract_period_value(text: object) -> tuple[int | None, float | None]:
    """Return ``(period_years, value_pct)`` parsed from one text field."""
    if not isinstance(text, str) or not text.strip():
        return None, None
    match = _YEARS_RE.search(text)
    if match:
        return int(match.group(1)), float(match.group(2))
    match = _TTM_RE.search(text)
    if match:
        return 1, float(match.group(1))
    match = _LAST_YEAR_RE.search(text)
    if match:
        return 1, float(match.group(1))
    return None, None


def parse_analysis_text(db_path=None) -> pd.DataFrame:
    """Extract a long-format table of periods/values from ``analysis`` text."""
    analysis = common.read_sql(
        "SELECT company_id, compounded_sales_growth, compounded_profit_growth, "
        "stock_price_cagr, roe FROM analysis",
        db_path=db_path,
    )

    rows: list[dict[str, object]] = []
    for record in analysis.itertuples(index=False):
        for field, metric_type in ANALYSIS_FIELDS.items():
            period_years, value_pct = _extract_period_value(getattr(record, field))
            if period_years is None:
                continue
            rows.append(
                {
                    "company_id": record.company_id,
                    "metric_type": metric_type,
                    "period_years": period_years,
                    "value_pct": value_pct,
                }
            )

    out = pd.DataFrame(
        rows,
        columns=["company_id", "metric_type", "period_years", "value_pct"],
    )
    outdir = common.ROOT / "output"
    outdir.mkdir(exist_ok=True)
    out.to_csv(outdir / "analysis_parsed.csv", index=False)
    logger.info("analysis_parsed rows=%d (companies=%d)", len(out), out["company_id"].nunique())
    return out


def _latest_computed(db_path=None) -> dict[str, dict[str, float]]:
    """Return ``{column: {company_id: last non-null value}}`` for computed CAGRs."""
    fr = common.read_sql(
        "SELECT company_id, year, revenue_cagr_5yr, pat_cagr_5yr, return_on_equity_pct "
        "FROM financial_ratios",
        db_path=db_path,
    )
    fr = fr.sort_values(["company_id", "year"])
    result: dict[str, dict[str, float]] = {}
    for column in {"revenue_cagr_5yr", "pat_cagr_5yr", "return_on_equity_pct"}:
        subset = fr.dropna(subset=[column])
        result[column] = subset.groupby("company_id")[column].last().to_dict()
    return result


def cross_validate_cagr(db_path=None) -> pd.DataFrame:
    """Compare parsed text CAGR vs the Ratio Engine computed CAGR per company."""
    parsed = parse_analysis_text(db_path)
    computed = _latest_computed(db_path)

    rows: list[dict[str, object]] = []
    for record in parsed.itertuples(index=False):
        column = COMPUTED_MAP.get(record.metric_type)
        computed_value = computed.get(column, {}).get(record.company_id) if column else None
        if computed_value is not None and pd.notna(computed_value):
            computed_value = float(computed_value)
            divergence = float(record.value_pct) - computed_value
            flag = abs(divergence) > DIVERGENCE_THRESHOLD_PCT
        else:
            computed_value = None
            divergence = None
            flag = False
        rows.append(
            {
                "company_id": record.company_id,
                "metric_type": record.metric_type,
                "period_years": record.period_years,
                "parsed_value_pct": record.value_pct,
                "computed_value_pct": computed_value,
                "divergence_pct": divergence,
                "flag": bool(flag),
            }
        )

    out = pd.DataFrame(
        rows,
        columns=[
            "company_id", "metric_type", "period_years", "parsed_value_pct",
            "computed_value_pct", "divergence_pct", "flag",
        ],
    )
    outdir = common.ROOT / "output"
    outdir.mkdir(exist_ok=True)
    out.to_csv(outdir / "nlp_cross_validation.csv", index=False)
    logger.info("nlp_cross_validation rows=%d flags=%d", len(out), int(out["flag"].sum()))
    return out


def _detect_tag(text: object) -> str | None:
    """Return the first sector tag whose keyword appears in ``text``."""
    if not isinstance(text, str) or not text.strip():
        return None
    low = text.lower()
    for keyword, tag in TAG_KEYWORDS:
        if re.search(r"\b" + re.escape(keyword), low):
            return tag
    return None


def tag_about_company(db_path=None) -> pd.DataFrame:
    """Classify every company's ``about_company`` text and compare to its sector."""
    companies = common.read_sql(
        "SELECT id AS company_id, about_company FROM companies", db_path=db_path
    )
    sectors = common.read_sql(
        "SELECT company_id, broad_sector FROM sectors", db_path=db_path
    )
    merged = companies.merge(sectors, on="company_id", how="left")

    rows: list[dict[str, object]] = []
    for record in merged.itertuples(index=False):
        detected = _detect_tag(record.about_company)
        actual = record.broad_sector if isinstance(record.broad_sector, str) else None
        match = bool(detected and actual and detected.lower() == actual.lower())
        rows.append(
            {
                "company_id": record.company_id,
                "detected_tag": detected,
                "actual_broad_sector": actual,
                "match": match,
            }
        )

    out = pd.DataFrame(
        rows, columns=["company_id", "detected_tag", "actual_broad_sector", "match"]
    )
    outdir = common.ROOT / "output"
    outdir.mkdir(exist_ok=True)
    out.to_csv(outdir / "business_tag_validation.csv", index=False)
    matched = int(out["match"].sum())
    tagged = int(out["detected_tag"].notna().sum())
    logger.info("business_tag_validation rows=%d tagged=%d matched=%d", len(out), tagged, matched)
    return out


def main() -> None:
    """Run the full parser pipeline and write all three output CSVs."""
    parse_analysis_text()
    cross_validate_cagr()
    tag_about_company()


if __name__ == "__main__":
    main()

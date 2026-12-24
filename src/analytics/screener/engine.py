"""Investment Screener engine (Module 3).

Builds a one-row-per-company screening universe from the latest financial
ratios, sector and market-cap data, scores every company on a 0-100 composite
block and runs the preset / custom screens declared in
``config/screener_config.yaml``.

Outputs
-------
``output/screener_output.xlsx``  one sheet per preset plus a ``composite`` sheet.
``output/screener_results.csv``  the full ranked composite universe.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src import common

logger = common.get_logger(__name__)

CONFIG_PATH: Path = common.ROOT / "config" / "screener_config.yaml"
OUTPUT_DIR: Path = common.ROOT / "output"
XLSX_PATH: Path = OUTPUT_DIR / "screener_output.xlsx"
CSV_PATH: Path = OUTPUT_DIR / "screener_results.csv"

# Composite-score block: weight key -> source column in the universe.
COMPOSITE_METRICS: list[str] = [
    "roe", "roce", "npm", "fcf_cagr_5yr", "cfo_pat", "fcf_positive",
    "revenue_cagr_5yr", "pat_cagr_5yr", "debt_to_equity", "interest_coverage",
]
METRIC_COLUMN_MAP: dict[str, str] = {
    "roe": "return_on_equity_pct",
    "roce": "return_on_capital_employed_pct",
    "npm": "net_profit_margin_pct",
    "fcf_cagr_5yr": "fcf_cagr_5yr",
    "cfo_pat": "cfo_pat_ratio",
    "fcf_positive": "fcf_positive",
    "revenue_cagr_5yr": "revenue_cagr_5yr",
    "pat_cagr_5yr": "pat_cagr_5yr",
    "debt_to_equity": "debt_to_equity",
    "interest_coverage": "interest_coverage",
}
# Metrics scored through config lookup tables instead of winsorisation.
LOOKUP_METRICS: dict[str, str] = {
    "debt_to_equity": "de_score_points",
    "interest_coverage": "icr_score_points",
}
# Short filter aliases (used by the custom-filter builder).
FILTER_ALIASES: dict[str, str] = {
    "roe": "return_on_equity_pct",
    "roce": "return_on_capital_employed_pct",
    "npm": "net_profit_margin_pct",
    "opm": "operating_profit_margin_pct",
    "de": "debt_to_equity",
    "icr": "interest_coverage",
    "cagr": "revenue_cagr_5yr",
    "revenue_cagr": "revenue_cagr_5yr",
    "pat_cagr": "pat_cagr_5yr",
    "fcf": "free_cash_flow_cr",
    "fcf_cagr": "fcf_cagr_5yr",
    "pe": "pe_ratio",
    "pb": "pb_ratio",
    "div_yield": "dividend_yield_pct",
    "dividend_yield": "dividend_yield_pct",
    "market_cap": "market_cap_crore",
}
# Canonical column order for the composite sheet.
UNIVERSE_COLUMNS: list[str] = [
    "company_id", "company_name", "broad_sector", "sub_sector", "year",
    "return_on_equity_pct", "return_on_capital_employed_pct", "return_on_assets_pct",
    "net_profit_margin_pct", "operating_profit_margin_pct", "ebit_margin_pct",
    "debt_to_equity", "interest_coverage", "net_debt_to_ebitda", "net_debt_cr",
    "asset_turnover", "fixed_asset_turnover", "working_capital_days",
    "revenue_cagr_3yr", "revenue_cagr_5yr", "revenue_cagr_10yr",
    "pat_cagr_3yr", "pat_cagr_5yr", "eps_cagr_5yr", "fcf_cagr_5yr",
    "free_cash_flow_cr", "cfo_pat_ratio", "capex_intensity_pct", "fcf_conversion_pct",
    "earnings_per_share", "book_value_per_share", "dividend_payout_ratio_pct",
    "total_debt_cr", "cash_from_operations_cr", "capex_cr", "sales", "net_profit",
    "pe_ratio", "pb_ratio", "ev_ebitda", "dividend_yield_pct", "market_cap_crore",
    "fcf_yield", "composite_score",
]
# Column subset written for each preset sheet (24+ KPI columns).
DISPLAY_COLUMNS: list[str] = [
    "company_id", "company_name", "broad_sector",
    "return_on_equity_pct", "return_on_capital_employed_pct", "net_profit_margin_pct",
    "operating_profit_margin_pct", "debt_to_equity", "interest_coverage", "net_debt_to_ebitda",
    "revenue_cagr_3yr", "revenue_cagr_5yr", "pat_cagr_3yr", "pat_cagr_5yr", "fcf_cagr_5yr",
    "free_cash_flow_cr", "cfo_pat_ratio", "fcf_conversion_pct", "capex_intensity_pct",
    "dividend_payout_ratio_pct", "pe_ratio", "pb_ratio", "ev_ebitda", "dividend_yield_pct",
    "market_cap_crore", "fcf_yield", "composite_score",
]
# Cell colour rules: column -> predicate returning True when the value is good.
COLOUR_RULES: dict[str, "object"] = {
    "return_on_equity_pct": lambda v: v > 15,
    "debt_to_equity": lambda v: v < 1,
    "free_cash_flow_cr": lambda v: v > 0,
    "revenue_cagr_5yr": lambda v: v > 10,
}
GOOD_FILL = PatternFill("solid", fgColor="C6EFCE")
BAD_FILL = PatternFill("solid", fgColor="FFC7CE")
HEADER_FONT = Font(bold=True)
HEADER_ALIGN = Alignment(horizontal="center")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def _load_config(path: Path = CONFIG_PATH) -> dict:
    """Load the screener YAML configuration."""
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


# ---------------------------------------------------------------------------
# Universe assembly
# ---------------------------------------------------------------------------
def _latest_complete_rows(fr: pd.DataFrame) -> pd.DataFrame:
    """Return the latest usable ratio row per company, one row per company.

    Some companies carry a sparse trailing period (e.g. ``2024-09``) holding
    only debt/equity while every other KPI is null. Such a row is not a valid
    reporting period, so completeness (a populated ROE) is required; companies
    without any complete row fall back to their most recent row.
    """
    fr = fr.copy()
    fr["year"] = fr["year"].astype(str)
    complete = fr[fr["return_on_equity_pct"].notna()]
    latest = complete.sort_values("year").groupby("company_id").tail(1)
    have = set(latest["company_id"])
    fallback = fr[~fr["company_id"].isin(have)].sort_values("year").groupby("company_id").tail(1)
    return pd.concat([latest, fallback], ignore_index=True)


def _lookup_score(values: pd.Series, points: dict) -> pd.Series:
    """Map raw values to a 0-100 score via linear interpolation of lookup points."""
    keys = sorted(points, key=lambda k: float(k))
    xp = np.array([float(k) for k in keys], dtype=float)
    fp = np.array([float(points[k]) for k in keys], dtype=float)
    v = pd.to_numeric(values, errors="coerce").astype(float)
    interp = np.interp(v.to_numpy(dtype=float), xp, fp)
    return pd.Series(interp, index=values.index).where(v.notna())


def _winsor_score(series: pd.Series) -> pd.Series:
    """Winsorise a KPI at P10-P90 and rescale it to a 0-100 score."""
    v = pd.to_numeric(series, errors="coerce").astype(float)
    median = v.median()
    v = v.fillna(median)
    if v.notna().sum() == 0:
        return pd.Series(50.0, index=series.index)
    lo, hi = v.quantile(0.10), v.quantile(0.90)
    if hi == lo:
        return pd.Series(50.0, index=series.index)
    return (v.clip(lower=lo, upper=hi) - lo) / (hi - lo) * 100.0


def _add_composite_score(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Add ``fcf_positive``, ``fcf_yield`` and the weighted ``composite_score``."""
    df = df.copy()
    df["fcf_positive"] = (pd.to_numeric(df["free_cash_flow_cr"], errors="coerce").fillna(0.0) > 0).astype(float)
    df["fcf_yield"] = (
        pd.to_numeric(df["free_cash_flow_cr"], errors="coerce")
        / pd.to_numeric(df["market_cap_crore"], errors="coerce").replace(0, np.nan)
        * 100.0
    )
    weights = cfg["composite_weights"]
    total = pd.Series(0.0, index=df.index)
    for metric in COMPOSITE_METRICS:
        weight = float(weights.get(metric, 0.0))
        if metric in LOOKUP_METRICS:
            score = _lookup_score(df[metric], cfg[LOOKUP_METRICS[metric]])
        else:
            score = _winsor_score(df[METRIC_COLUMN_MAP[metric]])
        total = total + score.fillna(score.median()) * weight
    df["composite_score"] = total.round(2)
    return df


def load_universe(db_path: Path | str | None = None) -> pd.DataFrame:
    """Return one row per company with its latest KPIs, sector and market-cap fields."""
    ratios = common.read_sql("SELECT * FROM financial_ratios", db_path=db_path)
    ratios = _latest_complete_rows(ratios)

    companies = common.read_sql(
        "SELECT id AS company_id, company_name FROM companies", db_path=db_path)
    sectors = common.read_sql(
        "SELECT company_id, broad_sector, sub_sector FROM sectors", db_path=db_path)
    market_cap = common.read_sql(
        "SELECT company_id, year, market_cap_crore, pe_ratio, pb_ratio, ev_ebitda, "
        "dividend_yield_pct FROM market_cap", db_path=db_path)
    market_cap = market_cap.sort_values("year").groupby("company_id").tail(1).drop(columns=["year"])

    universe = ratios.merge(companies, on="company_id", how="left")
    universe = universe.merge(sectors, on="company_id", how="left")
    universe = universe.merge(market_cap, on="company_id", how="left")
    universe = _add_composite_score(universe, _load_config())
    return _order_columns(universe.reset_index(drop=True))


def _order_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Reorder columns, placing the canonical universe columns first."""
    ordered = [c for c in UNIVERSE_COLUMNS if c in df.columns]
    rest = [c for c in df.columns if c not in ordered]
    return df[ordered + rest]


# ---------------------------------------------------------------------------
# Screening
# ---------------------------------------------------------------------------
def _resolve_metric(name: str) -> str:
    """Resolve a short filter alias to its universe column name."""
    return FILTER_ALIASES.get(name, name)


def _normalise_filters(filters: dict) -> dict:
    """Convert flat ``min_x``/``max_x`` filters into ``{column: {min|max: value}}``."""
    normalised: dict[str, dict] = {}
    for key, value in filters.items():
        if isinstance(value, dict):
            normalised[_resolve_metric(key)] = dict(value)
        elif key.startswith("min_"):
            normalised.setdefault(_resolve_metric(key[4:]), {})["min"] = value
        elif key.startswith("max_"):
            normalised.setdefault(_resolve_metric(key[4:]), {})["max"] = value
    return normalised


def _apply_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    """Apply ``{column: {min|max: value}}`` metric filters to a universe frame."""
    out = df
    for metric, bound in filters.items():
        if metric not in out.columns:
            continue
        values = pd.to_numeric(out[metric], errors="coerce")
        if bound.get("min") is not None:
            out = out[values >= bound["min"]]
            values = values.loc[out.index]
        if bound.get("max") is not None:
            out = out[values <= bound["max"]]
            values = values.loc[out.index]
    return out


def _screen(universe: pd.DataFrame, cfg: dict, filters: dict | None = None,
            preset: str | None = None, sector: str | None = None,
            limit: int | None = None) -> pd.DataFrame:
    """Filter, rank and trim a pre-loaded universe frame."""
    df = universe
    rank_by, rank_desc = "composite_score", True
    if preset is not None:
        preset_cfg = cfg["presets"][preset]
        df = _apply_filters(df, preset_cfg.get("filters", {}))
        rank_by = preset_cfg.get("rank_by", "composite_score")
        rank_desc = bool(preset_cfg.get("rank_desc", True))
    if filters:
        df = _apply_filters(df, _normalise_filters(filters))
    if sector:
        df = df[df["broad_sector"] == sector]
    if rank_by in df.columns:
        df = df.sort_values(rank_by, ascending=not rank_desc, na_position="last")
    if limit is None:
        limit = cfg.get("default_limit")
    if limit is not None:
        df = df.head(int(limit))
    return df.reset_index(drop=True)


def run_screener(filters: dict | None = None, preset: str | None = None,
                 sector: str | None = None, limit: int | None = None,
                 db_path: Path | str | None = None) -> pd.DataFrame:
    """Run a screen over the freshly loaded universe and return the ranked result set."""
    return _screen(load_universe(db_path), _load_config(), filters, preset, sector, limit)


def run_preset(name: str, db_path: Path | str | None = None) -> pd.DataFrame:
    """Run a single configured preset by name."""
    return run_screener(preset=name, db_path=db_path)


def run_all_presets(db_path: Path | str | None = None) -> dict[str, pd.DataFrame]:
    """Run every configured preset and return ``{preset_name: ranked_results}``."""
    cfg = _load_config()
    universe = load_universe(db_path)
    return {name: _screen(universe, cfg, preset=name) for name in cfg["presets"]}


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def _style_workbook(path: Path) -> None:
    """Bold the header row, freeze panes, colour-code KPIs and size columns."""
    workbook = load_workbook(path)
    for worksheet in workbook.worksheets:
        headers = [cell.value for cell in worksheet[1]]
        for cell in worksheet[1]:
            cell.font = HEADER_FONT
            cell.alignment = HEADER_ALIGN
        worksheet.freeze_panes = "A2"
        for col_idx, header in enumerate(headers, start=1):
            rule = COLOUR_RULES.get(header)
            width = len(str(header))
            for (cell,) in worksheet.iter_rows(min_row=2, min_col=col_idx, max_col=col_idx):
                value = cell.value
                if value is not None:
                    width = max(width, len(str(value)))
                if rule is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
                    cell.fill = GOOD_FILL if rule(float(value)) else BAD_FILL
            worksheet.column_dimensions[get_column_letter(col_idx)].width = min(width + 2, 40)
    workbook.save(path)


def export_results(preset_results: dict[str, pd.DataFrame], composite: pd.DataFrame,
                   xlsx_path: Path = XLSX_PATH, csv_path: Path = CSV_PATH) -> Path:
    """Write the preset workbook (one sheet each) plus the composite sheet and CSV."""
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        for name, result in preset_results.items():
            columns = [c for c in DISPLAY_COLUMNS if c in result.columns]
            result[columns].to_excel(writer, sheet_name=name[:31], index=False)
        composite.to_excel(writer, sheet_name="composite", index=False)
    _style_workbook(xlsx_path)
    composite.to_csv(csv_path, index=False)
    return xlsx_path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main(db_path: Path | str | None = None) -> dict[str, pd.DataFrame]:
    """Run all presets, export the workbook/CSV and log a per-preset summary."""
    cfg = _load_config()
    universe = load_universe(db_path)
    composite = universe.sort_values("composite_score", ascending=False).reset_index(drop=True)
    preset_results = {name: _screen(universe, cfg, preset=name) for name in cfg["presets"]}
    export_results(preset_results, composite)

    summary = {name: len(result) for name, result in preset_results.items()}
    print("Screener results per preset:")
    for name, count in summary.items():
        print(f"  {name}: {count}")
    print(f"  composite universe: {len(composite)} companies")
    logger.info("Screener summary: %s | composite=%d | workbook=%s",
                summary, len(composite), XLSX_PATH)
    return preset_results


if __name__ == "__main__":
    main()

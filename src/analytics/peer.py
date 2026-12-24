"""Peer Comparison Engine (Module 4).

Computes within-peer-group percentile rankings for 20 financial metrics and
persists them to the ``peer_percentiles`` table; produces the peer-comparison
workbook (``output/peer_comparison.xlsx``), one 8-axis radar chart per company
(``reports/radar_charts/``) and best-in-class / watch-list badges
(``output/peer_badges.csv``).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import common

logger = common.get_logger(__name__)

# 20 financial_ratios columns compared across peers.
METRICS: list[str] = [
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "ebit_margin_pct",
    "return_on_assets_pct",
    "debt_to_equity",
    "interest_coverage",
    "free_cash_flow_cr",
    "cfo_pat_ratio",
    "asset_turnover",
    "fcf_conversion_pct",
    "revenue_cagr_3yr",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "eps_cagr_5yr",
    "fcf_cagr_5yr",
    "book_value_per_share",
    "earnings_per_share",
    "net_debt_to_ebitda",
]

# Metrics where a *lower* value is better; their percentile is inverted.
INVERTED_METRICS: set[str] = {"debt_to_equity", "net_debt_to_ebitda"}

# (column, axis label) for the 8-axis radar chart.
RADAR_METRICS: list[tuple[str, str]] = [
    ("return_on_equity_pct", "ROE"),
    ("return_on_capital_employed_pct", "ROCE"),
    ("net_profit_margin_pct", "NPM"),
    ("debt_to_equity", "D/E"),
    ("free_cash_flow_cr", "FCF"),
    ("pat_cagr_5yr", "PAT CAGR 5yr"),
    ("revenue_cagr_5yr", "Revenue CAGR 5yr"),
    ("eps_cagr_5yr", "EPS CAGR 5yr"),
]

# 10 metrics used for the best-in-class / watch-list classification.
CORE_METRICS: list[str] = [
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "ebit_margin_pct",
    "return_on_assets_pct",
    "debt_to_equity",
    "interest_coverage",
    "pat_cagr_5yr",
    "revenue_cagr_5yr",
]

TOP_QUARTILE = 0.75
BOTTOM_QUARTILE = 0.25
BEST_IN_CLASS_MIN = 6
WATCH_LIST_MIN = 4


def _load_latest(db_path=None) -> pd.DataFrame:
    """Return the latest usable financial_ratios row per company, joined to names and peer group."""
    cols = ", ".join(METRICS)
    fr = common.read_sql(
        f"SELECT company_id, year, sales, net_profit, {cols} FROM financial_ratios",
        db_path=db_path,
    )
    fr["year"] = fr["year"].astype(str)
    fr = fr.sort_values(["company_id", "year"])
    # Drop fully-empty partial periods (e.g. a stray interim/quarter balance-sheet row)
    # before picking the latest, matching the convention in src/nlp/pros_cons_generator.py.
    usable = fr.dropna(subset=["net_profit", "return_on_equity_pct", "sales"], how="all")
    fr = usable.groupby("company_id", as_index=False).tail(1).reset_index(drop=True)
    fr = fr[["company_id", "year", *METRICS]]
    comp = common.read_sql(
        "SELECT id AS company_id, company_name FROM companies", db_path=db_path
    )
    pg = common.read_sql(
        "SELECT company_id, peer_group_name FROM peer_groups", db_path=db_path
    )
    df = fr.merge(comp, on="company_id", how="left")
    df = df.merge(pg, on="company_id", how="left")
    return df


def _percentiles(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Percentile rank (0-1) of a series, optionally inverted so lower values rank higher."""
    s = pd.to_numeric(values, errors="coerce").astype(float)
    out = pd.Series(np.nan, index=s.index, dtype=float)
    n = int(s.notna().sum())
    if n == 0:
        return out
    if n == 1:
        out[s.notna()] = 0.5
        return out
    rank = s.rank(method="average", ascending=True)
    pr = (rank - 1.0) / (n - 1.0)
    return (1.0 - pr) if not higher_is_better else pr


def _as_float(value) -> float:
    """Return a float value, mapping missing input to NaN."""
    return float(value) if pd.notna(value) else np.nan


def _pct_to_100(value) -> float:
    """Convert a 0-1 percentile to a 0-100 axis value, mapping NaN to 0."""
    return float(value) * 100.0 if pd.notna(value) else 0.0


def compute_peer_percentiles(db_path=None) -> pd.DataFrame:
    """Compute within-group percentiles for every member/metric and persist them."""
    df = _load_latest(db_path)
    scoped = df[df["peer_group_name"].notna()]
    records: list[dict] = []
    for pg_name, grp in scoped.groupby("peer_group_name", sort=True):
        for metric in METRICS:
            pr = _percentiles(grp[metric], metric not in INVERTED_METRICS)
            for idx, meta in grp.iterrows():
                records.append(
                    {
                        "company_id": meta["company_id"],
                        "peer_group_name": str(pg_name),
                        "metric": metric,
                        "year": meta["year"],
                        "value": _as_float(meta[metric]),
                        "percentile_rank": _as_float(pr.loc[idx]),
                    }
                )
    long = pd.DataFrame(
        records,
        columns=[
            "company_id",
            "peer_group_name",
            "metric",
            "year",
            "value",
            "percentile_rank",
        ],
    )
    conn = common.get_connection(db_path)
    try:
        conn.execute("DELETE FROM peer_percentiles")
        long.to_sql("peer_percentiles", conn, if_exists="append", index=False)
        conn.commit()
    finally:
        conn.close()
    logger.info(
        "peer_percentiles rows=%d groups=%d metrics=%d",
        len(long),
        long["peer_group_name"].nunique(),
        long["metric"].nunique(),
    )
    return long


def peer_comparison_table(peer_group_name: str, db_path=None) -> pd.DataFrame:
    """Return members (rows) x 20 within-group percentile columns for one peer group."""
    df = _load_latest(db_path)
    grp = df[df["peer_group_name"] == peer_group_name]
    if grp.empty:
        raise KeyError(f"unknown peer group: {peer_group_name}")
    out = pd.DataFrame(
        {
            "company_id": grp["company_id"].values,
            "company_name": grp["company_name"].values,
        }
    )
    for metric in METRICS:
        out[metric] = _percentiles(grp[metric], metric not in INVERTED_METRICS).values
    return out


def export_peer_comparison_xlsx(db_path=None, path=None) -> Path:
    """Write output/peer_comparison.xlsx with one colour-coded sheet per peer group."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    df = _load_latest(db_path)
    scoped = df[df["peer_group_name"].notna()]
    path = path or (common.ROOT / "output" / "peer_comparison.xlsx")
    path.parent.mkdir(parents=True, exist_ok=True)

    fills = {
        "green": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
        "yellow": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
        "red": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
    }
    header_font = Font(bold=True)
    center = Alignment(horizontal="center")
    headers = ["company_id", "company_name", *METRICS]

    wb = Workbook()
    wb.remove(wb.active)
    for pg_name, grp in scoped.groupby("peer_group_name", sort=True):
        ws = wb.create_sheet(title=str(pg_name)[:31])
        ws.append(headers)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col)
            cell.font = header_font
            cell.alignment = center
        pr = {m: _percentiles(grp[m], m not in INVERTED_METRICS) for m in METRICS}
        for offset, (idx, meta) in enumerate(grp.iterrows()):
            r = offset + 2
            ws.cell(row=r, column=1, value=meta["company_id"])
            ws.cell(row=r, column=2, value=meta["company_name"])
            for j, metric in enumerate(METRICS, start=3):
                val = meta[metric]
                cell = ws.cell(row=r, column=j, value=_as_float(val))
                if np.isnan(cell.value):
                    cell.value = None
                p = pr[metric].loc[idx]
                if pd.notna(p):
                    if p >= TOP_QUARTILE:
                        cell.fill = fills["green"]
                    elif p <= BOTTOM_QUARTILE:
                        cell.fill = fills["red"]
                    else:
                        cell.fill = fills["yellow"]
        ws.freeze_panes = "C2"
        ws.column_dimensions["A"].width = 12
        ws.column_dimensions["B"].width = 30
        for j in range(3, len(headers) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 16

    wb.save(path)
    logger.info("wrote %s (%d sheets)", path, len(wb.sheetnames))
    return path


def _scope_percentiles(scope: pd.DataFrame, idx) -> tuple[list[float], list[float]]:
    """Return (company, peer-average) 0-100 radar values for one member index."""
    company: list[float] = []
    peer_avg: list[float] = []
    for metric, _ in RADAR_METRICS:
        pr = _percentiles(scope[metric], metric not in INVERTED_METRICS)
        company.append(_pct_to_100(pr.loc[idx]))
        peer_avg.append(_pct_to_100(pr.mean()))
    return company, peer_avg


def radar_data(ticker: str, db_path=None) -> dict:
    """Return company vs peer-average radar values (0-100) for the 8 radar metrics."""
    df = _load_latest(db_path)
    match = df[df["company_id"] == ticker]
    if match.empty:
        raise KeyError(f"unknown ticker: {ticker}")
    row = match.iloc[0]
    idx = match.index[0]
    pg_name = row["peer_group_name"]
    if pd.notna(pg_name):
        scope = df[df["peer_group_name"] == pg_name]
        label = str(pg_name)
    else:
        scope = df
        label = "Universe"
    company, peer_avg = _scope_percentiles(scope, idx)
    return {
        "ticker": ticker,
        "peer_group": label,
        "axes": [lbl for _, lbl in RADAR_METRICS],
        "company": company,
        "peer_avg": peer_avg,
    }


def _draw_radar(ax, angles, company, peer_avg, labels, title) -> None:
    """Draw one filled radar polygon for a company overlaying its peer average."""
    ang = angles + angles[:1]
    cvals = list(company) + [company[0]]
    pvals = list(peer_avg) + [peer_avg[0]]
    ax.set_theta_offset(np.pi / 2.0)
    ax.set_theta_direction(-1)
    ax.set_xticks(angles)
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylim(0, 100)
    ax.set_yticks([25, 50, 75, 100])
    ax.set_yticklabels(["25", "50", "75", "100"], fontsize=6)
    ax.plot(ang, cvals, color="#1f77b4", linewidth=1.6, marker="o",
            markersize=3, label="Company")
    ax.fill(ang, cvals, color="#1f77b4", alpha=0.25)
    ax.plot(ang, pvals, color="#d62728", linewidth=1.3, linestyle="--",
            marker="o", markersize=3, label="Peer Avg")
    ax.fill(ang, pvals, color="#d62728", alpha=0.15)
    ax.set_title(title, fontsize=8, pad=18)
    ax.legend(loc="upper right", bbox_to_anchor=(1.30, 1.12), fontsize=6)


def generate_radar_charts(db_path=None, out_dir=None) -> int:
    """Render one 8-axis radar chart per company and return the number written."""
    df = _load_latest(db_path)
    out_dir = out_dir or (common.ROOT / "reports" / "radar_charts")
    out_dir.mkdir(parents=True, exist_ok=True)

    group_pr: dict[tuple[str, str], pd.Series] = {}
    for pg_name, grp in df[df["peer_group_name"].notna()].groupby(
        "peer_group_name", sort=True
    ):
        for metric, _ in RADAR_METRICS:
            group_pr[(str(pg_name), metric)] = _percentiles(
                grp[metric], metric not in INVERTED_METRICS
            )
    universe_pr = {
        m: _percentiles(df[m], m not in INVERTED_METRICS) for m, _ in RADAR_METRICS
    }
    angles = np.linspace(0.0, 2.0 * np.pi, len(RADAR_METRICS), endpoint=False).tolist()

    count = 0
    for idx, row in df.iterrows():
        pg_name = row["peer_group_name"]
        if pd.notna(pg_name):
            prs = {m: group_pr[(str(pg_name), m)] for m, _ in RADAR_METRICS}
            label = str(pg_name)
        else:
            prs = universe_pr
            label = "Universe"
        company = [_pct_to_100(prs[m].loc[idx]) for m, _ in RADAR_METRICS]
        peer_avg = [_pct_to_100(prs[m].mean()) for m, _ in RADAR_METRICS]

        fig = plt.figure(figsize=(5.2, 5.2))
        ax = fig.add_subplot(111, polar=True)
        _draw_radar(
            ax,
            angles,
            company,
            peer_avg,
            [lbl for _, lbl in RADAR_METRICS],
            f"{row['company_name']}\n{label}",
        )
        fig.savefig(out_dir / f"{row['company_id']}_radar.png", dpi=110, bbox_inches="tight")
        plt.close(fig)

        count += 1
        if count % 20 == 0:
            print(f"radar charts written: {count}")

    logger.info("radar charts written=%d dir=%s", count, out_dir)
    return count


def compute_peer_badges(db_path=None, path=None) -> pd.DataFrame:
    """Classify group members into best-in-class / watch-list badges and write the CSV."""
    df = _load_latest(db_path)
    scoped = df[df["peer_group_name"].notna()]
    records: list[dict] = []
    for pg_name, grp in scoped.groupby("peer_group_name", sort=True):
        pr = {m: _percentiles(grp[m], m not in INVERTED_METRICS) for m in CORE_METRICS}
        top = pd.Series(0, index=grp.index)
        bottom = pd.Series(0, index=grp.index)
        for metric in CORE_METRICS:
            p = pr[metric]
            top = top + (p >= TOP_QUARTILE).astype(int)
            bottom = bottom + (p <= BOTTOM_QUARTILE).astype(int)
        for idx, meta in grp.iterrows():
            records.append(
                {
                    "company_id": meta["company_id"],
                    "peer_group": str(pg_name),
                    "best_in_class": bool(top.loc[idx] >= BEST_IN_CLASS_MIN),
                    "watch_list": bool(bottom.loc[idx] >= WATCH_LIST_MIN),
                    "metrics_in_top_quartile": int(top.loc[idx]),
                    "metrics_in_bottom_quartile": int(bottom.loc[idx]),
                }
            )
    out = pd.DataFrame(
        records,
        columns=[
            "company_id",
            "peer_group",
            "best_in_class",
            "watch_list",
            "metrics_in_top_quartile",
            "metrics_in_bottom_quartile",
        ],
    )
    path = path or (common.ROOT / "output" / "peer_badges.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    logger.info(
        "peer_badges rows=%d best_in_class=%d watch_list=%d",
        len(out),
        int(out["best_in_class"].sum()),
        int(out["watch_list"].sum()),
    )
    return out


def build_all(db_path=None) -> dict:
    """Run the full Module 4 pipeline and return a summary dict."""
    long = compute_peer_percentiles(db_path)
    xlsx = export_peer_comparison_xlsx(db_path)
    n_charts = generate_radar_charts(db_path)
    badges = compute_peer_badges(db_path)
    return {
        "peer_percentiles": long,
        "peer_comparison_xlsx": xlsx,
        "radar_charts": n_charts,
        "badges": badges,
    }


if __name__ == "__main__":
    summary = build_all()
    print("peer_percentiles rows:", len(summary["peer_percentiles"]))
    print("peer_comparison.xlsx:", summary["peer_comparison_xlsx"])
    print("radar charts:", summary["radar_charts"])
    print("badges rows:", len(summary["badges"]))

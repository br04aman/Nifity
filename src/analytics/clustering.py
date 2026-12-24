"""Module 10 - Statistical Analysis & Clustering.

Clusters the Nifty 100 universe with KMeans on five standardised fundamental
features (elbow method + 5-cluster solution), names the resulting segments from a
fixed profile vocabulary, and produces the supporting statistics: a 10-KPI
Pearson correlation matrix, a within-sector outlier report and a portfolio
distribution summary. All artefacts are written to ``output/``.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from src import common

logger = common.get_logger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
OUTPUT_DIR: Path = common.ROOT / "output"

# Features used to build the clustering solution.
CLUSTER_FEATURES: list[str] = [
    "return_on_equity_pct",
    "debt_to_equity",
    "revenue_cagr_5yr",
    "fcf_cagr_5yr",
    "operating_profit_margin_pct",
]

# KPIs used for the correlation matrix and the within-sector outlier scan.
KPI_METRICS: list[str] = [
    "return_on_equity_pct",
    "return_on_capital_employed_pct",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "debt_to_equity",
    "asset_turnover",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "free_cash_flow_cr",
    "cfo_pat_ratio",
]

# Core KPIs used for the portfolio distribution summary.
PORTFOLIO_KPIS: list[str] = [
    "return_on_equity_pct",
    "debt_to_equity",
    "net_profit_margin_pct",
    "operating_profit_margin_pct",
    "return_on_capital_employed_pct",
    "asset_turnover",
    "revenue_cagr_5yr",
    "pat_cagr_5yr",
    "free_cash_flow_cr",
    "cfo_pat_ratio",
]

# Descriptive profile vocabulary for the five clusters.
PROFILE_NAMES: list[str] = [
    "High-Quality Growth",
    "Cash Machine",
    "Defensive Dividend",
    "Leveraged Value",
    "Low-Return Laggard",
]

# Per-profile feature weights used to match a cluster to its closest name.
# Weights are applied to the cross-cluster standardised feature means.
PROFILE_WEIGHTS: dict[str, dict[str, float]] = {
    "High-Quality Growth": {
        "return_on_equity_pct": 1.0,
        "debt_to_equity": -0.4,
        "revenue_cagr_5yr": 1.0,
        "fcf_cagr_5yr": 0.4,
        "operating_profit_margin_pct": 1.0,
    },
    "Cash Machine": {
        "return_on_equity_pct": 0.5,
        "debt_to_equity": -0.3,
        "revenue_cagr_5yr": 0.2,
        "fcf_cagr_5yr": 1.2,
        "operating_profit_margin_pct": 0.7,
    },
    "Defensive Dividend": {
        "return_on_equity_pct": 0.3,
        "debt_to_equity": -0.9,
        "revenue_cagr_5yr": -0.6,
        "fcf_cagr_5yr": 0.3,
        "operating_profit_margin_pct": 0.4,
    },
    "Leveraged Value": {
        "return_on_equity_pct": 0.2,
        "debt_to_equity": 1.2,
        "revenue_cagr_5yr": -0.1,
        "fcf_cagr_5yr": -0.2,
        "operating_profit_margin_pct": 0.0,
    },
    "Low-Return Laggard": {
        "return_on_equity_pct": -1.0,
        "debt_to_equity": 0.2,
        "revenue_cagr_5yr": -0.6,
        "fcf_cagr_5yr": -0.5,
        "operating_profit_margin_pct": -1.0,
    },
}

FEATURE_LABELS: dict[str, str] = {
    "return_on_equity_pct": "ROE (%)",
    "debt_to_equity": "Debt/Equity",
    "revenue_cagr_5yr": "Revenue CAGR 5yr (%)",
    "fcf_cagr_5yr": "FCF CAGR 5yr (%)",
    "operating_profit_margin_pct": "Operating Margin (%)",
}

N_CLUSTERS: int = 5
RANDOM_STATE: int = 42
N_INIT: int = 10
ELBOW_K_RANGE: range = range(2, 9)
OUTLIER_Z_THRESHOLD: float = 3.0

# Columns required from financial_ratios to build every downstream artefact.
_RATIO_COLUMNS: list[str] = sorted(
    set(CLUSTER_FEATURES + KPI_METRICS + ["net_profit", "sales"])
)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def latest_usable_ratios(db_path=None) -> pd.DataFrame:
    """Return the latest usable financial_ratios row per company (one row per company)."""
    cols = ", ".join(_RATIO_COLUMNS)
    fr = common.read_sql(
        f"SELECT company_id, year, {cols} FROM financial_ratios", db_path=db_path
    )
    fr["year"] = fr["year"].astype(str)
    fr = fr.sort_values(["company_id", "year"])
    # Drop fully-empty partial periods (stray quarter rows) before picking the latest,
    # matching the convention in src/analytics/peer.py and src/nlp/pros_cons_generator.py.
    usable = fr.dropna(subset=["net_profit", "return_on_equity_pct", "sales"], how="all")
    latest = usable.groupby("company_id", as_index=False).tail(1).reset_index(drop=True)
    return latest


def load_sectors(db_path=None) -> pd.DataFrame:
    """Load the sector mapping, recovering broad_sector from the source file if the DB copy is empty."""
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


# ---------------------------------------------------------------------------
# Clustering
# ---------------------------------------------------------------------------
def _impute_and_scale(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """Median-impute the cluster features, then standardise them."""
    features = df[CLUSTER_FEATURES].apply(pd.to_numeric, errors="coerce").astype(float)
    medians = features.median()
    imputed = features.fillna(medians).fillna(0.0)
    scaled = StandardScaler().fit_transform(imputed.values)
    return imputed, scaled


def compute_elbow(df: pd.DataFrame, path: Path) -> list[float]:
    """Compute KMeans inertia for k=2..8, save the elbow chart and return the inertias."""
    _, scaled = _impute_and_scale(df)
    inertias: list[float] = []
    ks: list[int] = []
    for k in ELBOW_K_RANGE:
        model = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=N_INIT)
        model.fit(scaled)
        inertias.append(float(model.inertia_))
        ks.append(k)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(ks, inertias, marker="o", linewidth=1.8, color="#1f6feb")
    ax.set_title("KMeans Elbow Method (k = 2..8)")
    ax.set_xlabel("Number of clusters (k)")
    ax.set_ylabel("Inertia (within-cluster sum of squares)")
    ax.set_xticks(ks)
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    logger.info("Elbow inertia: %s", [round(v, 1) for v in inertias])
    return inertias


def assign_cluster_names(profile_means: pd.DataFrame) -> dict[int, str]:
    """Match each cluster to a distinct profile name via optimal weight assignment."""
    means = profile_means[CLUSTER_FEATURES].astype(float)
    spread = means.std(ddof=0).replace(0.0, 1.0)
    z = (means - means.mean()) / spread

    names = PROFILE_NAMES
    score = np.zeros((len(names), len(means.index)), dtype=float)
    for i, name in enumerate(names):
        weights = PROFILE_WEIGHTS[name]
        for j, cid in enumerate(means.index):
            score[i, j] = sum(z.loc[cid, feat] * weights.get(feat, 0.0) for feat in CLUSTER_FEATURES)

    row_idx, col_idx = linear_sum_assignment(-score)
    return {int(means.index[col]): names[row] for row, col in zip(row_idx, col_idx)}


def run_clustering(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit the 5-cluster KMeans model and return (labels, profiles)."""
    imputed, scaled = _impute_and_scale(df)
    model = KMeans(n_clusters=N_CLUSTERS, random_state=RANDOM_STATE, n_init=N_INIT)
    labels = model.fit_predict(scaled)
    distances = np.linalg.norm(scaled - model.cluster_centers_[labels], axis=1)

    profiled = imputed.copy()
    profiled["cluster_id"] = labels
    profile_means = profiled.groupby("cluster_id")[CLUSTER_FEATURES].mean().sort_index()
    name_map = assign_cluster_names(profile_means)

    labels_df = pd.DataFrame(
        {
            "company_id": df["company_id"].values,
            "cluster_id": labels,
            "cluster_name": [name_map[int(c)] for c in labels],
            "distance_from_centroid": distances,
        }
    )

    profiles_df = profile_means.reset_index()
    profiles_df.insert(1, "cluster_name", profiles_df["cluster_id"].map(name_map))
    profiles_df.insert(2, "n_companies", profiled.groupby("cluster_id").size().values)
    return labels_df, profiles_df


# ---------------------------------------------------------------------------
# Correlation matrix
# ---------------------------------------------------------------------------
def compute_correlation(df: pd.DataFrame, matrix_path: Path, heatmap_path: Path) -> pd.DataFrame:
    """Compute the 10-KPI Pearson correlation matrix and save it as CSV and a heatmap."""
    corr = df[KPI_METRICS].apply(pd.to_numeric, errors="coerce").astype(float).corr(method="pearson")
    corr.to_csv(matrix_path)

    fig, ax = plt.subplots(figsize=(10, 8))
    im = ax.imshow(corr.values, cmap="coolwarm", vmin=-1.0, vmax=1.0)
    ax.set_xticks(range(len(corr.columns)))
    ax.set_yticks(range(len(corr.index)))
    ax.set_xticklabels(corr.columns, rotation=45, ha="right", fontsize=9)
    ax.set_yticklabels(corr.index, fontsize=9)
    for i in range(len(corr.index)):
        for j in range(len(corr.columns)):
            value = corr.values[i, j]
            if pd.notna(value):
                ax.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=7,
                        color="black")
    ax.set_title("KPI Pearson Correlation Matrix (latest year)")
    fig.colorbar(im, ax=ax, label="Pearson r")
    fig.tight_layout()
    fig.savefig(heatmap_path, dpi=150)
    plt.close(fig)
    return corr


# ---------------------------------------------------------------------------
# Outlier detection
# ---------------------------------------------------------------------------
def compute_outliers(df: pd.DataFrame, sectors: pd.DataFrame) -> pd.DataFrame:
    """Flag companies whose KPI z-score within their broad sector exceeds |3|."""
    merged = df.merge(sectors, on="company_id", how="left")
    merged["sector"] = merged["broad_sector"].fillna("Unclassified")

    frames: list[pd.DataFrame] = []
    for metric in KPI_METRICS:
        values = pd.to_numeric(merged[metric], errors="coerce").astype(float)
        grouped = merged.assign(_value=values).groupby("sector")["_value"]
        mean = grouped.transform("mean")
        std = grouped.transform("std")
        z = (values - mean) / std.replace(0.0, np.nan)
        mask = z.abs() > OUTLIER_Z_THRESHOLD
        if mask.any():
            frames.append(
                pd.DataFrame(
                    {
                        "company_id": merged.loc[mask, "company_id"].values,
                        "metric": metric,
                        "value": values[mask].values,
                        "z_score": z[mask].values,
                        "sector": merged.loc[mask, "sector"].values,
                        "sector_mean": mean[mask].values,
                        "sector_std": std[mask].values,
                    }
                )
            )

    columns = ["company_id", "metric", "value", "z_score", "sector", "sector_mean", "sector_std"]
    if not frames:
        return pd.DataFrame(columns=columns)
    out = pd.concat(frames, ignore_index=True).sort_values(
        ["metric", "z_score"], ascending=[True, False]
    )
    return out[columns].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Portfolio statistics
# ---------------------------------------------------------------------------
def compute_portfolio_stats(df: pd.DataFrame) -> pd.DataFrame:
    """Compute P10..P90, mean and std for each core KPI across all companies."""
    records: list[dict] = []
    for metric in PORTFOLIO_KPIS:
        values = pd.to_numeric(df[metric], errors="coerce").astype(float)
        records.append(
            {
                "Metric": metric,
                "P10": values.quantile(0.10),
                "P25": values.quantile(0.25),
                "P50": values.quantile(0.50),
                "P75": values.quantile(0.75),
                "P90": values.quantile(0.90),
                "Mean": values.mean(),
                "Std": values.std(),
            }
        )
    return pd.DataFrame(records)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def main() -> dict[str, object]:
    """Run the full Module 10 pipeline and write every output artefact."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    df = latest_usable_ratios()
    sectors = load_sectors()
    logger.info("Latest usable ratios for %d companies", len(df))

    compute_elbow(df, OUTPUT_DIR / "cluster_elbow.png")
    labels_df, profiles_df = run_clustering(df)
    labels_df.to_csv(OUTPUT_DIR / "cluster_labels.csv", index=False)
    profiles_df.to_csv(OUTPUT_DIR / "cluster_profiles.csv", index=False)

    compute_correlation(
        df,
        OUTPUT_DIR / "correlation_matrix.csv",
        OUTPUT_DIR / "correlation_heatmap.png",
    )
    outliers = compute_outliers(df, sectors)
    outliers.to_csv(OUTPUT_DIR / "outlier_report.csv", index=False)

    portfolio = compute_portfolio_stats(df)
    portfolio.to_csv(OUTPUT_DIR / "portfolio_stats.csv", index=False)

    sizes = labels_df["cluster_name"].value_counts().to_dict()
    logger.info("Cluster sizes: %s", sizes)
    logger.info("Distinct cluster names=%d | outlier rows=%d",
                labels_df["cluster_name"].nunique(), len(outliers))
    logger.info("Outputs written to %s", OUTPUT_DIR)

    print(f"cluster_labels rows: {len(labels_df)}")
    for name, count in sizes.items():
        print(f"  {name}: {count}")
    print(f"outlier rows: {len(outliers)}")
    return {
        "labels": labels_df,
        "profiles": profiles_df,
        "outliers": outliers,
        "portfolio": portfolio,
    }


if __name__ == "__main__":
    main()

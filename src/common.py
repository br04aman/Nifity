"""Shared configuration, database and logging helpers for the platform.

All thresholds and paths are resolved here so that analytics/ and api/ code
contains no hard-coded values (see coding standards in the project document).
"""

from __future__ import annotations

import glob
import logging
import os
import sqlite3
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def _load_env() -> None:
    """Load .env (if present) into the process environment."""
    env_path = ROOT / ".env"
    if env_path.exists():
        try:
            from dotenv import load_dotenv

            load_dotenv(env_path)
        except Exception:  # pragma: no cover - dotenv optional at runtime
            pass


_load_env()


def _resolve_db_path() -> Path:
    raw = os.environ.get("DB_PATH", str(DATA_DIR / "nifty100.db"))
    p = Path(raw)
    if not p.is_absolute():
        p = ROOT / p
    return p


DB_PATH: Path = _resolve_db_path()
SIMULATED_DATA_FLAG: bool = os.environ.get("SIMULATED_DATA_FLAG", "true").lower() in {
    "1",
    "true",
    "yes",
}


# ---------------------------------------------------------------------------
# Source-file discovery
# ---------------------------------------------------------------------------
# Logical dataset name -> (sheet name, header row).
# Core files carry a metadata title row (header=1); supplementary files do not.
DATASETS: dict[str, tuple[str, int]] = {
    "companies": ("Companies", 1),
    "profitandloss": ("Profit & Loss", 1),
    "balancesheet": ("Balance Sheet", 1),
    "cashflow": ("Cash Flow", 1),
    "analysis": ("Analysis", 1),
    "documents": ("Documents", 1),
    "prosandcons": ("Pros & Cons", 1),
    "sectors": ("Sheet1", 0),
    "stock_prices": ("Sheet1", 0),
    "market_cap": ("Sheet1", 0),
    "financial_ratios": ("Sheet1", 0),
    "peer_groups": ("Sheet1", 0),
}


def find_source_file(logical_name: str) -> Path:
    """Locate an Excel source file by logical name.

    Files are delivered with a hashed prefix (e.g. ``....-companies.xlsx``).
    Matching is done on the trailing logical name.
    """
    patterns = [
        str(DATA_DIR / f"*-{logical_name}.xlsx"),
        str(DATA_DIR / f"{logical_name}.xlsx"),
        str(DATA_DIR / f"*{logical_name}*.xlsx"),
    ]
    for pat in patterns:
        hits = sorted(glob.glob(pat))
        if hits:
            return Path(hits[0])
    raise FileNotFoundError(f"Source file for '{logical_name}' not found in {DATA_DIR}")


def read_source(logical_name: str) -> pd.DataFrame:
    """Read one source Excel file using its declared header row."""
    path = find_source_file(logical_name)
    _, header = DATASETS[logical_name]
    df = pd.read_excel(path, sheet_name=0, header=header, engine="openpyxl")
    # Drop fully-empty columns/rows that some exports carry.
    df = df.dropna(axis=1, how="all").dropna(axis=0, how="all")
    return df


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enforced."""
    conn = sqlite3.connect(str(db_path or DB_PATH))
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def read_sql(query: str, params: tuple | None = None, db_path: Path | str | None = None) -> pd.DataFrame:
    """Run a SELECT and return a DataFrame."""
    conn = get_connection(db_path)
    try:
        return pd.read_sql_query(query, conn, params=params)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger (console + optional file)."""
    global _CONFIGURED
    if not _CONFIGURED:
        level = getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO)
        root = logging.getLogger()
        root.setLevel(level)
        if not root.handlers:
            ch = logging.StreamHandler()
            ch.setFormatter(
                logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
            )
            root.addHandler(ch)
        # File handler into output/platform.log
        out_dir = ROOT / "output"
        out_dir.mkdir(exist_ok=True)
        if not any(isinstance(h, logging.FileHandler) for h in root.handlers):
            fh = logging.FileHandler(out_dir / "platform.log", encoding="utf-8")
            fh.setFormatter(
                logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
            )
            root.addHandler(fh)
        _CONFIGURED = True
    return logging.getLogger(name)

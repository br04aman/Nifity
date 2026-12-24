"""Health endpoint: service status, per-table row counts and uptime."""

from __future__ import annotations

from fastapi import APIRouter

from src import common
from src.api import deps
from src.api.schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health() -> dict:
    """Return service status with row counts for every table and uptime in seconds."""
    counts: dict[str, int] = {}
    conn = common.get_connection()
    try:
        for table in deps.TABLES:
            counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    finally:
        conn.close()
    return {
        "status": "ok",
        "uptime_seconds": deps.uptime_seconds(),
        "db_path": str(deps.DB_PATH),
        "db_row_counts": counts,
    }

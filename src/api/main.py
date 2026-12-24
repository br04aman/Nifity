"""FastAPI application for the Nifty 100 Financial Intelligence API (Module 11)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src import common
from src.api.routers import companies, health, peers, reports, screener, sectors

logger = common.get_logger(__name__)

API_PREFIX = "/api/v1"
DOCS_DIR: Path = common.ROOT / "docs"
OPENAPI_PATH: Path = DOCS_DIR / "openapi.json"

app = FastAPI(title="Nifty 100 Financial Intelligence API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (companies, screener, peers, sectors, reports, health):
    app.include_router(module.router, prefix=API_PREFIX)


def export_openapi(path: Path | None = None) -> Path:
    """Write the generated OpenAPI schema to docs/openapi.json and return its path."""
    target = path or OPENAPI_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")
    return target


export_openapi()

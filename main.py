"""Deployment entrypoint for the Nifty 100 Financial Intelligence API.

Hosting platforms look for a top-level ``main.py`` exposing a FastAPI ``app``.
The application itself is defined in :mod:`src.api.main`; this module simply
re-exports it so the default entrypoint convention is satisfied.
"""

from __future__ import annotations

from src.api.main import app

__all__ = ["app"]

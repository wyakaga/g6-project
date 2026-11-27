"""Vercel Serverless Function entrypoint for FastAPI backend."""

import os
import sys
from pathlib import Path

# Set VERCEL environment flag
os.environ["VERCEL"] = "1"

# Add backend directory to sys.path so app module can be resolved
backend_dir = Path(__file__).resolve().parent.parent / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.main import app

# Export ASGI application for Vercel Python runtime
__all__ = ["app"]

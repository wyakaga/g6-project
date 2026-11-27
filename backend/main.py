"""Entrypoint for Vercel Serverless Functions and ASGI servers."""

from app.main import app

__all__ = ["app"]

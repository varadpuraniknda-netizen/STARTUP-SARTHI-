"""Vercel Python Serverless Function ASGI entrypoint."""

from __future__ import annotations

from app.main import app as starlette_app
from app.main import bootstrap_application

# Pre-initialize database and dataset in /tmp during cold start
bootstrap_application()


async def app(scope, receive, send):
    """ASGI wrapper preserving original path if Vercel forwards via entrypoint path."""
    if scope.get("type") == "http" and scope.get("path") in ("/api/index", "/api/index.py"):
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        orig = headers.get(b"x-vercel-original-path") or headers.get(b"x-invoke-path")
        if orig:
            new_path = orig.decode("latin-1")
            scope = dict(scope)
            scope["path"] = new_path
            scope["raw_path"] = new_path.encode("utf-8")
    await starlette_app(scope, receive, send)

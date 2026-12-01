"""Vercel Python Serverless Function ASGI entrypoint."""

from app.main import app, bootstrap_application

# Pre-initialize database and dataset in /tmp during cold start
bootstrap_application()

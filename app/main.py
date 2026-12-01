"""Main Starlette ASGI entry point for Startup Sarthi."""

from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from app.config import APP_NAME, APP_TAGLINE
from app.database import init_db
from app.import_dataset import import_funding_dataset
from app.routes.admin import admin_routes
from app.routes.api_modules import api_module_routes
from app.routes.api_research import api_research_routes
from app.routes.auth import auth_routes
from app.routes.dashboard import dashboard_routes
from app.routes.public import public_routes
from app.services.funding_analytics import format_usd
from app.services.seed_data import seed_initial_data

APP_DIR = Path(__file__).resolve().parent
_BOOTSTRAP_LOCK = threading.Lock()
_BOOTSTRAPPED = False


def bootstrap_application(force: bool = False) -> None:
    """Initialize schema, import the 5,006-record Indian funding CSV, and seed reference data."""
    global _BOOTSTRAPPED
    with _BOOTSTRAP_LOCK:
        if _BOOTSTRAPPED and not force:
            return
        init_db()
        import_funding_dataset()
        seed_initial_data()
        _BOOTSTRAPPED = True


class EnsureBootstrappedMiddleware(BaseHTTPMiddleware):
    """Guarantees DB initialization even in serverless environments that skip ASGI lifespan."""

    async def dispatch(self, request, call_next):
        if not _BOOTSTRAPPED:
            bootstrap_application()
        return await call_next(request)


@asynccontextmanager
async def lifespan(app: Starlette):
    bootstrap_application()
    yield


templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
templates.env.globals["APP_NAME"] = APP_NAME
templates.env.globals["APP_TAGLINE"] = APP_TAGLINE
templates.env.filters["fromjson"] = lambda s: json.loads(s) if isinstance(s, str) and s.strip() else []
templates.env.filters["fmt_usd"] = format_usd
templates.env.filters["fmt_inr"] = lambda v: f"₹{float(v or 0):,.0f}"

routes = [
    Mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static"),
    *public_routes,
    *auth_routes,
    *dashboard_routes,
    *api_research_routes,
    *api_module_routes,
    *admin_routes,
]

app = Starlette(debug=False, routes=routes, lifespan=lifespan)
app.add_middleware(EnsureBootstrappedMiddleware)
app.state.templates = templates

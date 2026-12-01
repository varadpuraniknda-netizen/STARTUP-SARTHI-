"""Public marketing and informational routes for Startup Sarthi."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.database import db_session
from app.security import check_rate_limit, get_current_user
from app.services.funding_analytics import format_usd, get_dataset_overview


def _tpl(request: Request, name: str, context: dict | None = None) -> Response:
    templates = request.app.state.templates
    user = get_current_user(request)
    ctx = {"request": request, "user": user, "active_nav": context.get("active_nav", "") if context else ""}
    if context:
        ctx.update(context)
    return templates.TemplateResponse(request, name, ctx)


async def home_page(request: Request) -> Response:
    with db_session() as conn:
        plans = [dict(r) for r in conn.execute("SELECT * FROM pricing_plans ORDER BY price_inr ASC").fetchall()]
    dataset_summary = get_dataset_overview()["kpis"]
    return _tpl(
        request,
        "public/home.html",
        {
            "active_nav": "home",
            "plans": plans,
            "dataset_kpis": dataset_summary,
            "total_disclosed_fmt": format_usd(dataset_summary.get("total_disclosed_usd")),
        },
    )


async def about_page(request: Request) -> Response:
    return _tpl(request, "public/about.html", {"active_nav": "about"})


async def services_page(request: Request) -> Response:
    return _tpl(request, "public/services.html", {"active_nav": "services"})


async def how_it_works_page(request: Request) -> Response:
    return _tpl(request, "public/how_it_works.html", {"active_nav": "how"})


async def pricing_page(request: Request) -> Response:
    with db_session() as conn:
        plans = [dict(r) for r in conn.execute("SELECT * FROM pricing_plans ORDER BY price_inr ASC").fetchall()]
    return _tpl(request, "public/pricing.html", {"active_nav": "pricing", "plans": plans})


async def resources_page(request: Request) -> Response:
    with db_session() as conn:
        articles = [dict(r) for r in conn.execute("SELECT * FROM learning_articles ORDER BY id ASC").fetchall()]
        schemes = [dict(r) for r in conn.execute("SELECT name, category, official_url, last_verified_date FROM funding_resources ORDER BY id ASC LIMIT 6").fetchall()]
    return _tpl(request, "public/resources.html", {"active_nav": "resources", "articles": articles, "schemes": schemes})


async def contact_page(request: Request) -> Response:
    return _tpl(request, "public/contact.html", {"active_nav": "contact"})


async def submit_contact_api(request: Request) -> Response:
    if not check_rate_limit(request, "contact_submit", max_requests=10, window_seconds=60):
        return JSONResponse({"error": "Too many requests. Please wait a minute."}, status_code=429)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body."}, status_code=400)

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()

    if len(name) < 2 or "@" not in email or len(subject) < 3 or len(message) < 10:
        return JSONResponse(
            {"error": "Please provide a valid name, email, subject, and message (at least 10 characters)."},
            status_code=400,
        )

    with db_session() as conn:
        conn.execute(
            "INSERT INTO contact_enquiries (name, email, subject, message) VALUES (?, ?, ?, ?)",
            (name[:120], email[:160], subject[:200], message[:2000]),
        )
    return JSONResponse({"ok": True, "message": "Thank you! Your enquiry has been saved and our team will review it shortly."})


public_routes = [
    Route("/", home_page, methods=["GET"]),
    Route("/about", about_page, methods=["GET"]),
    Route("/services", services_page, methods=["GET"]),
    Route("/how-it-works", how_it_works_page, methods=["GET"]),
    Route("/pricing", pricing_page, methods=["GET"]),
    Route("/resources", resources_page, methods=["GET"]),
    Route("/contact", contact_page, methods=["GET"]),
    Route("/api/contact", submit_contact_api, methods=["POST"]),
]

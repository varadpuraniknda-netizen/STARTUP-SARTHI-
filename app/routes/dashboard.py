"""Authenticated user dashboard HTML views and startup project context resolution."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import unquote

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.routing import Route

from app.config import IDEA_VALIDATION_WEIGHTS, ROADMAP_STAGES
from app.database import db_session
from app.security import get_current_user
from app.services.funding_analytics import (
    format_usd,
    get_company_profile,
    get_dataset_overview,
    get_filter_options,
    get_funding_guidance_data,
    get_location_activity,
)


def _resolve_workspace_context(request: Request) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Load current user, their startups list, active startup, and unread notifications."""
    user = get_current_user(request)
    if not user:
        return None, {}

    with db_session() as conn:
        startups = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM startups WHERE user_id = ? ORDER BY updated_at DESC, id DESC",
                (user["id"],),
            ).fetchall()
        ]
        notif_count = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
            (user["id"],),
        ).fetchone()[0]
        sub_row = conn.execute(
            """
            SELECT s.plan_slug, p.name AS plan_name, p.price_inr
            FROM subscriptions s
            JOIN pricing_plans p ON p.slug = s.plan_slug
            WHERE s.user_id = ? AND s.status = 'active'
            ORDER BY s.id DESC LIMIT 1
            """,
            (user["id"],),
        ).fetchone()

    requested_sid = request.query_params.get("startup_id") or request.cookies.get("sarthi_active_startup")
    active_startup = startups[0] if startups else None
    if requested_sid and startups:
        try:
            sid_int = int(requested_sid)
            match = next((s for s in startups if s["id"] == sid_int), None)
            if match:
                active_startup = match
        except ValueError:
            pass

    return user, {
        "request": request,
        "user": user,
        "startups": startups,
        "active_startup": active_startup,
        "notif_count": notif_count,
        "subscription": dict(sub_row) if sub_row else {"plan_slug": "free", "plan_name": "Free Plan", "price_inr": 0},
    }


def _render_app(request: Request, template_name: str, extra: dict[str, Any]) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    ctx.update(extra)
    resp = request.app.state.templates.TemplateResponse(request, template_name, ctx)
    if ctx.get("active_startup"):
        resp.set_cookie("sarthi_active_startup", str(ctx["active_startup"]["id"]), max_age=60 * 60 * 24 * 30, samesite="lax")
    return resp


async def overview_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)

    with db_session() as conn:
        total_startups = len(ctx["startups"])
        active_projects = sum(1 for s in ctx["startups"] if s["status"] == "Active")
        validated_ideas = conn.execute(
            "SELECT COUNT(DISTINCT startup_id) FROM idea_analyses WHERE user_id = ?", (user["id"],)
        ).fetchone()[0]
        task_counts = conn.execute(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) AS done FROM roadmap_tasks WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        total_tasks = task_counts["total"] or 0
        completed_tasks = task_counts["done"] or 0
        overall_progress = round((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0

        recent_reports = [
            dict(r)
            for r in conn.execute(
                """
                SELECT r.id, r.title, r.report_type, r.version, r.created_at, s.name AS startup_name
                FROM reports r
                JOIN startups s ON s.id = r.startup_id
                WHERE r.user_id = ?
                ORDER BY r.created_at DESC LIMIT 5
                """,
                (user["id"],),
            ).fetchall()
        ]
        upcoming_tasks = [
            dict(r)
            for r in conn.execute(
                """
                SELECT t.*, s.name AS startup_name
                FROM roadmap_tasks t
                JOIN startups s ON s.id = t.startup_id
                WHERE t.user_id = ? AND t.completed = 0
                ORDER BY CASE t.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, t.id DESC
                LIMIT 6
                """,
                (user["id"],),
            ).fetchall()
        ]
        stage_progress = [
            dict(r)
            for r in conn.execute(
                """
                SELECT stage,
                       COUNT(*) AS total,
                       SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) AS done
                FROM roadmap_tasks
                WHERE user_id = ?
                GROUP BY stage
                """,
                (user["id"],),
            ).fetchall()
        ]

    # Dynamic recommended next steps based on profile + project completeness
    next_steps: list[dict[str, str]] = []
    if total_startups == 0:
        next_steps.append({"title": "Create your first startup project", "url": "/app/startups", "desc": "Organize all analyses, plans, and financials under one project."})
    if validated_ideas == 0:
        next_steps.append({"title": "Validate your startup idea", "url": "/app/validator", "desc": "Get an indicative weighted readiness score and SWOT analysis."})
    next_steps.append({"title": "Explore 5,006 Indian funding rounds", "url": "/app/research", "desc": "Benchmark your sector and city with historical dataset insights."})
    next_steps.append({"title": "Calculate your break-even point", "url": "/app/financials", "desc": "Test pricing, fixed costs, and 12-month cash flow."})

    ctx.update(
        {
            "active_nav": "overview",
            "stats": {
                "total_startups": total_startups,
                "validated_ideas": validated_ideas,
                "active_projects": active_projects,
                "completed_tasks": completed_tasks,
                "total_tasks": total_tasks,
                "overall_progress": overall_progress,
            },
            "recent_reports": recent_reports,
            "upcoming_tasks": upcoming_tasks,
            "stage_progress": stage_progress,
            "next_steps": next_steps[:4],
        }
    )
    return request.app.state.templates.TemplateResponse(request, "app/overview.html", ctx)


async def startups_page(request: Request) -> Response:
    return _render_app(request, "app/startups.html", {"active_nav": "startups"})


async def research_page(request: Request) -> Response:
    overview = get_dataset_overview()
    return _render_app(
        request,
        "app/research.html",
        {
            "active_nav": "research",
            "overview": overview,
            "total_disclosed_fmt": format_usd(overview["kpis"].get("total_disclosed_usd")),
        },
    )


async def directory_page(request: Request) -> Response:
    filters = get_filter_options()
    return _render_app(request, "app/directory.html", {"active_nav": "directory", "filters": filters})


async def company_profile_page(request: Request) -> Response:
    raw_name = unquote(request.path_params.get("company_name", ""))
    profile = get_company_profile(raw_name)
    return _render_app(
        request,
        "app/company_profile.html",
        {
            "active_nav": "directory",
            "company": profile,
            "total_disclosed_fmt": format_usd(profile["total_disclosed_usd"]) if profile else "Undisclosed",
        },
    )


async def validator_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    analyses: list[dict[str, Any]] = []
    if ctx["active_startup"]:
        with db_session() as conn:
            rows = conn.execute(
                "SELECT * FROM idea_analyses WHERE user_id = ? AND startup_id = ? ORDER BY created_at DESC",
                (user["id"], ctx["active_startup"]["id"]),
            ).fetchall()
            for r in rows:
                item = dict(r)
                item["category_scores"] = json.loads(item["category_scores_json"])
                item["analysis"] = json.loads(item["analysis_json"])
                analyses.append(item)
    ctx.update({"active_nav": "validator", "analyses": analyses, "weights": IDEA_VALIDATION_WEIGHTS})
    return request.app.state.templates.TemplateResponse(request, "app/validator.html", ctx)


async def market_research_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    saved_items: list[dict[str, Any]] = []
    if ctx["active_startup"]:
        with db_session() as conn:
            for r in conn.execute(
                "SELECT * FROM market_research WHERE user_id = ? AND startup_id = ? ORDER BY created_at DESC LIMIT 5",
                (user["id"], ctx["active_startup"]["id"]),
            ).fetchall():
                d = dict(r)
                d["research"] = json.loads(d["research_json"])
                d["sources"] = json.loads(d["sources_json"])
                saved_items.append(d)
    filters = get_filter_options()
    ctx.update({"active_nav": "market_research", "saved_research": saved_items, "filters": filters})
    return request.app.state.templates.TemplateResponse(request, "app/market_research.html", ctx)


async def competitors_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    comps: list[dict[str, Any]] = []
    if ctx["active_startup"]:
        with db_session() as conn:
            comps = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM competitors WHERE user_id = ? AND startup_id = ? ORDER BY id DESC",
                    (user["id"], ctx["active_startup"]["id"]),
                ).fetchall()
            ]
    filters = get_filter_options()
    ctx.update({"active_nav": "competitors", "competitors": comps, "filters": filters})
    return request.app.state.templates.TemplateResponse(request, "app/competitors.html", ctx)


async def business_plan_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    plan = None
    if ctx["active_startup"]:
        with db_session() as conn:
            row = conn.execute(
                "SELECT * FROM business_plans WHERE user_id = ? AND startup_id = ? ORDER BY version DESC, id DESC LIMIT 1",
                (user["id"], ctx["active_startup"]["id"]),
            ).fetchone()
            if row:
                plan = dict(row)
                plan["sections"] = json.loads(plan["sections_json"])
    ctx.update({"active_nav": "business_plan", "plan": plan})
    return request.app.state.templates.TemplateResponse(request, "app/business_plan.html", ctx)


async def lean_canvas_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    canvases: list[dict[str, Any]] = []
    if ctx["active_startup"]:
        with db_session() as conn:
            for r in conn.execute(
                "SELECT * FROM lean_canvases WHERE user_id = ? AND startup_id = ? ORDER BY id DESC",
                (user["id"], ctx["active_startup"]["id"]),
            ).fetchall():
                d = dict(r)
                d["canvas"] = json.loads(d["canvas_json"])
                canvases.append(d)
    ctx.update({"active_nav": "lean_canvas", "canvases": canvases})
    return request.app.state.templates.TemplateResponse(request, "app/lean_canvas.html", ctx)


async def financials_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    models: list[dict[str, Any]] = []
    if ctx["active_startup"]:
        with db_session() as conn:
            for r in conn.execute(
                "SELECT * FROM financial_models WHERE user_id = ? AND startup_id = ? ORDER BY id DESC",
                (user["id"], ctx["active_startup"]["id"]),
            ).fetchall():
                d = dict(r)
                d["inputs"] = json.loads(d["inputs_json"])
                d["outputs"] = json.loads(d["outputs_json"])
                models.append(d)
    ctx.update({"active_nav": "financials", "models": models})
    return request.app.state.templates.TemplateResponse(request, "app/financials.html", ctx)


async def funding_page(request: Request) -> Response:
    with db_session() as conn:
        schemes = [dict(r) for r in conn.execute("SELECT * FROM funding_resources ORDER BY id ASC").fetchall()]
    ds_funding = get_funding_guidance_data()
    return _render_app(
        request,
        "app/funding.html",
        {"active_nav": "funding", "schemes": schemes, "ds_funding": ds_funding},
    )


async def legal_page(request: Request) -> Response:
    with db_session() as conn:
        topics = [dict(r) for r in conn.execute("SELECT * FROM legal_resources ORDER BY id ASC").fetchall()]
    return _render_app(request, "app/legal.html", {"active_nav": "legal", "topics": topics})


async def location_page(request: Request) -> Response:
    top_cities = get_location_activity()
    return _render_app(request, "app/location.html", {"active_nav": "location", "top_cities": top_cities})


async def roadmap_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    tasks: list[dict[str, Any]] = []
    if ctx["active_startup"]:
        with db_session() as conn:
            tasks = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM roadmap_tasks WHERE user_id = ? AND startup_id = ? ORDER BY completed ASC, id DESC",
                    (user["id"], ctx["active_startup"]["id"]),
                ).fetchall()
            ]
    ctx.update({"active_nav": "roadmap", "tasks": tasks, "stages": ROADMAP_STAGES})
    return request.app.state.templates.TemplateResponse(request, "app/roadmap.html", ctx)


async def mentorship_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    with db_session() as conn:
        mentors = [dict(r) for r in conn.execute("SELECT * FROM mentors ORDER BY is_verified DESC, id ASC").fetchall()]
        requests_list = [
            dict(r)
            for r in conn.execute(
                """
                SELECT mr.*, m.name AS mentor_name, m.expertise
                FROM mentor_requests mr
                JOIN mentors m ON m.id = mr.mentor_id
                WHERE mr.user_id = ?
                ORDER BY mr.created_at DESC
                """,
                (user["id"],),
            ).fetchall()
        ]
    ctx.update({"active_nav": "mentorship", "mentors": mentors, "mentor_requests": requests_list})
    return request.app.state.templates.TemplateResponse(request, "app/mentorship.html", ctx)


async def assistant_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    sid = ctx["active_startup"]["id"] if ctx["active_startup"] else None
    with db_session() as conn:
        if sid:
            history = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM conversations WHERE user_id = ? AND (startup_id = ? OR startup_id IS NULL) ORDER BY id ASC LIMIT 40",
                    (user["id"], sid),
                ).fetchall()
            ]
        else:
            history = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM conversations WHERE user_id = ? ORDER BY id ASC LIMIT 40",
                    (user["id"],),
                ).fetchall()
            ]
    ctx.update({"active_nav": "assistant", "history": history})
    return request.app.state.templates.TemplateResponse(request, "app/assistant.html", ctx)


async def reports_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    with db_session() as conn:
        reports = [
            dict(r)
            for r in conn.execute(
                """
                SELECT r.*, s.name AS startup_name
                FROM reports r
                JOIN startups s ON s.id = r.startup_id
                WHERE r.user_id = ?
                ORDER BY r.created_at DESC, r.id DESC
                """,
                (user["id"],),
            ).fetchall()
        ]
    ctx.update({"active_nav": "reports", "reports": reports})
    return request.app.state.templates.TemplateResponse(request, "app/reports.html", ctx)


async def settings_page(request: Request) -> Response:
    user, ctx = _resolve_workspace_context(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    with db_session() as conn:
        plans = [dict(r) for r in conn.execute("SELECT * FROM pricing_plans ORDER BY price_inr ASC").fetchall()]
        notifs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 10",
                (user["id"],),
            ).fetchall()
        ]
    ctx.update({"active_nav": "settings", "plans": plans, "notifications": notifs})
    return request.app.state.templates.TemplateResponse(request, "app/settings.html", ctx)


dashboard_routes = [
    Route("/app", overview_page, methods=["GET"]),
    Route("/app/startups", startups_page, methods=["GET"]),
    Route("/app/research", research_page, methods=["GET"]),
    Route("/app/directory", directory_page, methods=["GET"]),
    Route("/app/directory/{company_name:path}", company_profile_page, methods=["GET"]),
    Route("/app/validator", validator_page, methods=["GET"]),
    Route("/app/market-research", market_research_page, methods=["GET"]),
    Route("/app/competitors", competitors_page, methods=["GET"]),
    Route("/app/business-plan", business_plan_page, methods=["GET"]),
    Route("/app/lean-canvas", lean_canvas_page, methods=["GET"]),
    Route("/app/financials", financials_page, methods=["GET"]),
    Route("/app/funding", funding_page, methods=["GET"]),
    Route("/app/legal", legal_page, methods=["GET"]),
    Route("/app/location", location_page, methods=["GET"]),
    Route("/app/roadmap", roadmap_page, methods=["GET"]),
    Route("/app/mentorship", mentorship_page, methods=["GET"]),
    Route("/app/assistant", assistant_page, methods=["GET"]),
    Route("/app/reports", reports_page, methods=["GET"]),
    Route("/app/settings", settings_page, methods=["GET"]),
]

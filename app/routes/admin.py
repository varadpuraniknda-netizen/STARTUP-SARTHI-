"""Protected Admin Dashboard & RBAC management APIs."""

from __future__ import annotations

import json
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from app.database import db_session
from app.security import get_current_user


def _require_admin_api(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    user = get_current_user(request)
    if not user:
        return None, JSONResponse({"error": "Authentication required."}, status_code=401)
    if user["role"] != "admin":
        return None, JSONResponse({"error": "Forbidden: Admin privileges required."}, status_code=403)
    return user, None


async def admin_dashboard_page(request: Request) -> Response:
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    if user["role"] != "admin":
        return RedirectResponse("/app", status_code=302)

    with db_session() as conn:
        analytics = {
            "total_users": conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0],
            "active_users": conn.execute("SELECT COUNT(*) FROM profiles WHERE is_active = 1").fetchone()[0],
            "total_startups": conn.execute("SELECT COUNT(*) FROM startups").fetchone()[0],
            "ideas_validated": conn.execute("SELECT COUNT(*) FROM idea_analyses").fetchone()[0],
            "reports_generated": conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0],
            "paid_subscribers": conn.execute("SELECT COUNT(*) FROM subscriptions WHERE status = 'active' AND amount_inr > 0").fetchone()[0],
            "dataset_records": conn.execute("SELECT COUNT(*) FROM historical_startup_funding").fetchone()[0],
        }
        users = [
            dict(r)
            for r in conn.execute(
                "SELECT id, email, full_name, role, is_active, email_verified, persona, created_at FROM profiles ORDER BY id DESC"
            ).fetchall()
        ]
        startups = [
            dict(r)
            for r in conn.execute(
                "SELECT s.*, p.email AS owner_email FROM startups s JOIN profiles p ON p.id = s.user_id ORDER BY s.id DESC"
            ).fetchall()
        ]
        mentors = [dict(r) for r in conn.execute("SELECT * FROM mentors ORDER BY id DESC").fetchall()]
        schemes = [dict(r) for r in conn.execute("SELECT * FROM funding_resources ORDER BY id DESC").fetchall()]
        legal_items = [dict(r) for r in conn.execute("SELECT * FROM legal_resources ORDER BY id DESC").fetchall()]
        plans = [dict(r) for r in conn.execute("SELECT * FROM pricing_plans ORDER BY price_inr ASC").fetchall()]
        articles = [dict(r) for r in conn.execute("SELECT * FROM learning_articles ORDER BY id DESC").fetchall()]
        enquiries = [dict(r) for r in conn.execute("SELECT * FROM contact_enquiries ORDER BY id DESC").fetchall()]
        feedback_items = [
            dict(r)
            for r in conn.execute(
                "SELECT f.*, p.email AS user_email FROM feedback f LEFT JOIN profiles p ON p.id = f.user_id ORDER BY f.id DESC"
            ).fetchall()
        ]

    return request.app.state.templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        {
            "request": request,
            "user": user,
            "active_nav": "admin",
            "analytics": analytics,
            "users": users,
            "startups": startups,
            "mentors": mentors,
            "schemes": schemes,
            "legal_items": legal_items,
            "plans": plans,
            "articles": articles,
            "enquiries": enquiries,
            "feedback_items": feedback_items,
        },
    )


async def api_admin_toggle_user(request: Request) -> Response:
    admin, err = _require_admin_api(request)
    if err:
        return err
    uid = int(request.path_params["user_id"])
    data = await request.json()
    with db_session() as conn:
        row = conn.execute("SELECT id, role, is_active FROM profiles WHERE id = ?", (uid,)).fetchone()
        if not row:
            return JSONResponse({"error": "User not found."}, status_code=404)
        if uid == admin["id"] and not data.get("is_active", True):
            return JSONResponse({"error": "Cannot deactivate your own admin account."}, status_code=400)
        new_active = 1 if data.get("is_active", row["is_active"]) else 0
        new_role = data.get("role", row["role"])
        if new_role not in ("user", "admin"):
            new_role = row["role"]
        conn.execute("UPDATE profiles SET is_active = ?, role = ?, updated_at = datetime('now') WHERE id = ?", (new_active, new_role, uid))
    return JSONResponse({"ok": True})


async def api_admin_pricing_update(request: Request) -> Response:
    _, err = _require_admin_api(request)
    if err:
        return err
    pid = int(request.path_params["plan_id"])
    data = await request.json()
    with db_session() as conn:
        conn.execute(
            "UPDATE pricing_plans SET name = ?, price_inr = ?, billing_cycle = ?, description = ?, updated_at = datetime('now') WHERE id = ?",
            (
                str(data.get("name", "")).strip(),
                int(data.get("price_inr") or 0),
                str(data.get("billing_cycle", "")).strip(),
                str(data.get("description", "")).strip(),
                pid,
            ),
        )
    return JSONResponse({"ok": True})


async def api_admin_mentors(request: Request) -> Response:
    _, err = _require_admin_api(request)
    if err:
        return err
    data = await request.json()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO mentors (name, background, expertise, experience_years, industry, biography, availability, is_verified)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(data.get("name", "")).strip(),
                str(data.get("background", "")).strip(),
                str(data.get("expertise", "")).strip(),
                int(data.get("experience_years") or 0),
                str(data.get("industry", "")).strip(),
                str(data.get("biography", "")).strip(),
                str(data.get("availability", "")).strip(),
                1 if data.get("is_verified") else 0,
            ),
        )
    return JSONResponse({"ok": True})


async def api_admin_mentor_toggle(request: Request) -> Response:
    _, err = _require_admin_api(request)
    if err:
        return err
    mid = int(request.path_params["mentor_id"])
    if request.method == "DELETE":
        with db_session() as conn:
            conn.execute("DELETE FROM mentors WHERE id = ?", (mid,))
        return JSONResponse({"ok": True})
    data = await request.json()
    with db_session() as conn:
        conn.execute("UPDATE mentors SET is_verified = ? WHERE id = ?", (1 if data.get("is_verified") else 0, mid))
    return JSONResponse({"ok": True})


async def api_admin_schemes(request: Request) -> Response:
    _, err = _require_admin_api(request)
    if err:
        return err
    data = await request.json()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO funding_resources (name, category, description, eligibility, benefits, required_documents, official_url, last_verified_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, date('now'))
            """,
            (
                str(data.get("name", "")).strip(),
                str(data.get("category", "Government schemes")).strip(),
                str(data.get("description", "")).strip(),
                str(data.get("eligibility", "")).strip(),
                str(data.get("benefits", "")).strip(),
                str(data.get("required_documents", "")).strip(),
                str(data.get("official_url", "")).strip(),
            ),
        )
    return JSONResponse({"ok": True})


async def api_admin_articles(request: Request) -> Response:
    _, err = _require_admin_api(request)
    if err:
        return err
    data = await request.json()
    with db_session() as conn:
        conn.execute(
            "INSERT INTO learning_articles (title, category, summary, content, source_label, external_url) VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(data.get("title", "")).strip(),
                str(data.get("category", "Guide")).strip(),
                str(data.get("summary", "")).strip(),
                str(data.get("content", "")).strip(),
                str(data.get("source_label", "Startup Sarthi")).strip(),
                str(data.get("external_url", "")).strip(),
            ),
        )
    return JSONResponse({"ok": True})


async def api_admin_enquiry_status(request: Request) -> Response:
    _, err = _require_admin_api(request)
    if err:
        return err
    eid = int(request.path_params["enquiry_id"])
    data = await request.json()
    with db_session() as conn:
        conn.execute("UPDATE contact_enquiries SET status = ? WHERE id = ?", (str(data.get("status", "Reviewed")), eid))
    return JSONResponse({"ok": True})


admin_routes = [
    Route("/admin", admin_dashboard_page, methods=["GET"]),
    Route("/api/admin/users/{user_id:int}", api_admin_toggle_user, methods=["PUT"]),
    Route("/api/admin/pricing/{plan_id:int}", api_admin_pricing_update, methods=["PUT"]),
    Route("/api/admin/mentors", api_admin_mentors, methods=["POST"]),
    Route("/api/admin/mentors/{mentor_id:int}", api_admin_mentor_toggle, methods=["PUT", "DELETE"]),
    Route("/api/admin/schemes", api_admin_schemes, methods=["POST"]),
    Route("/api/admin/articles", api_admin_articles, methods=["POST"]),
    Route("/api/admin/enquiries/{enquiry_id:int}", api_admin_enquiry_status, methods=["PUT"]),
]

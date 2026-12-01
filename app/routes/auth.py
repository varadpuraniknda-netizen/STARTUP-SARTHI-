"""Authentication, verification, password reset, and onboarding routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from app.config import ENABLE_DEMO_MODE
from app.database import db_session
from app.security import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    check_rate_limit,
    create_session_token,
    generate_token,
    get_current_user,
    hash_password,
    verify_password,
)


def _set_auth_cookie(resp: Response, user_id: int, role: str) -> Response:
    token = create_session_token(user_id, role)
    resp.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
    )
    return resp


async def login_page(request: Request) -> Response:
    user = get_current_user(request)
    if user:
        return RedirectResponse("/app" if user["onboarding_completed"] else "/onboarding", status_code=302)
    return request.app.state.templates.TemplateResponse(
        request,
        "auth/login.html",
        {"request": request, "user": None, "enable_demo": ENABLE_DEMO_MODE},
    )


async def signup_page(request: Request) -> Response:
    user = get_current_user(request)
    if user:
        return RedirectResponse("/app", status_code=302)
    return request.app.state.templates.TemplateResponse(
        request,
        "auth/signup.html",
        {"request": request, "user": None},
    )


async def verify_email_page(request: Request) -> Response:
    token = request.query_params.get("token", "").strip()
    verified = False
    message = "Invalid or missing verification token."
    if token:
        with db_session() as conn:
            row = conn.execute("SELECT id, email FROM profiles WHERE verification_token = ?", (token,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE profiles SET email_verified = 1, verification_token = NULL, updated_at = datetime('now') WHERE id = ?",
                    (row["id"],),
                )
                verified = True
                message = f"Email {row['email']} verified successfully! You can now continue."
    return request.app.state.templates.TemplateResponse(
        request,
        "auth/verify_email.html",
        {"request": request, "user": get_current_user(request), "verified": verified, "message": message},
    )


async def forgot_password_page(request: Request) -> Response:
    return request.app.state.templates.TemplateResponse(
        request,
        "auth/forgot_password.html",
        {"request": request, "user": None},
    )


async def reset_password_page(request: Request) -> Response:
    token = request.query_params.get("token", "").strip()
    return request.app.state.templates.TemplateResponse(
        request,
        "auth/reset_password.html",
        {"request": request, "user": None, "token": token},
    )


async def onboarding_page(request: Request) -> Response:
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/auth/login", status_code=302)
    return request.app.state.templates.TemplateResponse(
        request,
        "auth/onboarding.html",
        {"request": request, "user": user},
    )


async def api_signup(request: Request) -> Response:
    if not check_rate_limit(request, "signup", max_requests=10, window_seconds=60):
        return JSONResponse({"error": "Rate limit exceeded. Try again shortly."}, status_code=429)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if len(full_name) < 2 or "@" not in email or len(password) < 8:
        return JSONResponse(
            {"error": "Enter your full name, valid email, and password (at least 8 characters)."},
            status_code=400,
        )

    v_token = generate_token()
    with db_session() as conn:
        exists = conn.execute("SELECT id FROM profiles WHERE email = ?", (email,)).fetchone()
        if exists:
            return JSONResponse({"error": "An account with this email already exists."}, status_code=409)
        cur = conn.execute(
            """
            INSERT INTO profiles (email, password_hash, full_name, role, email_verified, verification_token)
            VALUES (?, ?, ?, 'user', 0, ?)
            """,
            (email, hash_password(password), full_name[:120], v_token),
        )
        uid = cur.lastrowid
        conn.execute(
            "INSERT INTO subscriptions (user_id, plan_slug, status, amount_inr) VALUES (?, 'free', 'active', 0)",
            (uid,),
        )
        conn.execute(
            "INSERT INTO notifications (user_id, title, message, link_url) VALUES (?, ?, ?, ?)",
            (uid, "Verify your email", "Complete email verification using your verification link.", f"/auth/verify?token={v_token}"),
        )

    resp = JSONResponse(
        {
            "ok": True,
            "redirect": "/onboarding",
            "verification_url": f"/auth/verify?token={v_token}",
        }
    )
    return _set_auth_cookie(resp, uid, "user")


async def api_login(request: Request) -> Response:
    if not check_rate_limit(request, "login", max_requests=20, window_seconds=60):
        return JSONResponse({"error": "Too many login attempts. Please wait a minute."}, status_code=429)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    with db_session() as conn:
        user = conn.execute("SELECT * FROM profiles WHERE email = ?", (email,)).fetchone()

    if not user or not verify_password(password, user["password_hash"]):
        return JSONResponse({"error": "Invalid email or password."}, status_code=401)
    if not user["is_active"]:
        return JSONResponse({"error": "This account has been deactivated by an administrator."}, status_code=403)

    redirect_to = "/admin" if user["role"] == "admin" else ("/app" if user["onboarding_completed"] else "/onboarding")
    resp = JSONResponse({"ok": True, "redirect": redirect_to, "role": user["role"]})
    return _set_auth_cookie(resp, user["id"], user["role"])


async def api_demo_login(request: Request) -> Response:
    if not ENABLE_DEMO_MODE:
        return JSONResponse({"error": "Demo mode is disabled."}, status_code=403)
    try:
        data = await request.json()
    except Exception:
        data = {}
    target_role = data.get("role", "user")
    email = "admin@startupsarthi.in" if target_role == "admin" else "founder@demo.startupsarthi.in"
    with db_session() as conn:
        user = conn.execute("SELECT id, role, is_active FROM profiles WHERE email = ?", (email,)).fetchone()
    if not user or not user["is_active"]:
        return JSONResponse({"error": "Demo account unavailable."}, status_code=404)
    redirect_to = "/admin" if user["role"] == "admin" else "/app"
    resp = JSONResponse({"ok": True, "redirect": redirect_to})
    return _set_auth_cookie(resp, user["id"], user["role"])


async def api_forgot_password(request: Request) -> Response:
    if not check_rate_limit(request, "forgot_pw", max_requests=10, window_seconds=60):
        return JSONResponse({"error": "Too many requests."}, status_code=429)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)
    email = str(data.get("email", "")).strip().lower()
    reset_url = ""
    with db_session() as conn:
        row = conn.execute("SELECT id FROM profiles WHERE email = ?", (email,)).fetchone()
        if row:
            token = generate_token()
            expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
            conn.execute(
                "UPDATE profiles SET reset_token = ?, reset_expires_at = ? WHERE id = ?",
                (token, expires, row["id"]),
            )
            reset_url = f"/auth/reset-password?token={token}"
    return JSONResponse(
        {
            "ok": True,
            "message": "If an account exists for that email, a password reset link has been generated.",
            "dev_reset_url": reset_url,
        }
    )


async def api_reset_password(request: Request) -> Response:
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)
    token = str(data.get("token", "")).strip()
    new_password = str(data.get("password", ""))
    if not token or len(new_password) < 8:
        return JSONResponse({"error": "Valid reset token and password (8+ chars) required."}, status_code=400)

    with db_session() as conn:
        row = conn.execute("SELECT id, reset_expires_at FROM profiles WHERE reset_token = ?", (token,)).fetchone()
        if not row:
            return JSONResponse({"error": "Invalid or expired reset token."}, status_code=400)
        if row["reset_expires_at"]:
            try:
                if datetime.fromisoformat(row["reset_expires_at"]) < datetime.now(timezone.utc):
                    return JSONResponse({"error": "Reset token has expired."}, status_code=400)
            except Exception:
                pass
        conn.execute(
            "UPDATE profiles SET password_hash = ?, reset_token = NULL, reset_expires_at = NULL, updated_at = datetime('now') WHERE id = ?",
            (hash_password(new_password), row["id"]),
        )
    return JSONResponse({"ok": True, "redirect": "/auth/login"})


async def api_save_onboarding(request: Request) -> Response:
    user = get_current_user(request)
    if not user:
        return JSONResponse({"error": "Authentication required."}, status_code=401)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON."}, status_code=400)

    full_name = str(data.get("full_name", user["full_name"])).strip()
    if len(full_name) < 2:
        return JSONResponse({"error": "Please enter your name."}, status_code=400)

    with db_session() as conn:
        conn.execute(
            """
            UPDATE profiles
            SET full_name = ?,
                education_background = ?,
                persona = ?,
                startup_stage = ?,
                preferred_industry = ?,
                preferred_location = ?,
                estimated_budget = ?,
                business_goals = ?,
                onboarding_completed = 1,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                full_name[:120],
                str(data.get("education_background", "")).strip()[:200],
                str(data.get("persona", "")).strip()[:80],
                str(data.get("startup_stage", "")).strip()[:80],
                str(data.get("preferred_industry", "")).strip()[:120],
                str(data.get("preferred_location", "")).strip()[:120],
                str(data.get("estimated_budget", "")).strip()[:80],
                str(data.get("business_goals", "")).strip()[:500],
                user["id"],
            ),
        )
    return JSONResponse({"ok": True, "redirect": "/app"})


async def logout_route(request: Request) -> Response:
    resp = RedirectResponse("/auth/login", status_code=302)
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


auth_routes = [
    Route("/auth/login", login_page, methods=["GET"]),
    Route("/auth/signup", signup_page, methods=["GET"]),
    Route("/auth/verify", verify_email_page, methods=["GET"]),
    Route("/auth/forgot-password", forgot_password_page, methods=["GET"]),
    Route("/auth/reset-password", reset_password_page, methods=["GET"]),
    Route("/auth/logout", logout_route, methods=["GET", "POST"]),
    Route("/onboarding", onboarding_page, methods=["GET"]),
    Route("/api/auth/signup", api_signup, methods=["POST"]),
    Route("/api/auth/login", api_login, methods=["POST"]),
    Route("/api/auth/demo-login", api_demo_login, methods=["POST"]),
    Route("/api/auth/forgot-password", api_forgot_password, methods=["POST"]),
    Route("/api/auth/reset-password", api_reset_password, methods=["POST"]),
    Route("/api/onboarding", api_save_onboarding, methods=["POST"]),
]

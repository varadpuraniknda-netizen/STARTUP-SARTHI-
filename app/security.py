"""Security, password hashing, signed session tokens, RBAC, and rate limiting."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from typing import Any

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from starlette.requests import Request

from app.config import SECRET_KEY
from app.database import db_session

SESSION_COOKIE_NAME = "sarthi_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7  # 7 days
_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="startup-sarthi-auth-v1")

# Simple sliding-window rate limiter store: key -> deque of timestamps
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a 16-byte random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash in constant time."""
    try:
        scheme, salt, hex_digest = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
        return hmac.compare_digest(candidate, hex_digest)
    except Exception:
        return False


def create_session_token(user_id: int, role: str) -> str:
    """Create a signed session cookie payload."""
    return _serializer.dumps({"uid": user_id, "role": role})


def decode_session_token(token: str) -> dict[str, Any] | None:
    """Decode and validate a signed session token."""
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE_SECONDS)
        if isinstance(data, dict) and "uid" in data:
            return data
        return None
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(request: Request) -> dict[str, Any] | None:
    """Resolve the currently signed-in active user from the session cookie."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT id, email, full_name, role, is_active, email_verified,
                   onboarding_completed, education_background, persona,
                   startup_stage, preferred_industry, preferred_location,
                   estimated_budget, business_goals, created_at
            FROM profiles
            WHERE id = ?
            """,
            (payload["uid"],),
        ).fetchone()
    if not row or not row["is_active"]:
        return None
    return dict(row)


def check_rate_limit(request: Request, bucket: str, max_requests: int = 30, window_seconds: int = 60) -> bool:
    """Return True if the request is within rate limits, False if exceeded."""
    client_ip = request.client.host if request.client else "local"
    key = f"{bucket}:{client_ip}"
    now = time.monotonic()
    q = _RATE_BUCKETS[key]
    while q and now - q[0] > window_seconds:
        q.popleft()
    if len(q) >= max_requests:
        return False
    q.append(now)
    return True


def generate_token(length_bytes: int = 24) -> str:
    """Generate a URL-safe random token for email verification or password resets."""
    return secrets.token_urlsafe(length_bytes)

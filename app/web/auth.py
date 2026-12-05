from __future__ import annotations

import hmac
import secrets
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import get_settings

SESSION_COOKIE_NAME = "botshop_admin_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days

_login_failures: dict[str, deque[float]] = defaultdict(deque)
MAX_LOGIN_FAILS = 8
LOGIN_WINDOW_SEC = 300.0


def _get_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().web_secret_key, salt="admin-session-v1")


def check_login_rate_limit(client_ip: str) -> bool:
    now = time.monotonic()
    q = _login_failures[client_ip]
    cutoff = now - LOGIN_WINDOW_SEC
    while q and q[0] < cutoff:
        q.popleft()
    return len(q) < MAX_LOGIN_FAILS


def record_login_failure(client_ip: str) -> None:
    _login_failures[client_ip].append(time.monotonic())


def clear_login_failures(client_ip: str) -> None:
    _login_failures.pop(client_ip, None)


def verify_admin_credentials(username: str, password: str) -> bool:
    cfg = get_settings()
    u_ok = hmac.compare_digest(username.strip(), cfg.admin_web_user.strip())
    p_ok = hmac.compare_digest(password, cfg.admin_web_password)
    return u_ok and p_ok


def create_admin_session(response: Response, username: str) -> str:
    csrf_token = secrets.token_hex(24)
    payload = {"u": username, "csrf": csrf_token}
    signed = _get_serializer().dumps(payload)
    cfg = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=signed,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=cfg.web_cookie_secure,
        path="/",
    )
    return csrf_token


def clear_admin_session(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


def get_session_data(request: Request) -> dict[str, str] | None:
    raw = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw:
        return None
    try:
        data = _get_serializer().loads(raw, max_age=SESSION_MAX_AGE)
        if isinstance(data, dict) and "u" in data and "csrf" in data:
            return {"u": str(data["u"]), "csrf": str(data["csrf"])}
    except (BadSignature, SignatureExpired):
        return None
    return None


def verify_csrf_token(request: Request, submitted_token: str | None) -> None:
    sess = get_session_data(request)
    if not sess or not submitted_token:
        raise HTTPException(status_code=403, detail="CSRF token không hợp lệ hoặc phiên đã hết hạn")
    if not hmac.compare_digest(sess["csrf"], submitted_token.strip()):
        raise HTTPException(status_code=403, detail="CSRF token không khớp")

"""Shared request checks. Only the framework resolves trusted proxy addresses."""

import hmac
import re
import secrets

from fastapi import Request, Response
from sqlalchemy import Connection

from ..errors import Rejected
from . import repository

SESSION = "df_session"
GUEST = "__Host-df_guest"
COOKIE = dict(httponly=True, secure=True, samesite="lax", path="/")
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def forbidden() -> Rejected:
    return Rejected(403, "FORBIDDEN", "权限、来源或防伪校验失败。")


def expired() -> Rejected:
    return Rejected(401, "SESSION_EXPIRED", "会话无效或已退出。")


def cookie(request: Request, name: str) -> str | None:
    value = request.cookies.get(name, "")
    return value if _TOKEN.fullmatch(value) else None


def csrf(request: Request, name: str, token: str) -> str:
    secret = request.app.state.settings.csrf_secret.get_secret_value().encode()
    return hmac.digest(secret, f"{name}:{token}".encode("ascii"), "sha256").hex()


def guest_csrf(request: Request, response: Response) -> str:
    guest = cookie(request, GUEST)
    if guest is None:
        guest = secrets.token_urlsafe(32)
        response.set_cookie(GUEST, guest, **COOKIE)
    return csrf(request, GUEST, guest)


def require_origin(request: Request) -> None:
    if request.headers.getlist("origin") != [request.app.state.settings.public_origin]:
        raise forbidden()


def require_csrf(request: Request, name: str, token: str) -> None:
    headers = request.headers.getlist("x-csrf-token")
    if (
        len(headers) != 1
        or not headers[0].isascii()
        or not hmac.compare_digest(csrf(request, name, token), headers[0])
    ):
        raise forbidden()


def require_member(connection: Connection, request: Request) -> int:
    """Resolve a protected read without trusting caller-supplied IDs or roles."""
    token = cookie(request, SESSION)
    if not token:
        raise expired()
    member = repository.active_member(connection, token)
    if member is None:
        raise expired()
    return member


def require_write_member(connection: Connection, request: Request) -> int:
    """Call again after acquiring business locks, on the same READ COMMITTED connection."""
    require_origin(request)
    member = require_member(connection, request)
    require_csrf(request, SESSION, request.cookies[SESSION])
    return member


def require_public_write(request: Request) -> None:
    """Registration and login need a token even for visitors."""
    require_origin(request)
    if SESSION in request.cookies:
        token = cookie(request, SESSION)
        if not token:
            raise forbidden()
        require_csrf(request, SESSION, token)
        with request.app.state.engine.connect() as conn:
            if repository.active_member(conn, token) is None:
                raise forbidden()
        return
    guest = cookie(request, GUEST)
    if not guest:
        raise forbidden()
    require_csrf(request, GUEST, guest)

"""Shared FastAPI contract declarations. Session guards perform the actual checks."""

from fastapi.security import APIKeyCookie

from .errors import Error
from .identity.guards import SESSION

session_cookie = APIKeyCookie(name=SESSION, scheme_name="sessionCookie", auto_error=False)
csrf_header = {
    "name": "X-CSRF-Token",
    "in": "header",
    "required": True,
    "schema": {"type": "string", "minLength": 1},
}


def errors(*statuses: int) -> dict:
    return {status: {"model": Error} for status in (*statuses, 422)}

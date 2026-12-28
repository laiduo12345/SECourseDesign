"""Shared FastAPI contract declarations. Session guards perform the actual checks."""

from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import APIKeyCookie

from .errors import Error, Rejected
from .identity.guards import SESSION

session_cookie = APIKeyCookie(name=SESSION, scheme_name="sessionCookie", auto_error=False)
csrf_header = {
    "name": "X-CSRF-Token",
    "in": "header",
    "required": True,
    "schema": {"type": "string", "minLength": 1},
}


def require_draft_version(
    request: Request, version: Annotated[int, Header(alias="X-Draft-Version", ge=1)]
) -> int:
    versions = request.headers.getlist("X-Draft-Version")
    if len(versions) != 1 or not versions[0].isascii() or not versions[0].isdecimal():
        raise Rejected(422, "INVALID_INPUT", "草稿版本必须是单个正整数。")
    return version


DraftVersion = Annotated[int, Depends(require_draft_version)]


def errors(*statuses: int) -> dict:
    return {status: {"model": Error} for status in (*statuses, 422)}

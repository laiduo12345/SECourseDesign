from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import APIKeyCookie

from ..errors import Error
from . import service
from .guards import SESSION
from .models import Credentials, Register, Session

# Let the guard distinguish missing credentials (401) from missing CSRF (403).
session_cookie = APIKeyCookie(name=SESSION, scheme_name="sessionCookie", auto_error=False)
router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])
csrf_header = {
    "name": "X-CSRF-Token",
    "in": "header",
    "required": True,
    "schema": {"type": "string", "minLength": 1},
}
public_write = {"security": [{}], "parameters": [csrf_header]}


def errors(*statuses: int) -> dict:
    return {status: {"model": Error} for status in (*statuses, 422)}


@router.get(
    "/session",
    operation_id="session",
    response_model_exclude_none=True,
    openapi_extra={"security": [{}]},
    responses=errors(403),
)
def session(request: Request, response: Response) -> Session:
    response.headers["Cache-Control"] = "no-store"
    return service.current(request, response)


@router.post(
    "/members",
    operation_id="register",
    status_code=201,
    openapi_extra=public_write,
    responses=errors(403, 409, 429),
)
def register(request: Request, credentials: Credentials) -> Register:
    return service.register(request, credentials)


@router.post(
    "/session",
    operation_id="login",
    response_model_exclude_none=True,
    openapi_extra=public_write,
    responses={
        **errors(401, 403, 429),
        200: {"headers": {"Set-Cookie": {"schema": {"type": "string", "minLength": 1}}}},
    },
)
def login(request: Request, response: Response, credentials: Credentials) -> Session:
    response.headers["Cache-Control"] = "no-store"
    return service.login(request, response, credentials)


@router.delete(
    "/session",
    operation_id="logout",
    status_code=204,
    openapi_extra={"parameters": [csrf_header]},
    responses=errors(401, 403),
)
def logout(request: Request) -> Response:
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    service.logout(request, response)
    return response

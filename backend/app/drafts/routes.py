from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic.json_schema import SkipJsonSchema

from ..http import csrf_header, errors, session_cookie
from ..identity.models import Identifier
from . import service
from .models import Draft, DraftResult, DraftsPage, DraftView

Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]
DraftVersion = Annotated[int, Header(alias="X-Draft-Version", ge=1)]
write_headers = {"parameters": [csrf_header]}
write_errors = errors(401, 403, 404, 409)


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1/drafts",
    dependencies=[Depends(session_cookie), Depends(no_store)],
)


@router.post(
    "",
    operation_id="saveDraft",
    status_code=201,
    responses=write_errors,
    openapi_extra=write_headers,
)
def create(request: Request, draft: Draft, key: Key) -> DraftResult:
    return service.write(request, key, draft=draft)


@router.get("", operation_id="drafts", response_model_exclude_none=True, responses=errors(401, 403))
def drafts(
    request: Request,
    cursor: Annotated[str, Query(min_length=1)] | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DraftsPage:
    return service.drafts(request, cursor, limit)


@router.get(
    "/{draftId}",
    operation_id="draft",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404),
)
def read(request: Request, draftId: Identifier) -> DraftView:
    return service.get(request, draftId)


@router.put(
    "/{draftId}",
    operation_id="replaceDraft",
    responses=write_errors,
    openapi_extra=write_headers,
)
def replace(
    request: Request, draftId: Identifier, draft: Draft, key: Key, version: DraftVersion
) -> DraftResult:
    return service.write(request, key, draft=draft, draft_id=draftId, version=version)


@router.delete(
    "/{draftId}",
    operation_id="removeDraft",
    status_code=204,
    responses=write_errors,
    openapi_extra=write_headers,
)
def remove(request: Request, draftId: Identifier, key: Key, version: DraftVersion) -> Response:
    service.write(request, key, draft=None, draft_id=draftId, version=version)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})

"""HTTP entry points for I2-L03/L04/L05."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic.json_schema import SkipJsonSchema

from ..community.shared import Key, identifier
from ..http import csrf_header, errors, session_cookie
from ..identity.models import Identifier
from . import catalog
from .models import (
    Ack,
    NewSource,
    RunItemsPage,
    RunsPage,
    Source,
    SourceInput,
    SourcesPage,
    Suggestion,
    SuggestionsPage,
)

router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post(
    "/source-suggestions",
    operation_id="suggestSource",
    response_model=Ack,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def suggest_source(
    request: Request,
    response: Response,
    body: Suggestion,
    key: Key,
) -> Ack:
    _no_store(response)
    return catalog.submit_suggestion(request, body, key)


@router.get(
    "/source-suggestions",
    operation_id="suggestions",
    response_model=SuggestionsPage,
    response_model_exclude_none=True,
    responses=errors(401, 403),
)
def suggestions(
    request: Request,
    response: Response,
    cursor: Annotated[str, Query(min_length=1)] | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SuggestionsPage:
    _no_store(response)
    return catalog.list_suggestions(request, cursor, limit)


@router.get(
    "/sources",
    operation_id="sources",
    response_model=SourcesPage,
    responses=errors(401, 403),
)
def sources(
    request: Request,
    response: Response,
    cursor: Annotated[str, Query(min_length=1)] | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SourcesPage:
    _no_store(response)
    return catalog.list_sources(request, cursor, limit)


@router.post(
    "/sources",
    operation_id="newSource",
    status_code=201,
    response_model=Source,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def new_source(
    request: Request,
    response: Response,
    body: NewSource,
    key: Key,
) -> Source:
    _no_store(response)
    return catalog.new_source(request, body, key)


@router.put(
    "/sources/{sourceId}",
    operation_id="updateSource",
    response_model=Source,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def update_source(
    sourceId: Identifier,
    request: Request,
    response: Response,
    body: SourceInput,
    key: Key,
) -> Source:
    _no_store(response)
    return catalog.update_source(request, identifier(sourceId), body, key)


@router.get(
    "/harvest-runs",
    operation_id="runs",
    response_model=RunsPage,
    response_model_exclude_none=True,
    responses=errors(401, 403),
)
def runs(
    request: Request,
    response: Response,
    sourceId: Identifier | SkipJsonSchema[None] = None,
    cursor: Annotated[str, Query(min_length=1)] | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    from_: Annotated[datetime | SkipJsonSchema[None], Query(alias="from")] = None,
    to: datetime | SkipJsonSchema[None] = None,
) -> RunsPage:
    _no_store(response)
    return catalog.list_runs(
        request,
        source_id=sourceId,
        cursor=cursor,
        limit=limit,
        from_=from_,
        to=to,
    )


@router.get(
    "/harvest-runs/{runId}/items",
    operation_id="runItems",
    response_model=RunItemsPage,
    response_model_exclude_none=True,
    responses=errors(401, 403, 404),
)
def run_items(
    runId: Identifier,
    request: Request,
    response: Response,
    cursor: Annotated[str, Query(min_length=1)] | SkipJsonSchema[None] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RunItemsPage:
    _no_store(response)
    return catalog.list_run_items(request, identifier(runId), cursor, limit)

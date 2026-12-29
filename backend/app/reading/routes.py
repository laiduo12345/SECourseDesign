from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response

from ..http import errors, session_cookie
from ..identity.models import Identifier, NonEmpty
from . import service
from .models import Absent, Catalog, Kind, Post, PostPage, Quality


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1", dependencies=[Depends(session_cookie), Depends(no_store)]
)
public_read = {"security": [{}]}


@router.get(
    "/catalog",
    operation_id="catalog",
    response_model_exclude_none=True,
    openapi_extra=public_read,
    responses=errors(403),
)
def catalog(request: Request) -> Catalog:
    return service.catalog(request)


@router.get(
    "/posts",
    operation_id="posts",
    response_model_exclude_none=True,
    openapi_extra=public_read,
    responses=errors(401, 403),
)
def posts(
    request: Request,
    entry: Literal["latest", "board", "questions", "featured", "following", "library"]
    | Absent = None,
    q: NonEmpty | Absent = None,
    boardId: Identifier | Absent = None,
    kind: Kind | Absent = None,
    tag: NonEmpty | Absent = None,
    quality: Quality | Absent = None,
    source: NonEmpty | Absent = None,
    sort: Literal["latest", "updated", "rank"] = "latest",
    cursor: NonEmpty | Absent = None,
    page: Annotated[int, Query(ge=1, le=2147483647)] | Absent = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    authorId: Identifier | Absent = None,
) -> PostPage:
    return service.posts(
        request,
        entry=entry or "latest",
        q=q,
        board=boardId,
        kind=kind,
        tag=tag,
        quality=quality,
        source=source,
        sort=sort,
        cursor=cursor,
        page_number=page,
        limit=limit,
        author=authorId,
    )


@router.get(
    "/posts/{postId}",
    operation_id="readPost",
    response_model_exclude_none=True,
    openapi_extra=public_read,
    responses=errors(403, 404),
)
def read_post(request: Request, postId: Identifier) -> Post:
    return service.read_post(request, postId)

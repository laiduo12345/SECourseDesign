from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from ..http import errors, session_cookie
from ..identity.models import Identifier
from . import service
from .models import Catalog, PostDetail, PostPage

router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])


@router.get(
    "/catalog",
    operation_id="catalog",
    response_model_exclude_none=True,
    responses=errors(403),
)
def catalog(request: Request) -> Catalog:
    return service.catalog(request)


@router.get(
    "/posts",
    operation_id="posts",
    response_model_exclude_none=True,
    responses=errors(401, 403),
)
def posts(
    request: Request,
    entry: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1)] = None,
    boardId: Identifier | None = None,
    kind: Annotated[str | None, Query()] = None,
    tag: Annotated[str | None, Query(min_length=1)] = None,
    quality: Annotated[str | None, Query()] = None,
    source: Annotated[str | None, Query(min_length=1)] = None,
    sort: Annotated[str | None, Query()] = None,
    cursor: Annotated[str | None, Query(min_length=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    authorId: Identifier | None = None,
) -> PostPage:
    return service.posts(
        request,
        entry=entry,
        q=q,
        board_id=boardId,
        kind=kind,
        tag=tag,
        quality=quality,
        source=source,
        sort=sort,
        cursor=cursor,
        limit=limit,
        author_id=authorId,
    )


@router.get(
    "/posts/{postId}",
    operation_id="readPost",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404),
)
def read_post(request: Request, postId: Identifier) -> PostDetail:
    return service.read_post(request, postId)

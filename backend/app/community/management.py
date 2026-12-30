"""Author operations on a published post, serialized with publication and replies."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, ValidationInfo, field_validator
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping

from ..errors import Rejected
from ..feature_candidates import close_candidate
from ..http import csrf_header, errors, session_cookie
from ..identity.guards import forbidden
from ..identity.models import Identifier, NonEmpty
from ..receipts import Receipt
from ..tags import normalize_tags, replace_tags
from .publication import PublishResult
from .shared import Key, identifier, lock_post, recheck_writer, writer

router = APIRouter(prefix="/api/v1/posts", dependencies=[Depends(session_cookie)])
PostVersion = Annotated[int, Header(alias="X-Post-Version", ge=1)]
version_header = {
    "required": True,
    "schema": {"type": "integer", "minimum": 1},
    "example": 2,
}


class EditPost(BaseModel, extra="forbid"):
    title: NonEmpty
    bodyMarkdown: str | SkipJsonSchema[None] = None
    tags: list[NonEmpty]
    boardId: Identifier | SkipJsonSchema[None] = None

    @field_validator("title", "bodyMarkdown", "boardId")
    @classmethod
    def check_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        # Editors may serialize an absent external body as "". Normalize before hashing.
        if info.field_name == "bodyMarkdown" and value == "":
            return None
        if not value or not value.strip() or "\x00" in value:
            raise ValueError("invalid post field")
        return value

    @field_validator("tags")
    @classmethod
    def check_tags(cls, names: list[str]) -> list[str]:
        return normalize_tags(names)


def require_transfer(db: Connection, member: int, source: int, target: int) -> None:
    # Hold both the role and any grants used for authorization until commit.
    params = {"member": member, "source": source, "target": target}
    roles = set(
        db.scalars(
            text("""
                SELECT role_code FROM member_roles
                WHERE member_id = :member AND role_code IN ('admin', 'moderator')
                FOR SHARE
            """),
            params,
        )
    )
    if "admin" not in roles:
        if "moderator" not in roles:
            raise forbidden()
        grants = set(
            db.scalars(
                text("""
                    SELECT board_id FROM board_grants WHERE member_id = :member
                      AND board_id IN (:source, :target) FOR SHARE
                """),
                params,
            )
        )
        if grants != {source, target}:
            raise forbidden()
    if not db.scalar(
        text("SELECT id FROM boards WHERE id = :target FOR KEY SHARE"), params
    ):
        raise Rejected(404, "NOT_FOUND", "目标板块不存在。")


def revise(db: Connection, post: RowMapping, data: EditPost) -> dict:
    if data.bodyMarkdown is None and post.kind != "external":
        raise Rejected(422, "INVALID_INPUT", "站内帖子必须提供正文。")
    board = identifier(data.boardId) if data.boardId else post.board_id
    if board != post.board_id:
        require_transfer(db, post.author_id, post.board_id, board)
    version = db.execute(
        text("""
            UPDATE posts SET title = :title, body_markdown = COALESCE(:body, body_markdown),
                board_id = :board,
                updated_at = clock_timestamp(), post_version = post_version + 1
            WHERE id = :id RETURNING post_version
        """),
        {"id": post.id, "title": data.title, "body": data.bodyMarkdown, "board": board},
    ).scalar_one()
    replace_tags(db, post.id, data.tags)
    return {"postId": str(post.id), "version": version}


def remove(db: Connection, post: RowMapping) -> None:
    close_candidate(db, post.id)
    after = (
        db.execute(
            text("""
                UPDATE posts SET publication_state = 'deleted', pinned = false,
                    feature_state = 'normal', updated_at = clock_timestamp(),
                    post_version = post_version + 1
                WHERE id = :id
                RETURNING publication_state, pinned, feature_state, post_version
            """),
            {"id": post.id},
        )
        .mappings()
        .one()
    )
    # Retain the state transition without copying the author's text to the log.
    db.execute(
        text("""
            INSERT INTO audit_logs (operator_id, target_kind, target_key, action,
                                    before_data, after_data, reason)
            VALUES (:author, 'post', :target, 'deletePost',
                    CAST(:before AS jsonb), CAST(:after AS jsonb), '作者删除本人帖子')
        """),
        {
            "author": post.author_id,
            "target": str(post.id),
            "before": json.dumps({name: post[name] for name in after}),
            "after": json.dumps(dict(after)),
        },
    )


def write(
    request: Request, post_id: str, key: str, version: int, data: EditPost | None
) -> dict:
    versions = request.headers.getlist("X-Post-Version")
    if len(versions) != 1 or not versions[0].isascii() or not versions[0].isdecimal():
        raise Rejected(422, "INVALID_INPUT", "请提供一个正整数帖子版本。")
    operation = "editPost" if data is not None else "deletePost"
    payload = {"version": version, "content": data.model_dump() if data else None}
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        post = lock_post(db, member, identifier(post_id), request, owned=True)
        receipt = Receipt(member, operation, post_id, key)
        # A retry carries the pre-write version, even after a successful deletion.
        prior = receipt.replay(db, payload)
        if prior is not None:
            return prior
        if post.publication_state == "deleted":
            raise Rejected(404, "NOT_FOUND", "帖子不存在或不可见。")
        if post.publication_state != "public":
            raise Rejected(409, "POST_STATE_CONFLICT", "仅可操作已公开的帖子。")
        if post.post_version != version:
            raise Rejected(409, "POST_VERSION_CONFLICT", "帖子已更新，请重新读取。")

        if data is None:
            remove(db, post)
            result = {}
        else:
            result = revise(db, post, data)
            # A transfer or tag insertion can block again after the post lock.
            recheck_writer(db, member, request)
        receipt.record(db, payload, result)
        return result


@router.put(
    "/{postId}",
    operation_id="editPost",
    responses={
        200: {"headers": {"X-Post-Version": version_header}},
        **errors(401, 403, 404, 409),
    },
    openapi_extra={"parameters": [csrf_header]},
)
def edit_post(
    postId: Identifier,
    data: EditPost,
    request: Request,
    response: Response,
    key: Key,
    version: PostVersion,
) -> PublishResult:
    result = write(request, postId, key, version, data)
    response.headers["X-Post-Version"] = str(result["version"])
    return PublishResult(postId=result["postId"])


@router.delete(
    "/{postId}",
    operation_id="deletePost",
    status_code=204,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def delete_post(
    postId: Identifier, request: Request, key: Key, version: PostVersion
) -> Response:
    write(request, postId, key, version, None)
    return Response(status_code=204)

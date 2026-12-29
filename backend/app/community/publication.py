from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import Connection, text

from ..errors import Rejected
from ..http import DraftVersion, csrf_header, errors, session_cookie
from ..identity.models import Identifier
from ..receipts import Receipt
from .shared import Key, identifier, lock_post, record_action, writer

router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])


class PublishResult(BaseModel, extra="forbid"):
    postId: Identifier


def publish(
    db: Connection,
    member: int,
    draft: int,
    key: str,
    *,
    version: int | None = None,
    external: tuple[int, int] | None = None,
    request: Request | None = None,
) -> dict:
    """Caller owns the transaction. Only trusted intake supplies a resource and revision."""
    post = lock_post(db, member, draft, request, owned=True)
    if (post.kind == "external") != (external is not None):
        raise Rejected(422, "INVALID_INPUT", "稿件类型与发布入口不匹配。")
    receipt = Receipt(member, "publish", str(draft), key)
    # Intake already verifies its own draft version and binds the approved revision.
    payload = external if external is not None else {"version": version}
    prior = receipt.replay(db, payload)
    if prior is not None and post.publication_state == "public":
        return prior
    allowed = ("draft", "pending") if external else ("draft",)
    if prior is not None or post.publication_state not in allowed:
        raise Rejected(409, "DRAFT_STATE_CONFLICT", "当前状态无法发布。")
    if external is None and post.draft_version != version:
        raise Rejected(409, "DRAFT_VERSION_CONFLICT", "草稿已更新，请核对最新版本后再发布。")
    if (
        not (post.title or "").strip()
        or not post.board_id
        or (not external and not (post.body_markdown or "").strip())
    ):
        raise Rejected(422, "INVALID_INPUT", "请补全标题、板块和正文。")
    resource, revision = external or (None, None)
    db.execute(
        text("""
            UPDATE posts SET publication_state='public',
                published_at=statement_timestamp(), updated_at=statement_timestamp(),
                resource_id=:resource, public_revision=:revision
            WHERE id=:id
        """),
        {"id": draft, "resource": resource, "revision": revision},
    )
    result = {"postId": str(draft)}
    record_action(db, receipt, payload, result, "post", post.body_markdown)
    return result


def publish_seed(db: Connection, board: int, title: str, resource: int) -> int:
    """Trusted intake already owns the seed row and resource in this transaction."""
    return db.execute(
        text("""
            INSERT INTO posts (kind, board_id, title, resource_id, public_revision,
                               publication_state, published_at)
            VALUES ('external', :board, :title, :resource, 1, 'public', statement_timestamp())
            RETURNING id
        """),
        {"board": board, "title": title, "resource": resource},
    ).scalar_one()


@router.post(
    "/drafts/{draftId}/publication",
    operation_id="publish",
    response_model=PublishResult,
    responses=errors(401, 403, 404, 409, 429),
    openapi_extra={"parameters": [csrf_header]},
)
def publication(draftId: Identifier, request: Request, key: Key, version: DraftVersion):
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        return publish(db, member, identifier(draftId), key, version=version, request=request)

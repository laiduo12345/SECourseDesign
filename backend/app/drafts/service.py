from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy import Connection
from sqlalchemy.engine import RowMapping

from ..errors import Rejected
from ..identity.guards import forbidden, require_member, require_write_member
from ..receipts import Receipt
from . import repository
from .models import Draft, DraftResult, DraftsPage, DraftView


def _missing() -> Rejected:
    return Rejected(404, "NOT_FOUND", "资源不存在或不可见。")


def _invalid() -> Rejected:
    return Rejected(422, "INVALID_INPUT", "请求字段不满足约束。")


def _identifier(value: str) -> int:
    if len(value) > 19:
        raise _invalid()
    identifier = int(value)
    if identifier > 2**63 - 1:
        raise _invalid()
    return identifier


def _cursor(value: str) -> tuple[datetime, int]:
    # The ID breaks ties between drafts saved at the same microsecond.
    try:
        stamp, key = value.split("/")
        updated = datetime.strptime(stamp, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=UTC)
    except ValueError:
        raise _invalid() from None
    if not key.isascii() or not key.isdecimal() or key.startswith("0"):
        raise _invalid()
    return updated, _identifier(key)


def get(request: Request, draft_id: str) -> DraftView:
    with request.app.state.engine.connect() as conn:
        member = require_member(conn, request)
        result = repository.find(conn, member, _identifier(draft_id))
        if result is None:
            raise _missing()
        return result


def drafts(request: Request, cursor: str | None, limit: int) -> DraftsPage:
    with request.app.state.engine.connect() as conn:
        member = require_member(conn, request)
        after = _cursor(cursor) if cursor else None
        rows = repository.page(conn, member, after, limit + 1)
    if len(rows) <= limit:
        return DraftsPage(items=rows)
    last = rows[limit - 1]
    stamp = last.updatedAt.astimezone(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    return DraftsPage(items=rows[:limit], nextCursor=f"{stamp}/{last.draftId}")


def lock_for_write(
    conn: Connection, request: Request, draft_id: int | None
) -> tuple[int, RowMapping | None]:
    """Shared with submission flows. The caller owns the transaction and state policy."""
    member = require_write_member(conn, request)
    repository.lock_member(conn, member)
    row = repository.lock_owned(conn, member, draft_id) if draft_id is not None else None
    if require_write_member(conn, request) != member or repository.restricted(conn, member):
        raise forbidden()
    if draft_id is not None and row is None:
        raise _missing()
    return member, row


def write(
    request: Request,
    key: str,
    *,
    draft: Draft | None,
    draft_id: str | None = None,
    version: int | None = None,
) -> DraftResult | None:
    """Serialize a member's writes. Check authorization even on a receipt replay."""
    if not key.strip() or "\x00" in key or len(request.headers.getlist("Idempotency-Key")) != 1:
        raise _invalid()
    if draft_id is not None:
        versions = request.headers.getlist("X-Draft-Version")
        if len(versions) != 1 or not versions[0].isascii() or not versions[0].isdecimal():
            raise _invalid()
    target = _identifier(draft_id) if draft_id is not None else None
    if draft and draft.boardId:
        _identifier(draft.boardId)
    if target is None:
        operation = "saveDraft"
    else:
        operation = "replaceDraft" if draft is not None else "removeDraft"
    payload = {
        "version": version,
        "content": draft.model_dump(exclude_none=True) if draft else None,
    }

    with request.app.state.engine.begin() as conn:
        member, row = lock_for_write(conn, request, target)
        # A successful retry includes the *previous* version. Do not reject it
        # because the original write has already advanced the version or deleted the draft.
        receipt = Receipt(member, operation, draft_id or "drafts", key)
        previous = receipt.replay(conn, payload)
        if previous is not None:
            return DraftResult.model_validate(previous) if draft else None

        if row is not None:
            if row["publication_state"] == "deleted":
                raise _missing()
            if row["publication_state"] != "draft":
                raise Rejected(409, "DRAFT_STATE_CONFLICT", "稿件当前状态不可修改。")
            if row["draft_version"] != version:
                raise Rejected(409, "DRAFT_VERSION_CONFLICT", "草稿已更新，请重新读取。")

        if draft is None:
            assert target is not None
            repository.remove(conn, member, target)
            receipt.record(conn, payload, {})
            return None

        result = repository.save(conn, member, target, draft)
        receipt.record(conn, payload, result.model_dump(mode="json"))
        return result

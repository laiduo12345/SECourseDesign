"""Transaction and locking conventions shared by community writes."""

from hashlib import sha256
from typing import Annotated

from fastapi import Header, Request
from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping

from ..drafts.repository import lock_member, restricted
from ..errors import Rejected
from ..identity.guards import forbidden, require_write_member
from ..receipts import Receipt

Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


def identifier(value: str) -> int:
    if (
        len(value) > 19
        or not value.isascii()
        or not value.isdecimal()
        or value.startswith("0")
    ):
        raise Rejected(422, "INVALID_INPUT", "编号或游标无效。")
    result = int(value)
    if result > 2**63 - 1:
        raise Rejected(422, "INVALID_INPUT", "编号超出范围。")
    return result


def writer(db: Connection, request: Request, key: str) -> int:
    if (
        not key.strip()
        or "\x00" in key
        or len(request.headers.getlist("Idempotency-Key")) != 1
    ):
        raise Rejected(422, "INVALID_INPUT", "请求键无效。")
    return require_write_member(db, request)


def recheck_writer(db: Connection, member: int, request: Request | None) -> None:
    if request is not None and require_write_member(db, request) != member:
        raise forbidden()
    if restricted(db, member):
        raise forbidden()


def lock_post(
    db: Connection,
    member: int,
    target: int,
    request: Request | None,
    *,
    owned: bool = False,
) -> RowMapping:
    # HTTP callers pass the original request. Trusted internal callers (e.g. intake)
    # already own the transaction and have checked their own submission policy.
    lock_member(db, member)
    scope = "author_id=:member" if owned else "publication_state='public'"
    post = (
        db.execute(
            text(f"SELECT * FROM posts WHERE id=:id AND {scope} FOR UPDATE"),
            {"id": target, "member": member},
        )
        .mappings()
        .one_or_none()
    )
    recheck_writer(db, member, request)
    if post is None:
        raise Rejected(404, "NOT_FOUND", "稿件不存在或不可见。")
    return post


def record_action(
    db: Connection,
    receipt: Receipt,
    payload: object,
    result: dict,
    kind: str,
    body: str | None,
) -> None:
    db.execute(
        text("""
            INSERT INTO publication_actions(member_id, action_key, kind, body_hash)
            VALUES (:member, :key, :kind, :digest)
        """),
        {
            "member": receipt.member,
            "key": f"{receipt.operation}/{receipt.target}/{receipt.key}",
            "kind": kind,
            "digest": sha256((body or "").encode()).hexdigest(),
        },
    )
    receipt.record(db, payload, result)

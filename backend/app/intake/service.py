"""Member, seed and harvest intake. Only the caller commits the transaction."""

from fastapi import Request
from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping

from ..community.shared import identifier, recheck_writer
from ..drafts import repository
from ..drafts.service import lock_for_write
from ..errors import Rejected
from ..identity.guards import forbidden
from . import records, resources, versions
from .harvest import load_submission
from .models import Receipt, Recommendation, SeedItem
from .policy import DedupPolicy
from .records import Submission


def eligible_for_external(db: Connection, member: int) -> bool:
    """Use the same current eligibility for submission and reviewed publication."""
    return db.execute(
        text("""
            SELECT registered_at <= clock_timestamp() - interval '168 hours'
                AND NOT EXISTS (
                    SELECT 1 FROM account_restrictions WHERE member_id = :member
                      AND action IN ('throttle', 'mute', 'ban')
                      AND starts_at <= statement_timestamp()
                      AND (ends_at IS NULL OR ends_at > statement_timestamp())
                )
            FROM members WHERE id = :member
        """),
        {"member": member},
    ).scalar_one()


def _eligible(db: Connection, member: int) -> None:
    if not eligible_for_external(db, member):
        raise Rejected(403, "FORBIDDEN", "账号尚不具备外链推荐资格。")


def _check_draft(
    db: Connection, submission: Submission, row: RowMapping, version: int
) -> None:
    if row.kind != "external" or row.publication_state != "draft":
        raise Rejected(409, "DRAFT_STATE_CONFLICT", "只能提交本人可编辑的外链草稿。")
    if row.draft_version != version:
        raise Rejected(409, "DRAFT_VERSION_CONFLICT", "草稿已更新，请重新读取。")
    saved = repository.find(db, submission.operator, row.id)
    fields = ("title", "originalUrl", "source", "boardId", "reason")
    if saved is None or any(
        getattr(saved.content, k) != submission.data[k] for k in fields
    ):
        raise Rejected(409, "DRAFT_CONTENT_CONFLICT", "请先保存草稿，再提交推荐。")


def _seed_submission(
    db: Connection, seed_id: int, key: str, item: SeedItem
) -> Submission:
    # Reserve the operator FK before taking address locks, in the same order
    # as member submissions by this admin.
    batch = db.execute(
        text("""
            SELECT s.operator_id, s.reason FROM seed_imports s
            JOIN members m ON m.id = s.operator_id
            JOIN member_roles r ON r.member_id = s.operator_id AND r.role_code = 'admin'
            WHERE s.id = :seed FOR UPDATE OF s FOR SHARE OF r FOR KEY SHARE OF m
        """),
        {"seed": seed_id},
    ).one_or_none()
    if batch is None or not batch.reason.strip():
        raise forbidden()
    data = item.model_dump()
    data["reason"] = batch.reason
    return Submission(batch.operator_id, key, data, seed_id=seed_id)


def accept_input(
    db: Connection,
    key: str,
    item: SeedItem | None = None,
    *,
    policy: DedupPolicy | None,
    request: Request | None = None,
    draft_version: int | None = None,
    seed_id: int | None = None,
    run_id: int | None = None,
) -> Receipt:
    """Exactly one input owner, with harvest data read only from the batch."""
    if not key.strip() or "\x00" in key:
        raise Rejected(422, "INVALID_INPUT", "请求键无效。")
    row = None
    if run_id is not None:
        if any(v is not None for v in (item, seed_id, request, draft_version)):
            raise forbidden()
        submission = load_submission(db, run_id, key)
    elif isinstance(item, Recommendation):
        if request is None or seed_id is not None:
            raise forbidden()
        draft = identifier(item.draftId) if item.draftId else None
        if (draft is None) != (draft_version is None) or (
            draft_version is not None and draft_version < 1
        ):
            raise Rejected(422, "INVALID_INPUT", "草稿编号和版本需同时提供。")
        member, row = lock_for_write(db, request, draft)
        _eligible(db, member)
        data = item.model_dump(exclude_none=True)
        if draft_version is not None:
            data["draftVersion"] = draft_version
        submission = Submission(member, key, data, draft_id=draft)
    else:
        if (
            item is None
            or seed_id is None
            or request is not None
            or draft_version is not None
        ):
            raise forbidden()
        submission = _seed_submission(db, seed_id, key, item)

    # A previous submission may itself have moved this draft out of 'draft'.
    prior = records.replay(db, submission)
    if prior is not None:
        return prior
    if row is not None:
        assert draft_version is not None
        _check_draft(db, submission, row, draft_version)
    if item is not None and not db.scalar(
        text("SELECT id FROM boards WHERE id = :id FOR KEY SHARE"),
        {"id": identifier(item.boardId)},
    ):
        raise Rejected(404, "NOT_FOUND", "板块不存在。")
    if policy is None:
        raise Rejected(503, "DEDUP_UNAVAILABLE", "外链查重暂不可用，请稍后重试。")

    try:
        address, resource = resources.lock_address(
            db, policy, submission.data.get("originalUrl") or ""
        )
    except Rejected as exc:
        if run_id is None or exc.status != 422:
            raise
        # No shared address can be reserved. Only this manifest key may
        # deduplicate the incomplete item until a reviewer supplies a link.
        address, resource = None, None
    if resource is not None:
        revision = (
            versions.append_update(db, resource, address, submission)
            if run_id is not None
            else None
        )
        result = records.record(
            db, submission, address, "linked", resource=resource, revision=revision
        )
    else:
        candidate = resources.pending_candidate(db, policy, address, submission)
        if candidate is not None:
            result = records.record(
                db, submission, address, "pending", candidate=candidate
            )
        else:
            resource = resources.publish_new(db, submission, address)
            result = records.record(
                db,
                submission,
                address,
                "published",
                resource=resource,
                revision=1 if run_id is not None else None,
            )

    if request is not None:
        # Waiting for an address, candidate or concurrent comparison may outlive
        # a session or a grant. A rejection here rolls back every write above.
        recheck_writer(db, submission.operator, request)
        _eligible(db, submission.operator)
    return result

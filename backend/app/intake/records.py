"""One immutable input per member, seed batch or harvest run and key."""

import json
from dataclasses import dataclass

from sqlalchemy import Connection, text

from ..errors import Rejected
from .models import Receipt, ReceiptEntry, ReceiptsPage


@dataclass(frozen=True)
class Submission:
    operator: int | None
    key: str
    data: dict
    seed_id: int | None = None
    draft_id: int | None = None
    run_id: int | None = None
    source_id: int | None = None
    review_reason: str = ""

    @property
    def scope(self) -> dict:
        return {
            "member": self.operator if self.seed_id is None else None,
            "seed": self.seed_id,
            "run": self.run_id,
            "key": self.key,
        }


def list_own(
    db: Connection, member: int, draft: int | None, cursor: int | None, limit: int
) -> ReceiptsPage:
    # Only the submitter can enumerate records, even if the viewer is an admin.
    # Use the submitted title, never the current private draft or a hidden post.
    rows = db.execute(
        text("""
            SELECT id, submitted_data->>'title' AS title, outcome, draft_id
            FROM intake_records
            WHERE member_id = :member
              AND (CAST(:draft AS bigint) IS NULL OR draft_id = :draft)
              AND (CAST(:cursor AS bigint) IS NULL OR id < :cursor)
            ORDER BY id DESC LIMIT :size
        """),
        {"member": member, "draft": draft, "cursor": cursor, "size": limit + 1},
    ).all()
    return ReceiptsPage(
        items=[
            ReceiptEntry(
                receiptId=str(row.id),
                title=row.title,
                outcome=row.outcome,
                draftId=str(row.draft_id) if row.draft_id is not None else None,
            )
            for row in rows[:limit]
        ],
        nextCursor=str(rows[limit - 1].id) if len(rows) > limit else None,
    )


def read(db: Connection, viewer: int, receipt_id: int) -> Receipt:
    return _read(db, viewer, receipt_id, run_id=None)


def _read(
    db: Connection, viewer: int | None, receipt_id: int, run_id: int | None
) -> Receipt:
    # A receipt is a reference, never a cached grant to read the original post.
    row = db.execute(
        text("""
            SELECT r.id, r.outcome, p.id AS post,
                   COALESCE(r.original_candidate_id, r.candidate_id) AS candidate_id,
                   CASE WHEN r.original_candidate_id IS NOT NULL THEN r.candidate_id
                        ELSE c.merged_into END AS merged_into, d.reason
            FROM intake_records r
            LEFT JOIN posts p ON p.resource_id = r.resource_id AND p.publication_state = 'public'
            LEFT JOIN candidates c ON c.id = r.candidate_id
            LEFT JOIN intake_decisions d ON d.candidate_id = c.id
            WHERE r.id = :id AND (r.run_id = :run OR r.member_id = :viewer OR EXISTS (
                SELECT 1 FROM member_roles WHERE member_id = :viewer AND role_code = 'admin'
            ))
        """),
        {"id": receipt_id, "viewer": viewer, "run": run_id},
    ).one_or_none()
    if row is None:
        raise Rejected(404, "NOT_FOUND", "回执不存在或不可见。")
    result = Receipt(receiptId=str(row.id), outcome=row.outcome)
    if row.outcome in ("published", "linked") and row.post is not None:
        result.postId = str(row.post)
    if row.outcome == "pending":
        result.candidateId = str(row.candidate_id)
        if row.merged_into is not None:
            result.mergedInto = str(row.merged_into)
    if row.outcome in ("returned", "failed"):
        result.reason = row.reason or "本次输入未通过处理。"
    return result


def replay(db: Connection, submission: Submission) -> Receipt | None:
    # The member, seed_imports or harvest_items row is locked before this lookup.
    prior = db.execute(
        text("""
            SELECT id, submitted_data FROM intake_records
            WHERE input_key = :key AND (member_id = :member OR seed_id = :seed OR run_id = :run)
        """),
        submission.scope,
    ).one_or_none()
    if prior is None:
        return None
    if prior.submitted_data != submission.data:
        raise Rejected(409, "IDEMPOTENCY_CONFLICT", "同一请求键已绑定其他输入。")
    return _read(db, submission.operator, prior.id, submission.run_id)


def record(
    db: Connection,
    submission: Submission,
    address: int | None,
    outcome: str,
    *,
    resource: int | None = None,
    candidate: int | None = None,
    revision: int | None = None,
) -> Receipt:
    receipt_id = db.execute(
        text("""
            INSERT INTO intake_records (
                member_id, seed_id, run_id, input_key, draft_id, original_url, submitted_data,
                address_id, resource_id, candidate_id, initial_outcome, outcome
            ) VALUES (
                :member, :seed, :run, :key, :draft, :url, CAST(:data AS jsonb),
                :address, :resource, :candidate, :outcome, :outcome
            ) RETURNING id
        """),
        {
            **submission.scope,
            "draft": submission.draft_id,
            "url": submission.data.get("originalUrl"),
            "data": json.dumps(submission.data),
            "address": address,
            "resource": resource,
            "candidate": candidate,
            "outcome": outcome,
        },
    ).scalar_one()
    result = _read(db, submission.operator, receipt_id, submission.run_id)
    after = {"outcome": outcome, "resourceId": resource, "candidateId": candidate}
    kind, target, task = "intake_record", str(receipt_id), None
    if submission.run_id is not None:
        task = f"harvest/{submission.run_id}"
        action, reason = "harvest", "接收采集条目"
        if outcome == "published":
            kind, target = "post", result.postId
            action, reason = "publish", "可信来源通过初筛"
            after.update(status="public", receiptId=str(receipt_id))
        if revision is not None:
            after["revision"] = revision
    elif submission.seed_id is not None:
        action, reason = "importSeed", "接收种子条目"
    else:
        action, reason = "recommend", "接收成员推荐"
    db.execute(
        text("""
            INSERT INTO audit_logs (operator_id, task_key, target_kind, target_key, action,
                                    before_data, after_data, reason)
            VALUES (:operator, :task, :kind, :id, :action, '{}', CAST(:after AS jsonb), :reason)
        """),
        {
            "operator": submission.operator,
            "task": task,
            "kind": kind,
            "id": target,
            "action": action,
            "after": json.dumps(after),
            "reason": reason,
        },
    )
    return result

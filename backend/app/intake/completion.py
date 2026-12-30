"""Administrator metadata edits, address reconciliation and candidate transfers."""

from fastapi import Request
from sqlalchemy import Connection, text

from ..community.shared import identifier, recheck_writer, writer
from ..errors import Rejected
from ..receipts import Receipt
from . import resources, review
from .models import Candidate, CandidateEdit
from .policy import DedupPolicy


def _lock_addresses(
    db: Connection, policy: DedupPolicy, old_id: int | None, raw_url: str | None
) -> tuple[int | None, int | None]:
    old = db.scalar(
        text("SELECT normalized_url FROM resource_addresses WHERE id = :id"),
        {"id": old_id},
    )
    try:
        new = policy.normalize(raw_url) if raw_url else old
    except ValueError as exc:
        raise Rejected(422, "INVALID_INPUT", "请提供有效的 HTTP(S) 原文地址。") from exc
    if new is None:
        return None, None
    # Two edits exchanging addresses must acquire them in the same order.
    locked = {url: resources.lock_address(db, policy, url) for url in sorted({old, new} - {None})}
    return locked[new]


def _merge(db: Connection, original: int, target: int) -> None:
    # Do not let a transferred, lower receipt ID replace the surviving input.
    db.execute(
        text("""
            UPDATE intake_records
            SET original_candidate_id = COALESCE(original_candidate_id, candidate_id),
                candidate_id = :target
            WHERE candidate_id = :original
        """),
        {"original": original, "target": target},
    )
    db.execute(
        text("UPDATE candidate_drafts SET candidate_id = :target WHERE candidate_id = :original"),
        {"original": original, "target": target},
    )
    db.execute(
        text("UPDATE candidates SET review_version = review_version + 1 WHERE id = :target"),
        {"target": target},
    )


def _link(db: Connection, candidate_id: int, resource: int, reviewer: int, reason: str) -> None:
    # A known URL already has its primary/alias role. Never reassign that address.
    db.execute(
        text("""
            INSERT INTO intake_decisions (candidate_id, reviewer_id, outcome, reason)
            VALUES (:id, :reviewer, 'link', :reason)
        """),
        {"id": candidate_id, "reviewer": reviewer, "reason": reason},
    )
    db.execute(
        text("""
            UPDATE intake_records SET outcome = 'linked', resource_id = :resource
            WHERE candidate_id = :id
        """),
        {"id": candidate_id, "resource": resource},
    )
    db.execute(text("DELETE FROM candidate_drafts WHERE candidate_id = :id"), {"id": candidate_id})


def _detail(db: Connection, candidate_id: int) -> Candidate:
    return review.list_candidates(
        db, candidate_id=candidate_id, source_id=None, status=None, q=None, cursor=None, limit=1
    ).items[0]


def _evidence(candidate: Candidate) -> dict:
    return candidate.model_dump(
        include={"candidateId", "version", "title", "boardId", "source", "attribution",
                 "status", "matches", "reason", "mergedInto", "receiptIds"},
        exclude_none=True,
    )


def complete_candidate(
    request: Request, candidate_id: int, edit: CandidateEdit, key: str
) -> Candidate:
    with request.app.state.engine.begin() as db:
        reviewer = writer(db, request, key)
        review._require_admin(db, reviewer)
        parties = review.lock_parties(db, candidate_id, reviewer)
        recheck_writer(db, reviewer, request)
        receipt = Receipt(reviewer, "completeCandidate", str(candidate_id), key)
        payload = edit.model_dump(exclude_none=True)
        prior = receipt.replay(db, payload)
        if prior is not None:
            return Candidate.model_validate(prior)

        policy = request.app.state.intake_policy
        if policy is None:
            raise Rejected(503, "DEDUP_UNAVAILABLE", "外链查重暂不可用，请稍后重试。")
        board = identifier(edit.boardId)
        if db.scalar(text("SELECT id FROM boards WHERE id=:id FOR KEY SHARE"), {"id": board}) is None:
            raise Rejected(404, "NOT_FOUND", "板块不存在。")
        address, resource = _lock_addresses(
            db, policy, parties.pre["address_id"], edit.originalUrl
        )
        # Address locks stabilize the target. Lock both candidates in numeric order.
        rows = db.execute(
            text("""
                SELECT * FROM candidates
                WHERE id = :id OR (address_id = :address AND status = 'pending')
                ORDER BY id FOR UPDATE
            """),
            {"id": candidate_id, "address": address},
        ).mappings().all()
        current = next(row for row in rows if row["id"] == candidate_id)
        target = next((row["id"] for row in rows if row["id"] != candidate_id), None)
        if (
            current["status"] != "pending"
            or current["review_version"] != edit.version
            or current["address_id"] != parties.pre["address_id"]
        ):
            raise Rejected(409, "STATE_CONFLICT", "候选已更新，请刷新后重新核对。")
        inputs = review.review_inputs(db, current, parties)
        if not inputs:
            raise Rejected(409, "STATE_CONFLICT", "候选缺少输入回执。")
        before = _detail(db, candidate_id)
        summary = edit.summary if edit.summary is not None else current["summary"]
        # Only the resolved address changes. The raw URL and submission JSON
        # remain the basis for worker and member idempotency checks.
        db.execute(
            text("UPDATE intake_records SET address_id = :address WHERE candidate_id = :id"),
            {"address": address, "id": candidate_id},
        )
        restored = []
        if resource is not None:
            status, reason = "linked", "补全后的地址已归属原文，关联原帖。"
            restored = review._restore_drafts(db, parties.drafts)
            _link(db, candidate_id, resource, reviewer, reason)
        elif target is not None:
            status, reason = "merged", "补全后的地址已有待审项，合并候选。"
            _merge(db, candidate_id, target)
        else:
            status = "pending"
            matches = resources.compare_for_publication(db, policy, edit.title, summary)
            db.execute(
                text("DELETE FROM candidate_matches WHERE candidate_id = :id"),
                {"id": candidate_id},
            )
            if matches:
                resources.record_matches(db, candidate_id, matches)
            reason = "待补有效原文链接" if address is None else "资料已更新，待人工复核"
            if matches:
                reason += "，" + resources.match_evidence(matches)

        db.execute(
            text("""
                UPDATE candidates
                SET title = :title, summary = :summary, review_board_id = :board,
                    review_source = COALESCE(:source, review_source),
                    attribution = COALESCE(:attribution, attribution),
                    review_reason = :reason, review_version = review_version + 1,
                    address_id = :address, merged_into = :target,
                    resolved_resource_id = :resource, status = :status
                WHERE id = :id
            """),
            {
                "title": edit.title, "summary": summary, "board": board,
                "source": edit.source, "attribution": edit.attribution, "reason": reason,
                "address": address, "target": target, "resource": resource,
                "status": status, "id": candidate_id,
            },
        )
        result = _detail(db, candidate_id)
        review._save_audit(
            db, reviewer=reviewer, candidate_id=candidate_id, action="completeCandidate",
            reason=reason,
            before={**_evidence(before), "addressId": parties.pre["address_id"]},
            after={
                **_evidence(result), "addressId": address,
                "resourceId": str(resource) if resource is not None else None,
                "restoredDraftIds": restored,
                "runIds": [str(i["run_id"]) for i in inputs if i["run_id"] is not None],
            },
        )
        receipt.record(db, payload, result.model_dump(exclude_none=True))
        recheck_writer(db, reviewer, request)
        return result

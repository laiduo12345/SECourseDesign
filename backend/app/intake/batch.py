"""An immutable batch request with one committed result reference per item."""

from fastapi import Request
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from ..community.shared import identifier, recheck_writer, writer
from ..drafts.repository import lock_member
from ..errors import Error, Rejected
from ..receipts import Receipt as RequestReceipt
from . import records, review
from .models import BatchDecisionResult, BatchDecisions, Receipt, ReviewItem, ReviewResult


def _decide_item(
    db: Connection, request: Request, reviewer: int, item: ReviewItem
) -> Receipt | Error:
    try:
        # Keep the result record outside this savepoint. Even an error after
        # publication must undo every change belonging to this item.
        with db.begin_nested():
            result = review.decide_candidate(
                db, request=request, candidate_id=identifier(item.candidateId),
                reviewer=reviewer, decision=item.decision, version=item.version,
            )
    except Rejected as exc:
        if exc.status in (401, 403):
            raise
        return exc.error
    except SQLAlchemyError:
        if db.invalidated or not db.in_transaction():
            raise
        return Error(code="UNAVAILABLE", message="本项写入失败，请稍后重试。")
    if result is None:
        # Commit newly discovered evidence before reporting the stale decision.
        return Error(code="STATE_CONFLICT", message="发现新的相似原文，请核对匹配依据再裁定。")
    return result


def _run_item(
    db: Connection, request: Request, batch: RequestReceipt, index: int, item: ReviewItem
) -> Receipt | Error:
    # Serialize only competing replays of this exact batch. Taking the reviewer
    # member lock here would invert the shared reviewer/contributor lock order.
    db.execute(
        text("""
            SELECT 1 FROM request_receipts
            WHERE member_id=:member AND operation=:operation
              AND target_key=:target AND request_key=:key FOR UPDATE
        """),
        vars(batch),
    ).one()
    member = batch.member
    recheck_writer(db, member, request)
    review._require_admin(db, member)
    row = RequestReceipt(member, batch.operation, f"items/{index}", batch.key)
    payload = item.model_dump()
    prior = row.replay(db, payload)
    if prior is None:
        result = _decide_item(db, request, member, item)
        ref = (
            {"receiptId": result.receiptId}
            if isinstance(result, Receipt)
            else {"error": result.model_dump(mode="json", exclude_none=True)}
        )
        row.record(db, payload, ref)
    elif "error" in prior:
        result = Error.model_validate(prior["error"])
    else:
        # A replay must not expose a post that is no longer public.
        result = records.read(db, member, int(prior["receiptId"]))
    review._require_admin(db, member, lock=True)
    recheck_writer(db, member, request)
    return result


def batch_decide(request: Request, decisions: BatchDecisions, key: str) -> BatchDecisionResult:
    engine = request.app.state.engine
    with engine.begin() as db:
        member = writer(db, request, key)
        review._require_admin(db, member)
        lock_member(db, member)
        review._require_admin(db, member, lock=True)
        recheck_writer(db, member, request)
        batch = RequestReceipt(member, "batchDecide", "candidate-decisions", key)
        payload = decisions.model_dump()
        if batch.replay(db, payload) is None:
            batch.record(db, payload, {"count": len(decisions.items)})

    results = []
    for index, item in enumerate(decisions.items):
        with engine.begin() as db:
            result = _run_item(db, request, batch, index, item)
        results.append(ReviewResult(candidateId=item.candidateId, result=result))
    return BatchDecisionResult(items=results)

"""Value votes. The caller owns the transaction, including any feature decision."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NamedTuple

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import Connection, text

from .community.shared import Key, identifier, writer
from .drafts.repository import lock_member
from .errors import Rejected
from .feature_candidates import reconcile_votes
from .http import csrf_header, errors, session_cookie
from .identity.guards import forbidden, require_write_member
from .identity.models import Identifier
from .reading.models import VoteResult
from .receipts import Receipt

router = APIRouter(prefix="/api/v1", dependencies=[Depends(session_cookie)])


class Vote(BaseModel, extra="forbid"):
    direction: Literal["positive", "negative", "withdraw"]


class VoteTotals(NamedTuple):
    positive: int
    negative: int


@dataclass(frozen=True)
class VoteHooks:
    """Inject a fixture clock or reconcile new totals inside the vote transaction."""

    clock: Callable[[], datetime] | None = None
    reconcile: Callable[[Connection, int, VoteTotals], None] | None = None

    def now(self, db: Connection) -> datetime:
        return (
            self.clock() if self.clock else db.scalar(text("SELECT clock_timestamp()"))
        )


# The list, detail and locked writer use the same definition. No separate counter
# can drift after a withdrawal. The only substitutions are fixed SQL expressions.
TOTALS = """
    SELECT count(*) FILTER (WHERE direction='positive') AS positive,
           count(*) FILTER (WHERE direction='negative') AS negative
    FROM vote_submissions
    WHERE post_id={post} AND ended_at IS NULL AND status='effective'
"""


def effective_totals(db: Connection, post: int) -> VoteTotals:
    row = db.execute(text(TOTALS.format(post=":post")), {"post": post}).one()
    return VoteTotals(row.positive, row.negative)


def participation_status(db: Connection, member: int, at: datetime) -> str | None:
    """Return None for muted or banned actors, including nomination rechecks."""
    return db.scalar(
        text("""
            WITH active AS (
                SELECT action FROM account_restrictions
                WHERE member_id=:member AND starts_at <= :at
                  AND (ends_at IS NULL OR ends_at > :at)
            )
            SELECT CASE
                WHEN EXISTS (SELECT FROM active WHERE action IN ('mute','ban')) THEN NULL
                WHEN registered_at > :at - interval '168 hours'
                    OR EXISTS (SELECT FROM active WHERE action='throttle') THEN 'personal'
                ELSE 'effective'
            END FROM members WHERE id=:member
        """),
        {"member": member, "at": at},
    )


def eligibility(db: Connection, member: int, status: str) -> str:
    """Snapshot trust after retiring the old vote, which may be on the author's own post."""
    if status == "personal":
        return "personal"
    trusted = db.scalar(
        text("""
            SELECT EXISTS (
                SELECT FROM posts p JOIN vote_submissions v ON v.post_id=p.id
                WHERE p.author_id=:member AND p.publication_state='public'
                  AND v.direction='positive' AND v.status='effective' AND v.ended_at IS NULL
                GROUP BY p.id HAVING count(*) >= 3
            )
        """),
        {"member": member},
    )
    return "trusted" if trusted else "regular"


def change_vote(
    db: Connection,
    member: int,
    post: int,
    key: str,
    data: Vote,
    *,
    hooks: VoteHooks,
    request: Request,
) -> VoteResult:
    # Follow the community lock order. Recheck the session after any wait and
    # use the same instant for timed restrictions, eligibility and both rows.
    lock_member(db, member)
    visible = db.scalar(
        text(
            "SELECT id FROM posts WHERE id=:post AND publication_state='public' FOR UPDATE"
        ),
        {"post": post},
    )
    if require_write_member(db, request) != member:
        raise forbidden()
    if visible is None:
        raise Rejected(404, "NOT_FOUND", "帖子不存在或不可见。")
    at = hooks.now(db)
    status = participation_status(db, member, at)
    if status is None:
        raise Rejected(403, "FORBIDDEN", "当前不可评价。")
    receipt = Receipt(member, "vote", str(post), key)
    payload = data.model_dump()
    prior = receipt.replay(db, payload)
    if prior is not None:
        return VoteResult.model_validate(prior)

    old = db.execute(
        text("""
            SELECT id, status, direction, accepted_at FROM vote_submissions
            WHERE post_id=:post AND member_id=:member AND ended_at IS NULL
        """),
        {"post": post, "member": member},
    ).one_or_none()
    if old and old.direction == data.direction:
        result = VoteResult(
            submissionId=str(old.id),
            direction=old.direction,
            status=old.status,
            acceptedAt=old.accepted_at,
        )
    else:
        if old:
            db.execute(
                text(
                    "UPDATE vote_submissions SET status='inactive', ended_at=:at WHERE id=:id"
                ),
                {"at": at, "id": old.id},
            )
        if data.direction == "withdraw":
            result = VoteResult(status="inactive" if old else "none")
        else:
            tier = eligibility(db, member, status)
            submission = db.scalar(
                text("""
                    INSERT INTO vote_submissions
                        (post_id, member_id, direction, eligibility, status, accepted_at)
                    VALUES (:post, :member, :direction, :tier, :status, :at) RETURNING id
                """),
                {
                    "post": post,
                    "member": member,
                    "direction": data.direction,
                    "tier": tier,
                    "status": status,
                    "at": at,
                },
            )
            result = VoteResult(
                submissionId=str(submission),
                direction=data.direction,
                status=status,
                acceptedAt=at,
            )

        if result.status == "effective" or (old and old.status == "effective"):
            totals = effective_totals(db, post)
            if hooks.reconcile:
                hooks.reconcile(db, post, totals)
            else:
                reconcile_votes(
                    db,
                    post,
                    totals.positive,
                    totals.negative,
                    at,
                    added_positive=result.status == "effective"
                    and data.direction == "positive",
                    added_negative=result.status == "effective"
                    and data.direction == "negative",
                )

    receipt.record(db, payload, result.model_dump(mode="json", exclude_none=True))
    return result


@router.put(
    "/posts/{postId}/vote",
    operation_id="vote",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def vote(
    postId: Identifier, key: Key, data: Vote, request: Request, response: Response
) -> VoteResult:
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.engine.begin() as db:
        return change_vote(
            db,
            writer(db, request, key),
            identifier(postId),
            key,
            data,
            hooks=request.app.state.vote_hooks,
            request=request,
        )

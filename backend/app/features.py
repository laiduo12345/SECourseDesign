"""UC-11–13. Personal filters, nominations and decisions on a locked post."""

import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, field_validator
from sqlalchemy import Connection, text

from .community.discussion import Cursor, Limit
from .community.shared import Key, identifier, lock_post, recheck_writer, writer
from .curation import effective_totals, eligibility, participation_status
from .delivery import deliver
from .errors import Rejected
from .feature_candidates import THRESHOLD, close_candidate, open_candidate
from .http import csrf_header, errors, session_cookie
from .identity.guards import forbidden, require_member
from .identity.models import Identifier, NonEmpty
from .reading import service as reading
from .reading.models import Absent, Count, PostSummary, Quality
from .reading.routes import no_store
from .receipts import Receipt

router = APIRouter(
    prefix="/api/v1", dependencies=[Depends(session_cookie), Depends(no_store)]
)
WRITE = {
    "responses": errors(401, 403, 404, 409),
    "openapi_extra": {"parameters": [csrf_header]},
}


class Restore(BaseModel, extra="forbid"):
    reason: NonEmpty

    @field_validator("reason")
    @classmethod
    def reason_required(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("invalid reason")
        return value


class FeatureDecision(Restore):
    action: Literal[
        "approve", "return", "restore_featured", "restore_normal", "maintain_downrank"
    ]


class NominationResult(BaseModel, extra="forbid"):
    candidateId: Identifier


class FeatureResult(BaseModel, extra="forbid"):
    decisionId: Identifier
    featureState: Quality


class DecisionResult(BaseModel, extra="forbid"):
    decisionId: Identifier
    action: NonEmpty
    decidedAt: datetime
    reason: NonEmpty | Absent = None


class QueueItem(BaseModel, extra="forbid"):
    post: PostSummary
    basis: NonEmpty
    positiveVotes: Count
    negativeVotes: Count
    decisionHistory: list[DecisionResult]


class FeatureQueuePage(BaseModel, extra="forbid"):
    items: list[QueueItem]
    nextCursor: NonEmpty | Absent = None


def conflict():
    return Rejected(409, "CONFLICT", "精选状态或候选依据已变化，请刷新后核对。")


class Ack(BaseModel, extra="forbid"):
    accepted: bool


def _filter(request: Request, post_id: str, key: str, *, ignore: bool) -> None:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        post = lock_post(db, member, identifier(post_id), request)
        operation = "ignorePost" if ignore else "unignorePost"
        receipt = Receipt(member, operation, post_id, key)
        if receipt.replay(db, {}) is not None:
            return
        params = {"member": member, "post": post.id}
        if ignore:
            db.execute(
                text("""INSERT INTO personal_filters(member_id,post_id)
                        VALUES (:member,:post) ON CONFLICT DO NOTHING"""),
                params,
            )
        else:
            db.execute(
                text(
                    "DELETE FROM personal_filters WHERE member_id=:member AND post_id=:post"
                ),
                params,
            )
        receipt.record(db, {}, {"accepted": True})


@router.put("/me/filters/{postId}", operation_id="ignorePost", **WRITE)
def ignore_post(postId: Identifier, key: Key, request: Request) -> Ack:
    _filter(request, postId, key, ignore=True)
    return Ack(accepted=True)


@router.delete(
    "/me/filters/{postId}", operation_id="unignorePost", status_code=204, **WRITE
)
def unignore_post(postId: Identifier, key: Key, request: Request) -> None:
    _filter(request, postId, key, ignore=False)


def require_admin(db: Connection, member: int, *, lock: bool = False) -> None:
    sql = "SELECT 1 FROM member_roles WHERE member_id=:member AND role_code='admin'"
    if not db.scalar(text(sql + (" FOR SHARE" if lock else "")), {"member": member}):
        raise forbidden()


def nomination_basis(
    db: Connection, member: int, board: int, at: datetime
) -> str | None:
    status = participation_status(db, member, at)
    if status != "effective":
        return None
    roles = set(
        db.scalars(
            text(
                "SELECT role_code FROM member_roles WHERE member_id=:member FOR SHARE"
            ),
            {"member": member},
        )
    )
    if "admin" in roles:
        return "管理员遴选"
    if "moderator" in roles:
        if db.scalar(
            text("""SELECT 1 FROM board_grants WHERE member_id=:member
                    AND board_id=:board FOR SHARE"""),
            {"member": member, "board": board},
        ):
            return "授权版主提名"
        return None
    if eligibility(db, member, status) == "trusted":
        return "高信誉成员提名"
    return None


@router.post("/posts/{postId}/nominations", operation_id="nominate", **WRITE)
def nominate(
    postId: Identifier, data: Restore, key: Key, request: Request
) -> NominationResult:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        post = lock_post(db, member, identifier(postId), request)
        at = request.app.state.vote_hooks.now(db)
        basis = nomination_basis(db, member, post.board_id, at)
        if not basis:
            raise forbidden()
        # Role and board grants can also be locked by another transaction.
        recheck_writer(db, member, request)
        receipt = Receipt(member, "nominate", postId, key)
        payload = data.model_dump()
        if prior := receipt.replay(db, payload):
            return NominationResult.model_validate(prior)
        result = nominate_locked(db, member, post, data.reason, basis, at)
        receipt.record(db, payload, result.model_dump())
        return result


def nominate_locked(db, member, post, reason, basis, at) -> NominationResult:
    """The caller owns the public post lock, authorization and receipt."""
    if (
        post.feature_state not in ("normal", "candidate")
        or effective_totals(db, post.id).negative >= THRESHOLD
    ):
        raise conflict()
    candidate = open_candidate(db, post.id, basis, at)
    db.execute(
        text("""INSERT INTO nominations(candidate_id,member_id,reason,created_at)
                VALUES (:candidate,:member,:reason,:at)
                ON CONFLICT (candidate_id,member_id) DO NOTHING"""),
        {"candidate": candidate, "member": member, "reason": reason, "at": at},
    )
    return NominationResult(candidateId=str(candidate))


@router.get(
    "/feature-candidates",
    operation_id="featureQueue",
    responses=errors(401, 403),
    response_model_exclude_none=True,
)
def feature_queue(
    request: Request,
    state: Literal["candidate", "downranked"] | Absent = None,
    cursor: Cursor = None,
    limit: Limit = 20,
) -> FeatureQueuePage:
    with request.app.state.engine.connect() as db:
        db.execution_options(isolation_level="REPEATABLE READ")
        require_admin(db, require_member(db, request))
        scope = state or "all"
        last = 0
        if cursor:
            prefix, _, value = cursor.partition("/")
            if prefix != scope:
                raise reading.invalid()
            last = identifier(value)
        # Keep all nominations visible to the reviewer, including those added
        # after a post first qualified by votes. None enter the public summary.
        rows = db.execute(
            text(f"""
                WITH page AS (
                    SELECT p.id, c.id AS candidate_id,
                        CASE WHEN p.feature_state='downranked' THEN '低评降权复核'
                             ELSE c.basis END AS basis
                    FROM posts p LEFT JOIN featured_candidates c
                        ON c.post_id=p.id AND c.closed_at IS NULL
                    WHERE p.publication_state='public' AND p.id>:last
                        AND (:scope='all' OR p.feature_state=:scope)
                        AND ((p.feature_state='downranked' AND (
                            SELECT d.action FROM featured_decisions d
                            WHERE d.post_id=p.id ORDER BY d.decided_at DESC,d.id DESC LIMIT 1
                        )='downrank')
                             OR (p.feature_state='candidate' AND c.id IS NOT NULL))
                    ORDER BY p.id LIMIT :size
                )
                SELECT {reading.FIELDS}, left({reading.BODY},180) AS body,
                    concat_ws('；',page.basis,(
                        SELECT string_agg(concat('成员 ',n.member_id,' 提名理由：',n.reason),
                                          '；' ORDER BY n.created_at,n.member_id)
                        FROM nominations n WHERE n.candidate_id=page.candidate_id
                    )) AS basis,
                    (SELECT jsonb_agg(jsonb_build_object(
                        'decisionId',d.id::text,'action',d.action,'decidedAt',d.decided_at,
                        'reason',d.reason) ORDER BY d.decided_at DESC, d.id DESC)
                     FROM featured_decisions d WHERE d.post_id=p.id) AS history
                FROM page JOIN posts p ON p.id=page.id {reading.JOINS}
                ORDER BY p.id
            """),
            {"last": last, "scope": scope, "size": limit + 1},
        ).all()
    return FeatureQueuePage(
        items=[
            QueueItem(
                post=reading.summary(row),
                basis=row.basis,
                positiveVotes=row.positive,
                negativeVotes=row.negative,
                decisionHistory=row.history or [],
            )
            for row in rows[:limit]
        ],
        nextCursor=f"{scope}/{rows[limit - 1].id}" if len(rows) > limit else None,
    )


def review_evidence(db, post, candidate, at, approve):
    totals = effective_totals(db, post.id)
    evidence = {
        "featureState": post.feature_state,
        "candidateId": str(candidate.id),
        "basis": candidate.basis,
        "postVersion": post.post_version,
        "positiveVotes": totals.positive,
        "negativeVotes": totals.negative,
    }
    if approve:
        if totals.negative >= THRESHOLD:
            raise conflict()
        if totals.positive < THRESHOLD:
            # The opening label is historical. A transferred post or withdrawn
            # contribution can invalidate an earlier nomination.
            for member in db.scalars(
                text(
                    "SELECT member_id FROM nominations WHERE candidate_id=:id ORDER BY member_id"
                ),
                {"id": candidate.id},
            ):
                basis = nomination_basis(db, member, post.board_id, at)
                if basis:
                    evidence.update(qualifiedBy=basis, nominatorId=str(member))
                    break
            else:
                raise conflict()
        else:
            evidence.update(qualifiedBy="有效正评达标")
    return evidence


def downrank_evidence(db: Connection, post, restore: bool) -> tuple[dict, int | None]:
    # Only an unresolved downrank on this still-public post may be consumed.
    # Never resurrect a different approval after moderation or a later review.
    latest = db.execute(
        text("""SELECT d.id,d.action,a.id AS approval_id
                FROM featured_decisions d
                LEFT JOIN featured_decisions a ON a.id=d.approval_id AND a.post_id=d.post_id
                  AND a.action='approve' AND a.decided_at <= d.decided_at
                WHERE d.post_id=:post
                ORDER BY d.decided_at DESC, d.id DESC LIMIT 1"""),
        {"post": post.id},
    ).one_or_none()
    if (
        not latest
        or latest.action != "downrank"
        or (restore and not latest.approval_id)
    ):
        raise conflict()
    totals = effective_totals(db, post.id)
    before = {
        "featureState": post.feature_state,
        "postVersion": post.post_version,
        "downrankId": str(latest.id),
        "positiveVotes": totals.positive,
        "negativeVotes": totals.negative,
        "approvalId": str(latest.approval_id) if latest.approval_id else None,
    }
    return before, latest.approval_id if restore else None


@router.post("/posts/{postId}/feature-decisions", operation_id="decideFeature", **WRITE)
def decide_feature(
    postId: Identifier,
    data: FeatureDecision,
    key: Key,
    request: Request,
) -> FeatureResult:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        require_admin(db, member)
        post = lock_post(db, member, identifier(postId), request)
        require_admin(db, member, lock=True)
        recheck_writer(db, member, request)
        at = request.app.state.vote_hooks.now(db)
        receipt = Receipt(member, "decideFeature", postId, key)
        payload = data.model_dump()
        if prior := receipt.replay(db, payload):
            return FeatureResult.model_validate(prior)
        result = decide_locked(db, member, post, data, at, request)
        receipt.record(db, payload, result.model_dump())
        return result


def decide_locked(
    db, member, post, data: FeatureDecision, at, request
) -> FeatureResult:
    """Run an authorized administrator decision in the caller's transaction."""
    payload = data.model_dump()
    approve = data.action == "approve"
    candidate_id = approval_id = None
    if data.action in ("approve", "return"):
        if post.feature_state != "candidate":
            raise conflict()
        candidate = db.execute(
            text(
                "SELECT id,basis FROM featured_candidates WHERE post_id=:id AND closed_at IS NULL"
            ),
            {"id": post.id},
        ).one_or_none()
        if not candidate:
            raise conflict()
        candidate_id = candidate.id
        before = review_evidence(db, post, candidate, at, approve)
        state = "featured" if approve else "normal"
    else:
        if post.feature_state != "downranked":
            raise conflict()
        before, approval_id = downrank_evidence(
            db, post, data.action == "restore_featured"
        )
        state = {
            "restore_featured": "featured",
            "restore_normal": "normal",
            "maintain_downrank": "downranked",
        }[data.action]
    recheck_writer(db, member, request)
    decision = db.scalar(
        text("""INSERT INTO featured_decisions
                (post_id,candidate_id,operator_id,action,reason,decided_at,approval_id)
                VALUES (:post,:candidate,:member,:action,:reason,:at,:approval) RETURNING id"""),
        dict(
            post=post.id,
            candidate=candidate_id,
            member=member,
            at=at,
            approval=approval_id,
            **payload,
        ),
    )
    close_candidate(db, post.id, at)
    db.execute(
        text("UPDATE posts SET feature_state=:state WHERE id=:id"),
        {"state": state, "id": post.id},
    )
    result = FeatureResult(decisionId=str(decision), featureState=state)
    db.execute(
        text("""INSERT INTO audit_logs(operator_id,target_kind,target_key,action,
                   before_data,after_data,reason,occurred_at)
                VALUES (:member,'post',:post,:action,CAST(:before AS jsonb),
                        CAST(:after AS jsonb),:reason,:at)"""),
        dict(
            member=member,
            post=str(post.id),
            at=at,
            before=json.dumps(before),
            after=result.model_dump_json(),
            **payload,
        ),
    )
    if approve:
        recipients = [post.author_id] if post.author_id else []
        deliver(db, "featured", decision, f"post/{post.id}", recipients)
    return result

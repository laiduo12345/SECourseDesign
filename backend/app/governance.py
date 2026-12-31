"""UC-17/18: board-scoped decisions, locked targets and immutable evidence."""

import json
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import text

from . import features
from .community.discussion import Cursor, Limit, one
from .community.shared import Key, identifier, recheck_writer, writer
from .delivery import MODERATION_LABELS, deliver
from .drafts.repository import lock_member
from .errors import Rejected
from .feature_candidates import close_candidate
from .http import csrf_header, errors, session_cookie
from .identity.guards import forbidden, require_member
from .identity.models import Identifier, NonEmpty
from .reading.models import Absent
from .receipts import Receipt


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1", dependencies=[Depends(session_cookie), Depends(no_store)]
)
WRITE = {
    "responses": errors(401, 403, 404, 409),
    "openapi_extra": {"parameters": [csrf_header]},
}
Action = Literal[
    "dismiss", "hide_post", "hide_comment", "withdraw", "delete", "lock", "unpin"
]
State = Literal["accepted", "verifying", "escalated", "closed"]
ADMIN_ONLY = {"withdraw", "delete", "feature"}
VISIBILITY = {
    "hide_post": "hidden",
    "hide_comment": "hidden",
    "withdraw": "withdrawn",
    "delete": "deleted",
    "restore": "public",
}
FLAGS = {
    "pin": ("pinned", True),
    "unpin": ("pinned", False),
    "lock": ("locked", True),
    "unlock": ("locked", False),
}
STEPS = {"verify": "开始核实", "escalate": "移交管理员", "take_over": "管理员接手"}


class Input(BaseModel, extra="forbid"):
    @field_validator("*", check_fields=False)
    @classmethod
    def valid(cls, v):
        if not v.strip() or "\x00" in v:
            raise ValueError("empty or invalid value")
        return v


class Report(Input):
    category: NonEmpty
    description: NonEmpty


class PostReport(Report):
    postId: Identifier


class CommentReport(Report):
    commentId: Identifier


class Reason(Input):
    reason: NonEmpty


class Close(Reason):
    action: Action


class ReportStep(Input):
    action: Literal["verify", "escalate", "take_over"]


class ReportResult(BaseModel, extra="forbid"):
    reportId: Identifier
    status: State
    handlerId: Identifier | Absent = None
    takenOver: bool | Absent = None
    decision: features.DecisionResult | Absent = None
    resolution: NonEmpty | Absent = None


class DirectPost(Reason):
    postId: Identifier
    action: Literal[
        "hide_post",
        "withdraw",
        "delete",
        "lock",
        "unlock",
        "pin",
        "unpin",
        "nominate",
        "feature",
    ]


class HideComment(Reason):
    commentId: Identifier
    action: Literal["hide_comment"]


def missing():
    return Rejected(404, "NOT_FOUND", "目标不存在或不可见。")


def conflict():
    return Rejected(409, "CONFLICT", "状态已改变，请刷新后核对。")


def begin(db, request, key):
    member = writer(db, request, key)
    lock_member(db, member)
    recheck_writer(db, member, request)
    return member


def scope(db, member, *, lock=False):
    suffix = " FOR SHARE" if lock else ""
    roles = set(
        db.scalars(
            text("SELECT role_code FROM member_roles WHERE member_id=:m" + suffix),
            {"m": member},
        )
    )
    if "admin" in roles:
        return None
    if "moderator" not in roles:
        if lock:
            raise forbidden()
        return set()
    return set(
        db.scalars(
            text("SELECT board_id FROM board_grants WHERE member_id=:m" + suffix),
            {"m": member},
        )
    )


def authorize(db, member, board):
    boards = scope(db, member)
    if boards is not None and board not in boards:
        raise forbidden()


def target(data):
    if "postId" in data:
        return identifier(data["postId"]), None
    return None, identifier(data["commentId"])


def locked(db, p, c):
    post = one(
        db,
        """SELECT * FROM posts WHERE id=coalesce(:p,
        (SELECT post_id FROM comments WHERE id=:c)) FOR UPDATE""",
        p=p,
        c=c,
    )
    if not post:
        raise missing()
    comment = (
        one(
            db,
            "SELECT * FROM comments WHERE id=:c AND post_id=:p FOR UPDATE",
            c=c,
            p=post.id,
        )
        if c
        else None
    )
    if c and not comment:
        raise missing()
    return post, comment


def evidence_snapshot(db, post, comment):
    if comment:
        return comment.body[:500]
    # The post lock pins the published revision. The external draft may still
    # contain the submitter's private notes, even after the link is public.
    if post.kind == "external":
        body = db.scalar(
            text("""SELECT summary FROM resource_versions
                    WHERE resource_id=:resource AND revision=:revision"""),
            {"resource": post.resource_id, "revision": post.public_revision},
        )
    else:
        body = post.body_markdown
    return (post.title + "\n" + (body or ""))[:500]


@router.post("/reports", operation_id="report", status_code=201, **WRITE)
def report(request: Request, key: Key, data: PostReport | CommentReport):
    payload = data.model_dump()
    p, c = target(payload)
    with request.app.state.engine.begin() as db:
        m = begin(db, request, key)
        receipt = Receipt(m, "report", "reports", key)
        if prior := receipt.replay(db, payload):
            return prior
        post, comment = locked(db, p, c)
        recheck_writer(db, m, request)
        if post.publication_state != "public" or (comment and comment.hidden):
            raise missing()
        evidence = evidence_snapshot(db, post, comment)
        rid = db.scalar(
            text("""INSERT INTO reports(reporter_id,post_id,comment_id,category,description,evidence)
            VALUES (:m,:p,:c,:cat,:note,:e) RETURNING id"""),
            {
                "m": m,
                "p": p,
                "c": c,
                "cat": data.category,
                "note": data.description,
                "e": evidence,
            },
        )
        deliver(db, "accepted", rid, f"report/{rid}", [m])
        result = {"reportId": str(rid), "status": "accepted"}
        receipt.record(db, payload, result)
        return result


# A transferred case never goes back to accepted. The append-only takeover
# record distinguishes it from an ordinary verification by the same member.
TAKEN_OVER = """r.status='verifying' AND EXISTS (
    SELECT 1 FROM audit_logs a WHERE a.target_kind='report'
    AND a.target_key=CAST(r.id AS text) AND a.action='take_over')"""

REPORTS = f"""SELECT r.*,p.board_id,d.id AS decision_id,d.action,d.reason,d.decided_at,
 ({TAKEN_OVER}) AS taken_over
 FROM reports r LEFT JOIN comments c ON r.comment_id=c.id
 JOIN posts p ON p.id=coalesce(r.post_id,c.post_id)
 LEFT JOIN moderation_decisions d ON d.report_id=r.id AND d.kind='close' """


def decision(i, action, when, reason):
    return {
        "decisionId": str(i),
        "action": action,
        "decidedAt": when.isoformat(),
        "reason": reason,
    }


def summary(row, staff):
    value = {"reportId": str(row.id), "status": row.status}
    if staff and row.handler_id:
        value["handlerId"] = str(row.handler_id)
        if row.taken_over:
            value["takenOver"] = True
    if row.decision_id:
        value["resolution"] = MODERATION_LABELS.get(row.action, "已处理")
        if staff:
            value["decision"] = decision(
                row.decision_id, row.action, row.decided_at, row.reason
            )
    return value


@router.get(
    "/reports/{reportId}", operation_id="reportStatus", responses=errors(401, 403, 404)
)
def status(request: Request, reportId: Identifier):
    with request.app.state.engine.begin() as db:
        m = require_member(db, request)
        row = one(db, REPORTS + " WHERE r.id=:id", id=identifier(reportId))
        if not row:
            raise missing()
        if m != row.reporter_id:
            authorize(db, m, row.board_id)
        return summary(row, m != row.reporter_id)


@router.get("/reports", operation_id="reports", responses=errors(401, 403))
def reports(
    request: Request,
    boardId: Identifier | None = None,
    status: State | None = None,
    closed: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = 20,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
):
    with request.app.state.engine.connect() as db:
        # Keep scope, counts and rows consistent if another moderator acts mid-read.
        db.execution_options(isolation_level="REPEATABLE READ")
        boards = scope(db, require_member(db, request))
        filters = ["true"]
        params = {"n": limit + 1}
        if boards is not None:
            if not boards or (boardId and identifier(boardId) not in boards):
                raise forbidden()
            filters.append("p.board_id=ANY(:boards)")
            params["boards"] = list(boards)
        for cond, name, value in [
            ("p.board_id=:board", "board", boardId and identifier(boardId)),
            ("r.status=:status", "status", status),
            ("r.created_at>=:start", "start", start),
            ("r.created_at<:end", "end", to),
        ]:
            if value is not None:
                filters.append(cond)
                params[name] = value
        counts = db.execute(
            text(
                """SELECT count(*) FILTER (WHERE r.status!='closed') AS pending,
                count(*) FILTER (WHERE r.status='closed') AS closed
                FROM reports r LEFT JOIN comments c ON r.comment_id=c.id
                JOIN posts p ON p.id=coalesce(r.post_id,c.post_id) WHERE """
                + " AND ".join(filters)
            ),
            params,
        ).one()
        if closed is not None:
            filters.append("(r.status='closed')=:closed")
            params["closed"] = closed
        if cursor:
            filters.append(
                "(r.priority,r.id)<(SELECT priority,id FROM reports WHERE id=:cursor)"
            )
            params["cursor"] = identifier(cursor)
        rows = (
            db.execute(
                text(
                    REPORTS
                    + " WHERE "
                    + " AND ".join(filters)
                    + " ORDER BY r.priority DESC,r.id DESC LIMIT :n"
                ),
                params,
            )
            .mappings()
            .all()
        )
        items = []
        for r in rows[:limit]:
            obj = (
                {"postId": str(r.post_id)}
                if r.post_id
                else {"commentId": str(r.comment_id)}
            )
            items.append(
                {
                    "report": summary(r, True),
                    "target": dict(obj, category=r.category, description=r.description),
                    "evidence": r.evidence,
                    "priority": r.priority,
                }
            )
        result = {
            "items": items,
            "pendingCount": counts.pending,
            "closedCount": counts.closed,
        }
        if len(rows) > limit:
            result["nextCursor"] = str(rows[limit - 1].id)
        return result


def lock_case(db, report_id):
    case = one(db, "SELECT * FROM reports WHERE id=:id FOR UPDATE", id=report_id)
    if not case:
        raise missing()
    return case


def audit_change(db, member, kind, target, action, reason, before, after):
    db.execute(
        text("""INSERT INTO audit_logs
            (operator_id,target_kind,target_key,action,before_data,after_data,reason)
            VALUES (:m,:kind,:target,:action,CAST(:before AS jsonb),CAST(:after AS jsonb),:reason)"""),
        {
            "m": member,
            "kind": kind,
            "target": str(target),
            "action": action,
            "reason": reason,
            "before": json.dumps(before),
            "after": json.dumps(after),
        },
    )


def check_handler(report, member):
    if report.status not in ("accepted", "verifying"):
        raise conflict()
    if (report.status == "verifying") != (report.handler_id is not None):
        raise conflict()
    if report.handler_id is not None and report.handler_id != member:
        raise forbidden()


@router.put(
    "/reports/{reportId}/handling",
    operation_id="handle",
    response_model=ReportResult,
    response_model_exclude_none=True,
    **WRITE,
)
def handle(request: Request, key: Key, reportId: Identifier, data: ReportStep):
    with request.app.state.engine.begin() as db:
        member = begin(db, request, key)
        case = lock_case(db, identifier(reportId))
        post, _ = locked(db, case.post_id, case.comment_id)
        boards = scope(db, member, lock=True)
        recheck_writer(db, member, request)
        # Out-of-scope moderators may forward a known case, never read its
        # evidence or take it away from another handler.
        action = data.action
        if action == "escalate":
            if boards is None:
                raise forbidden()
        elif boards is not None and (
            action == "take_over" or post.board_id not in boards
        ):
            raise forbidden()

        receipt = Receipt(member, "handle", reportId, key)
        payload = data.model_dump()
        if replay := receipt.replay(db, payload):
            return replay
        if action == "escalate":
            check_handler(case, member)
            state, handler = "escalated", None
        else:
            expected = "escalated" if action == "take_over" else "accepted"
            if case.status != expected or case.handler_id is not None:
                raise conflict()
            state, handler = "verifying", member

        db.execute(
            text("UPDATE reports SET status=:status,handler_id=:handler WHERE id=:id"),
            {"status": state, "handler": handler, "id": case.id},
        )
        result = {"reportId": reportId, "status": state}
        if handler:
            result["handlerId"] = str(handler)
        if action == "take_over":
            result["takenOver"] = True
        before = {
            "status": case.status,
            "boardId": str(post.board_id),
            "handlerId": str(case.handler_id) if case.handler_id else None,
        }
        audit_change(
            db,
            member,
            "report",
            case.id,
            action,
            STEPS[action],
            before,
            {"status": state, "handlerId": str(handler) if handler else None},
        )
        receipt.record(db, payload, result)
        return result


def active_hide(db, p, c):
    # Independent closures can confirm the same removal. Resolve them to
    # the first decision in the current period, never an earlier period.
    return db.scalar(
        text("""SELECT min(id) FROM moderation_decisions
                WHERE (post_id=:p OR comment_id=:c)
                  AND action IN ('hide_post','hide_comment','withdraw')
                  AND id > (SELECT coalesce(max(id),0) FROM moderation_decisions
                            WHERE (post_id=:p OR comment_id=:c) AND action='restore')"""),
        {"p": p, "c": c},
    )


def target_state(post, comment):
    if comment:
        return {"state": "hidden" if comment.hidden else "public"}
    return {
        "state": post.publication_state,
        "locked": post.locked,
        "pinned": post.pinned,
        "featureState": post.feature_state,
        "postVersion": post.post_version,
    }


def change_target(db, post, comment, action, *, report, prior):
    """Return the effective removal ID for a restoration or another case in the same period."""
    if action == "dismiss":
        return None
    if not prior and (action == "hide_comment") != bool(comment):
        raise Rejected(422, "INVALID_INPUT", "处置与举报对象不匹配。")
    if comment and post.publication_state != "public":
        raise conflict()
    state = target_state(post, comment)["state"]
    p, c = (None, comment.id) if comment else (post.id, None)
    effective = None
    if prior:
        if (
            prior.action not in ("hide_post", "hide_comment", "withdraw")
            or state != VISIBILITY[prior.action]
        ):
            raise conflict()
        effective = active_hide(db, p, c)
        if effective is None or prior.id < effective:
            raise conflict()
    elif (
        report
        and action in ("hide_post", "hide_comment", "withdraw")
        and state == VISIBILITY[action]
    ):
        effective = active_hide(db, p, c)
        if not effective:
            raise conflict()
        return effective
    elif state != "public" and not (
        action == "delete" and state in ("hidden", "withdrawn")
    ):
        raise conflict()

    if action in FLAGS:
        column, value = FLAGS[action]
        if post[column] == value:
            raise conflict()
        db.execute(
            text(
                f"UPDATE posts SET {column}=:value,post_version=post_version+1 WHERE id=:id"
            ),
            {"value": value, "id": post.id},
        )
    elif comment:
        db.execute(
            text("UPDATE comments SET hidden=:hidden WHERE id=:id"),
            {"hidden": not bool(prior), "id": comment.id},
        )
    elif action in VISIBILITY:
        close_candidate(db, post.id)
        db.execute(
            text("""UPDATE posts SET publication_state=:state,pinned=false,
                        feature_state='normal',post_version=post_version+1 WHERE id=:id"""),
            {"state": VISIBILITY[action], "id": post.id},
        )
    return effective


def curate(db, request, member, post, data):
    """Direct moderation and the curation endpoints share one approval history."""
    at = request.app.state.vote_hooks.now(db)
    if data.action == "nominate" or post.feature_state == "normal":
        basis = features.nomination_basis(db, member, post.board_id, at)
        recheck_writer(db, member, request)
        if not basis:
            raise forbidden()
        candidate = features.nominate_locked(db, member, post, data.reason, basis, at)
        if data.action == "nominate":
            return {"candidateId": candidate.candidateId}
        post = one(db, "SELECT * FROM posts WHERE id=:id", id=post.id)
    result = features.decide_locked(
        db,
        member,
        post,
        features.FeatureDecision(action="approve", reason=data.reason),
        at,
        request,
    )
    return {"approvalId": result.decisionId}


def decide(request, key, data, op, ref=None):
    payload = data.model_dump()
    with request.app.state.engine.begin() as db:
        m = begin(db, request, key)
        report = prior = None
        if op == "closeReport":
            report = lock_case(db, ref)
            p, c = report.post_id, report.comment_id
        elif op == "restore":
            prior = one(db, "SELECT * FROM moderation_decisions WHERE id=:id", id=ref)
            if not prior:
                raise missing()
            p, c = prior.post_id, prior.comment_id
        else:
            p, c = target(payload)
        post, comment = locked(db, p, c)
        boards = scope(db, m, lock=True)
        recheck_writer(db, m, request)
        action = "restore" if prior else data.action
        if boards is not None and (
            post.board_id not in boards
            or action in ADMIN_ONLY
            or (prior and prior.action == "withdraw")
        ):
            raise forbidden()
        receipt = Receipt(m, op, str(ref or "direct"), key)
        if replay := receipt.replay(db, payload):
            return replay
        if report:
            # The original one-step close can claim an unassigned accepted case.
            # Once explicitly claimed, only its handler can finish the review.
            check_handler(report, m)
            # Read the takeover after locking the case, even if the caller
            # still has a local moderator grant after losing the admin role.
            if (
                boards is not None
                and report.handler_id
                and db.scalar(
                    text(f"SELECT {TAKEN_OVER} FROM reports r WHERE r.id=:id"),
                    {"id": ref},
                )
            ):
                raise forbidden()
        before = target_state(post, comment)
        effective = change_target(db, post, comment, action, report=report, prior=prior)
        links = {}
        if action in ("nominate", "feature"):
            links = curate(db, request, m, post, data)
        row = one(
            db,
            """INSERT INTO moderation_decisions
            (report_id,prior_id,operator_id,post_id,comment_id,kind,action,reason)
            VALUES (:r,:prior,:m,:p,:c,:kind,:a,:reason) RETURNING id,decided_at""",
            r=ref if report else None,
            prior=effective if prior else None,
            m=m,
            p=p,
            c=c,
            kind="close" if report else op,
            a=action,
            reason=data.reason,
        )
        if effective:
            links["effectiveDecisionId"] = str(effective)
        if report:
            db.execute(
                text("UPDATE reports SET status='closed',handler_id=:m WHERE id=:id"),
                {"m": m, "id": ref},
            )
            before.update(
                reportStatus=report.status,
                handlerId=str(report.handler_id) if report.handler_id else None,
            )
            links.update(reportId=str(ref), reportStatus="closed", handlerId=str(m))

        after = target_state(*locked(db, p, c))
        after.update(decisionId=str(row.id), **links)
        audit_change(
            db,
            m,
            "comment" if c else "post",
            c or p,
            action,
            data.reason,
            before,
            after,
        )
        author = comment.author_id if c else post.author_id
        if report:
            recipients = {report.reporter_id}
            if author and action != "dismiss":
                recipients.add(author)
            deliver(db, "closed", ref, f"report/{ref}", recipients)
        elif author and action not in ("nominate", "feature"):
            deliver(
                db,
                "restore" if prior else "moderated",
                row.id,
                f"post/{post.id}",
                [author],
            )
        result = decision(row.id, action, row.decided_at, data.reason)
        receipt.record(db, payload, result)
        return result


@router.post("/reports/{reportId}/closure", operation_id="closeReport", **WRITE)
def close(request: Request, key: Key, reportId: Identifier, data: Close):
    return decide(request, key, data, "closeReport", identifier(reportId))


@router.post("/moderation-decisions", operation_id="direct", **WRITE)
def direct(request: Request, key: Key, data: DirectPost | HideComment):
    return decide(request, key, data, "direct")


@router.post(
    "/moderation-decisions/{decisionId}/restoration", operation_id="restore", **WRITE
)
def restore(request: Request, key: Key, decisionId: Identifier, data: Reason):
    return decide(request, key, data, "restore", identifier(decisionId))


@router.get("/audit", operation_id="audit", responses=errors(401, 403))
def audit(
    request: Request,
    targetKey: NonEmpty | None = None,
    taskKey: NonEmpty | None = None,
    operatorId: Identifier | None = None,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    cursor: Cursor = None,
    limit: Limit = 20,
):
    with request.app.state.engine.begin() as db:
        if scope(db, require_member(db, request)) is not None:
            raise forbidden()
        filters = ["true"]
        params = {"n": limit + 1}
        for cond, name, value in [
            ("concat(target_kind,'/',target_key)=:target", "target", targetKey),
            ("task_key=:task", "task", taskKey),
            (
                "operator_id=:operator",
                "operator",
                operatorId and identifier(operatorId),
            ),
            ("occurred_at>=:start", "start", start),
            ("occurred_at<:end", "end", to),
            ("id<:cursor", "cursor", cursor and identifier(cursor)),
        ]:
            if value is not None:
                filters.append(cond)
                params[name] = value
        rows = (
            db.execute(
                text(
                    """SELECT id::text AS "auditId",
            concat(target_kind,'/',target_key) AS "targetKey",operator_id::text AS "operatorId",
            task_key AS "taskKey",action,reason,before_data AS "before",after_data AS "after",
            occurred_at AS "occurredAt" FROM audit_logs WHERE """
                    + " AND ".join(filters)
                    + " ORDER BY id DESC LIMIT :n"
                ),
                params,
            )
            .mappings()
            .all()
        )
        result = {
            "items": [
                {k: v for k, v in row.items() if v is not None} for row in rows[:limit]
            ]
        }
        if len(rows) > limit:
            result["nextCursor"] = rows[limit - 1]["auditId"]
        return result

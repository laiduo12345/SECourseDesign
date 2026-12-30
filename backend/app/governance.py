"""UC-17/18: board-scoped decisions, locked targets and immutable evidence."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import text

from .community.discussion import Cursor, Limit, one
from .community.shared import Key, identifier, writer, recheck_writer
from .delivery import deliver
from .drafts.repository import lock_member
from .errors import Rejected
from .feature_candidates import close_candidate
from .http import csrf_header, errors, session_cookie
from .identity.guards import forbidden, require_member
from .identity.models import Identifier, NonEmpty
from .receipts import Receipt


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1", dependencies=[Depends(session_cookie), Depends(no_store)]
)
WRITE = dict(
    responses=errors(401, 403, 404, 409), openapi_extra={"parameters": [csrf_header]}
)
Action = Literal["dismiss", "hide_post", "hide_comment"]
State = Literal["accepted", "verifying", "escalated", "closed"]
LABELS = {
    "dismiss": "举报不成立",
    "hide_post": "帖子已隐藏",
    "hide_comment": "回复已隐藏",
}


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


class HidePost(Reason):
    postId: Identifier
    action: Literal["hide_post"]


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


def scope(db, member):
    roles = set(
        db.scalars(
            text("SELECT role_code FROM member_roles WHERE member_id=:m"), {"m": member}
        )
    )
    if "admin" in roles:
        return None
    if "moderator" not in roles:
        return set()
    return set(
        db.scalars(
            text("SELECT board_id FROM board_grants WHERE member_id=:m"), {"m": member}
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
            dict(resource=post.resource_id, revision=post.public_revision),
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
            dict(
                m=m,
                p=p,
                c=c,
                cat=data.category,
                note=data.description,
                e=evidence,
            ),
        )
        deliver(db, "accepted", rid, f"report/{rid}", [m])
        result = dict(reportId=str(rid), status="accepted")
        receipt.record(db, payload, result)
        return result


REPORTS = """SELECT r.*,p.board_id,d.id AS decision_id,d.action,d.reason,d.decided_at
 FROM reports r LEFT JOIN comments c ON r.comment_id=c.id
 JOIN posts p ON p.id=coalesce(r.post_id,c.post_id)
 LEFT JOIN moderation_decisions d ON d.report_id=r.id AND d.kind='close' """


def decision(i, action, when, reason):
    return dict(
        decisionId=str(i), action=action, decidedAt=when.isoformat(), reason=reason
    )


def summary(row, staff):
    value = dict(reportId=str(row.id), status=row.status)
    if row.decision_id:
        value["resolution"] = LABELS.get(row.action, "已处理")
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
    start: datetime | None = Query(None, alias="from"),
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
                dict(
                    report=summary(r, True),
                    target=dict(obj, category=r.category, description=r.description),
                    evidence=r.evidence,
                    priority=r.priority,
                )
            )
        result = {"items": items, "pendingCount": counts.pending, "closedCount": counts.closed}
        if len(rows) > limit:
            result["nextCursor"] = str(rows[limit - 1].id)
        return result


def active_hide(db, p, c):
    # Multiple reports may have been upheld during one continuous hide.
    # The first hide after the last restoration is the effective decision.
    return db.scalar(
        text("""SELECT min(id) FROM moderation_decisions
                WHERE (post_id=:p OR comment_id=:c)
                  AND action IN ('hide_post','hide_comment')
                  AND id > (SELECT coalesce(max(id),0) FROM moderation_decisions
                            WHERE (post_id=:p OR comment_id=:c) AND action='restore')"""),
        dict(p=p, c=c),
    )


def decide(request, key, data, op, ref=None):
    payload = data.model_dump()
    with request.app.state.engine.begin() as db:
        m = begin(db, request, key)
        report = prior = None
        if op == "closeReport":
            report = one(db, "SELECT * FROM reports WHERE id=:id FOR UPDATE", id=ref)
            if not report:
                raise missing()
            p, c = report.post_id, report.comment_id
        elif op == "restore":
            prior = one(
                db,
                """SELECT * FROM moderation_decisions
                WHERE id=:id AND action IN ('hide_post','hide_comment')""",
                id=ref,
            )
            if not prior:
                raise missing()
            p, c = prior.post_id, prior.comment_id
        else:
            p, c = target(payload)
        post, comment = locked(db, p, c)
        recheck_writer(db, m, request)
        authorize(db, m, post.board_id)
        receipt = Receipt(m, op, str(ref or "direct"), key)
        if replay := receipt.replay(db, payload):
            return replay
        if report and report.status == "closed":
            raise conflict()
        action = "restore" if prior else data.action
        if action not in ("restore", "dismiss") and (action == "hide_comment") != bool(
            c
        ):
            raise Rejected(422, "INVALID_INPUT", "处置与举报对象不匹配。")
        before = (
            ("hidden" if comment.hidden else "public") if c else post.publication_state
        )
        effective = None
        if prior:
            effective = active_hide(db, p, c)
            if before != "hidden" or effective is None or ref < effective:
                raise conflict()
        elif report and action != "dismiss" and before == "hidden":
            # Close this separate case without applying a second visibility
            # change or invalidating the decision that actually hid the target.
            effective = active_hide(db, p, c)
            if effective is None:
                raise conflict()
        elif action != "dismiss" and (
            before != "public" or post.publication_state != "public"
        ):
            raise conflict()
        after = before
        if prior or (action != "dismiss" and effective is None):
            after = "public" if prior else "hidden"
            if c:
                db.execute(
                    text("UPDATE comments SET hidden=:hidden WHERE id=:id"),
                    dict(hidden=not bool(prior), id=c),
                )
            else:
                close_candidate(db, p)
                db.execute(
                    text(
                        "UPDATE posts SET publication_state=:state, pinned=false, feature_state='normal', post_version=post_version+1 WHERE id=:id"
                    ),
                    dict(state=after, id=p),
                )
        row = one(
            db,
            """INSERT INTO moderation_decisions
            (report_id,prior_id,operator_id,post_id,comment_id,kind,action,reason)
            VALUES (:r,:prior,:m,:p,:c,:kind,:a,:reason) RETURNING id,decided_at""",
            r=ref if report else None,
            prior=ref if prior else None,
            m=m,
            p=p,
            c=c,
            kind="close" if report else op,
            a=action,
            reason=data.reason,
        )
        db.execute(
            text("""INSERT INTO audit_logs
            (operator_id,target_kind,target_key,action,before_data,after_data,reason)
            VALUES (:m,:kind,:target,:a,jsonb_build_object('state',CAST(:before AS text)),
              jsonb_strip_nulls(jsonb_build_object('state',CAST(:after AS text),
                'decisionId',CAST(:id AS text),'effectiveDecisionId',CAST(:effective AS text))),:reason)"""),
            dict(
                m=m,
                kind="comment" if c else "post",
                target=str(c or p),
                a=action,
                before=before,
                after=after,
                id=str(row.id),
                effective=str(effective) if effective is not None else None,
                reason=data.reason,
            ),
        )
        author = comment.author_id if c else post.author_id
        if report:
            db.execute(
                text("UPDATE reports SET status='closed',handler_id=:m WHERE id=:id"),
                dict(m=m, id=ref),
            )
            recipients = {report.reporter_id}
            if author and action != "dismiss":
                recipients.add(author)
            deliver(db, "closed", ref, f"report/{ref}", recipients)
        elif prior and author:
            deliver(db, "restore", row.id, f"post/{post.id}", [author])
        result = decision(row.id, action, row.decided_at, data.reason)
        receipt.record(db, payload, result)
        return result


@router.post("/reports/{reportId}/closure", operation_id="closeReport", **WRITE)
def close(request: Request, key: Key, reportId: Identifier, data: Close):
    return decide(request, key, data, "closeReport", identifier(reportId))


@router.post("/moderation-decisions", operation_id="direct", **WRITE)
def direct(request: Request, key: Key, data: HidePost | HideComment):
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
    start: datetime | None = Query(None, alias="from"),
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
        result = dict(
            items=[
                {k: v for k, v in row.items() if v is not None} for row in rows[:limit]
            ]
        )
        if len(rows) > limit:
            result["nextCursor"] = rows[limit - 1]["auditId"]
        return result

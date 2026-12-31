"""Deliver in the originating transaction. Replays must never reset read state."""

from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from .community.discussion import Cursor, Limit
from .community.shared import Key, recheck_writer, writer
from .delivery import MODERATION_LABELS
from .drafts.repository import lock_member
from .errors import Rejected
from .http import csrf_header, errors, session_cookie
from .identity.guards import require_member
from .identity.models import NonEmpty
from .receipts import Receipt


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1", dependencies=[Depends(session_cookie), Depends(no_store)]
)
MESSAGES = {
    "reply": "你收到了一条新回复。",
    "adoption": "你的答案已被采纳。",
    "featured": "你的帖子已入选精选。",
    "closed": "举报已结案。",
    "restore": "你的内容已恢复。",
}


def unread(db, member):
    return db.scalar(
        text("""SELECT count(*) FROM inbox_items
        WHERE member_id=:m AND read_at IS NULL AND archived_at IS NULL"""),
        {"m": member},
    )


@router.get("/inbox", operation_id="inbox", responses=errors(401, 403))
def inbox(
    request: Request,
    archived: bool = False,
    unreadOnly: bool = False,
    cursor: Cursor = None,
    limit: Limit = 20,
):
    with request.app.state.engine.connect() as db:
        # The rows, tab total and unread badge must describe the same snapshot.
        db.execution_options(isolation_level="REPEATABLE READ")
        member = require_member(db, request)
        params = {
            "m": member,
            "archived": archived,
            "only": unreadOnly,
            "cursor": cursor,
            "n": limit + 1,
        }
        rows = (
            db.execute(
                text("""WITH page AS (SELECT i.event_key AS "eventKey", e.kind,
            d.action, CASE WHEN e.kind!='closed' OR r.reporter_id=:m
                THEN e.object_key END AS "objectKey", i.delivered_at AS "deliveredAt",
            i.read_at IS NOT NULL AS read, i.archived_at IS NOT NULL AS archived
            FROM inbox_items i JOIN notification_events e USING(event_key)
            LEFT JOIN moderation_decisions d ON
                (d.kind='close' AND e.kind='closed' AND e.event_key=concat('closed/',d.report_id))
                OR (d.kind='direct' AND e.kind='moderated' AND e.event_key=concat('moderated/',d.id))
            LEFT JOIN reports r ON r.id=d.report_id
            WHERE i.member_id=:m AND (i.archived_at IS NOT NULL)=:archived
            AND (NOT :only OR i.read_at IS NULL)
            AND (CAST(:cursor AS text) IS NULL OR (i.delivered_at,i.event_key) <
                (SELECT delivered_at,event_key FROM inbox_items
                 WHERE member_id=:m AND event_key=:cursor))
            ORDER BY i.delivered_at DESC,i.event_key DESC LIMIT :n),
            parsed AS (
              SELECT "eventKey", CAST(CASE
                WHEN kind='adoption' THEN substring("objectKey" FROM '^([1-9][0-9]{0,18})$')
                WHEN kind IN ('reply','restore','featured','moderated') THEN substring("objectKey" FROM '^post/([1-9][0-9]{0,18})$')
              END AS numeric) AS ref FROM page
            ), targets AS (
              SELECT "eventKey", CASE WHEN ref<=9223372036854775807 THEN CAST(ref AS bigint) END AS id
              FROM parsed
            )
            SELECT page.*, p.id AS pid, p.title FROM page JOIN targets t USING ("eventKey")
            LEFT JOIN adoptions a ON page.kind='adoption' AND a.id=t.id
            LEFT JOIN posts p ON p.publication_state='public' AND p.id=
                CASE WHEN page.kind='adoption' THEN a.question_id ELSE t.id END
            ORDER BY page."deliveredAt" DESC,page."eventKey" DESC"""),
                params,
            )
            .mappings()
            .all()
        )
        items = []
        for row in rows[:limit]:
            msg = MESSAGES.get(row.kind, "你有新的社区消息。")
            if row.kind == "accepted":
                msg = f"案件 #{row.objectKey.split('/')[-1]} 已受理。"
            elif row.kind == "closed":
                label = (
                    f"案件 #{row.objectKey.split('/')[-1]}"
                    if row.objectKey
                    else "相关举报"
                )
                msg = label + "已结案，" + MODERATION_LABELS.get(row.action, "已处理")
            elif row.kind == "moderated":
                msg = MODERATION_LABELS.get(row.action, "内容已处理") + "。"
            item = dict(row, message=msg)
            item.pop("action")
            item.pop("pid")
            item.pop("title")
            if not row.objectKey:
                item.pop("objectKey")
            if row.pid:
                item.update(postId=str(row.pid), postTitle=row.title)
            items.append(item)
        counts = db.execute(
            text("""SELECT count(*) FILTER (WHERE (archived_at IS NOT NULL)=:archived
                AND (NOT :only OR read_at IS NULL)) AS total,
                count(*) FILTER (WHERE archived_at IS NULL AND read_at IS NULL) AS unread
                FROM inbox_items WHERE member_id=:m"""),
            params,
        ).one()
        result = {"items": items, "unread": counts.unread, "total": counts.total}
        if len(rows) > limit:
            result["nextCursor"] = items[-1]["eventKey"]
        return result


class Single(BaseModel, extra="forbid"):
    eventKey: NonEmpty
    action: Literal["read", "archive", "unarchive"]


class All(BaseModel, extra="forbid"):
    action: Literal["read_all"]


@router.post(
    "/inbox/actions",
    operation_id="noticeAction",
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def mark(request: Request, key: Key, data: Single | All):
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        lock_member(db, member)
        recheck_writer(db, member, request)
        receipt = Receipt(member, "noticeAction", "inbox", key)
        payload = data.model_dump()
        prior = receipt.replay(db, payload)
        if prior is not None:
            return prior
        if isinstance(data, All):
            db.execute(
                text("""UPDATE inbox_items SET read_at=clock_timestamp()
                WHERE member_id=:m AND read_at IS NULL AND archived_at IS NULL"""),
                {"m": member},
            )
        else:
            change = {
                "read": "read_at=coalesce(read_at,clock_timestamp())",
                "archive": "archived_at=coalesce(archived_at,clock_timestamp())",
                "unarchive": "archived_at=NULL",
            }[data.action]
            if not db.execute(
                text(f"""UPDATE inbox_items SET {change}
                WHERE member_id=:m AND event_key=:key"""),
                {"m": member, "key": data.eventKey},
            ).rowcount:
                raise Rejected(404, "NOT_FOUND", "消息不存在。")
        result = {"unread": unread(db, member)}
        receipt.record(db, payload, result)
        return result

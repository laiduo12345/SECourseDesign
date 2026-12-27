"""Deliver in the originating transaction. Replays must never reset read state."""

from typing import Literal
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from .community.discussion import Cursor, Limit
from .community.shared import Key, writer, recheck_writer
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
    request: Request, archived: bool = False, cursor: Cursor = None, limit: Limit = 20
):
    with request.app.state.engine.begin() as db:
        member = require_member(db, request)
        rows = (
            db.execute(
                text("""SELECT i.event_key AS "eventKey", e.kind,
            d.action, e.object_key AS "objectKey", i.delivered_at AS "deliveredAt",
            i.read_at IS NOT NULL AS read, i.archived_at IS NOT NULL AS archived
            FROM inbox_items i JOIN notification_events e USING(event_key)
            LEFT JOIN moderation_decisions d ON d.kind='close' AND e.kind='closed' AND e.event_key=concat('closed/',d.report_id)
            WHERE i.member_id=:m AND (i.archived_at IS NOT NULL)=:archived
            AND (CAST(:cursor AS text) IS NULL OR (i.delivered_at,i.event_key) <
                (SELECT delivered_at,event_key FROM inbox_items
                 WHERE member_id=:m AND event_key=:cursor))
            ORDER BY i.delivered_at DESC,i.event_key DESC LIMIT :n"""),
                dict(m=member, archived=archived, cursor=cursor, n=limit + 1),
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
                msg = f"案件 #{row.objectKey.split('/')[-1]} 已结案：" + {
                    "dismiss": "举报不成立",
                    "hide_comment": "回复已隐藏",
                    "hide_post": "帖子已隐藏",
                }.get(row.action, "已处理")
            item = dict(row, message=msg)
            item.pop("action")
            items.append(item)
        result = dict(items=items, unread=unread(db, member))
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
                dict(m=member, key=data.eventKey),
            ).rowcount:
                raise Rejected(404, "NOT_FOUND", "消息不存在。")
        result = {"unread": unread(db, member)}
        receipt.record(db, payload, result)
        return result

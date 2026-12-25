"""I1 community routes. Inject a transaction factory and the #62 write guard."""
from hashlib import sha256
import json
from typing import Annotated

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


class Rejected(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def error_response(request, exc):
    return JSONResponse({"code": f"COMMUNITY_{exc.status}", "message": exc.message},
                        status_code=exc.status)


def one(db, sql, **params):
    return db.execute(text(sql), params).mappings().one_or_none()


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def lock_member(db, member):
    if not one(db, "SELECT id FROM members WHERE id=:m FOR UPDATE", m=member):
        raise Rejected(401, "请登录")
    if one(db, """SELECT 1 FROM account_restrictions WHERE member_id=:m
               AND action IN ('mute','ban') AND starts_at<=now()
               AND (ends_at IS NULL OR ends_at>now()) LIMIT 1""", m=member):
        raise Rejected(403, "账号受限")


def receipt(db, member, op, target, key, payload):
    previous = one(db, """SELECT payload_hash, result_ref FROM request_receipts
        WHERE member_id=:m AND operation=:op AND target_key=:t AND request_key=:k""",
        m=member, op=op, t=str(target), k=key)
    if previous:
        if previous.payload_hash != digest(payload):
            raise Rejected(409, "请求键已用于其他内容")
        return json.loads(previous.result_ref)


def record(db, member, op, target, key, payload, result, kind, body):
    db.execute(text("""INSERT INTO publication_actions(member_id,action_key,kind,body_hash)
        VALUES (:m,:a,:kind,:hash)"""),
        dict(m=member, a=f"{op}/{target}/{key}", kind=kind, hash=digest(body)))
    db.execute(text("""INSERT INTO request_receipts
        (member_id,operation,target_key,request_key,payload_hash,result_ref)
        VALUES (:m,:op,:t,:k,:hash,:result)"""),
        dict(m=member, op=op, t=str(target), k=key, hash=digest(payload),
             result=json.dumps(result)))


def publish(db, member, draft, key, *, external=None):
    """Caller owns transaction. Trusted intake may supply (resource_id, revision)."""
    lock_member(db, member)
    post = one(db, "SELECT * FROM posts WHERE id=:id FOR UPDATE", id=draft)
    if not post or post.author_id != member:
        raise Rejected(404, "稿件不可用")
    if (post.kind == "external") != (external is not None):
        raise Rejected(422, "稿件类型与发布入口不匹配")
    prior = receipt(db, member, "publish", draft, key, external)
    if prior and post.publication_state == "public":
        return prior
    allowed = ("draft", "pending") if external else ("draft",)
    if post.publication_state not in allowed:
        raise Rejected(409, "当前状态无法发布")
    if not (post.title or "").strip() or not post.board_id or (
        not external and not (post.body_markdown or "").strip()
    ):
        raise Rejected(422, "请补全标题、板块和正文")
    resource, revision = external or (None, None)
    db.execute(text("""UPDATE posts SET publication_state='public',
        published_at=now(), updated_at=now(), resource_id=:resource,
        public_revision=:revision WHERE id=:id"""),
        dict(id=draft, resource=resource, revision=revision))
    result = {"postId": str(draft)}
    record(db, member, "publish", draft, key, external, result, "post", post.body_markdown)
    return result


def router(transaction, authorize):
    routes = APIRouter(prefix="/api/v1")

    @routes.post("/drafts/{draftId}/publication", operation_id="publish")
    def publication(draftId: int, request: Request, key: Key):
        with transaction() as db:
            return publish(db, authorize(db, request), draftId, key)

    return routes

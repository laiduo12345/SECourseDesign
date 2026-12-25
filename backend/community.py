"""I1 community routes. Inject a transaction factory and the #62 write guard."""
from hashlib import sha256
import json
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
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


Identifier = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]


class AnswerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, pattern=r"\S")


class CommentInput(AnswerInput):
    parentId: Identifier | None = None
    mentionIds: list[Identifier] = Field(default_factory=list)


def readable(db, post_id, *, question=False, write=False):
    sql = "SELECT * FROM posts WHERE id=:id AND publication_state='public'"
    post = one(db, sql + (" FOR UPDATE" if write else " FOR SHARE"), id=post_id)
    if not post:
        raise Rejected(404, "帖子不可见")
    if question and post.kind != "question":
        raise Rejected(422, "仅问答可作答")
    return post


COMMENTS = """SELECT id AS seq, id::text AS "commentId", parent_id::text AS "parentId",
    author_id::text AS "authorId", body, created_at AS "createdAt"
    FROM comments WHERE post_id=:id AND NOT hidden"""
ANSWERS = """SELECT a.answer_no AS seq, a.answer_no AS "answerNo",
    a.author_id::text AS "authorId", a.body, a.created_at AS "createdAt",
    EXISTS (SELECT FROM adoptions d WHERE d.question_id=a.question_id
        AND d.answer_no=a.answer_no AND d.ended_at IS NULL) AS adopted
    FROM answers a WHERE a.question_id=:id"""


def public_item(row):
    return {k: v for k, v in row.items() if k != "seq" and v is not None}


def page(db, post, query, cursor, limit):
    readable(db, post, question=query == ANSWERS)
    rows = db.execute(text(f"""SELECT * FROM ({query}) items
        WHERE seq>:cursor ORDER BY seq LIMIT :count"""),
        dict(id=post, cursor=cursor, count=limit+1)).mappings().all()
    result = {"items": [public_item(row) for row in rows[:limit]]}
    if len(rows) > limit:
        result["nextCursor"] = str(rows[limit-1].seq)
    return result


def contribute(db, member, post_id, key, data):
    comment = isinstance(data, CommentInput)
    op = "addComment" if comment else "addAnswer"
    query = COMMENTS if comment else ANSWERS
    lock_member(db, member)
    post = readable(db, post_id, question=not comment, write=True)
    payload = data.model_dump()
    prior = receipt(db, member, op, post_id, key, payload)
    if prior:
        row = one(db, f"SELECT * FROM ({query}) items WHERE seq=:seq",
                  id=post_id, seq=prior["seq"])
        if not row:
            raise Rejected(404, "回复不可见")
        return public_item(row)
    if post.locked:
        raise Rejected(403, "已锁帖")
    params = dict(id=post_id, m=member, body=data.body)
    if comment:
        parent = int(data.parentId) if data.parentId else None
        if parent and not one(db, """SELECT id FROM comments
                WHERE post_id=:id AND id=:parent AND NOT hidden FOR SHARE""",
                id=post_id, parent=parent):
            raise Rejected(422, "父评论不可用")
        seq = db.scalar(text("""INSERT INTO comments(post_id,parent_id,author_id,body)
            VALUES (:id,:parent,:m,:body) RETURNING id"""), dict(params, parent=parent))
    else:
        seq = db.scalar(text("""INSERT INTO answers(question_id,answer_no,author_id,body)
            SELECT :id,coalesce(max(answer_no),0)+1,:m,:body FROM answers
            WHERE question_id=:id RETURNING answer_no"""), params)
    result = {"seq": seq}
    if comment:
        result["mentionIds"] = list(dict.fromkeys(data.mentionIds))
    record(db, member, op, post_id, key, payload, result,
           "comment" if comment else "answer", data.body)
    return public_item(one(db, f"SELECT * FROM ({query}) items WHERE seq=:seq",
                           id=post_id, seq=seq))



class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answerNo: PositiveInt


def adopt(db, member, question, key, number):
    lock_member(db, member)
    post = readable(db, question, question=True, write=True)
    if post.author_id != member:
        raise Rejected(403, "只有提问者可以采纳")
    previous = one(db, """SELECT * FROM adoption_requests
        WHERE question_id=:q AND request_key=:k""", q=question, k=key)
    if previous:
        if previous.answer_no != number:
            raise Rejected(409, "请求键与原答案不匹配")
        return {"adoptionId": str(previous.adoption_id), "answerNo": number,
                "changed": previous.changed}
    answer = one(db, """SELECT author_id FROM answers
        WHERE question_id=:q AND answer_no=:n""", q=question, n=number)
    if not answer:
        raise Rejected(404, "本题没有该答案")
    current = one(db, """SELECT * FROM adoptions
        WHERE question_id=:q AND ended_at IS NULL""", q=question)
    changed = current is None or current.answer_no != number
    if changed:
        db.execute(text("""UPDATE adoptions SET ended_at=clock_timestamp()
            WHERE question_id=:q AND ended_at IS NULL"""), {"q": question})
        selected = db.scalar(text("""INSERT INTO adoptions(question_id,answer_no)
            VALUES (:q,:n) RETURNING id"""), dict(q=question,n=number))
        # I2 can resolve the immutable answer author via (question_id, answer_no).
        db.execute(text("""INSERT INTO notification_events(event_key,kind,object_key)
            VALUES (:event,'adoption',:ref)"""),
            dict(event=f"adoption/{selected}", ref=str(selected)))
    else:
        selected = current.id
    db.execute(text("""INSERT INTO adoption_requests
        (question_id,request_key,answer_no,adoption_id,changed)
        VALUES (:q,:k,:n,:id,:changed)"""),
        dict(q=question,k=key,n=number,id=selected,changed=changed))
    return {"adoptionId": str(selected), "answerNo": number, "changed": changed}



def router(transaction, authorize):
    routes = APIRouter(prefix="/api/v1")

    @routes.post("/drafts/{draftId}/publication", operation_id="publish")
    def publication(draftId: int, request: Request, key: Key):
        with transaction() as db:
            return publish(db, authorize(db, request), draftId, key)

    @routes.get("/posts/{postId}/comments", operation_id="comments")
    def comments(postId: int, cursor: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
        with transaction() as db:
            return page(db, postId, COMMENTS, cursor, limit)

    @routes.get("/posts/{postId}/answers", operation_id="answers")
    def answers(postId: int, cursor: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
        with transaction() as db:
            return page(db, postId, ANSWERS, cursor, limit)

    @routes.post("/posts/{postId}/comments", status_code=201, operation_id="addComment")
    def reply(postId: int, data: CommentInput, request: Request, key: Key):
        with transaction() as db:
            return contribute(db, authorize(db, request), postId, key, data)

    @routes.post("/posts/{postId}/answers", status_code=201, operation_id="addAnswer")
    def answer(postId: int, data: AnswerInput, request: Request, key: Key):
        with transaction() as db:
            return contribute(db, authorize(db, request), postId, key, data)

    @routes.put("/questions/{questionId}/adoption", operation_id="adopt")
    def select_answer(questionId: int, data: Choice, request: Request, key: Key):
        with transaction() as db:
            return adopt(db, authorize(db, request), questionId, key, data.answerNo)

    return routes

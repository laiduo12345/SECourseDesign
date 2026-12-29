from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy import Connection, text

from ..delivery import deliver
from ..errors import Rejected
from ..http import csrf_header, errors, session_cookie
from ..identity.models import Identifier, NonEmpty
from ..receipts import Receipt
from .shared import Key, identifier, lock_post, record_action, writer

router = APIRouter(prefix="/api/v1/posts", dependencies=[Depends(session_cookie)])
public_read = {"security": [{}]}
protected_write = {"parameters": [csrf_header]}
Cursor = Annotated[str | SkipJsonSchema[None], Query(min_length=1)]
Limit = Annotated[int, Query(ge=1, le=100)]
PageNo = Annotated[
    Annotated[int, Field(ge=1, le=2147483647)] | SkipJsonSchema[None],
    Query(alias="page"),
]
Count = Annotated[int, Field(ge=0)]
AnswerNo = Annotated[int, Field(ge=1, strict=True)]


class AnswerInput(BaseModel, extra="forbid"):
    body: NonEmpty

    @field_validator("body")
    @classmethod
    def check_body(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("empty or invalid body")
        return value


class CommentInput(AnswerInput):
    parentId: Identifier | SkipJsonSchema[None] = None
    mentionIds: list[Identifier] = Field(default_factory=list)

    @field_validator("parentId")
    @classmethod
    def check_parent(cls, value):
        if value is None:
            raise ValueError("omit parentId if the comment is a root")
        return value


class Comment(BaseModel, extra="forbid"):
    commentId: Identifier
    authorId: Identifier
    authorName: NonEmpty | SkipJsonSchema[None] = None
    parentName: NonEmpty | SkipJsonSchema[None] = None
    body: NonEmpty
    parentId: Identifier | SkipJsonSchema[None] = None
    createdAt: datetime
    replyCount: Count | SkipJsonSchema[None] = None


class Answer(BaseModel, extra="forbid"):
    answerNo: AnswerNo
    authorId: Identifier
    authorName: NonEmpty | SkipJsonSchema[None] = None
    body: NonEmpty
    adopted: bool
    createdAt: datetime


class CommentsPage(BaseModel, extra="forbid"):
    items: list[Comment]
    total: Count | SkipJsonSchema[None] = None
    nextCursor: NonEmpty | SkipJsonSchema[None] = None


class AnswersPage(BaseModel, extra="forbid"):
    items: list[Answer]
    total: Count | SkipJsonSchema[None] = None
    adoptedPage: AnswerNo | SkipJsonSchema[None] = None
    nextCursor: NonEmpty | SkipJsonSchema[None] = None


def one(db, sql, **params):
    return db.execute(text(sql), params).mappings().one_or_none()


def require_question(post):
    if post.kind != "question":
        raise Rejected(422, "INVALID_INPUT", "仅问答可作答或采纳。")


COMMENTS = """SELECT c.id AS seq, c.id::text AS "commentId", c.parent_id::text AS "parentId",
    c.author_id::text AS "authorId", c.body, c.created_at AS "createdAt",
    nullif(pr.nickname,'') AS "authorName",
    CASE WHEN parent.id IS NOT NULL THEN
        coalesce(nullif(pp.nickname,''), concat('成员 ',parent.author_id))
    END AS "parentName"
    FROM comments c
    LEFT JOIN profiles pr ON pr.member_id=c.author_id
    LEFT JOIN comments parent ON parent.id=c.parent_id AND parent.post_id=c.post_id AND NOT parent.hidden
    LEFT JOIN profiles pp ON pp.member_id=parent.author_id
    WHERE c.post_id=:id AND NOT c.hidden"""
ANSWERS = """SELECT a.answer_no AS seq, a.answer_no AS "answerNo",
    a.author_id::text AS "authorId", a.body, a.created_at AS "createdAt",
    nullif(pr.nickname,'') AS "authorName",
    EXISTS (SELECT FROM adoptions d WHERE d.question_id=a.question_id
        AND d.answer_no=a.answer_no AND d.ended_at IS NULL) AS adopted
    FROM answers a LEFT JOIN profiles pr ON pr.member_id=a.author_id
    WHERE a.question_id=:id"""


def public_item(row):
    return {k: v for k, v in row.items() if k != "seq" and v is not None}


def numbered_answers(db, post, number, limit):
    # Answer numbers are immutable. Count the actual position even if numbers have gaps.
    stats = one(
        db,
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE a.answer_no <= d.answer_no) AS accepted
           FROM answers a LEFT JOIN adoptions d
             ON d.question_id=a.question_id AND d.ended_at IS NULL
           WHERE a.question_id=:id""",
        id=post,
    )
    skip = min(number - 1, max(stats.total - 1, 0) // limit) * limit
    rows = db.execute(
        text(f"{ANSWERS} ORDER BY seq LIMIT :limit OFFSET :skip"),
        {"id": post, "limit": limit, "skip": skip},
    ).mappings()
    result = {"items": [public_item(row) for row in rows], "total": stats.total}
    if stats.accepted:
        result["adoptedPage"] = (stats.accepted - 1) // limit + 1
    return result


def numbered_comments(db, post, number, limit, thread):
    # Only traverse selected roots. Hidden parents break the chain, as in the flat view.
    # The schema enforces parent_id < id. Rank keys before fetching any bodies.
    rows = db.execute(
        text(f"""
        WITH RECURSIVE roots AS (
            SELECT c.id FROM comments c
            WHERE c.post_id=:id AND NOT c.hidden
              AND (CAST(:thread AS bigint) IS NULL OR c.id=:thread)
              AND NOT EXISTS (
                  SELECT FROM comments p WHERE p.id=c.parent_id AND NOT p.hidden
              )
        ), chosen AS (
            SELECT id, count(*) OVER () AS total FROM roots ORDER BY id
            LIMIT :size OFFSET least(:skip, (SELECT greatest(count(*)-1,0)/:size*:size FROM roots))
        ), tree AS (
            SELECT id AS root, id FROM chosen
            UNION ALL
            SELECT t.root, c.id FROM tree t JOIN comments c ON c.parent_id=t.id
            WHERE c.post_id=:id AND NOT c.hidden
        ), ranked AS (
            SELECT root, id, row_number() OVER (PARTITION BY root ORDER BY id)-1 AS n,
                   count(*) OVER (PARTITION BY root)-1 AS replies FROM tree
        ), sliced AS (
            SELECT *, least(:offset, greatest(replies-1,0)/:take*:take) AS start_at FROM ranked
        )
        SELECT items.*, chosen.total, CASE WHEN s.n=0 THEN s.replies END AS "replyCount"
        FROM sliced s JOIN chosen ON chosen.id=s.root JOIN ({COMMENTS}) items ON items.seq=s.id
        WHERE s.n=0 OR s.n BETWEEN s.start_at+1 AND s.start_at+:take
        ORDER BY s.root, s.n
        """),
        {
            "id": post, "thread": thread, "size": limit,
            "skip": 0 if thread else (number - 1) * limit,
            "offset": (number - 1) * limit if thread else 0,
            "take": limit if thread else 2,
        },
    ).mappings().all()
    if thread and not rows:
        raise Rejected(404, "NOT_FOUND", "主评论不可见。")
    items = [public_item({k: v for k, v in row.items() if k != "total"}) for row in rows]
    total = items[0]["replyCount"] if thread else (rows[0].total if rows else 0)
    return {"items": items, "total": total}


def page(db: Connection, post: int, query: str, cursor: str | None, limit: int,
         number=None, thread=None):
    # The post lock keeps the adoption version and this page consistent.
    row = one(
        db,
        """SELECT kind FROM posts
        WHERE id=:id AND publication_state='public' FOR SHARE""",
        id=post,
    )
    if row is None:
        raise Rejected(404, "NOT_FOUND", "帖子不可见。")
    if (number and cursor) or (thread and not number):
        raise Rejected(422, "INVALID_INPUT", "页码与游标互斥，读取楼内回复需指定页码。")
    if number and query == COMMENTS:
        return numbered_comments(db, post, number, limit, thread)
    suffix = ""
    if query == ANSWERS:
        require_question(row)
        if number:
            return numbered_answers(db, post, number, limit)
        current = db.scalar(
            text("""
            SELECT id FROM adoptions WHERE question_id=:id AND ended_at IS NULL
        """),
            {"id": post},
        )
        suffix = f":{current or 0}"
        if cursor is not None:
            cursor, sep, version = cursor.partition(":")
            if sep + version != suffix:
                raise Rejected(422, "STALE_CURSOR", "采纳已变化，请从第一页重新读取。")
    after = identifier(cursor) if cursor is not None else 0
    rows = (
        db.execute(
            text(f"""SELECT * FROM ({query}) items
        WHERE seq>:cursor ORDER BY seq LIMIT :count"""),
            {"id": post, "cursor": after, "count": limit + 1},
        )
        .mappings()
        .all()
    )
    result = {"items": [public_item(r) for r in rows[:limit]]}
    if len(rows) > limit:
        result["nextCursor"] = str(rows[limit - 1].seq) + suffix
    return result


def contribute(db, member, post_id, key, data, *, request=None):
    comment = isinstance(data, CommentInput)
    op = "addComment" if comment else "addAnswer"
    query = COMMENTS if comment else ANSWERS
    post = lock_post(db, member, post_id, request)
    if not comment:
        require_question(post)
    payload = data.model_dump()
    receipt = Receipt(member, op, str(post_id), key)
    prior = receipt.replay(db, payload)
    if prior is not None:
        row = one(
            db,
            f"SELECT * FROM ({query}) items WHERE seq=:seq",
            id=post_id,
            seq=prior["seq"],
        )
        if row is None:
            raise Rejected(404, "NOT_FOUND", "回复不可见。")
        item = public_item(row)
        if not comment:
            # The creation receipt precedes any adoption. GET shows current state.
            item["adopted"] = False
        return item
    if post.locked:
        raise Rejected(403, "FORBIDDEN", "已锁帖。")
    params = {"id": post_id, "m": member, "body": data.body}
    if comment:
        parent = identifier(data.parentId) if data.parentId else None
        if parent and not one(
            db,
            """SELECT id FROM comments
                WHERE post_id=:id AND id=:parent AND NOT hidden FOR SHARE""",
            id=post_id,
            parent=parent,
        ):
            raise Rejected(422, "INVALID_INPUT", "父评论不可用。")
        seq = db.scalar(
            text("""INSERT INTO comments(post_id,parent_id,author_id,body)
            VALUES (:id,:parent,:m,:body) RETURNING id"""),
            dict(params, parent=parent),
        )
    else:
        seq = db.scalar(
            text("""INSERT INTO answers(question_id,answer_no,author_id,body)
            SELECT :id,coalesce(max(answer_no),0)+1,:m,:body FROM answers
            WHERE question_id=:id RETURNING answer_no"""),
            params,
        )

    result = {"seq": seq}
    if comment:
        recipient = post.author_id if not parent else db.scalar(
            text("SELECT author_id FROM comments WHERE id=:id"), {"id": parent}
        )
        # Automatically imported external posts may have no local author.
        if recipient is not None and recipient != member:
            deliver(db, "reply", seq, f"post/{post_id}", [recipient])
        result["mentionIds"] = list(dict.fromkeys(data.mentionIds))
    record_action(
        db, receipt, payload, result, "comment" if comment else "answer", data.body
    )
    return public_item(
        one(db, f"SELECT * FROM ({query}) items WHERE seq=:seq", id=post_id, seq=seq)
    )


@router.get(
    "/{postId}/comments",
    operation_id="comments",
    response_model=CommentsPage,
    response_model_exclude_none=True,
    responses=errors(403, 404),
    openapi_extra=public_read,
)
def comments(
    postId: Identifier, request: Request, cursor: Cursor = None, limit: Limit = 20,
    number: PageNo = None, threadId: Identifier | SkipJsonSchema[None] = None,
):
    with request.app.state.engine.begin() as db:
        return page(db, identifier(postId), COMMENTS, cursor, limit, number,
                         identifier(threadId) if threadId else None)


@router.get(
    "/{postId}/answers",
    operation_id="answers",
    response_model=AnswersPage,
    response_model_exclude_none=True,
    responses=errors(403, 404),
    openapi_extra=public_read,
)
def answers(
    postId: Identifier, request: Request, cursor: Cursor = None, limit: Limit = 20,
    number: PageNo = None,
):
    with request.app.state.engine.begin() as db:
        return page(db, identifier(postId), ANSWERS, cursor, limit, number)


@router.post(
    "/{postId}/comments",
    operation_id="addComment",
    status_code=201,
    response_model=Comment,
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 429),
    openapi_extra=protected_write,
)
def reply(postId: Identifier, data: CommentInput, request: Request, key: Key):
    with request.app.state.engine.begin() as db:
        return contribute(
            db, writer(db, request, key), identifier(postId), key, data, request=request
        )


@router.post(
    "/{postId}/answers",
    operation_id="addAnswer",
    status_code=201,
    response_model=Answer,
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 409, 429),
    openapi_extra=protected_write,
)
def answer(postId: Identifier, data: AnswerInput, request: Request, key: Key):
    with request.app.state.engine.begin() as db:
        return contribute(
            db, writer(db, request, key), identifier(postId), key, data, request=request
        )

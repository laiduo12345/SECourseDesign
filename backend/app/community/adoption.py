from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import Connection, text

from ..errors import Rejected
from ..http import csrf_header, errors, session_cookie
from ..identity.models import Identifier
from .discussion import AnswerNo, one, require_question
from .shared import Key, identifier, lock_post, writer

router = APIRouter(prefix="/api/v1/questions", dependencies=[Depends(session_cookie)])


class Adopt(BaseModel, extra="forbid"):
    answerNo: AnswerNo


class AdoptionResult(BaseModel, extra="forbid"):
    adoptionId: Identifier
    answerNo: AnswerNo
    changed: bool


def adopt(
    db: Connection,
    member: int,
    question: int,
    key: str,
    number: int,
    *,
    request: Request | None = None,
):
    post = lock_post(db, member, question, request)
    require_question(post)
    if post.author_id != member:
        raise Rejected(403, "FORBIDDEN", "只有提问者可以采纳。")
    if number > 2**31 - 1:
        raise Rejected(422, "INVALID_INPUT", "答案序号超出范围。")
    previous = one(
        db,
        """SELECT * FROM adoption_requests
        WHERE question_id=:q AND request_key=:k""",
        q=question,
        k=key,
    )
    if previous:
        if previous.answer_no != number:
            raise Rejected(409, "IDEMPOTENCY_CONFLICT", "请求键与原答案不匹配。")
        return {
            "adoptionId": str(previous.adoption_id),
            "answerNo": number,
            "changed": previous.changed,
        }
    answer = one(
        db,
        """SELECT author_id FROM answers
        WHERE question_id=:q AND answer_no=:n""",
        q=question,
        n=number,
    )
    if not answer:
        raise Rejected(404, "NOT_FOUND", "本题没有该答案。")
    current = one(
        db,
        """SELECT * FROM adoptions
        WHERE question_id=:q AND ended_at IS NULL""",
        q=question,
    )
    changed = current is None or current.answer_no != number
    if changed:
        db.execute(
            text("""UPDATE adoptions SET ended_at=clock_timestamp()
            WHERE question_id=:q AND ended_at IS NULL"""),
            {"q": question},
        )
        selected = db.scalar(
            text("""INSERT INTO adoptions(question_id,answer_no)
            VALUES (:q,:n) RETURNING id"""),
            {"q": question, "n": number},
        )
        # I2 can resolve the immutable answer author via (question_id, answer_no).
        db.execute(
            text("""INSERT INTO notification_events(event_key,kind,object_key)
            VALUES (:event,'adoption',:ref)"""),
            {"event": f"adoption/{selected}", "ref": str(selected)},
        )
    else:
        selected = current.id
    db.execute(
        text("""INSERT INTO adoption_requests
        (question_id,request_key,answer_no,adoption_id,changed)
        VALUES (:q,:k,:n,:id,:changed)"""),
        {"q": question, "k": key, "n": number, "id": selected, "changed": changed},
    )
    return {"adoptionId": str(selected), "answerNo": number, "changed": changed}


@router.put(
    "/{questionId}/adoption",
    operation_id="adopt",
    response_model=AdoptionResult,
    responses=errors(401, 403, 404, 409),
    openapi_extra={"parameters": [csrf_header]},
)
def select_answer(questionId: Identifier, data: Adopt, request: Request, key: Key):
    with request.app.state.engine.begin() as db:
        return adopt(
            db,
            writer(db, request, key),
            identifier(questionId),
            key,
            data.answerNo,
            request=request,
        )

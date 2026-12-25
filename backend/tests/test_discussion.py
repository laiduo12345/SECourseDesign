import pytest
from sqlalchemy import text
from backend.community import (COMMENTS, ANSWERS, AnswerInput, CommentInput,
                               Rejected, contribute, page, publish)


def test_discussion(engine):
    with engine.begin() as db:
        publish(db, 1, 1, "q")
        publish(db, 1, 2, "post")
        data = CommentInput(body="why?")
        root = contribute(db, 2, 1, "c", data)
        assert contribute(db, 2, 1, "c", data) == root
        child = CommentInput(body="reply", parentId=root["commentId"])
        with pytest.raises(Rejected):
            contribute(db, 2, 2, "bad", child)
        contribute(db, 3, 1, "reply", child)
        assert page(db, 1, COMMENTS, 0, 20)["items"][1]["parentId"] == root["commentId"]
        with pytest.raises(Rejected):
            contribute(db, 2, 2, "bad", AnswerInput(body="wrong type"))
        for member in (2, 3):
            answer = AnswerInput(body=f"solution {member}")
            result = contribute(db, member, 1, "answer", answer)
            assert contribute(db, member, 1, "answer", answer) == result
        assert [a["answerNo"] for a in page(db, 1, ANSWERS, 0, 20)["items"]] == [1, 2]
        assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 6
        db.exec_driver_sql("UPDATE posts SET locked=true WHERE id=1")
        with pytest.raises(Rejected):
            contribute(db, 2, 1, "new", data)
        db.exec_driver_sql("UPDATE posts SET publication_state='hidden' WHERE id=1")
        for query in (COMMENTS, ANSWERS):
            with pytest.raises(Rejected):
                page(db, 1, query, 0, 20)

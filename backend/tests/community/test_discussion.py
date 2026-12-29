import pytest
from sqlalchemy import text

from backend.app.community import publish
from backend.app.community.discussion import (
    ANSWERS,
    COMMENTS,
    AnswerInput,
    CommentInput,
    contribute,
    page,
)
from backend.app.errors import Rejected
from backend.tests.drafts.helpers import write_headers

from .helpers import (
    assert_contract,
    assert_logout_while_waiting,
    check_response,
    question,
)


def test_discussion(engine):
    with engine.begin() as db:
        publish(db, 1, 1, "q", version=1)
        publish(db, 1, 2, "post", version=1)
        data = CommentInput(body="why?")
        root = contribute(db, 2, 1, "c", data)
        assert contribute(db, 2, 1, "c", data) == root
        child = CommentInput(body="reply", parentId=root["commentId"])
        with pytest.raises(Rejected):
            contribute(db, 2, 2, "bad", child)
        contribute(db, 3, 1, "reply", child)
        assert (
            page(db, 1, COMMENTS, None, 20)["items"][1]["parentId"] == root["commentId"]
        )
        with pytest.raises(Rejected):
            contribute(db, 2, 2, "bad", AnswerInput(body="wrong type"))
        for member in (2, 3):
            answer = AnswerInput(body=f"solution {member}")
            result = contribute(db, member, 1, "answer", answer)
            assert contribute(db, member, 1, "answer", answer) == result
        assert [a["answerNo"] for a in page(db, 1, ANSWERS, None, 20)["items"]] == [
            1,
            2,
        ]
        assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 6
        db.exec_driver_sql("UPDATE posts SET locked=true WHERE id=1")
        with pytest.raises(Rejected):
            contribute(db, 2, 1, "new", data)
        db.exec_driver_sql("UPDATE posts SET publication_state='hidden' WHERE id=1")
        for query in (COMMENTS, ANSWERS):
            with pytest.raises(Rejected):
                page(db, 1, query, None, 20)


def test_public_discussion_names_follow_visibility(engine):
    with engine.begin() as db:
        publish(db, 1, 1, "q", version=1)
        db.exec_driver_sql("INSERT INTO profiles(member_id,nickname) VALUES (2,'苏禾')")
        root = contribute(db, 2, 1, "root", CommentInput(body="提问"))
        assert root["authorName"] == "苏禾"
        child = CommentInput(body="追问", parentId=root["commentId"])
        reply = contribute(db, 3, 1, "reply", child)
        assert reply["parentName"] == "苏禾" and "authorName" not in reply
        assert page(db, 1, COMMENTS, root["commentId"], 1)["items"] == [reply]
        answer = contribute(db, 2, 1, "answer", AnswerInput(body="解答"))
        assert answer["authorName"] == "苏禾"
        assert page(db, 1, ANSWERS, None, 1, 1)["items"] == [answer]
        db.execute(text("UPDATE comments SET hidden=true WHERE id=:id"), {"id": int(root["commentId"])})
        promoted = page(db, 1, COMMENTS, None, 1, 1)["items"][0]
        assert "parentName" not in promoted
        assert "parentName" not in contribute(db, 3, 1, "reply", child)


def test_numbered_discussion_pages(engine):
    with engine.begin() as db:
        publish(db, 1, 1, "q", version=1)

        def add(key, parent=None):
            data = CommentInput(body=key, **({"parentId": parent} if parent else {}))
            return contribute(db, 2, 1, key, data)["commentId"]

        root = add("root")
        other = add("other")
        child = add("child", root)
        add("nested", child)
        tail = add("tail", root)
        first = page(db, 1, COMMENTS, None, 1, 1)
        assert first["total"] == 2 and first["items"][0]["replyCount"] == 3
        assert [c["body"] for c in first["items"]] == ["root", "child", "nested"]
        assert first["items"][2]["parentId"] == child
        last = page(db, 1, COMMENTS, None, 1, 50)
        assert [c["commentId"] for c in last["items"]] == [other]
        replies = page(db, 1, COMMENTS, None, 2, 2, int(root))
        assert [c["commentId"] for c in replies["items"]] == [root, tail]
        assert replies["total"] == 3
        db.execute(text("UPDATE comments SET hidden=true WHERE id=:id"), {"id": int(root)})
        with pytest.raises(Rejected):
            page(db, 1, COMMENTS, None, 2, 1, int(root))
        promoted = page(db, 1, COMMENTS, None, 5, 1)
        assert promoted["total"] == 3
        assert all(c["commentId"] != root for c in promoted["items"])
        for n in range(3):
            contribute(db, 2, 1, str(n), AnswerInput(body=str(n)))
        db.exec_driver_sql("INSERT INTO adoptions(question_id,answer_no) VALUES(1,3)")
        answers = page(db, 1, ANSWERS, None, 2, 1)
        assert answers["adoptedPage"] == 2 and answers["total"] == 3
        assert page(db, 1, ANSWERS, None, 2, 2)["items"][0]["adopted"]


def test_discussion_contract_and_routes(app, author):
    paths = ["/posts/{postId}/comments", "/posts/{postId}/answers"]
    assert_contract(
        app,
        paths,
        [
            "CommentInput",
            "Comment",
            "CommentsPage",
            "AnswerInput",
            "Answer",
            "AnswersPage",
        ],
    )
    post = question(author)
    for path in paths:
        url = "/api/v1" + path.format(postId=post)
        h = write_headers(author, "first")
        result = check_response(
            author.post(url, headers=h, json={"body": "first"}), path, 201
        )
        assert (
            check_response(
                author.post(url, headers=h, json={"body": "first"}), path, 201
            )
            == result
        )
        check_response(
            author.post(url, headers=h, json={"body": "different"}), path, 409
        )
        check_response(
            author.post(
                url, headers=write_headers(author, "second"), json={"body": "more"}
            ),
            path,
            201,
        )
        first = check_response(author.get(url, params={"limit": 1}), path, 200)
        assert first["items"] == [result]
        second = check_response(
            author.get(url, params={"cursor": first["nextCursor"]}), path, 200
        )
        assert [item["body"] for item in second["items"]] == ["more"]
        numbered = check_response(author.get(url, params={"page": 2, "limit": 1}), path, 200)
        assert numbered["total"] == 2 and numbered["items"][0]["body"] == "more"
        assert author.get(url, params={"cursor": first["nextCursor"], "page": 1}).status_code == 422


@pytest.mark.parametrize("kind", ["comments", "answers"])
def test_queued_contribution(app, author, db, kind):
    post = question(author)
    assert_logout_while_waiting(
        app, author, db, "POST", f"/api/v1/posts/{post}/{kind}", {"body": "reply"}
    )

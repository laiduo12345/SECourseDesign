"""End-to-end HTTP contract on the same app factory used by Uvicorn."""

from sqlalchemy import text

from backend.tests.contract import SPEC
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import client_for, login, register

from .helpers import assert_contract, check_response, question


def test_real_community_api(app, author, db):
    answers = "/posts/{postId}/answers"
    comments = "/posts/{postId}/comments"
    adoption = "/questions/{questionId}/adoption"
    assert_contract(app, [adoption], ["Adopt", "AdoptionResult"])
    implemented = {
        op["operationId"]
        for path in app.openapi()["paths"].values()
        for op in path.values()
    }
    planned = {
        op["operationId"] for path in SPEC["paths"].values() for op in path.values()
    }
    assert {
        "publish",
        "editPost",
        "deletePost",
        "comments",
        "addComment",
        "answers",
        "addAnswer",
        "adopt",
    } <= implemented
    print("Deferred operations:", sorted(planned - implemented))
    post = question(author)
    adopt_url = "/api/v1" + adoption.format(questionId=post)
    answer_url = "/api/v1" + answers.format(postId=post)
    comment_url = "/api/v1" + comments.format(postId=post)
    h = write_headers(author, "choose")
    with client_for(app, "192.0.2.2") as reader:
        bob = {"login": "reader", "password": "reader-only"}
        check_response(
            reader.post(
                answer_url,
                headers={"Idempotency-Key": "guest", "X-CSRF-Token": "guest"},
                json={"body": "guest"},
            ),
            answers,
            401,
        )
        register(reader, bob)
        login(reader, bob)
        first = write_headers(reader, "first")
        check_response(
            reader.post(comment_url, headers=first, json={"body": "why?"}),
            comments,
            201,
        )
        check_response(reader.get(comment_url), comments, 200)
        result = check_response(
            reader.post(answer_url, headers=first, json={"body": "solution"}),
            answers,
            201,
        )
        check_response(
            reader.post(
                answer_url,
                headers=write_headers(reader, "next"),
                json={"body": "second"},
            ),
            answers,
            201,
        )
        check_response(
            reader.put(adopt_url, headers=first, json={"answerNo": 1}), adoption, 403
        )

        selected = check_response(
            author.put(adopt_url, headers=h, json={"answerNo": 1}), adoption, 200
        )
        assert (
            check_response(
                reader.post(answer_url, headers=first, json={"body": "solution"}),
                answers,
                201,
            )
            == result
        )
        check_response(
            author.put(
                adopt_url, headers=write_headers(author, "change"), json={"answerNo": 2}
            ),
            adoption,
            200,
        )
        assert (
            check_response(
                author.put(adopt_url, headers=h, json={"answerNo": 1}), adoption, 200
            )
            == selected
        )
        check_response(
            author.put(adopt_url, headers=h, json={"answerNo": 2}), adoption, 409
        )
        check_response(
            author.put(adopt_url, headers=h, json={"answerNo": 0}), adoption, 422
        )
        items = check_response(reader.get(answer_url), answers, 200)["items"]
        assert [a["adopted"] for a in items] == [False, True]
        with db.begin():
            db.execute(
                text("""INSERT INTO account_restrictions(member_id,operator_id,action,reason)
                        VALUES(2,1,'mute','test')""")
            )
        check_response(
            reader.post(
                comment_url,
                headers=write_headers(reader, "mute"),
                json={"body": "again"},
            ),
            comments,
            403,
        )
        check_response(
            reader.post(
                answer_url,
                headers=write_headers(reader, "mute"),
                json={"body": "again"},
            ),
            answers,
            403,
        )

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app.community import publish
from backend.app.community.adoption import adopt
from backend.app.community.discussion import ANSWERS, AnswerInput, contribute, page
from backend.app.errors import Rejected
from backend.tests.drafts.helpers import write_headers

from .helpers import assert_logout_while_waiting, question


def prepare(db):
    publish(db, 1, 1, "q", version=1)
    publish(db, 1, 3, "other", version=1)
    for member in (2, 3):
        contribute(db, member, 1, "a", AnswerInput(body=str(member)))
    contribute(db, 2, 3, "b", AnswerInput(body="only one"))


def test_replay(engine):
    with engine.begin() as db:
        prepare(db)
        first = adopt(db, 1, 1, "k1", 1)
        adopt(db, 1, 1, "k2", 2)
        assert not adopt(db, 1, 1, "k3", 2)["changed"]
        assert adopt(db, 1, 1, "k1", 1) == first
        for actor, qid, key, status in [
            (2, 1, "k4", 403),
            (1, 3, "k5", 404),
            (1, 1, "k1", 409),
        ]:
            with pytest.raises(Rejected) as exc:
                adopt(db, actor, qid, key, 2)
            assert exc.value.status == status
        assert [a["adopted"] for a in page(db, 1, ANSWERS, None, 20)["items"]] == [
            False,
            True,
        ]
        assert db.scalar(text("SELECT count(*) FROM adoptions")) == 2
        assert db.scalar(text("SELECT count(*) FROM notification_events")) == 2


def test_competing_choices(engine):
    with engine.begin() as db:
        prepare(db)
    barrier = Barrier(2)

    def choose(number):
        with engine.begin() as db:
            barrier.wait(timeout=10)
            return adopt(db, 1, 1, str(number), number)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(choose, [1, 2]))
    assert all(item["changed"] for item in results)
    with engine.connect() as db:
        assert (
            db.scalar(text("SELECT count(*) FROM adoptions WHERE ended_at IS NULL"))
            == 1
        )


def test_queued_adoption(app, author, db):
    post = question(author)
    assert (
        author.post(
            f"/api/v1/posts/{post}/answers",
            headers=write_headers(author, "a"),
            json={"body": "solution"},
        ).status_code
        == 201
    )
    assert_logout_while_waiting(
        app, author, db, "PUT", f"/api/v1/questions/{post}/adoption", {"answerNo": 1}
    )


@pytest.mark.parametrize("before, after", [(1, 21), (21, 1)])
def test_change_between_pages(author, db, before, after):
    post = question(author)
    with db.begin():
        db.execute(
            text("""
            INSERT INTO answers(question_id, answer_no, author_id, body)
            SELECT id, n, author_id, 'answer ' || n FROM posts CROSS JOIN generate_series(1,21) n
        """)
        )
    url = f"/api/v1/posts/{post}/answers"

    def choose(n):
        response = author.put(
            f"/api/v1/questions/{post}/adoption",
            headers=write_headers(author, f"adopt-{n}"),
            json={"answerNo": n},
        )
        assert response.status_code == 200

    choose(before)
    cursor = author.get(url).json()["nextCursor"]
    choose(after)
    stale = author.get(url, params={"cursor": cursor})
    assert stale.status_code == 422 and stale.json()["code"] == "STALE_CURSOR"
    first = author.get(url).json()
    last = author.get(url, params={"cursor": first["nextCursor"]}).json()
    assert [a["answerNo"] for a in first["items"] + last["items"] if a["adopted"]] == [
        after
    ]

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.app.community import publish
from backend.app.errors import Rejected
from backend.tests.drafts.helpers import create, write_headers
from backend.tests.identity.helpers import client_for, login, register

from .helpers import (
    assert_contract,
    assert_logout_while_waiting,
    check_response,
    question,
)


@pytest.mark.parametrize(
    "keys,expected", [(("a", "a"), [200, 200]), (("a", "b"), [200, 409])]
)
def test_publication_race(engine, keys, expected):
    barrier = Barrier(2)

    def send(key):
        try:
            with engine.begin() as db:
                barrier.wait(timeout=10)
                assert publish(db, 1, 1, key, version=1) == {"postId": "1"}
            return 200
        except Rejected as exc:
            return exc.status

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, keys)) == expected
    with engine.connect() as db:
        for table in ("request_receipts", "publication_actions"):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1


def test_atomic_failure(engine):
    with engine.begin() as db:
        db.exec_driver_sql(
            "ALTER TABLE publication_actions ADD CONSTRAINT fail CHECK(false)"
        )
    with pytest.raises(IntegrityError), engine.begin() as db:
        publish(db, 1, 1, "retry", version=1)
    with engine.begin() as db:
        assert (
            db.scalar(text("SELECT publication_state FROM posts WHERE id=1")) == "draft"
        )
        assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 0
        db.exec_driver_sql("ALTER TABLE publication_actions DROP CONSTRAINT fail")
        assert publish(db, 1, 1, "retry", version=1) == {"postId": "1"}


PATH = "/drafts/{draftId}/publication"


def test_real_publication(app, author, db):
    assert_contract(app, [PATH], ["PublishResult"])
    post = question(author, publish=False)
    path = f"/api/v1/drafts/{post}/publication"
    h = write_headers(author, "publish", version=1)
    missing_csrf = {"Idempotency-Key": "missing", "X-Draft-Version": "1"}
    check_response(author.post(path, headers=missing_csrf), PATH, 403)
    with client_for(app) as reader:
        bob = {"login": "bob", "password": "test-only"}
        register(reader, bob)
        login(reader, bob)
        check_response(reader.post(path, headers=write_headers(reader, version=1)), PATH, 404)
    for _ in range(2):
        assert check_response(author.post(path, headers=h), PATH, 200) == {
            "postId": post
        }
    other = write_headers(author, "new", version=1)
    check_response(author.post(path, headers=other), PATH, 409)
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 1
    incomplete = create(author, key="partial")
    check_response(author.post(incomplete + "/publication", headers=h), PATH, 422)


def test_publish_requires_exactly_one_version(author, db):
    post = question(author, publish=False)
    path = f"/api/v1/drafts/{post}/publication"
    for values in ([], ["0"], ["1.0"], ["1", "1"], ["1", "2"]):
        h = list(write_headers(author).items()) + [("X-Draft-Version", v) for v in values]
        check_response(author.post(path, headers=h), PATH, 422)
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0


def test_publish_confirms_only_the_version_the_author_saw(author, db):
    post = question(author, publish=False)
    path = f"/api/v1/drafts/{post}"
    updated = author.put(
        path,
        headers=write_headers(author, "save", version=1),
        json={"kind": "question", "title": "Q", "boardId": "1", "bodyMarkdown": "private v2"},
    )
    assert updated.json()["version"] == 2
    path += "/publication"
    stale = write_headers(author, "old", version=1)
    error = check_response(author.post(path, headers=stale), PATH, 409)
    assert error["code"] == "DRAFT_VERSION_CONFLICT"
    assert db.execute(text("SELECT publication_state, body_markdown FROM posts")).one() == (
        "draft", "private v2"
    )
    assert db.scalar(text("SELECT count(*) FROM request_receipts WHERE operation='publish'")) == 0
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0

    current = write_headers(author, "confirmed", version=2)
    for _ in range(2):
        assert check_response(author.post(path, headers=current), PATH, 200) == {"postId": post}
    changed = write_headers(author, "confirmed", version=1)
    error = check_response(author.post(path, headers=changed), PATH, 409)
    assert error["code"] == "IDEMPOTENCY_CONFLICT"
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 1


def test_queued_publication(app, author, db):
    post = question(author, publish=False)
    assert_logout_while_waiting(
        app, author, db, "POST", f"/api/v1/drafts/{post}/publication",
        extra_headers={"X-Draft-Version": "1"},
    )

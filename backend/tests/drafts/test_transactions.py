"""Use independent sessions, real row locks and database failures."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep

import pytest
from sqlalchemy import text

from backend.tests.identity.helpers import SESSION, client_for, error, headers, login

from .helpers import ARTICLE, DRAFTS, EXTERNAL, create, write_headers


def together(left, right):
    start = Barrier(2, timeout=5)

    def run(action):
        start.wait()
        return action()

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(run, action) for action in (left, right)]
        return [job.result(timeout=10) for job in jobs]


def test_concurrent_create_and_retry(app, author, db):
    with client_for(app) as phone:
        login(phone)
        laptop_headers, phone_headers = write_headers(author), write_headers(phone)
        left, right = together(
            lambda: author.post(DRAFTS, headers=laptop_headers, json=EXTERNAL),
            lambda: phone.post(DRAFTS, headers=phone_headers, json=EXTERNAL),
        )
    assert left.status_code == right.status_code == 201
    assert left.json() == right.json()
    assert db.scalar(text("SELECT count(*) FROM posts")) == 1
    assert db.scalar(text("SELECT count(*) FROM post_tags")) == 2
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 1
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0


@pytest.mark.parametrize("second", ["save", "delete", "retry"])
def test_concurrent_same_version(app, author, db, second):
    url = create(author)
    with client_for(app) as phone:
        login(phone)
        h1 = write_headers(author, "save", 1)
        h2 = write_headers(phone, "save" if second == "retry" else "other", 1)

        def another_write():
            if second == "delete":
                return phone.delete(url, headers=h2)
            return phone.put(url, headers=h2, json=EXTERNAL if second == "retry" else ARTICLE)

        left, right = together(lambda: author.put(url, headers=h1, json=EXTERNAL), another_write)

    if second == "retry":
        assert left.status_code == right.status_code == 200
        assert left.json() == right.json()
    elif right.status_code == 204:
        assert second == "delete"
        error(left, 404, "NOT_FOUND")
        error(author.get(url), 404, "NOT_FOUND")
    else:
        winner, loser = (left, right) if left.status_code == 200 else (right, left)
        assert winner.status_code == 200
        error(loser, 409, "DRAFT_VERSION_CONFLICT")
        expected = EXTERNAL if winner is left else ARTICLE
        assert author.get(url).json()["content"] == expected
    assert db.scalar(text("SELECT draft_version FROM posts")) == 2
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 2
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0


def test_failed_create_and_delete_leave_no_partial_changes(author, db):
    db.execute(text("ALTER TABLE external_drafts ADD CONSTRAINT injected CHECK (false)"))
    db.commit()
    failed = author.post(DRAFTS, headers=write_headers(author), json=EXTERNAL)
    error(failed, 503, "UNAVAILABLE")
    for table in ("posts", "post_tags", "tags", "external_drafts", "request_receipts"):
        assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
    db.execute(text("ALTER TABLE external_drafts DROP CONSTRAINT injected"))
    db.commit()

    url = create(author, EXTERNAL)
    before = author.get(url).json()
    db.execute(text("ALTER TABLE request_receipts ADD CONSTRAINT injected CHECK (false) NOT VALID"))
    db.commit()
    h = write_headers(author, "delete", 1)
    error(author.delete(url, headers=h), 503, "UNAVAILABLE")
    assert author.get(url).json() == before
    db.execute(text("ALTER TABLE request_receipts DROP CONSTRAINT injected"))
    db.commit()
    assert author.delete(url, headers=h).status_code == 204
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 2


@pytest.mark.parametrize("event", ["logout", "pending", "published"])
def test_recheck_after_post_lock_wait(app, author, db, event):
    original = dict(ARTICLE, title="待发布") if event == "published" else EXTERNAL
    url = create(author, original)
    with client_for(app) as writer, ThreadPoolExecutor(1) as pool:
        h = write_headers(author, "update", 1)
        h["Cookie"] = "df_session=" + author.cookies["df_session"]
        with db.begin():
            db.execute(text("SELECT id FROM posts FOR UPDATE"))
            job = pool.submit(
                writer.put, url, headers=h, json=dict(ARTICLE, bodyMarkdown="changed")
            )
            deadline = monotonic() + 5
            while not db.scalar(
                text("""
                SELECT EXISTS (SELECT 1 FROM pg_locks WHERE NOT granted
                               AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
            """)
            ):
                assert monotonic() < deadline, "writer did not wait for the locked draft"
                sleep(0.01)
            if event == "logout":
                assert author.delete(SESSION, headers=headers(author)).status_code == 204
            elif event == "pending":
                db.execute(text("UPDATE posts SET publication_state='pending'"))
            else:
                board = db.scalar(text("INSERT INTO boards(name) VALUES ('B') RETURNING id"))
                db.execute(
                    text("""
                    UPDATE posts SET publication_state='public', board_id=:board,
                        published_at=clock_timestamp()
                """),
                    {"board": board},
                )
        response = job.result(timeout=5)
    if event == "logout":
        error(response, 401, "SESSION_EXPIRED")
    else:
        error(response, 409, "DRAFT_STATE_CONFLICT")
    assert db.scalar(text("SELECT body_markdown FROM posts")) == original["bodyMarkdown"]
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 1


@pytest.mark.parametrize("failure", ["post_tags", "external_drafts", "request_receipts"])
def test_rollback_and_retry_same_key(author, db, failure):
    url = create(author, EXTERNAL)
    before = author.get(url).json()
    h = write_headers(author, "replace", 1)
    changed = dict(EXTERNAL, bodyMarkdown="changed", tags=["new"], reason="changed")
    # Existing data stays valid. Force the next related row or final receipt to fail.
    db.execute(text(f"ALTER TABLE {failure} ADD CONSTRAINT injected CHECK (false) NOT VALID"))
    db.commit()
    rejected = author.put(url, headers=h, json=changed)
    error(rejected, 503, "UNAVAILABLE")
    assert "changed" not in rejected.text
    assert author.get(url).json() == before
    assert db.scalar(text("SELECT count(*) FROM tags WHERE name='new'")) == 0
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 1

    db.execute(text(f"ALTER TABLE {failure} DROP CONSTRAINT injected"))
    db.commit()
    result = author.put(url, headers=h, json=changed)
    assert result.status_code == 200
    assert result.json()["version"] == 2
    assert author.get(url).json()["content"] == changed
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 2
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0

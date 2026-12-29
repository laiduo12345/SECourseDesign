import pytest
from sqlalchemy import text

from backend.tests.identity.helpers import (
    SESSION,
    client_for,
    error,
    headers,
    login,
    register,
)

from .helpers import ARTICLE, DRAFTS, EXTERNAL, create, write_headers


def test_incomplete_kinds_and_relogin(author, db):
    for kind in ("discussion", "question", "external"):
        minimal = {"kind": kind}
        path = create(author, minimal, key=kind)
        assert author.get(path).json()["content"] == minimal

    url = create(author)
    assert author.delete(SESSION, headers=headers(author)).status_code == 204
    error(author.get(url), 401, "SESSION_EXPIRED")
    login(author)
    first = author.get(url).json()
    assert first["content"] == ARTICLE
    assert first["state"] == "draft" and first["version"] == 1
    assert first["draftId"] == url.rsplit("/", 1)[1]

    board = db.scalar(text("INSERT INTO boards (name) VALUES ('Board') RETURNING id"))
    db.commit()
    saved = dict(ARTICLE, title="事后复盘", boardId=str(board), tags=["SQL", "API", "SQL"])
    response = author.put(url, headers=write_headers(author, "update", 1), json=saved)
    assert response.status_code == 200
    current = author.get(url).json()
    assert current["version"] == 2
    assert current["content"] == dict(saved, tags=["API", "SQL"])
    assert current["updatedAt"] == response.json()["updatedAt"]
    assert len(author.get(DRAFTS).json()["items"]) == 4
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0


def test_full_replace_external_and_associations(author, db):
    url = create(author, EXTERNAL)
    assert author.get(url).json()["content"] == EXTERNAL
    assert author.put(url, headers=write_headers(author, "u", 1), json=ARTICLE).status_code == 200
    assert author.get(url).json()["content"] == ARTICLE
    assert db.scalar(text("SELECT count(*) FROM external_drafts")) == 0
    assert db.scalar(text("SELECT count(*) FROM post_tags")) == 0
    assert db.scalar(text("SELECT count(*) FROM tags")) == 2
    bad_board = dict(ARTICLE, boardId="999")
    error(author.put(url, headers=write_headers(author, "v", 2), json=bad_board), 404, "NOT_FOUND")
    assert author.get(url).json()["version"] == 2


def test_owner_isolation_and_same_key_different_accounts(app, author, db):
    url = create(author, EXTERNAL)
    before = author.get(url).json()
    with client_for(app, "192.0.2.2") as other:
        for signed_in in (False, True):
            if signed_in:
                creds = {"login": "bob", "password": "synthetic-example-only"}
                register(other, creds)
                login(other, creds)
                assert other.get(DRAFTS).json() == {"items": []}
                assert create(other, ARTICLE) != url
                assert [v["content"] for v in other.get(DRAFTS).json()["items"]] == [ARTICLE]
            else:
                error(other.get(DRAFTS), 401, "SESSION_EXPIRED")
            h = write_headers(other, "first", 1)
            for res in (
                other.get(url),
                other.put(url, headers=h, json=ARTICLE),
                other.delete(url, headers=h),
            ):
                if signed_in:
                    error(res, 404, "NOT_FOUND")
                    assert res.json() == other.get(DRAFTS + "/99999").json()
                else:
                    error(res, 401, "SESSION_EXPIRED")
                assert all(
                    secret not in res.text
                    for secret in (
                        EXTERNAL["title"],
                        EXTERNAL["bodyMarkdown"],
                        EXTERNAL["originalUrl"],
                        EXTERNAL["reason"],
                        EXTERNAL["source"],
                        *EXTERNAL["tags"],
                    )
                )
    assert author.get(url).json() == before
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 2


def test_stable_pagination_and_pending_protection(author, db):
    urls = [create(author, EXTERNAL, key=str(i)) for i in range(5)]
    db.execute(text("UPDATE posts SET updated_at = '2026-01-01T12:00:00.123456Z'"))
    db.execute(text("UPDATE posts SET publication_state='pending' WHERE id=3"))
    db.commit()
    items = []
    params = {"limit": 2}
    for count in (2, 2, 1):
        data = author.get(DRAFTS, params=params).json()
        assert len(data["items"]) == count
        items.extend(data["items"])
        if count == 2:
            params["cursor"] = data["nextCursor"]
        else:
            assert "nextCursor" not in data
    assert [DRAFTS + "/" + item["draftId"] for item in items] == urls[::-1]
    assert items[2]["state"] == "pending"
    h = write_headers(author, "change", 1)
    error(author.put(urls[2], headers=h, json=ARTICLE), 409, "DRAFT_STATE_CONFLICT")
    error(author.delete(urls[2], headers=h), 409, "DRAFT_STATE_CONFLICT")
    assert author.get(urls[2]).json() == items[2]
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 5
    for params in (
        {"limit": 0},
        {"limit": 101},
        {"cursor": ""},
        {"cursor": "bad"},
        {"cursor": "20261218T100000.000000Z/0"},
    ):
        error(author.get(DRAFTS, params=params), 422, "INVALID_INPUT")


def test_receipt_scope_replay_and_deletion(author, db):
    h = write_headers(author)
    first = author.post(DRAFTS, headers=h, json=ARTICLE)
    url = DRAFTS + "/" + first.json()["draftId"]
    assert author.post(DRAFTS, headers=h, json=ARTICLE).json() == first.json()
    error(author.post(DRAFTS, headers=h, json=EXTERNAL), 409, "IDEMPOTENCY_CONFLICT")
    assert author.get(url).json()["content"] == ARTICLE
    other = create(author, key="next")
    h1 = write_headers(author, "first", 1)
    original = author.put(url, headers=h1, json=EXTERNAL)
    assert original.status_code == 200 and original.json()["version"] == 2
    assert author.put(other, headers=h1, json=ARTICLE).status_code == 200
    h2 = write_headers(author, "first", 2)
    error(author.put(url, headers=h2, json=EXTERNAL), 409, "IDEMPOTENCY_CONFLICT")
    error(author.put(url, headers=h1, json=ARTICLE), 409, "IDEMPOTENCY_CONFLICT")

    stale = write_headers(author, "stale", 1)
    error(author.put(url, headers=stale, json=ARTICLE), 409, "DRAFT_VERSION_CONFLICT")
    error(author.delete(url, headers=stale), 409, "DRAFT_VERSION_CONFLICT")
    assert author.get(url).json()["content"] == EXTERNAL
    ok = author.put(url, headers=write_headers(author, "latest", 2), json=ARTICLE)
    assert ok.json()["version"] == 3
    assert author.put(url, headers=h1, json=EXTERNAL).json() == original.json()
    assert author.get(url).json()["content"] == ARTICLE

    current = write_headers(author, "first", 3)
    for _ in range(2):
        removed = author.delete(url, headers=current)
        assert removed.status_code == 204 and not removed.content
    error(author.delete(url, headers=h1), 409, "IDEMPOTENCY_CONFLICT")
    error(author.get(url), 404, "NOT_FOUND")
    error(author.delete(url, headers=write_headers(author, "new", 3)), 404, "NOT_FOUND")
    assert author.get(DRAFTS).json()["items"] == [author.get(other).json()]
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state='deleted'")) == 1
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 6
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 0


def test_delete_returned_external_preserves_review_reference(author, db):
    url = create(author, EXTERNAL)
    db.execute(
        text("""
        INSERT INTO candidates (origin_draft_id, title, review_reason, status)
        SELECT id, title, 'fixture', 'returned' FROM posts
    """)
    )
    db.commit()
    h = write_headers(author, "delete", 1)
    assert author.delete(url, headers=h).status_code == 204
    error(author.get(url), 404, "NOT_FOUND")
    assert author.get(DRAFTS).json() == {"items": []}
    assert db.execute(
        text("""
        SELECT c.status, c.title, p.publication_state FROM candidates c
        JOIN posts p ON p.id = c.origin_draft_id
    """)
    ).one() == ("returned", EXTERNAL["title"], "deleted")


def test_guards_and_invalid_requests(author, db):
    h = write_headers(author)
    for bad in ({"Origin": "https://other.example.org"}, {"X-CSRF-Token": "invalid"}):
        error(author.post(DRAFTS, headers={**h, **bad}, json=ARTICLE), 403, "FORBIDDEN")
    for body in (
        {},
        {"kind": "unknown"},
        dict(ARTICLE, authorId="1"),
        dict(ARTICLE, title=None),
        dict(ARTICLE, bodyMarkdown="a\x00b"),
        dict(ARTICLE, tags=[" "]),
        dict(ARTICLE, boardId="9" * 35),
        dict(EXTERNAL, originalUrl="file:///test"),
    ):
        error(author.post(DRAFTS, headers=h, json=body), 422, "INVALID_INPUT")
    for bad in (headers(author), write_headers(author, "a" * 129), write_headers(author, " ")):
        error(author.post(DRAFTS, headers=bad, json=ARTICLE), 422, "INVALID_INPUT")
    assert db.scalar(text("SELECT count(*) FROM posts")) == 0
    url = create(author)
    for version in (None, "bad", "0", "-1", "1.0"):
        bad = write_headers(author, "change", version)
        error(author.put(url, headers=bad, json=ARTICLE), 422, "INVALID_INPUT")
        error(author.delete(url, headers=bad), 422, "INVALID_INPUT")
    for bad in ("0", "-1", "9" * 60):
        error(author.get(DRAFTS + "/" + bad), 422, "INVALID_INPUT")
    assert author.get(url).json()["version"] == 1
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 1


@pytest.mark.parametrize("action", ["mute", "ban"])
def test_restriction_blocks_new_writes_and_replay(author, db, action):
    url = create(author)
    db.execute(
        text("""
        INSERT INTO account_restrictions (member_id, operator_id, action, reason)
        SELECT id, id, :action, 'fixture' FROM members
    """),
        {"action": action},
    )
    db.commit()
    h = write_headers(author, "change", 1)
    error(author.post(DRAFTS, headers=write_headers(author), json=ARTICLE), 403, "FORBIDDEN")
    error(author.put(url, headers=h, json=ARTICLE), 403, "FORBIDDEN")
    error(author.delete(url, headers=h), 403, "FORBIDDEN")
    assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 1

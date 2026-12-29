"""FR-04 / FT-02. Exercise the author endpoints through the real HTTP app."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app.community import publish
from backend.tests.drafts.helpers import EXTERNAL, create, write_headers
from backend.tests.identity.helpers import client_for, error, login, register

from .helpers import (
    assert_contract,
    assert_logout_while_waiting,
    check_response,
    question,
)

PATH = "/posts/{postId}"
EDIT = {
    "title": "新标题",
    "bodyMarkdown": "修订正文\n\n~~~py\nprint(42)\n~~~",
    "tags": ["API", "SQL"],
}


def post_headers(client, key="edit", version=1):
    return {**write_headers(client, key), "X-Post-Version": str(version)}


def snapshot(db):
    return (
        db.execute(
            text("""
                SELECT p.*, ARRAY(SELECT name FROM tags JOIN post_tags ON tags.id = tag_id
                                   WHERE post_id = p.id ORDER BY name) AS tags,
                       (SELECT count(*) FROM request_receipts) AS receipts,
                       (SELECT count(*) FROM publication_actions) AS actions,
                       (SELECT count(*) FROM audit_logs) AS audits
                FROM posts p
            """)
        )
        .mappings()
        .one()
    )


def test_author_updates_same_post_and_replays_original_version(app, author, db):
    # GET belongs to #68. Check both write methods against the shared path.
    assert_contract(
        app, [PATH], ["EditPost", "PublishResult"], methods=["put", "delete"]
    )
    post = question(author)
    url = f"/api/v1/posts/{post}"
    before = snapshot(db)
    h = post_headers(author)
    saved = author.put(url, headers=h, json=EDIT)
    assert check_response(saved, PATH, 200) == {"postId": post}
    assert saved.headers["X-Post-Version"] == "2"
    current = snapshot(db)
    assert current.id == before.id and current.author_id == before.author_id
    assert (
        current.board_id == before.board_id
        and current.published_at == before.published_at
    )
    assert current.updated_at > before.updated_at
    assert (
        current.title == EDIT["title"] and current.body_markdown == EDIT["bodyMarkdown"]
    )
    assert current.tags == EDIT["tags"]
    assert current.post_version == 2 and current.draft_version == 1
    assert current.actions == 1 and current.receipts == before.receipts + 1

    stale = post_headers(author, "stale")
    error(author.put(url, headers=stale, json=EDIT), 409, "POST_VERSION_CONFLICT")
    error(author.delete(url, headers=stale), 409, "POST_VERSION_CONFLICT")
    error(
        author.put(url, headers=h, json=dict(EDIT, title="另一篇")),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    error(
        author.put(url, headers=post_headers(author, version=2), json=EDIT),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert snapshot(db) == current

    next_edit = dict(EDIT, boardId="1", tags=[], title="第二次修订")
    second = author.put(url, headers=post_headers(author, "next", 2), json=next_edit)
    assert second.headers["X-Post-Version"] == "3"
    replay = author.put(url, headers=h, json=dict(EDIT, tags=["SQL", "API", "SQL"]))
    assert replay.json() == saved.json() and replay.headers["X-Post-Version"] == "2"
    latest = snapshot(db)
    assert (
        latest.post_version == 3
        and latest.title == next_edit["title"]
        and not latest.tags
    )
    assert latest.actions == 1 and latest.receipts == current.receipts + 1


def test_public_rows_follow_edits_and_deletion(author, db):
    """Exercise the database visibility predicate independently of #68's HTTP queries."""
    draft = create(
        author,
        {
            "kind": "article",
            "title": "原题独有词",
            "boardId": "1",
            "bodyMarkdown": "正文",
            "tags": ["old"],
        },
    )
    published = author.post(
        draft + "/publication", headers=write_headers(author, "pub", version=1)
    )
    post = published.json()["postId"]
    url = f"/api/v1/posts/{post}"

    def matching(title):
        return db.scalars(
            text("""
            SELECT id FROM posts WHERE publication_state = 'public' AND board_id = 1
            AND strpos(title, :title) > 0
        """),
            {"title": title},
        ).all()

    assert matching("原题独有词") == [int(post)] and not matching(EDIT["title"])
    assert author.put(url, headers=post_headers(author), json=EDIT).status_code == 200
    assert not matching("原题独有词") and matching(EDIT["title"]) == [int(post)]
    assert (
        author.delete(url, headers=post_headers(author, "delete", 2)).status_code == 204
    )
    assert not matching(EDIT["title"])
    assert (
        db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'"))
        == 0
    )


def test_delete_with_discussion_and_old_receipts(author, db):
    post = question(author)
    url = f"/api/v1/posts/{post}"
    h = post_headers(author)
    assert author.put(url, headers=h, json=EDIT).status_code == 200
    replies = [url + "/comments", url + "/answers"]
    for path in replies:
        assert author.post(path, headers=h, json={"body": "回应"}).status_code == 201
        assert author.get(path).json()["items"]
    with db.begin():
        db.execute(text("UPDATE posts SET pinned=true, feature_state='featured'"))
    before = snapshot(db)
    remove = post_headers(author, "remove", 2)
    for _ in range(2):
        deleted = author.delete(url, headers=remove)
        assert deleted.status_code == 204 and not deleted.content
    error(
        author.delete(url, headers=post_headers(author, "remove", 3)),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    error(author.delete(url, headers=post_headers(author, "new", 3)), 404, "NOT_FOUND")
    error(
        author.put(url, headers=post_headers(author, "new", 3), json=EDIT),
        404,
        "NOT_FOUND",
    )
    error(
        author.post(
            f"/api/v1/drafts/{post}/publication", headers=write_headers(author, "pub", version=1)
        ),
        409,
        "DRAFT_STATE_CONFLICT",
    )
    for path in replies:
        error(author.get(path), 404, "NOT_FOUND")
        error(author.post(path, headers=h, json={"body": "回应"}), 404, "NOT_FOUND")
        error(
            author.post(
                path, headers=write_headers(author, "after"), json={"body": "新"}
            ),
            404,
            "NOT_FOUND",
        )
    after = snapshot(db)
    assert after.id == before.id and after.publication_state == "deleted"
    assert (
        after.post_version == 3 and not after.pinned and after.feature_state == "normal"
    )
    assert after.receipts == before.receipts + 1 and after.actions == before.actions
    audit = db.execute(text("SELECT * FROM audit_logs")).one()
    assert audit.operator_id == before.author_id and audit.target_kind == "post"
    assert audit.target_key == post and audit.action == "deletePost" and audit.reason
    for data, row in [(audit.before_data, before), (audit.after_data, after)]:
        assert data == {
            k: row[k]
            for k in ("publication_state", "pinned", "feature_state", "post_version")
        }


def publish_external(author, db, content):
    post = create(author, dict(content, boardId="1")).split("/")[-1]
    with db.begin():
        db.execute(text("INSERT INTO resources DEFAULT VALUES"))
        db.execute(
            text("""
            INSERT INTO resource_versions(resource_id, revision, fingerprint, title)
            VALUES (1, 7, 'v7', '原文')
        """)
        )
        publish(db, 1, int(post), "external", external=(1, 7))
    return post


@pytest.mark.parametrize("has_body", [False, True])
@pytest.mark.parametrize("body", [{}, {"bodyMarkdown": ""}])
def test_external_title_and_tags_only(author, db, has_body, body):
    content = EXTERNAL.copy()
    if not has_body:
        del content["bodyMarkdown"]
    post = publish_external(author, db, content)
    url = f"/api/v1/posts/{post}"
    before = snapshot(db)
    headers = post_headers(author)
    fields = {"title": "更正后的标题", "tags": ["new"]}
    response = author.put(url, headers=headers, json={**fields, **body})
    assert check_response(response, PATH, 200) == {"postId": post}
    assert response.headers["X-Post-Version"] == "2"
    after = snapshot(db)
    assert after.title == fields["title"] and after.tags == fields["tags"]
    assert after.body_markdown == before.body_markdown == content.get("bodyMarkdown")
    assert (after.resource_id, after.public_revision) == (1, 7)
    assert after.actions == before.actions and after.receipts == before.receipts + 1

    # Both representations mean keep the current body, including on retry.
    retry = author.put(url, headers=headers, json=fields)
    assert retry.status_code == 200 and retry.headers["X-Post-Version"] == "2"
    error(author.put(url, headers=headers, json=EDIT), 409, "IDEMPOTENCY_CONFLICT")
    error(
        author.put(url, headers=post_headers(author, "stale"), json=fields),
        409,
        "POST_VERSION_CONFLICT",
    )
    assert snapshot(db) == after


@pytest.mark.parametrize("kind", ["article", "discussion", "question"])
def test_internal_post_still_requires_body(author, db, kind):
    path = create(author, dict(EDIT, kind=kind, boardId="1"))
    published = author.post(path + "/publication", headers=write_headers(author, "pub", version=1))
    url = "/api/v1/posts/" + published.json()["postId"]
    before = snapshot(db)
    for body in (
        {},
        {"bodyMarkdown": ""},
        {"bodyMarkdown": None},
        {"bodyMarkdown": "  "},
    ):
        response = author.put(
            url,
            headers=post_headers(author),
            json={"title": "修改", "tags": [], **body},
        )
        error(response, 422, "INVALID_INPUT")
    assert snapshot(db) == before


def test_external_identity_is_immutable(author, db):
    post = publish_external(author, db, EXTERNAL)
    url = f"/api/v1/posts/{post}"
    h = post_headers(author)
    before = snapshot(db)
    for invalid in (None, " \t", "bad\x00"):
        error(
            author.put(url, headers=h, json=dict(EDIT, bodyMarkdown=invalid)),
            422,
            "INVALID_INPUT",
        )
    for field in (
        "originalUrl",
        "source",
        "resourceId",
        "publicRevision",
        "authorId",
        "kind",
    ):
        error(
            author.put(url, headers=h, json={**EDIT, field: "2"}), 422, "INVALID_INPUT"
        )
    assert snapshot(db) == before
    assert author.put(url, headers=h, json=dict(EDIT, tags=["one"])).status_code == 200
    after = snapshot(db)
    assert after.body_markdown == EDIT["bodyMarkdown"]
    assert after.kind == "external" and (after.resource_id, after.public_revision) == (
        1,
        7,
    )
    assert after.tags == ["one"] and after.title == EDIT["title"]
    assert (
        db.scalar(text("SELECT original_url FROM external_drafts"))
        == EXTERNAL["originalUrl"]
    )
    assert (
        author.delete(url, headers=post_headers(author, version=2)).status_code == 204
    )
    assert db.execute(text("SELECT resource_id, public_revision FROM posts")).one() == (
        1,
        7,
    )


def test_other_member_and_admin_cannot_manage_author_post(app, author, db):
    url = f"/api/v1/posts/{question(author)}"
    assert author.put(url, headers=post_headers(author), json=EDIT).status_code == 200
    before = snapshot(db)
    with client_for(app) as other:
        user = {"login": "bob", "password": "bob-only"}
        register(other, user)
        login(other, user)
        h = post_headers(other, version=2)
        for role in ("member", "moderator", "admin"):
            if role != "member":
                db.execute(
                    text("INSERT INTO roles VALUES (:role, :role)"), {"role": role}
                )
                db.execute(
                    text("INSERT INTO member_roles VALUES (2, :role)"), {"role": role}
                )
                if role == "moderator":
                    db.execute(text("INSERT INTO board_grants VALUES (2, 1)"))
                db.commit()
            error(other.put(url, headers=h, json=dict(EDIT, tags=[])), 404, "NOT_FOUND")
            error(other.delete(url, headers=h), 404, "NOT_FOUND")
    assert snapshot(db) == before


@pytest.mark.parametrize(
    "role,boards,allowed",
    [
        ("member", [], False),
        ("member", [1, 2], False),
        ("moderator", [1], False),
        ("moderator", [2], False),
        ("moderator", [1, 2], True),
        ("admin", [], True),
    ],
)
def test_board_transfer(author, db, role, boards, allowed):
    url = f"/api/v1/posts/{question(author)}"
    with db.begin():
        db.execute(text("INSERT INTO boards(name) VALUES ('target')"))
        if role != "member":
            db.execute(text("INSERT INTO roles VALUES (:role, :role)"), {"role": role})
            db.execute(
                text("INSERT INTO member_roles VALUES (1, :role)"), {"role": role}
            )
        for board in boards:
            db.execute(
                text("INSERT INTO board_grants VALUES (1, :board)"), {"board": board}
            )
    h = post_headers(author)
    before = snapshot(db)
    if role == "admin":
        error(
            author.put(url, headers=h, json=dict(EDIT, boardId="999")), 404, "NOT_FOUND"
        )
        assert snapshot(db) == before
    response = author.put(url, headers=h, json=dict(EDIT, boardId="2"))
    if allowed:
        assert response.status_code == 200
        assert snapshot(db).board_id == 2
    else:
        error(response, 403, "FORBIDDEN")
        assert snapshot(db) == before


def test_required_headers_and_input_validation(app, author, db):
    url = f"/api/v1/posts/{question(author)}"
    h = post_headers(author)
    before = snapshot(db)
    with client_for(app) as guest:
        error(guest.delete(url, headers=h), 401, "SESSION_EXPIRED")
    error(
        author.put(url, headers={**h, "X-CSRF-Token": "wrong"}, json=EDIT),
        403,
        "FORBIDDEN",
    )
    error(
        author.delete(url, headers={**h, "Origin": "https://other.example.org"}),
        403,
        "FORBIDDEN",
    )
    invalid = [
        write_headers(author),
        {**h, "Idempotency-Key": " "},
        [*h.items(), ("X-Post-Version", "2")],
        [*h.items(), ("Idempotency-Key", "another")],
        *[post_headers(author, version=v) for v in ("0", "-1", "1.0", "abc")],
    ]
    for bad in invalid:
        error(author.put(url, headers=bad, json=EDIT), 422, "INVALID_INPUT")
        error(author.delete(url, headers=bad), 422, "INVALID_INPUT")
    for change in [
        {"boardId": None},
        {"boardId": str(2**63)},
        {"title": "  "},
        {"bodyMarkdown": "\t"},
        {"bodyMarkdown": "bad\x00"},
        {"tags": [" "]},
        {"tags": ["bad\x00"]},
        {"post_version": 1},
        {"pinned": True},
    ]:
        error(author.put(url, headers=h, json={**EDIT, **change}), 422, "INVALID_INPUT")
    assert snapshot(db) == before


@pytest.mark.parametrize("state", ["draft", "pending", "hidden", "withdrawn"])
def test_nonpublic_posts_reject_both_operations(author, db, state):
    url = f"/api/v1/posts/{question(author, publish=state in ('hidden', 'withdrawn'))}"
    with db.begin():
        db.execute(
            text("UPDATE posts SET publication_state = :state"), {"state": state}
        )
    before = snapshot(db)
    h = post_headers(author)
    error(author.put(url, headers=h, json=EDIT), 409, "POST_STATE_CONFLICT")
    error(author.delete(url, headers=h), 409, "POST_STATE_CONFLICT")
    assert snapshot(db) == before


def test_restricted_author_cannot_replay_or_delete(author, db):
    url = f"/api/v1/posts/{question(author)}"
    h = post_headers(author)
    assert author.put(url, headers=h, json=EDIT).status_code == 200
    with db.begin():
        db.execute(
            text("""
            INSERT INTO account_restrictions(member_id, operator_id, action, reason)
            VALUES (1, 1, 'mute', 'test')
        """)
        )
    before = snapshot(db)
    error(author.put(url, headers=h, json=EDIT), 403, "FORBIDDEN")
    error(author.delete(url, headers=post_headers(author, version=2)), 403, "FORBIDDEN")
    assert snapshot(db) == before


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_logout_during_post_lock_wait(app, author, db, method):
    url = f"/api/v1/posts/{question(author)}"
    assert_logout_while_waiting(
        app,
        author,
        db,
        method,
        url,
        EDIT if method == "PUT" else None,
        extra_headers={"X-Post-Version": "1"},
    )


def test_logout_during_transfer_lock_wait(app, author, db):
    url = f"/api/v1/posts/{question(author)}"
    with db.begin():
        db.execute(
            text("""
            INSERT INTO boards(name) VALUES ('target');
            INSERT INTO roles VALUES ('moderator', 'moderator');
            INSERT INTO member_roles VALUES (1, 'moderator');
            INSERT INTO board_grants VALUES (1, 1), (1, 2)
        """)
        )
    assert_logout_while_waiting(
        app,
        author,
        db,
        "PUT",
        url,
        dict(EDIT, boardId="2"),
        extra_headers={"X-Post-Version": "1"},
        lock_sql="SELECT board_id FROM board_grants WHERE board_id = 2 FOR UPDATE",
    )
    unchanged = snapshot(db)
    assert unchanged.board_id == 1 and not unchanged.tags


@pytest.mark.parametrize("second", ["edit", "delete", "retry"])
def test_competing_windows(app, author, db, second):
    url = f"/api/v1/posts/{question(author)}"
    start = Barrier(2, timeout=5)
    before = snapshot(db)
    with client_for(app) as phone, ThreadPoolExecutor(2) as pool:
        login(phone)
        first = post_headers(author)
        other = post_headers(phone, "edit" if second == "retry" else "other")

        def edit():
            start.wait()
            return author.put(url, headers=first, json=EDIT)

        def compete():
            start.wait()
            if second == "delete":
                return phone.delete(url, headers=other)
            body = EDIT if second == "retry" else dict(EDIT, title="手机端")
            return phone.put(url, headers=other, json=body)

        left, right = pool.submit(edit), pool.submit(compete)
        a, b = left.result(timeout=10), right.result(timeout=10)

    after = snapshot(db)
    assert after.post_version == 2 and after.receipts == before.receipts + 1
    assert after.actions == before.actions and after.audits == int(b.status_code == 204)
    if second == "retry":
        assert a.status_code == b.status_code == 200 and a.json() == b.json()
        assert a.headers["X-Post-Version"] == b.headers["X-Post-Version"] == "2"
    elif b.status_code == 204:
        assert second == "delete" and after.publication_state == "deleted"
        error(a, 404, "NOT_FOUND")
    else:
        winner, loser = (a, b) if a.status_code == 200 else (b, a)
        assert winner.status_code == 200 and after.publication_state == "public"
        assert after.title == (EDIT["title"] if winner is a else "手机端")
        error(loser, 409, "POST_VERSION_CONFLICT")


def test_transaction_failure_and_retry(author, db):
    url = f"/api/v1/posts/{question(author)}"
    h = post_headers(author)
    # Fail after writing the post and all its tags.
    db.execute(
        text(
            "ALTER TABLE request_receipts ADD CONSTRAINT injected CHECK (false) NOT VALID"
        )
    )
    db.commit()
    before = snapshot(db)
    error(author.put(url, headers=h, json=EDIT), 503, "UNAVAILABLE")
    assert snapshot(db) == before
    assert db.scalar(text("SELECT count(*) FROM tags")) == 0
    db.execute(text("ALTER TABLE request_receipts DROP CONSTRAINT injected"))
    db.commit()
    assert author.put(url, headers=h, json=EDIT).status_code == 200

    remove = post_headers(author, "remove", 2)
    current = snapshot(db)
    for table in ("audit_logs", "request_receipts"):
        db.execute(
            text(f"ALTER TABLE {table} ADD CONSTRAINT injected CHECK (false) NOT VALID")
        )
        db.commit()
        error(author.delete(url, headers=remove), 503, "UNAVAILABLE")
        assert snapshot(db) == current
        db.execute(text(f"ALTER TABLE {table} DROP CONSTRAINT injected"))
        db.commit()
    assert author.delete(url, headers=remove).status_code == 204
    assert snapshot(db).audits == 1

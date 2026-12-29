import pytest
from sqlalchemy import text

from backend.app.intake import Match
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.drafts.helpers import create, write_headers
from backend.tests.identity.helpers import client_for, error

from .helpers import (
    ITEM,
    PATH,
    RECEIPTS,
    SIMILAR,
    URL,
    VARIANT,
    counts,
    draft,
    recommend,
    submit,
)


def test_contract_and_missing_dependency(app, author, db):
    assert_contract(
        app,
        ["/recommendations", "/receipts", "/receipts/{receiptId}"],
        ["Recommendation", "Receipt", "ReceiptEntry", "ReceiptsPage"],
    )
    response = submit(author)
    check_response(response, "/recommendations", 503)
    error(response, 503, "DEDUP_UNAVAILABLE")
    assert counts(db) == (0,) * 8
    assert not db.scalar(text("SELECT count(*) FROM posts"))


@pytest.mark.parametrize("bad_result", [None, [Match(1, 1, 0)]])
def test_incomplete_policy_never_means_no_match(
    author, db, policy, monkeypatch, bad_result
):
    monkeypatch.setattr(policy, "matches", lambda *_: bad_result)
    error(submit(author), 503, "DEDUP_UNAVAILABLE")
    assert counts(db) == (0,) * 8


def test_published_linked_alias_and_access(app, author, other, policy, db):
    item = dict(ITEM, originalUrl=VARIANT, summary="original summary")
    published = recommend(author, item)
    assert published == {"receiptId": "1", "outcome": "published", "postId": "1"}
    assert recommend(author, item) == published
    error(submit(author, dict(item, reason="changed")), 409, "IDEMPOTENCY_CONFLICT")
    linked = recommend(other, dict(ITEM, title="unrelated"))
    assert linked == {"receiptId": "2", "outcome": "linked", "postId": "1"}
    with db.begin():
        db.execute(
            text("""
            INSERT INTO resource_addresses(normalized_url, resource_id, address_role)
            VALUES ('https://example.org/alias', 1, 'alias')
        """)
        )
    alias = recommend(
        author, dict(ITEM, originalUrl="https://example.org/alias"), "alias"
    )
    assert alias == {"receiptId": "3", "outcome": "linked", "postId": "1"}
    assert policy.comparisons == [(ITEM["title"], item["summary"])]
    assert counts(db) == (2, 1, 1, 1, 0, 3, 1, 3)
    row = db.execute(
        text("""
        SELECT i.submitted_data, i.original_url, i.initial_outcome, a.normalized_url,
               p.author_id, p.board_id, x.source_name, x.reason, v.summary
        FROM intake_records i JOIN resource_addresses a ON i.address_id = a.id
        JOIN posts p ON p.resource_id = i.resource_id
        JOIN external_drafts x ON x.post_id = p.id
        JOIN resource_versions v ON v.resource_id = p.resource_id AND v.revision = p.public_revision
        WHERE i.id = 1
    """)
    ).one()
    assert row == (
        item,
        VARIANT,
        "published",
        URL,
        1,
        1,
        ITEM["source"],
        ITEM["reason"],
        item["summary"],
    )
    path = RECEIPTS + published["receiptId"]
    with client_for(app) as guest:
        error(guest.get(path), 401, "SESSION_EXPIRED")
    error(other.get(path), 404, "NOT_FOUND")
    error(other.get(RECEIPTS + "999"), 404, "NOT_FOUND")
    db.execute(
        text(
            "INSERT INTO roles VALUES ('admin','admin'); INSERT INTO member_roles VALUES (2,'admin')"
        )
    )
    db.commit()
    assert other.get(path).json() == published
    app.state.intake_policy = None
    response = author.get(path)
    assert response.headers["cache-control"] == "no-store"
    assert check_response(response, "/receipts/{receiptId}", 200) == published
    assert recommend(author, item) == published
    error(submit(author, item, "new"), 503, "DEDUP_UNAVAILABLE")


@pytest.mark.parametrize("state", ["hidden", "withdrawn", "deleted"])
def test_invisible_original_never_leaks_or_republishes(
    author, other, policy, db, state
):
    original = recommend(author)
    with db.begin():
        db.execute(
            text("UPDATE posts SET publication_state = :state"), {"state": state}
        )
    del original["postId"]
    assert author.get(RECEIPTS + original["receiptId"]).json() == original
    assert recommend(author) == original
    assert recommend(other) == {"receiptId": "2", "outcome": "linked"}
    assert counts(db) == (1, 1, 1, 0, 0, 2, 1, 2)


def test_recover_own_receipts_after_lost_response(app, author, other, policy, batch):
    path = "/api/v1/receipts"
    with client_for(app) as guest:
        error(guest.get(path), 401, "SESSION_EXPIRED")
    first = recommend(author)
    draft_path, item = draft(author, SIMILAR)
    pending = recommend(author, item, "lost", version=1)
    assert author.get(draft_path).json()["state"] == "pending"
    entry = {
        "receiptId": pending["receiptId"],
        "title": SIMILAR["title"],
        "outcome": "pending",
        "draftId": item["draftId"],
    }
    response = author.get(path, params={"limit": 1})
    assert response.headers["cache-control"] == "no-store"
    page = check_response(response, "/receipts", 200)
    assert page == {"items": [entry], "nextCursor": entry["receiptId"]}
    assert author.get(path, params={"cursor": page["nextCursor"]}).json() == {
        "items": [{"receiptId": first["receiptId"], "title": ITEM["title"], "outcome": "published"}]
    }
    filtered = {"draftId": item["draftId"]}
    assert author.get(path, params=filtered).json() == {"items": [entry]}
    # The second member has admin privileges but can only enumerate their own inputs.
    assert other.get(path, params=filtered).json() == {"items": []}
    assert other.get(path).json() == {"items": []}
    assert other.get(RECEIPTS + entry["receiptId"]).json() == pending
    for query in ({"cursor": "0"}, {"draftId": "9" * 20}, {"limit": 101}):
        check_response(author.get(path, params=query), "/receipts", 422)


def test_draft_version_content_and_publication(author, other, policy, db):
    path, item = draft(author)
    initial = author.get(path).json()
    error(submit(other, item, version=1), 404, "NOT_FOUND")
    error(submit(author, item), 422, "INVALID_INPUT")
    error(submit(author, item, version=2), 409, "DRAFT_VERSION_CONFLICT")
    for field in ITEM:
        change = "2" if field == "boardId" else ITEM[field] + "x"
        error(
            submit(author, {**item, field: change}, version=1),
            409,
            "DRAFT_CONTENT_CONFLICT",
        )
    assert author.get(path).json() == initial and counts(db) == (0,) * 8
    updated = dict(initial["content"], title="saved")
    assert (
        author.put(
            path, headers=write_headers(author, "save", 1), json=updated
        ).status_code
        == 200
    )
    error(submit(author, item, version=1), 409, "DRAFT_VERSION_CONFLICT")
    item.update(title="saved", summary="from form only")
    result = recommend(author, item, version=2)
    assert result["outcome"] == "published" and result["postId"] == item["draftId"]
    assert recommend(author, item, version=2) == result
    error(submit(author, item, version=1), 409, "IDEMPOTENCY_CONFLICT")
    error(submit(author, item, "new", 2), 409, "DRAFT_STATE_CONFLICT")
    error(author.get(path), 404, "NOT_FOUND")
    assert db.execute(
        text("""
        SELECT p.title, p.body_markdown, t.name, p.draft_version, v.summary
        FROM posts p JOIN post_tags pt ON p.id = pt.post_id JOIN tags t ON pt.tag_id = t.id
        JOIN resource_versions v ON p.resource_id = v.resource_id
    """)
    ).one() == ("saved", "private notes", "API", 2, item["summary"])
    assert counts(db) == (1, 1, 1, 1, 0, 1, 1, 1)


def test_linked_draft_remains_private(author, other, policy, db):
    published = recommend(author)
    path, item = draft(other)
    before = other.get(path).json()
    linked = recommend(other, item, version=1)
    assert linked["outcome"] == "linked" and linked["postId"] == published["postId"]
    assert other.get(path).json() == before
    assert counts(db) == (1, 1, 1, 1, 0, 2, 1, 2)


def test_pending_shares_candidate_and_freezes_both_drafts(author, other, policy, db):
    recommend(author)
    for browser in [author, other]:
        path, item = draft(browser, SIMILAR)
        pending = recommend(browser, item, "send", 1)
        assert pending["outcome"] == "pending" and pending["candidateId"] == "1"
        assert recommend(browser, item, "send", 1) == pending
        saved = browser.get(path).json()
        assert saved["version"] == 2 and saved["state"] == "pending"
        h = write_headers(browser, "after", 2)
        error(
            browser.put(path, headers=h, json=saved["content"]),
            409,
            "DRAFT_STATE_CONFLICT",
        )
        error(browser.delete(path, headers=h), 409, "DRAFT_STATE_CONFLICT")
        error(submit(browser, item, "next", 2), 409, "DRAFT_STATE_CONFLICT")
    assert counts(db) == (2, 1, 1, 1, 1, 3, 1, 3)
    assert (
        db.scalar(text("SELECT count(*) FROM candidate_drafts WHERE candidate_id=1"))
        == 2
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM intake_records WHERE submitted_data::text LIKE '%private notes%'"
            )
        )
        == 0
    )
    assert db.scalar(text("SELECT similarity = 0.8 FROM candidate_matches"))
    assert "4/5" in db.scalar(text("SELECT review_reason FROM candidates"))
    assert policy.comparisons == [("ABCDE", None), ("ABCDEF", None)]


@pytest.mark.parametrize("outcome", ["published", "linked", "returned"])
def test_current_outcome_from_review_fixture(author, other, policy, db, outcome):
    """#79 owns decisions. Supply a post-decision snapshot for the receipt reader."""
    recommend(author)
    first = recommend(other, SIMILAR)
    assert first == {"receiptId": "2", "outcome": "pending", "candidateId": "1"}
    expected = {"receiptId": "2", "outcome": outcome}
    with db.begin():
        if outcome == "returned":
            db.execute(
                text(
                    "INSERT INTO intake_decisions VALUES (1,1,'return','missing source')"
                )
            )
            expected["reason"] = "missing source"
            resource = None
        elif outcome == "published":
            db.execute(
                text("""
                INSERT INTO resources DEFAULT VALUES;
                INSERT INTO resource_versions(resource_id,revision,fingerprint,title) VALUES (2,1,'b','ABCDEF');
                UPDATE resource_addresses SET address_role='primary', resource_id=2 WHERE id=2;
                INSERT INTO posts(author_id,board_id,kind,title,publication_state,resource_id,public_revision,published_at)
                VALUES (2,1,'external','ABCDEF','public',2,1,clock_timestamp())
            """)
            )
            expected["postId"] = "2"
            resource = 2
        else:
            db.execute(
                text(
                    "UPDATE resource_addresses SET address_role='alias', resource_id=1 WHERE id=2"
                )
            )
            expected["postId"] = "1"
            resource = 1
        values = {"outcome": outcome, "resource": resource}
        db.execute(
            text(
                "UPDATE candidates SET status=:outcome, resolved_resource_id=:resource"
            ),
            values,
        )
        db.execute(
            text(
                "UPDATE intake_records SET outcome=:outcome, resource_id=:resource WHERE id=2"
            ),
            values,
        )
    assert other.get(RECEIPTS + "2").json() == expected
    assert other.get("/api/v1/receipts").json()["items"] == [
        {"receiptId": "2", "title": SIMILAR["title"], "outcome": outcome}
    ]
    assert recommend(other, SIMILAR) == expected
    assert (
        db.scalar(text("SELECT initial_outcome FROM intake_records WHERE id=2"))
        == "pending"
    )
    assert db.scalar(text("SELECT count(*) FROM intake_records")) == 2


def test_auth_input_and_headers(app, author, policy, db):
    with client_for(app) as guest:
        error(submit(guest), 401, "SESSION_EXPIRED")
    h = write_headers(author)
    for header in [{"Origin": "https://elsewhere.com"}, {"X-CSRF-Token": "wrong"}]:
        error(author.post(PATH, headers={**h, **header}, json=ITEM), 403, "FORBIDDEN")
    for field in ITEM:
        error(
            submit(author, {k: v for k, v in ITEM.items() if k != field}),
            422,
            "INVALID_INPUT",
        )
    for change in [
        {"summary": None},
        {"title": " "},
        {"source": "\x00"},
        {"reason": " \n"},
        {"draftId": None},
        {"originalUrl": "ftp://invalid"},
        {"originalUrl": "https://"},
        {"memberId": "2"},
        {"boardId": str(2**63)},
        {"seedId": "1"},
    ]:
        error(submit(author, {**ITEM, **change}), 422, "INVALID_INPUT")
    error(submit(author, dict(ITEM, boardId="42")), 404, "NOT_FOUND")
    error(submit(author, key=" "), 422, "INVALID_INPUT")
    error(submit(author, version=1), 422, "INVALID_INPUT")
    article = create(author)
    item = dict(ITEM, draftId=article.split("/")[-1])
    error(submit(author, item, version=1), 409, "DRAFT_STATE_CONFLICT")
    for bad in ["0", "-1", "1.0", "1,2"]:
        error(submit(author, item, version=bad), 422, "INVALID_INPUT")
    for name in ["Idempotency-Key", "X-Draft-Version"]:
        headers = [*write_headers(author, "try", 1).items(), (name, "1")]
        error(author.post(PATH, headers=headers, json=item), 422, "INVALID_INPUT")
    assert counts(db) == (0,) * 8


@pytest.mark.parametrize("restriction", ["new", "mute", "ban", "throttle"])
def test_eligibility(author, db, policy, restriction):
    with db.begin():
        if restriction == "new":
            db.execute(
                text("UPDATE members SET registered_at = now() - interval '167 hours'")
            )
        else:
            db.execute(
                text("""
                INSERT INTO account_restrictions(member_id,operator_id,action,reason)
                VALUES (1,1,:action,'test')
            """),
                {"action": restriction},
            )
    error(submit(author), 403, "FORBIDDEN")
    assert counts(db) == (0,) * 8
    db.execute(
        text("""
        UPDATE members SET registered_at = clock_timestamp() - interval '168 hours';
        UPDATE account_restrictions SET starts_at=now()-interval '1 hour', ends_at=now()
    """)
    )
    db.commit()
    assert recommend(author)["outcome"] == "published"

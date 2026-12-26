"""Each request uses its own connection to the same PostgreSQL schema."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app.errors import Rejected
from backend.tests.community.helpers import assert_logout_while_waiting
from backend.tests.identity.helpers import client_for, error, login

from .helpers import (
    ITEM,
    PATH,
    RECEIPTS,
    SIMILAR,
    VARIANT,
    counts,
    draft,
    recommend,
    seed,
    submit,
)


def together(left, right):
    start = Barrier(2, timeout=5)

    def run(action):
        start.wait()
        return action()

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(run, action) for action in (left, right)]
        return [job.result(timeout=10) for job in jobs]


def test_competing_equivalent_addresses(author, other, db, policy, monkeypatch):
    # Both callers have observed a miss before either tries to reserve the URL.
    misses = Barrier(2, timeout=5)
    lookup = policy.lookup

    def simultaneous_lookup(conn, url):
        result = lookup(conn, url)
        assert result is None
        misses.wait()
        return result

    monkeypatch.setattr(policy, "lookup", simultaneous_lookup)
    variant = dict(ITEM, originalUrl=VARIANT, reason="第二位推荐者")
    a, b = together(lambda: recommend(author), lambda: recommend(other, variant))
    assert {a["outcome"], b["outcome"]} == {"published", "linked"}
    assert a["postId"] == b["postId"] and a["receiptId"] != b["receiptId"]
    assert db.execute(
        text("""
        SELECT member_id, submitted_data FROM intake_records ORDER BY member_id
    """)
    ).all() == [(1, ITEM), (2, variant)]
    assert counts(db) == (1, 1, 1, 1, 0, 2, 1, 2)
    error(author.get(RECEIPTS + b["receiptId"]), 404, "NOT_FOUND")
    error(other.get(RECEIPTS + a["receiptId"]), 404, "NOT_FOUND")


def test_distinct_addresses_compete_for_first_publication(author, other, db, policy):
    a, b = together(lambda: recommend(author), lambda: recommend(other, SIMILAR))
    assert {a["outcome"], b["outcome"]} == {"published", "pending"}
    assert counts(db) == (2, 1, 1, 1, 1, 2, 1, 2)
    assert db.scalar(text("SELECT count(*) FROM candidate_matches")) == 1


def test_competing_pending_inputs(author, other, db, policy):
    recommend(author)
    a, b = together(
        lambda: recommend(author, SIMILAR, "next"), lambda: recommend(other, SIMILAR)
    )
    assert a["outcome"] == b["outcome"] == "pending"
    assert a["candidateId"] == b["candidateId"] and a["receiptId"] != b["receiptId"]
    assert counts(db) == (2, 1, 1, 1, 1, 3, 1, 3)


@pytest.mark.parametrize("different", [False, True])
def test_two_sessions_same_member_key(app, author, db, policy, different):
    with client_for(app) as phone:
        login(phone)
        a, b = together(
            lambda: submit(author),
            lambda: submit(phone, SIMILAR if different else ITEM),
        )
    if different:
        winner, loser = (a, b) if a.status_code == 200 else (b, a)
        assert winner.json()["outcome"] == "published"
        error(loser, 409, "IDEMPOTENCY_CONFLICT")
    else:
        assert a.status_code == b.status_code == 200 and a.json() == b.json()
    assert counts(db) == (1, 1, 1, 1, 0, 1, 1, 1)


@pytest.mark.parametrize("wait", ["draft", "comparison"])
def test_logout_while_blocked(app, author, db, policy, wait):
    _, item = draft(author)
    lock = (
        "SELECT id FROM posts FOR UPDATE"
        if wait == "draft"
        else "SELECT pg_advisory_xact_lock(78, 1)"
    )
    assert_logout_while_waiting(
        app,
        author,
        db,
        "POST",
        PATH,
        item,
        extra_headers={"X-Draft-Version": "1"},
        lock_sql=lock,
    )
    assert counts(db) == (0,) * 8
    assert db.scalar(text("SELECT draft_version FROM posts")) == 1


@pytest.mark.parametrize("pending", [False, True])
def test_failed_audit_rolls_back_and_allows_retry(author, db, policy, pending):
    if pending:
        recommend(author)
    path, item = draft(author, SIMILAR if pending else ITEM)
    before = counts(db)
    initial = author.get(path).json()
    db.execute(
        text("ALTER TABLE audit_logs ADD CONSTRAINT fail CHECK (false) NOT VALID")
    )
    db.commit()
    error(submit(author, item, "retry", 1), 503, "UNAVAILABLE")
    assert counts(db) == before
    assert author.get(path).json() == initial
    assert not db.scalar(text("SELECT count(*) FROM candidate_drafts"))
    assert not db.scalar(text("SELECT count(*) FROM candidate_matches"))
    assert not db.scalar(
        text("SELECT count(*) FROM request_receipts WHERE request_key='retry'")
    )
    db.execute(text("ALTER TABLE audit_logs DROP CONSTRAINT fail"))
    db.commit()
    result = recommend(author, item, "retry", 1)
    assert result["outcome"] == ("pending" if pending else "published")
    assert recommend(author, item, "retry", 1) == result


def test_seed_rows_reuse_member_flow_and_keep_operator_separate(
    author, other, db, batch, policy
):
    with db.begin():
        first = seed(db, policy, batch)
        assert first == {"receiptId": "1", "outcome": "published", "postId": "1"}
        assert seed(db, policy, batch) == first
        assert seed(db, policy, batch, "row-2", SIMILAR)["outcome"] == "pending"
        assert seed(db, policy, batch, "row-3")["outcome"] == "linked"
    with pytest.raises(Rejected) as conflict, db.begin():
        seed(db, policy, batch, item=SIMILAR)
    assert conflict.value.error.code == "IDEMPOTENCY_CONFLICT"
    assert db.execute(text("SELECT author_id, kind FROM posts")).one() == (
        None,
        "external",
    )
    assert db.execute(
        text("""
        SELECT member_id, draft_id, seed_id, submitted_data->>'reason' FROM intake_records WHERE id=1
    """)
    ).one() == (None, None, 1, "selected by team")
    assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE operator_id=2")) == 3
    assert counts(db) == (2, 1, 1, 1, 1, 3, 0, 3)
    assert other.get(RECEIPTS + "1").json() == first
    error(author.get(RECEIPTS + "1"), 404, "NOT_FOUND")
    linked = recommend(author, dict(ITEM, originalUrl=VARIANT))
    assert linked["postId"] == first["postId"] and linked["outcome"] == "linked"
    assert counts(db) == (2, 1, 1, 1, 1, 4, 0, 4)


def test_seed_needs_admin_and_callers_transaction(db, batch, policy):
    with db.begin() as transaction:
        seed(db, policy, batch)
        transaction.rollback()
    assert counts(db) == (0,) * 8
    db.execute(text("DELETE FROM member_roles WHERE role_code='admin'"))
    db.commit()
    with pytest.raises(Rejected) as denied, db.begin():
        seed(db, policy, batch)
    assert denied.value.status == 403
    assert counts(db) == (0,) * 8


@pytest.mark.parametrize("same_operator", [False, True])
def test_seed_racing_member(app, author, other, db, batch, policy, same_operator):
    def run_seed():
        with app.state.engine.begin() as conn:
            return seed(conn, policy, batch)

    browser = other if same_operator else author
    member, imported = together(lambda: recommend(browser), run_seed)
    assert {member["outcome"], imported["outcome"]} == {"published", "linked"}
    assert (
        member["postId"] == imported["postId"]
        and member["receiptId"] != imported["receiptId"]
    )
    published_by_member = int(member["outcome"] == "published")
    assert counts(db) == (1, 1, 1, 1, 0, 2, published_by_member, 2)
    expected_author = 2 if same_operator else 1
    assert db.scalar(text("SELECT author_id FROM posts")) == (
        expected_author if published_by_member else None
    )

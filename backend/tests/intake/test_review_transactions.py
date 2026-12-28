"""Review regressions using real PostgreSQL locks in the per-test schema."""

from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from sqlalchemy import text

from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import SESSION, client_for, error, headers, login

from .helpers import ITEM, SIMILAR, counts, draft, recommend, seed_payload, submit

DECIDE = "/api/v1/candidates/1/decision"
SEEDS = "/api/v1/seed-imports"
QUEUE = "/api/v1/candidates"
APPROVE = {"action": "approve", "reason": "核实为独立原文"}
RETURN = {"action": "return", "reason": "补充署名"}


def pending(author, with_draft=False):
    recommend(author)
    if with_draft:
        _, item = draft(author, SIMILAR)
        result = recommend(author, item, "send", version=1)
    else:
        result = recommend(author, SIMILAR, "send")
    assert result["candidateId"] == "1"


def restrict(db, member, action):
    db.execute(
        text("""
            INSERT INTO account_restrictions(member_id, operator_id, action, reason)
            VALUES (:member, 2, :action, 'test')
        """),
        {"member": member, "action": action},
    )
    db.commit()


def wait_for_blocked(db, count=1, *, behind=None):
    """Wait for actual waiters, not a guessed delay. Return one blocked PID."""
    blocker = behind or db.scalar(text("SELECT pg_backend_pid()"))
    deadline = monotonic() + 8
    while monotonic() < deadline:
        waiting = db.scalars(
            text("""
                SELECT DISTINCT pid FROM pg_locks
                WHERE NOT granted AND :blocker = ANY(pg_blocking_pids(pid))
            """),
            {"blocker": blocker},
        ).all()
        if len(waiting) >= count:
            return waiting[0]
        sleep(0.01)
    pytest.fail(f"Expected {count} requests waiting for backend {blocker}")


@pytest.mark.parametrize("path", [DECIDE, SEEDS])
def test_banned_admin_cannot_write(admin, author, policy, db, path):
    pending(author)
    restrict(db, 2, "ban")
    before = counts(db)
    body = APPROVE if path == DECIDE else seed_payload()
    error(admin.post(path, headers=write_headers(admin), json=body), 403, "FORBIDDEN")
    assert counts(db) == before
    assert not db.scalar(text("SELECT count(*) FROM seed_imports"))
    assert not db.scalar(text("SELECT count(*) FROM intake_decisions"))


@pytest.mark.parametrize("stage", ["decision", "batch", "second-row"])
def test_admin_logout_while_waiting(app, admin, author, policy, db, stage):
    body, path = seed_payload(), SEEDS
    if stage == "decision":
        pending(author, with_draft=True)
        body, path = APPROVE, DECIDE
        lock = "SELECT id FROM candidates WHERE id=1 FOR UPDATE"
    elif stage == "batch":
        lock = "SELECT id FROM members WHERE id=2 FOR NO KEY UPDATE"
    else:
        db.execute(
            text("INSERT INTO resource_addresses(normalized_url) VALUES (:url)"),
            {"url": body["items"][1]["originalUrl"]},
        )
        db.commit()
        lock = "SELECT id FROM resource_addresses FOR UPDATE"

    h = write_headers(admin, "queued")
    h["Cookie"] = "df_session=" + admin.cookies["df_session"]
    with client_for(app) as browser, ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text(lock))
            job = pool.submit(browser.post, path, headers=h, json=body)
            wait_for_blocked(db)
            before = counts(db)
            assert admin.delete(SESSION, headers=headers(admin)).status_code == 204
        error(job.result(timeout=10), 401, "SESSION_EXPIRED")
    assert counts(db) == before
    assert not db.scalar(text("SELECT count(*) FROM intake_decisions"))
    if stage == "second-row":
        assert db.scalars(text("SELECT input_key FROM intake_records")).all() == ["row-1"]
        login(admin, {"login": "bob", "password": "bob-only"})
        result = admin.post(path, headers=write_headers(admin, "queued"), json=body)
        assert result.status_code == 200 and result.json()["receipts"][0]["receiptId"] == "1"
        assert counts(db)[3:6] == (2, 0, 2)
        assert db.scalar(text("SELECT count(*) FROM seed_imports")) == 1
    else:
        assert not db.scalar(text("SELECT count(*) FROM seed_imports"))


@pytest.mark.parametrize("with_draft", [False, True])
def test_author_loses_external_eligibility(admin, author, policy, db, with_draft):
    pending(author, with_draft)
    restrict(db, 1, "throttle")
    before = counts(db)
    error(admin.post(DECIDE, headers=write_headers(admin), json=APPROVE), 409, "STATE_CONFLICT")
    assert counts(db) == before
    assert db.scalar(text("SELECT status FROM candidates")) == "pending"
    assert not db.scalar(text("SELECT count(*) FROM intake_decisions"))
    if with_draft:
        assert author.get("/api/v1/drafts/2").json()["state"] == "pending"
    result = admin.post(DECIDE, headers=write_headers(admin, "return"), json=RETURN)
    assert result.json()["outcome"] == "returned"


def test_two_admin_contributors(admin, author, policy, db):
    pending(author, with_draft=True)
    _, item = draft(admin, SIMILAR)
    assert recommend(admin, item, "bob-send", version=1)["candidateId"] == "1"
    with db.begin():
        db.execute(text("INSERT INTO member_roles VALUES (1, 'admin')"))
    a, b = write_headers(author, "approve"), write_headers(admin, "return")
    with ThreadPoolExecutor(2) as pool:
        with db.begin():
            # Release both initial candidate reads at once. Locking each
            # reviewer first would leave the transactions waiting on each other.
            db.execute(text("LOCK TABLE candidates IN ACCESS EXCLUSIVE MODE"))
            left = pool.submit(author.post, DECIDE, headers=a, json=APPROVE)
            right = pool.submit(admin.post, DECIDE, headers=b, json=RETURN)
            wait_for_blocked(db, 2)
        responses = [job.result(timeout=10) for job in (left, right)]
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 1
    assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE target_kind='candidate'")) == 1


def matching_seed(admin, author):
    # A and C have dissimilar summaries. B has no summary, matches A at 4/5
    # and C at 5/5. B is a seed so approval doesn't hold the C author's lock.
    recommend(author, dict(ITEM, summary="first topic profiling memory"))
    batch = seed_payload()
    batch["items"] = [dict(batch["items"][0], title=SIMILAR["title"])]
    res = admin.post(SEEDS, headers=write_headers(admin, "seed"), json=batch)
    assert res.json()["receipts"][0]["candidateId"] == "1"
    return dict(SIMILAR, summary="trace data network latency")


def test_concurrent_submission_sees_approval(admin, author, policy, db):
    item = matching_seed(admin, author)
    h = write_headers(admin, "approve")
    with ThreadPoolExecutor(2) as pool:
        with db.begin():
            # Block the decision INSERT after the new version has been written.
            db.execute(text("LOCK TABLE intake_decisions IN SHARE MODE"))
            approval = pool.submit(admin.post, DECIDE, headers=h, json=APPROVE)
            reviewer = wait_for_blocked(db)
            incoming = pool.submit(submit, author, item, "third")
            wait_for_blocked(db, behind=reviewer)
        assert approval.result(timeout=10).json()["outcome"] == "published"
        assert incoming.result(timeout=10).json()["outcome"] == "pending"
    assert counts(db)[3] == 2
    assert db.scalar(text("SELECT resource_id FROM candidate_matches WHERE candidate_id=2")) == 2


def test_new_match_requires_another_review(admin, author, policy, db):
    item = matching_seed(admin, author)
    assert recommend(author, item, "third")["outcome"] == "published"
    before = counts(db)
    error(admin.post(DECIDE, headers=write_headers(admin), json=APPROVE), 409, "STATE_CONFLICT")
    assert counts(db) == before
    candidate = admin.get(QUEUE, params={"status": "pending"}).json()["items"][0]
    assert [m["resourceId"] for m in candidate["matches"]] == ["1", "2"]
    assert "5/5" in candidate["reason"]
    link = {"action": "link", "reason": "同一原文", "resourceId": "2"}
    result = admin.post(DECIDE, headers=write_headers(admin, "link"), json=link)
    assert result.json() == {"receiptId": "2", "outcome": "linked", "postId": "2"}
    assert counts(db)[3] == 2


def test_unavailable_comparison_never_publishes(app, admin, author, policy, db):
    pending(author)
    before = counts(db)
    app.state.intake_policy = None
    h = write_headers(admin, "approve")
    error(admin.post(DECIDE, headers=h, json=APPROVE), 503, "DEDUP_UNAVAILABLE")
    assert counts(db) == before
    assert db.scalar(text("SELECT status FROM candidates")) == "pending"
    app.state.intake_policy = policy
    assert admin.post(DECIDE, headers=h, json=APPROVE).json()["outcome"] == "published"


def test_seed_row_key_byte_limit_applies_before_batch(admin, policy, db):
    batch = seed_payload()
    key = "行" * 866 + "ab"
    batch["items"][1]["rowKey"] = key + "c"
    h = write_headers(admin, "same")
    error(admin.post(SEEDS, headers=h, json=batch), 422, "INVALID_INPUT")
    assert counts(db) == (0,) * 8
    assert not db.scalar(text("SELECT count(*) FROM seed_imports"))
    batch["items"][1]["rowKey"] = key
    result = admin.post(SEEDS, headers=h, json=batch)
    assert result.status_code == 200
    assert admin.post(SEEDS, headers=h, json=batch).json() == result.json()
    assert counts(db)[3:6] == (2, 0, 2)


def test_candidate_keyword_is_literal(admin, author, policy):
    recommend(author)
    recommend(author, dict(SIMILAR, summary="50% a_b"), "send")
    for q in ("abc", "50%", "A_B"):
        assert len(admin.get(QUEUE, params={"q": q}).json()["items"]) == 1
    for q in ("A_C", "ABC%", "a\\"):
        assert admin.get(QUEUE, params={"q": q}).json()["items"] == []
    error(admin.get(QUEUE, params={"q": "\x00"}), 422, "INVALID_INPUT")

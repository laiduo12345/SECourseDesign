"""I2-K05: HTTP, PostgreSQL transactions and the actual intake/dedup policies."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import text

from backend.app.feed_identity import feed_fingerprint
from backend.app.intake import review
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import error

from .helpers import ITEM, SIMILAR, VARIANT, counts, draft, recommend
from .test_harvest_intake import SNAPSHOT, receive, stage
from .test_harvest_intake import feeds as feeds
from .test_review_transactions import wait_for_blocked

QUEUE = "/api/v1/candidates"
EDIT = "/candidates/{candidateId}"
BATCH = "/candidate-decisions"
METADATA = {
    "version": 1, "title": "索引调优", "boardId": "1", "source": "核对后的来源",
    "attribution": "作者甲", "originalUrl": "https://EXAMPLE.org/B?utm_medium=weekly#ref",
}


def put(admin, cid="1", body=METADATA, key="edit"):
    return admin.put(f"{QUEUE}/{cid}", headers=write_headers(admin, key), json=body)


def item(cid, action="approve", version=1, **extra):
    return {
        "candidateId": str(cid), "version": version,
        "decision": {"action": action, "reason": "核实原文", **extra},
    }


def post(admin, *rows, key="batch"):
    return admin.post(
        "/api/v1" + BATCH, headers=write_headers(admin, key), json={"items": rows}
    )


def results(admin, *rows, key="batch"):
    response = check_response(post(admin, *rows, key=key), BATCH, 200)
    assert [r["candidateId"] for r in response["items"]] == [r["candidateId"] for r in rows]
    return [r["result"] for r in response["items"]]


def missing(feeds, **fields):
    raw = {**SNAPSHOT, "originalUrl": None, **fields}
    run = stage(feeds, raw, source=2)
    assert receive(feeds, run)["outcome"] == "pending"
    return run


def test_contract_and_permissions(app, author, admin, feeds, policy, db):
    assert_contract(app, [EDIT, BATCH], ["CandidateEdit"])
    missing(feeds)
    for fn in (lambda who: put(who), lambda who: post(who, item(1))):
        error(fn(author), 403, "FORBIDDEN")
    bad = {k: v for k, v in METADATA.items() if k != "version"}
    error(put(admin, body=bad), 422, "INVALID_INPUT")
    bad_row = item(1)
    del bad_row["version"]
    error(post(admin, bad_row), 422, "INVALID_INPUT")
    for value in (0, -1, True, "1", None, 1.3):
        error(put(admin, body=dict(METADATA, version=value)), 422, "INVALID_INPUT")
        error(post(admin, item(1, version=value)), 422, "INVALID_INPUT")
    error(put(admin, body=dict(METADATA, boardId="999")), 404, "NOT_FOUND")
    error(put(admin, body=dict(METADATA, originalUrl="ftp://host/x")), 422, "INVALID_INPUT")
    error(post(admin, item(1, "return", reason="  ")), 422, "INVALID_INPUT")
    assert db.scalar(text("SELECT review_version FROM candidates")) == 1
    assert counts(db)[3] == 0
    assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 0


def test_complete_rechecks_version_and_publishes_verified_metadata(
    feeds, admin, author, policy, db
):
    run = missing(feeds, boardId=None, title=None)
    initial = receive(feeds, run)
    assert results(admin, item(1))[0]["code"] == "INVALID_INPUT"
    assert author.get("/api/v1/posts").json()["items"] == []
    body = dict(METADATA, summary="实测摘要")
    edited = check_response(put(admin, body=body), EDIT, 200)
    assert edited["status"] == "pending" and edited["version"] == 2
    assert edited["originalUrl"] == "https://example.org/B"
    assert edited["inputs"][0]["runId"] == str(run)
    assert edited["source"] == body["source"] and edited["attribution"] == "作者甲"
    assert policy.comparisons[-1] == ("索引调优", "实测摘要")
    assert receive(feeds, run) == initial
    error(put(admin, body=dict(body, title="改写")), 409, "IDEMPOTENCY_CONFLICT")
    error(put(admin, key="stale"), 409, "STATE_CONFLICT")
    assert results(admin, item(1), key="stale")[0]["code"] == "STATE_CONFLICT"
    ok = item(1, version=2)
    approved = results(admin, ok, key="publish")
    assert approved == [{"receiptId": "1", "outcome": "published", "postId": "1"}]
    before = counts(db)
    assert results(admin, ok, key="publish") == approved
    assert results(admin, item(1))[0]["code"] == "INVALID_INPUT"
    assert put(admin, body=body).json() == edited
    assert receive(feeds, run) == approved[0]
    assert counts(db) == before
    assert db.execute(text("""
        SELECT i.submitted_data = h.snapshot, i.original_url, i.initial_outcome, i.outcome
        FROM intake_records i JOIN harvest_items h USING (run_id, input_key)
    """)).one() == (True, None, "pending", "published")
    entry = author.get("/api/v1/posts").json()["items"][0]
    assert (entry["boardId"], entry["title"], entry["externalAuthor"], entry["source"]) == (
        "1", "索引调优", "作者甲", "核对后的来源"
    )
    assert entry["excerpt"] == "实测摘要" and entry["quality"] == "normal"
    assert db.execute(text("""
        SELECT action, operator_id, before_data->>'status', after_data->>'status',
               after_data->'runIds' FROM audit_logs WHERE target_kind='candidate' ORDER BY id
    """)).all() == [
        ("completeCandidate", 2, "pending", "pending", ["1"]),
        ("approve", 2, "pending", "published", ["1"]),
    ]


def test_complete_links_existing_and_reuses_alias(feeds, admin, author, policy, db):
    recommend(author)
    recommend(author, SIMILAR, "similar")
    assert results(admin, item(1, "link", resourceId="1"))[0]["outcome"] == "linked"
    for index, url in enumerate([VARIANT, METADATA["originalUrl"]], 2):
        run = missing(feeds)
        response = put(admin, str(index), dict(METADATA, originalUrl=url))
        result = check_response(response, EDIT, 200)
        assert result["status"] == "linked"
        assert receive(feeds, run)["postId"] == "1"
    assert counts(db)[:4] == (2, 1, 1, 1)
    assert db.scalars(text("SELECT address_role FROM resource_addresses ORDER BY id")).all() == [
        "primary", "alias",
    ]


def test_merge_preserves_target_input_and_rejects_stale_decision(
    feeds, admin, author, policy, db
):
    # The moved receipt predates the member recommendation. The member must
    # remain the author and their own board and contributor checks must apply.
    run = missing(feeds, boardId=None)
    recommend(author)
    member = recommend(author, SIMILAR, "pending")
    merged = check_response(put(admin), EDIT, 200)
    assert merged["status"] == "merged" and merged["mergedInto"] == member["candidateId"]
    assert merged["inputs"][0]["runId"] == str(run)
    assert receive(feeds, run) == {
        "receiptId": "1", "outcome": "pending", "candidateId": "1", "mergedInto": "2",
    }
    target = admin.get(QUEUE + "?status=pending").json()["items"][0]
    assert target["version"] == 2 and target["receiptIds"] == ["1", "3"]
    assert target["boardId"] == "1" and target["submittedReason"] == ITEM["reason"]
    assert results(admin, item(2))[0]["code"] == "STATE_CONFLICT"
    published = results(admin, item(2, version=2), key="fresh")[0]
    assert published["receiptId"] == "3"
    assert receive(feeds, run)["postId"] == published["postId"]
    assert db.execute(text("""
        SELECT author_id, board_id, title FROM posts WHERE resource_id = 2
    """)).one() == (1, 1, SIMILAR["title"])
    assert db.execute(text("""
        SELECT original_candidate_id, candidate_id, initial_outcome, outcome
        FROM intake_records WHERE id=1
    """)).one() == (1, 2, "pending", "published")


def test_mixed_batch_and_replay(feeds, admin, author, db, policy):
    recommend(author)
    recommend(author, dict(ITEM, originalUrl="https://example.org/mirror"), "member")
    same_title = dict(SNAPSHOT, originalUrl="https://example.org/independent")
    second = stage(feeds, same_title)
    assert receive(feeds, second)["outcome"] == "pending"
    missing(feeds)
    returned = missing(feeds)
    rows = [
        item(1, "link", resourceId="1"), item(3), item(2),
        item(4, "return", reason="缺少署名"), item(2, "return"), item(999),
    ]
    sample = Path(__file__).resolve().parents[3] / "api/examples/i2/intake.json"
    case = json.loads(sample.read_text("utf-8"))["mixed"]
    assert case["body"] == {"items": rows}
    first = results(admin, *rows)
    assert first == [entry["result"] for entry in case["response"]["items"]]
    assert [v.get("outcome") or v["code"] for v in first] == [
        "linked", "INVALID_INPUT", "published", "returned", "STATE_CONFLICT", "NOT_FOUND",
    ]
    assert first[0]["postId"] == "1" and first[2]["postId"] == "2"
    assert receive(feeds, returned)["reason"] == "缺少署名"
    before = counts(db)
    assert results(admin, *rows) == first
    assert counts(db) == before
    assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 3
    assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE target_kind='candidate'")) == 3
    assert db.scalar(text("SELECT count(*) FROM intake_records WHERE initial_outcome='pending'")) == 4
    error(post(admin, *reversed(rows)), 409, "IDEMPOTENCY_CONFLICT")
    alias = recommend(author, dict(ITEM, originalUrl="https://example.org/mirror"), "again")
    assert alias["outcome"] == "linked" and alias["postId"] == "1"
    assert len(author.get("/api/v1/posts").json()["items"]) == 2
    assert counts(db)[3] == 2
    control = stage(feeds, dict(SNAPSHOT, title="完全无关", originalUrl="https://example.org/control"))
    assert receive(feeds, control)["outcome"] == "published"
    assert counts(db)[3] == 3


@pytest.mark.parametrize("change", ["enabled = false", "feed_url = 'https://other.example/rss'"])
def test_approval_still_checks_original_subscription(feeds, admin, policy, db, change):
    missing(feeds, feedFingerprint=feed_fingerprint("atom", "https://feed.example.org/atom"))
    check_response(put(admin), EDIT, 200)
    with db.begin():
        db.execute(text(f"UPDATE sources SET {change} WHERE id = 2"))
    rejected, returned = results(admin, item(1, version=2), item(1, "return", 2))
    assert rejected["code"] == "STATE_CONFLICT"
    assert returned["outcome"] == "returned"
    assert counts(db)[3] == 0


def test_drafts_move_and_return_to_owner(feeds, admin, author, db, policy):
    recommend(author)
    path, sending = draft(author, SIMILAR)
    recommend(author, sending, "pending", version=1)
    target = missing(feeds)
    check_response(
        put(admin, "2", dict(METADATA, originalUrl="https://example.org/c")), EDIT, 200
    )
    merged = check_response(
        put(admin, "1", dict(METADATA, originalUrl="https://example.org/c")), EDIT, 200
    )
    assert merged["status"] == "merged"
    with db.begin():
        assert db.scalar(text("SELECT candidate_id FROM candidate_drafts")) == 2
    assert author.get(path).json()["state"] == "pending"
    assert results(admin, item(2, "return", 3))[0]["outcome"] == "returned"
    returned = author.get(path).json()
    assert returned["state"] == "draft"
    assert returned["content"]["title"] == SIMILAR["title"]
    assert returned["content"]["bodyMarkdown"] == "private notes"
    assert receive(feeds, target)["reason"] == "核实原文"
    assert counts(db)[3] == 1


def test_new_match_commits_evidence_but_not_publication(feeds, admin, policy, db):
    missing(feeds)
    edited = check_response(put(admin), EDIT, 200)
    assert edited["matches"] == []
    different_url = dict(SNAPSHOT, title=METADATA["title"])
    assert receive(feeds, stage(feeds, different_url))["outcome"] == "published"
    assert results(admin, item(1, version=2))[0]["code"] == "STATE_CONFLICT"
    current = admin.get(QUEUE).json()["items"][0]
    assert current["status"] == "pending" and current["version"] == 3
    assert current["matches"][0]["resourceId"] == "1"
    assert results(admin, item(1, "link", 3, resourceId="1"), key="new")[0]["postId"] == "1"
    assert counts(db)[3] == 1


def test_completion_recomputes_matches_and_keeps_prior_evidence(feeds, admin, policy, db):
    assert receive(feeds, stage(feeds))["outcome"] == "published"
    missing(feeds, title="other")
    edited = check_response(put(admin, body=dict(METADATA, title="ABCDEF")), EDIT, 200)
    assert edited["matches"] == [{"resourceId": "1", "similarity": 0.8, "title": "ABCDE"}]
    assert db.scalar(text("SELECT matched_revision FROM candidate_matches")) == 1
    updated = check_response(put(admin, body=dict(METADATA, version=2), key="again"), EDIT, 200)
    assert updated["matches"] == []
    assert db.scalar(text("""
        SELECT before_data->'matches' FROM audit_logs
        WHERE target_kind='candidate' ORDER BY id DESC LIMIT 1
    """)) == edited["matches"]


def test_concurrent_reviewers_have_one_winner(feeds, admin, author, policy, db):
    missing(feeds)
    check_response(put(admin), EDIT, 200)
    with db.begin():
        db.execute(text("INSERT INTO member_roles VALUES (1, 'admin')"))
    with ThreadPoolExecutor(2) as pool:
        with db.begin():
            db.execute(text("LOCK TABLE candidates IN ACCESS EXCLUSIVE MODE"))
            left = pool.submit(results, admin, item(1, version=2))
            right = pool.submit(results, author, item(1, "return", 2))
            wait_for_blocked(db, 2)
        replies = [job.result(timeout=10)[0] for job in (left, right)]
    assert sum(r.get("code") == "STATE_CONFLICT" for r in replies) == 1
    assert sum(r.get("outcome") in ("published", "returned") for r in replies) == 1
    assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 1
    assert db.scalar(text("""
        SELECT count(*) FROM audit_logs WHERE target_kind='candidate' AND action<>'completeCandidate'
    """)) == 1


def test_database_error_rolls_back_only_one_row(feeds, admin, db, policy):
    missing(feeds)
    missing(feeds)
    missing(feeds)
    check_response(put(admin, cid="2"), EDIT, 200)
    with db.begin():
        # Raise at audit time after inserting the resource, post and decision.
        db.execute(text("""
            ALTER TABLE audit_logs ADD CONSTRAINT reject_second_approval
            CHECK (NOT (target_kind='candidate' AND target_key='2' AND action='approve'))
        """))
    first, failed, last = results(admin, item(1, "return"), item(2, version=2), item(3, "return"))
    assert first["outcome"] == last["outcome"] == "returned"
    assert failed["code"] == "UNAVAILABLE"
    assert counts(db)[1:4] == (0, 0, 0)
    assert db.scalars(text("SELECT status FROM candidates ORDER BY id")).all() == [
        "returned", "pending", "returned",
    ]
    assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 2


def test_lost_access_between_rows_and_restart(feeds, admin, policy, db, monkeypatch):
    missing(feeds)
    missing(feeds)
    original = review.decide_candidate

    def revoke(db, **kwargs):
        if kwargs["candidate_id"] == 2:
            with db.engine.begin() as control:
                control.execute(text("DELETE FROM member_roles WHERE role_code='admin'"))
        return original(db, **kwargs)

    rows = [item(1, "return"), item(2, "return")]
    with monkeypatch.context() as patch:
        patch.setattr(review, "decide_candidate", revoke)
        error(post(admin, *rows), 403, "FORBIDDEN")
    with db.begin():
        assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 1
        db.execute(text("INSERT INTO member_roles VALUES (2, 'admin')"))
    assert [r["outcome"] for r in results(admin, *rows)] == ["returned", "returned"]
    assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE target_kind='candidate'")) == 2


def test_changed_match_revision_requires_fresh_review(feeds, admin, policy, db):
    receive(feeds, stage(feeds))
    missing(feeds, title="ABCDEF")
    response = put(admin, body=dict(METADATA, title="ABCDEF"))
    assert response.json()["matches"][0]["title"] == "ABCDE"
    receive(feeds, stage(feeds, dict(SNAPSHOT, title="ABCDEF")))
    assert results(admin, item(1, version=2))[0]["code"] == "STATE_CONFLICT"
    refreshed = admin.get(QUEUE).json()["items"][0]
    assert refreshed["version"] == 3
    assert refreshed["matches"] == [{"resourceId": "1", "title": "ABCDEF", "similarity": 1.0}]
    assert db.scalar(text("SELECT matched_revision FROM candidate_matches")) == 2
    assert counts(db)[3] == 1


def test_replay_does_not_reveal_hidden_post(feeds, admin, policy, db):
    missing(feeds)
    check_response(put(admin), EDIT, 200)
    row = item(1, version=2)
    assert results(admin, row)[0]["postId"] == "1"
    with db.begin():
        db.execute(text("UPDATE posts SET publication_state='hidden' WHERE id = 1"))
    assert results(admin, row) == [{"receiptId": "1", "outcome": "published"}]
    with db.begin():
        db.execute(text("DELETE FROM member_roles WHERE role_code='admin'"))
    error(post(admin, row), 403, "FORBIDDEN")
    error(put(admin), 403, "FORBIDDEN")

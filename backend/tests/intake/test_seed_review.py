"""I1-18 / #79: seed batches, candidate queue and single-candidate decisions."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from backend.tests.community.helpers import check_response
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import error

from .helpers import ITEM, SIMILAR, URL, draft, recommend

SEED_PATH = "/seed-imports"
CANDIDATES = "/candidates"
DECISION = "/candidates/{candidateId}/decision"


@pytest.fixture
def admin(other, db):
    """The `other` browser is bob (member id 2); grant only the admin role."""
    with db.begin():
        db.execute(
            text("""
                INSERT INTO roles(code, name) VALUES ('admin', '管理员')
                ON CONFLICT (code) DO NOTHING
            """)
        )
        db.execute(
            text("""
                INSERT INTO member_roles(member_id, role_code) VALUES (2, 'admin')
                ON CONFLICT DO NOTHING
            """)
        )
    return other


def seed_payload(reason="团队遴选：数据库案例"):
    return {
        "reason": reason,
        "items": [
            {
                "rowKey": "row-1",
                "originalUrl": "https://example.org/seed/alpha",
                "title": "种子文章甲",
                "source": "团队资料",
                "boardId": "1",
            },
            {
                "rowKey": "row-2",
                "originalUrl": "https://example.org/seed/beta",
                "title": "种子文章乙",
                "source": "团队资料",
                "boardId": "1",
            },
        ],
    }


def _pending_candidate(author, admin):
    """Publish ABCDE, then submit ABCDEF from an external draft as a pending candidate."""
    first = recommend(author)
    draft_path, item = draft(author, SIMILAR)
    pending = recommend(author, item, "send-review", version=1)
    assert first["outcome"] == "published"
    assert pending["outcome"] == "pending" and pending["candidateId"] == "1"
    return first, draft_path, item, pending


def test_seed_batch_replays_and_member_alias_links(admin, author, policy, db):
    payload = seed_payload()
    response = admin.post(
        "/api/v1" + SEED_PATH, headers=write_headers(admin, "seed-batch-1"), json=payload
    )
    result = check_response(response, SEED_PATH, 200)
    assert [r["outcome"] for r in result["receipts"]] == ["published", "published"]
    assert [r["postId"] for r in result["receipts"]] == ["1", "2"]
    assert result["receipts"][0]["receiptId"] == "1"
    assert result["receipts"][1]["receiptId"] == "2"

    # Same request key and payload: same receipts, no new seed rows, posts or audit.
    again = check_response(
        admin.post(
            "/api/v1" + SEED_PATH,
            headers=write_headers(admin, "seed-batch-1"),
            json=payload,
        ),
        SEED_PATH,
        200,
    )
    assert again == result
    row = db.execute(
        text("""
            SELECT s.operator_id, s.reason,
                   (SELECT count(*) FROM seed_imports),
                   (SELECT count(*) FROM intake_records WHERE seed_id = s.id),
                   (SELECT count(*) FROM posts WHERE publication_state = 'public'),
                   (SELECT count(*) FROM posts WHERE author_id IS NULL AND publication_state = 'public')
            FROM seed_imports s
        """)
    ).one()
    assert tuple(row) == (2, "团队遴选：数据库案例", 1, 2, 2, 2)

    # The same key cannot silently bind a different batch.
    changed = seed_payload("另一批理由")
    error(
        admin.post(
            "/api/v1" + SEED_PATH,
            headers=write_headers(admin, "seed-batch-1"),
            json=changed,
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )

    # A member uses the tracking-parameter variant of a seed address: linked to
    # the same public post, with an independent intake record and receipt.
    variant = "https://EXAMPLE.org/seed/alpha?utm_source=feed#part"
    linked = recommend(author, dict(ITEM, originalUrl=variant, title="不同标题"))
    assert linked == {"receiptId": "3", "outcome": "linked", "postId": "1"}
    assert db.scalar(
        text("SELECT count(*) FROM posts WHERE publication_state = 'public'")
    ) == 2
    assert db.execute(
        text("""
            SELECT a.normalized_url, a.address_role, a.resource_id,
                   i.original_url, i.initial_outcome, i.outcome
            FROM intake_records i JOIN resource_addresses a ON a.id = i.address_id
            WHERE i.id = 3
        """)
    ).one() == (
        "https://example.org/seed/alpha",
        "primary",
        1,
        variant,
        "linked",
        "linked",
    )
    assert db.execute(
        text("""
            SELECT submitted_data->>'reason' FROM intake_records WHERE seed_id = 1 ORDER BY id LIMIT 1
        """)
    ).scalar_one() == "团队遴选：数据库案例"


def test_seed_batch_is_admin_only_and_validates_rows(admin, author, policy, db):
    error(
        author.post(
            "/api/v1" + SEED_PATH,
            headers=write_headers(author, "member-seed"),
            json=seed_payload(),
        ),
        403,
        "FORBIDDEN",
    )
    assert db.scalar(text("SELECT count(*) FROM seed_imports")) == 0
    assert db.scalar(text("SELECT count(*) FROM intake_records")) == 0

    bad = seed_payload()
    bad["items"][1]["rowKey"] = "row-1"
    error(
        admin.post(
            "/api/v1" + SEED_PATH, headers=write_headers(admin, "duplicate-row"), json=bad
        ),
        422,
        "INVALID_INPUT",
    )
    assert db.scalar(text("SELECT count(*) FROM seed_imports")) == 0

    missing_board = seed_payload()
    missing_board["items"][0]["boardId"] = "999"
    error(
        admin.post(
            "/api/v1" + SEED_PATH,
            headers=write_headers(admin, "missing-board"),
            json=missing_board,
        ),
        404,
        "NOT_FOUND",
    )
    assert db.scalar(text("SELECT count(*) FROM seed_imports")) == 0
    assert db.scalar(text("SELECT count(*) FROM posts")) == 0


def test_candidate_queue_link_alias_and_replay(admin, author, policy, db):
    first, draft_path, item, pending = _pending_candidate(author, admin)
    page = check_response(admin.get("/api/v1" + CANDIDATES, params={"status": "pending"}), CANDIDATES, 200)
    assert len(page["items"]) == 1
    candidate = page["items"][0]
    assert candidate["candidateId"] == "1"
    assert candidate["status"] == "pending"
    assert candidate["title"] == "ABCDEF"
    assert candidate["originalUrl"] == "https://example.org/B"
    assert candidate["boardId"] == "1"
    assert candidate["submittedReason"] == SIMILAR["reason"]
    assert candidate["matches"] == [
        {"resourceId": "1", "title": "ABCDE", "similarity": 0.8}
    ]
    assert candidate["receiptIds"] == ["2"]
    assert "4/5" in candidate["reason"]

    error(author.get("/api/v1" + CANDIDATES), 403, "FORBIDDEN")
    error(admin.get("/api/v1" + CANDIDATES, params={"status": "bogus"}), 422, "INVALID_INPUT")
    assert admin.get("/api/v1" + CANDIDATES, params={"q": "不存在"}).json()["items"] == []

    decision = {"action": "link", "resourceId": "1", "reason": "确认重复原文"}
    linked = check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "link-1"),
            json=decision,
        ),
        DECISION,
        200,
    )
    assert linked == {"receiptId": "2", "outcome": "linked", "postId": "1"}

    assert author.get(draft_path).json()["state"] == "draft"
    assert author.get(draft_path).json()["version"] == 3
    restored = author.get(draft_path).json()["content"]
    assert restored["kind"] == "external"
    assert restored["title"] == "ABCDEF"
    assert restored["originalUrl"] == "https://example.org/B"
    row = db.execute(
        text("""
            SELECT a.normalized_url, a.address_role, a.resource_id,
                   c.status, c.resolved_resource_id, i.outcome, i.initial_outcome,
                   i.resource_id
            FROM candidates c
            JOIN resource_addresses a ON a.id = c.address_id
            JOIN intake_records i ON i.candidate_id = c.id
            WHERE c.id = 1 AND i.id = 2
        """)
    ).one()
    assert tuple(row) == (
        "https://example.org/B",
        "alias",
        1,
        "linked",
        1,
        "linked",
        "pending",
        1,
    )
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'")) == 1
    assert db.scalar(text("SELECT count(*) FROM candidate_drafts WHERE candidate_id = 1")) == 0
    decision_row = db.execute(
        text("""
            SELECT reviewer_id, outcome, reason FROM intake_decisions WHERE candidate_id = 1
        """)
    ).one()
    assert tuple(decision_row) == (2, "link", "确认重复原文")
    audit = db.execute(
        text("""
            SELECT operator_id, action, reason, before_data->>'status', after_data->>'status'
            FROM audit_logs WHERE target_kind = 'candidate' AND target_key = '1'
        """)
    ).one()
    assert tuple(audit) == (2, "link", "确认重复原文", "pending", "linked")

    # Replaying the same decision under a new request key reuses the first result.
    replay = check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "link-2"),
            json=decision,
        ),
        DECISION,
        200,
    )
    assert replay == linked
    assert db.scalar(text("SELECT count(*) FROM intake_decisions WHERE candidate_id = 1")) == 1
    assert db.scalar(
        text("SELECT count(*) FROM audit_logs WHERE target_kind = 'candidate' AND target_key = '1'")
    ) == 1

    # A different decision after the first valid one is a state conflict.
    error(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "different"),
            json={"action": "approve", "reason": "改判"},
        ),
        409,
        "STATE_CONFLICT",
    )
    # Re-recommending the now-alias URL still points at the original post.
    again = recommend(author, dict(ITEM, originalUrl="https://example.org/B", title="再次推荐"), "alias-again")
    assert again == {"receiptId": "3", "outcome": "linked", "postId": "1"}
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'")) == 1


def test_candidate_approve_publishes_origin_and_restores_other_drafts(admin, author, policy, db):
    first = recommend(author)
    author_draft, author_item = draft(author, SIMILAR)
    first_pending = recommend(author, author_item, "author-send", version=1)
    assert first_pending["candidateId"] == "1"

    # bob (admin) submits his own external draft to the same pending address.
    bob_item = dict(SIMILAR, reason="另一位成员也推荐了它")
    bob_draft, bob_payload = draft(admin, bob_item)
    bob_pending = recommend(admin, bob_payload, "bob-send", version=1)
    assert bob_pending["candidateId"] == "1" and bob_pending["receiptId"] == "3"

    approve = {"action": "approve", "reason": "核实为独立原文"}
    published = check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "approve-1"),
            json=approve,
        ),
        DECISION,
        200,
    )
    assert published == {"receiptId": "2", "outcome": "published", "postId": "2"}

    # All candidate receipts now point at the same published result.
    second_receipt = admin.get("/api/v1/receipts/3").json()
    assert second_receipt == {"receiptId": "3", "outcome": "published", "postId": "2"}
    assert db.execute(
        text("""
            SELECT status, (SELECT count(*) FROM posts WHERE publication_state = 'public'),
                   (SELECT count(*) FROM resource_versions WHERE resource_id = c.resolved_resource_id)
            FROM candidates c WHERE id = 1
        """)
    ).one() == ("published", 2, 1)
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'")) == 2
    assert db.execute(
        text("""
            SELECT i.outcome, i.resource_id, i.initial_outcome
            FROM intake_records i WHERE i.candidate_id = 1 ORDER BY i.id
        """)
    ).all() == [("published", 2, "pending"), ("published", 2, "pending")]
    assert db.execute(
        text("""
            SELECT p.author_id, p.publication_state, p.draft_version
            FROM posts p WHERE p.id IN (2, 3) ORDER BY p.id
        """)
    ).all() == [(1, "public", 2), (2, "draft", 3)]
    assert db.scalar(text("SELECT count(*) FROM posts WHERE id = 3 AND publication_state = 'draft'")) == 1
    assert db.scalar(text("SELECT count(*) FROM candidate_drafts WHERE candidate_id = 1")) == 0

    # Replay under another key returns the original receipt and writes nothing.
    assert check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "approve-replay"),
            json=approve,
        ),
        DECISION,
        200,
    ) == published
    assert db.scalar(text("SELECT count(*) FROM intake_decisions")) == 1
    assert db.scalar(
        text("SELECT count(*) FROM audit_logs WHERE target_kind = 'candidate' AND target_key = '1'")
    ) == 1
    # One publish action for the baseline ABCDE post, one for the approved draft.
    assert db.scalar(text("SELECT count(*) FROM publication_actions")) == 2


def test_candidate_approve_creates_new_seed_post_when_no_draft(admin, author, policy, db):
    recommend(author)  # baseline ABCDE at /A, post 1
    payload = {
        "reason": "种子批次",
        "items": [
            {
                "rowKey": "seed-candidate",
                "originalUrl": "https://example.org/C",
                "title": "ABCDEF",
                "source": "团队资料",
                "boardId": "1",
            }
        ],
    }
    seed_result = check_response(
        admin.post("/api/v1/seed-imports", headers=write_headers(admin, "seed-pending"), json=payload),
        SEED_PATH,
        200,
    )
    assert seed_result["receipts"][0]["outcome"] == "pending"
    candidate_id = seed_result["receipts"][0]["candidateId"]
    assert candidate_id == "1"
    assert admin.get("/api/v1/candidates", params={"status": "pending"}).json()["items"][0]["receiptIds"] == ["2"]

    approved = check_response(
        admin.post(
            f"/api/v1/candidates/{candidate_id}/decision",
            headers=write_headers(admin, "approve-seed-candidate"),
            json={"action": "approve", "reason": "种子资料齐全"},
        ),
        DECISION,
        200,
    )
    assert approved == {"receiptId": "2", "outcome": "published", "postId": "2"}
    assert db.execute(
        text("""
            SELECT author_id, kind, title, board_id, publication_state, resource_id, public_revision
            FROM posts WHERE id = 2
        """)
    ).one() == (None, "external", "ABCDEF", 1, "public", 2, 1)
    assert db.scalar(text("SELECT publication_state FROM posts WHERE id = 1")) == "public"
    assert db.scalar(text("SELECT status FROM candidates WHERE id = 1")) == "published"


def test_member_direct_candidate_approve_creates_authored_external_post(admin, author, policy, db):
    recommend(author)  # baseline ABCDE at /A, post 1
    pending = recommend(author, SIMILAR, "direct-pending")
    assert pending == {"receiptId": "2", "outcome": "pending", "candidateId": "1"}

    approved = check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "approve-direct"),
            json={"action": "approve", "reason": "直接推荐经复核独立"},
        ),
        DECISION,
        200,
    )
    assert approved == {"receiptId": "2", "outcome": "published", "postId": "2"}
    assert db.execute(
        text("""
            SELECT author_id, kind, title, board_id, publication_state, resource_id, public_revision
            FROM posts WHERE id = 2
        """)
    ).one() == (1, "external", "ABCDEF", 1, "public", 2, 1)
    assert db.execute(
        text("""
            SELECT original_url, source_name, reason FROM external_drafts WHERE post_id = 2
        """)
    ).one() == ("https://example.org/B", SIMILAR["source"], SIMILAR["reason"])
    assert db.scalar(
        text("SELECT count(*) FROM posts WHERE publication_state = 'public'")
    ) == 2


def test_return_and_missing_link_cannot_publish(admin, author, policy, db):
    first = recommend(author)
    draft_path, item = draft(author, SIMILAR)
    pending = recommend(author, item, "send", version=1)
    assert pending["candidateId"] == "1"

    returned = check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "return-1"),
            json={"action": "return", "reason": "缺少可核验署名"},
        ),
        DECISION,
        200,
    )
    assert returned == {"receiptId": "2", "outcome": "returned", "reason": "缺少可核验署名"}
    assert author.get(draft_path).json()["state"] == "draft"
    assert author.get(draft_path).json()["version"] == 3
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'")) == 1
    assert db.scalar(text("SELECT status FROM candidates WHERE id = 1")) == "returned"

    # Replaying return is harmless; changing to approve remains a conflict.
    assert check_response(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "return-replay"),
            json={"action": "return", "reason": "缺少可核验署名"},
        ),
        DECISION,
        200,
    ) == returned
    error(
        admin.post(
            "/api/v1/candidates/1/decision",
            headers=write_headers(admin, "approve-after-return"),
            json={"action": "approve", "reason": "改判"},
        ),
        409,
        "STATE_CONFLICT",
    )

    # A candidate with no original link cannot be forced to publish.
    missing_id = db.scalar(
        text("""
            INSERT INTO candidates(title, summary, review_reason)
            VALUES ('缺少链接的候选', '摘要', '来源缺少原文链接')
            RETURNING id
        """)
    )
    db.commit()
    before_posts = db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'"))
    error(
        admin.post(
            f"/api/v1/candidates/{missing_id}/decision",
            headers=write_headers(admin, "approve-missing"),
            json={"action": "approve", "reason": "尝试强行通过"},
        ),
        422,
        "INVALID_INPUT",
    )
    assert db.scalar(text("SELECT status FROM candidates WHERE id = :id"), {"id": missing_id}) == "pending"
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'")) == before_posts
    assert db.scalar(
        text("SELECT count(*) FROM intake_decisions WHERE candidate_id = :id"), {"id": missing_id}
    ) == 0


def test_concurrent_decisions_leave_one_winner(admin, author, policy, db):
    _pending_candidate(author, admin)
    with db.begin():
        db.execute(text("INSERT INTO member_roles(member_id, role_code) VALUES (1, 'admin')"))
    approve = {"action": "approve", "reason": "独立作品"}
    reject = {"action": "return", "reason": "退回重填"}
    admin_headers = write_headers(admin, "race-approve")
    author_headers = write_headers(author, "race-return")
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(
                admin.post,
                "/api/v1/candidates/1/decision",
                headers=admin_headers,
                json=approve,
            ),
            pool.submit(
                author.post,
                "/api/v1/candidates/1/decision",
                headers=author_headers,
                json=reject,
            ),
        ]
        responses = [future.result() for future in futures]
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert db.scalar(text("SELECT count(*) FROM intake_decisions WHERE candidate_id = 1")) == 1
    assert db.scalar(
        text("SELECT count(*) FROM audit_logs WHERE target_kind = 'candidate' AND target_key = '1'")
    ) == 1
    status = db.scalar(text("SELECT status FROM candidates WHERE id = 1"))
    assert status in {"published", "returned"}
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state = 'public'")) in {1, 2}

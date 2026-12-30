"""K03: persisted snapshots, real URL policy and real PostgreSQL transactions."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.app.errors import Rejected
from backend.app.intake import accept_input
from backend.app.intake.harvest import accept_item
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import error

from .helpers import ITEM, RECEIPTS, URL, VARIANT, counts, recommend, seed

SNAPSHOT = {
    "title": "ABCDE",
    "originalUrl": URL,
    "source": "后端周刊",
    "domain": "数据库",
    "boardId": "1",
}


@pytest.fixture
def feeds(author, db):
    with db.begin():
        db.execute(
            text("""
            INSERT INTO sources(feed_url, name, protocol, domain, reputation,
                                policy, interval_minutes, default_board_id)
            VALUES ('https://feed.example.org/rss', '后端周刊', 'rss', '数据库', 80, 'auto', 60, 1),
                   ('https://feed.example.org/atom', '新源', 'atom', '数据库', 95, 'review', 60, 1)
        """)
        )
    return db.engine


def stage(engine, data=SNAPSHOT, source=1, key="first"):
    """Only the upstream network and parser are replaced with fixed inputs."""
    with engine.begin() as db:
        run = db.scalar(
            text("""
                INSERT INTO harvest_runs (source_id, batch_key, status)
                VALUES (:source, gen_random_uuid()::text, 'running') RETURNING id
            """),
            {"source": source},
        )
        db.execute(
            text("INSERT INTO harvest_items VALUES (:run, :key, CAST(:data AS jsonb))"),
            {"run": run, "key": key, "data": json.dumps(data)},
        )
        return run


def receive(engine, run, key="first"):
    with engine.begin() as db:
        return accept_item(db, run, key).model_dump(exclude_none=True)


def decide(admin, pending, action="approve", **extra):
    return admin.post(
        "/api/v1/candidates/" + pending["candidateId"] + "/decision",
        headers=write_headers(admin, "decide-" + pending["candidateId"]),
        json={"action": action, "reason": "核对完毕", **extra},
    )


def concurrent(*actions):
    barrier = Barrier(len(actions), timeout=10)

    def run(action):
        barrier.wait()
        return action()

    with ThreadPoolExecutor(len(actions)) as pool:
        futures = [pool.submit(run, action) for action in actions]
        return [future.result(timeout=20) for future in futures]


@pytest.mark.parametrize("existing", [False, True])
def test_three_entries_one_discussion_and_separate_replays(
    feeds, author, batch, db, policy, existing
):
    if existing:
        recommend(author, key="baseline")
        with db.begin():
            db.execute(
                text(
                    "INSERT INTO comments(post_id, author_id, body) VALUES (1, 1, '保留讨论')"
                )
            )
    run = stage(feeds)

    def seed_row():
        with feeds.begin() as connection:
            return seed(connection, policy, batch, key="first")

    def submit_all():
        return concurrent(
            lambda: recommend(author, dict(ITEM, originalUrl=VARIANT)),
            seed_row,
            lambda: receive(feeds, run),
            lambda: receive(feeds, run),
        )

    results = submit_all()
    assert results[2] == results[3]
    assert len({v["receiptId"] for v in results}) == 3
    assert {v["postId"] for v in results} == {"1"}
    assert sum(v["outcome"] == "published" for v in results[:3]) == int(not existing)
    before = counts(db)
    assert before[:6] == (1, 1, 1, 1, 0, 3 + existing)
    assert before[-1] == 3 + existing
    assert submit_all() == results
    assert counts(db) == before
    assert db.execute(
        text("""
        SELECT count(member_id), count(seed_id), count(run_id), count(DISTINCT resource_id)
        FROM intake_records WHERE input_key = 'first'
    """)
    ).one() == (1, 1, 1, 1)
    if existing:
        assert db.execute(text("SELECT post_id, body FROM comments")).one() == (
            1,
            "保留讨论",
        )

    # IT-04 also applies when the member or seed won the first publication.
    update = stage(feeds, dict(SNAPSHOT, title="更新版"))
    assert receive(feeds, update)["outcome"] == "linked"
    assert db.execute(
        text("SELECT revision, title FROM resource_versions ORDER BY revision")
    ).all() == [(1, "ABCDE"), (2, "更新版")]
    assert db.scalar(text("SELECT public_revision FROM posts")) == 1


def test_auto_and_review_disjoint_flows(feeds, admin, author, policy, db):
    auto = stage(
        feeds,
        dict(SNAPSHOT, authorName="作者甲", publishedAt="2026-12-01T08:00:00+08:00"),
    )
    manual = stage(
        feeds, dict(SNAPSHOT, title="进程调度", originalUrl="https://example.org/b"), 2
    )
    published, pending = concurrent(
        lambda: receive(feeds, auto), lambda: receive(feeds, manual)
    )
    assert published["outcome"] == "published" and pending["outcome"] == "pending"
    items = author.get("/api/v1/posts").json()["items"]
    assert len(items) == 1 and items[0]["quality"] == "normal"
    assert (items[0]["source"], items[0]["externalAuthor"]) == ("后端周刊", "作者甲")
    assert author.get("/api/v1/posts?entry=featured").json()["items"] == []
    assert db.scalar(text("SELECT published_at FROM resource_versions")) == datetime(
        2026, 12, 1, tzinfo=UTC
    )
    candidate = admin.get("/api/v1/candidates?sourceId=2").json()["items"][0]
    assert "人工审核" in candidate["reason"] and candidate["matches"] == []
    assert candidate["inputs"] == [
        {
            "kind": "harvest",
            "receiptId": pending["receiptId"],
            "runId": str(manual),
            "sourceId": "2",
            "sourceName": "新源",
        }
    ]
    audit = admin.get("/api/v1/audit", params={"taskKey": f"harvest/{auto}"}).json()[
        "items"
    ]
    assert len(audit) == 1 and audit[0]["targetKey"] == "post/1"
    assert audit[0]["action"] == "publish" and "operatorId" not in audit[0]
    assert audit[0]["after"]["receiptId"] == published["receiptId"]
    assert db.scalar(text("SELECT count(*) FROM featured_candidates")) == 0
    assert db.scalar(
        text("""
        SELECT bool_and(i.submitted_data = h.snapshot)
        FROM intake_records i JOIN harvest_items h USING (run_id, input_key)
    """)
    )


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"domain": "其他"}, "领域"),
        ({"qualityOk": False}, "质量"),
        ({"qualityOk": False, "reason": ""}, "质量"),
        ({"title": ""}, "标题"),
        ({"boardId": None}, "板块"),
        ({"boardId": "unknown"}, "板块"),
        ({"originalUrl": None}, "链接"),
        ({"originalUrl": "bad-url"}, "链接"),
    ],
)
def test_suspect_snapshots_retained_for_review(
    feeds, admin, policy, db, changes, reason
):
    data = dict(SNAPSHOT, **changes)
    run = stage(feeds, data)
    pending = receive(feeds, run)
    assert pending["outcome"] == "pending" and receive(feeds, run) == pending
    assert counts(db)[1:6] == (0, 0, 0, 1, 1)
    assert db.scalar(text("SELECT submitted_data FROM intake_records")) == data
    item = admin.get("/api/v1/candidates").json()["items"][0]
    assert reason in item["reason"] and item["sourceId"] == "1"
    assert "submittedReason" not in item
    if "originalUrl" in changes:
        assert "originalUrl" not in item
        error(decide(admin, pending), 422, "INVALID_INPUT")
        assert decide(admin, pending, "return").json()["outcome"] == "returned"
        assert receive(feeds, run)["outcome"] == "returned"


@pytest.mark.parametrize(
    "edit, reason",
    [
        ("reputation = 79", "信誉"),
        ("enabled = false", "停用"),
        ("default_board_id = NULL", "板块"),
    ],
)
def test_recheck_source_at_intake(feeds, admin, policy, db, edit, reason):
    run = stage(feeds)
    with db.begin():
        db.execute(text(f"UPDATE sources SET {edit} WHERE id = 1"))
    pending = receive(feeds, run)
    assert pending["outcome"] == "pending"
    assert reason in db.scalar(text("SELECT review_reason FROM candidates"))
    if reason == "停用":
        error(decide(admin, pending), 409, "STATE_CONFLICT")
        assert receive(feeds, run) == pending
    assert counts(db)[1:6] == (0, 0, 0, 1, 1)


@pytest.mark.parametrize(
    "title, expected", [("ABCDEF", "pending"), ("ABCDEFG", "published")]
)
def test_auto_source_similarity_boundary(feeds, author, db, policy, title, expected):
    recommend(author)
    run = stage(feeds, dict(SNAPSHOT, originalUrl="https://example.org/b", title=title))
    receipt = receive(feeds, run)
    assert receipt["outcome"] == expected and receive(feeds, run) == receipt
    if expected == "pending":
        assert "4/5" in db.scalar(text("SELECT review_reason FROM candidates"))
        assert db.scalar(text("SELECT similarity FROM candidate_matches")) * 5 == 4
    else:
        assert counts(db)[1:6] == (2, 2, 2, 0, 2)


def test_independent_approval_link_and_version_history(
    feeds, author, admin, policy, db
):
    baseline = recommend(author)
    member_item = dict(ITEM, originalUrl="https://example.org/alias")
    submitted = recommend(author, member_item, "member-alias")
    assert recommend(author, member_item, "member-alias") == submitted
    data = dict(
        SNAPSHOT,
        originalUrl="HTTPS://Articles.Example.ORG/elsewhere?utm_source=a#top",
        authorName="甲",
        publishedAt="2026-12-01T00:00:00Z",
    )
    run = stage(feeds, data)
    harvested = receive(feeds, run)
    assert receive(feeds, run) == harvested
    assert submitted["outcome"] == harvested["outcome"] == "pending"
    assert submitted["candidateId"] != harvested["candidateId"]
    queue = admin.get("/api/v1/candidates?status=pending").json()["items"]
    assert queue[0]["attribution"] == "甲"
    assert [c["originalUrl"] for c in queue] == [
        "https://articles.example.org/elsewhere",
        member_item["originalUrl"],
    ]
    assert (
        db.scalar(text("SELECT original_url FROM intake_records WHERE run_id=1"))
        == data["originalUrl"]
    )
    assert counts(db)[:6] == (3, 1, 1, 1, 2, 3)

    linked = decide(admin, submitted, "link", resourceId="1").json()
    assert linked["postId"] == baseline["postId"] and linked["outcome"] == "linked"
    alias = stage(
        feeds, dict(SNAPSHOT, originalUrl=member_item["originalUrl"], title="别名")
    )
    assert receive(feeds, alias)["postId"] == baseline["postId"]
    approved = decide(admin, harvested).json()
    assert approved == receive(feeds, run) == decide(admin, harvested).json()
    assert approved == {
        "receiptId": harvested["receiptId"],
        "postId": "2",
        "outcome": "published",
    }
    assert db.execute(
        text("""
        SELECT i.initial_outcome, i.outcome, r.source_id, v.author_name, p.public_revision
        FROM intake_records i JOIN resources r ON r.id = i.resource_id
        JOIN posts p ON p.resource_id = r.id
        JOIN resource_versions v ON v.resource_id = r.id AND v.revision = p.public_revision
        WHERE i.run_id = 1
    """)
    ).one() == ("pending", "published", 1, "甲", 1)
    assert db.scalar(
        text("""
        SELECT after_data->'runIds' FROM audit_logs WHERE target_kind='candidate' AND action='approve'
    """)
    ) == [str(run)]

    # Only a real change from the same source appends a revision. Race two runs
    # with identical content and retry both against the same manifest keys.
    update = dict(data, title="未批准更新", summary="内部更新摘要", authorName="乙")
    runs = [stage(feeds, update), stage(feeds, update)]
    results = concurrent(
        lambda: receive(feeds, runs[0]), lambda: receive(feeds, runs[1])
    )
    assert [receive(feeds, n) for n in runs] == results
    assert all(v["postId"] == "2" and v["outcome"] == "linked" for v in results)
    different_source = stage(feeds, dict(update, title="其他来源"), source=2)
    assert receive(feeds, different_source)["postId"] == "2"
    assert db.execute(
        text("""
        SELECT resource_id, revision, title, author_name FROM resource_versions
        ORDER BY resource_id, revision
    """)
    ).all() == [
        (1, 1, "ABCDE", None),
        (2, 1, "ABCDE", "甲"),
        (2, 2, "未批准更新", "乙"),
    ]
    assert db.execute(
        text("SELECT id, public_revision FROM posts ORDER BY id")
    ).all() == [(1, 1), (2, 1)]
    detail = author.get("/api/v1/posts/2").json()
    assert detail["summary"]["title"] == "ABCDE" and detail["attribution"] == "甲"
    assert not author.get("/api/v1/posts?q=内部更新摘要").json()["items"]
    control = stage(
        feeds, dict(SNAPSHOT, title="连接池容量", originalUrl="https://example.org/c")
    )
    assert receive(feeds, control)["outcome"] == "published"


@pytest.mark.parametrize(
    "updated, incoming, matched, score",
    [
        ("全新标题", "ABCDE", "ABCDE", 1.0),  # still public
        ("全新标题", "全新标题", "全新标题", 1.0),  # latest
        ("ABCDEF", "ABCDEF", "ABCDEF", 1.0),  # both hit, latest scores higher
        ("ABCDEF", "ABCDE", "ABCDE", 1.0),  # both hit, public scores higher
        ("abcde", "ABCDEF", "ABCDE", 0.8),  # tie, prefer the public title
    ],
)
def test_similarity_keeps_one_matching_revision_after_feed_updates(
    feeds, author, admin, policy, db, updated, incoming, matched, score
):
    receive(feeds, stage(feeds))
    receive(feeds, stage(feeds, dict(SNAPSHOT, title=updated)))
    member = recommend(author, dict(ITEM, title=incoming, originalUrl=URL + "1"))
    other = stage(feeds, dict(SNAPSHOT, title=incoming, originalUrl=URL + "2"))
    harvested = receive(feeds, other)
    assert member["outcome"] == harvested["outcome"] == "pending"
    assert counts(db)[1:6] == (1, 2, 1, 2, 4)

    def check_queue():
        queue = admin.get("/api/v1/candidates?status=pending").json()["items"]
        assert len(queue) == 2
        for item in queue:
            assert item["matches"] == [
                {"resourceId": "1", "title": matched, "similarity": score}
            ]

    check_queue()
    # A later update must not change the title attached to an earlier score.
    receive(feeds, stage(feeds, dict(SNAPSHOT, title="再次更新")))
    check_queue()
    assert receive(feeds, other) == harvested
    assert author.get("/api/v1/posts/1").json()["summary"]["title"] == "ABCDE"


def test_source_replacement_blocks_old_candidate_without_changing_receipt(
    feeds, admin, policy, db
):
    fingerprint = sha256(b"atom\nhttps://feed.example.org/atom").hexdigest()
    run = stage(feeds, dict(SNAPSHOT, feedFingerprint=fingerprint), source=2)
    pending = receive(feeds, run)
    with db.begin():
        db.execute(text("UPDATE sources SET feed_url='https://example.org/replacement' WHERE id=2"))
    error(decide(admin, pending), 409, "STATE_CONFLICT")
    assert receive(feeds, run) == pending
    assert counts(db)[1:6] == (0, 0, 0, 1, 1)
    assert decide(admin, pending, "return").json()["outcome"] == "returned"


def test_approval_with_unchanged_subscription_and_historical_match(
    feeds, admin, author, policy, db
):
    recommend(author)
    fingerprint = sha256(b"atom\nhttps://feed.example.org/atom").hexdigest()
    data = dict(SNAPSHOT, feedFingerprint=fingerprint, originalUrl=URL + "1")
    pending = receive(feeds, stage(feeds, data, source=2))
    with db.begin():
        db.execute(text("UPDATE candidate_matches SET matched_revision = NULL"))
    match = admin.get("/api/v1/candidates").json()["items"][0]["matches"][0]
    assert match == {"resourceId": "1", "title": "历史匹配未记录版本", "similarity": 1.0}
    assert decide(admin, pending).json()["outcome"] == "published"


def test_hidden_post_retains_identity_without_reader_reference(
    feeds, author, admin, policy, db
):
    run = stage(feeds)
    initial = receive(feeds, run)
    member = recommend(author)
    assert member["postId"] == initial["postId"]
    error(author.get(RECEIPTS + initial["receiptId"]), 404, "NOT_FOUND")
    with db.begin():
        db.execute(text("UPDATE posts SET publication_state = 'hidden'"))
    assert "postId" not in recommend(author)
    assert "postId" not in receive(feeds, run)
    assert "postId" not in admin.get(RECEIPTS + initial["receiptId"]).json()
    assert "postId" not in author.get(RECEIPTS + member["receiptId"]).json()
    hidden = receive(feeds, stage(feeds, dict(SNAPSHOT, originalUrl=VARIANT)))
    assert hidden["outcome"] == "linked" and "postId" not in hidden
    assert db.execute(text("SELECT id, publication_state FROM posts")).one() == (
        1,
        "hidden",
    )
    assert counts(db)[:6] == (1, 1, 1, 0, 0, 3)


def test_manifest_key_is_the_only_worker_input(feeds, db, policy):
    run = stage(feeds)
    with pytest.raises(Rejected) as missing:
        receive(feeds, run, "other-key")
    assert missing.value.status == 404
    with pytest.raises(Rejected) as invalid, db.begin():
        accept_input(db, "first", run_id=run, seed_id=1, policy=policy)
    assert invalid.value.status == 403
    assert receive(feeds, run)["outcome"] == "published"
    with db.begin():
        db.execute(text("UPDATE harvest_items SET snapshot = snapshot - 'title'"))
    with pytest.raises(Rejected) as changed:
        receive(feeds, run)
    assert changed.value.error.code == "IDEMPOTENCY_CONFLICT"
    assert counts(db) == (1, 1, 1, 1, 0, 1, 0, 1)


@pytest.mark.parametrize("update", [False, True])
def test_failed_harvest_audit_rolls_back_all_writes(feeds, db, update):
    if update:
        receive(feeds, stage(feeds))
    run = stage(feeds, dict(SNAPSHOT, title="变更标题"))
    before = counts(db)
    db.execute(
        text("ALTER TABLE audit_logs ADD CONSTRAINT fail CHECK (false) NOT VALID")
    )
    db.commit()
    with pytest.raises(IntegrityError):
        receive(feeds, run)
    assert counts(db) == before
    db.execute(text("ALTER TABLE audit_logs DROP CONSTRAINT fail"))
    db.commit()
    result = receive(feeds, run)
    assert result["outcome"] == ("linked" if update else "published")
    assert receive(feeds, run) == result
    assert counts(db) == (1, 1, 1 + update, 1, 0, 1 + update, 0, 1 + update)

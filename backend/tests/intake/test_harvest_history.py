"""I2-L05 #135: read-only harvest run history and per-item receipts."""

from datetime import datetime, timezone

from sqlalchemy import text

from backend.app.intake.harvest import accept_item
from backend.tests.community.helpers import check_response
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import client_for, error

RUNS = "/harvest-runs"
RUN_ITEMS = "/harvest-runs/{runId}/items"


def source(db, *, url: str, policy: str, reputation: int = 80) -> int:
    with db.begin():
        return db.scalar(
            text("""
                INSERT INTO sources(feed_url, name, protocol, domain, reputation,
                                    policy, interval_minutes, default_board_id)
                VALUES (:url, :url, 'rss', 'DB', :reputation, :policy, 60, 1)
                RETURNING id
            """),
            {"url": url, "reputation": reputation, "policy": policy},
        )


def run_row(db, source_id: int, batch: str, *, created: datetime, status="completed", retries=0, failure=None) -> int:
    with db.begin():
        return db.scalar(
            text("""
                INSERT INTO harvest_runs(source_id, batch_key, status, retry_count,
                                         failure, created_at)
                VALUES (:source, :batch, :status, :retries, :failure, :created)
                RETURNING id
            """),
            {
                "source": source_id,
                "batch": batch,
                "status": status,
                "retries": retries,
                "failure": failure,
                "created": created,
            },
        )


def item(db, run_id: int, key: str, snapshot: dict) -> None:
    with db.begin():
        db.execute(
            text("INSERT INTO harvest_items(run_id, input_key, snapshot) VALUES (:run, :key, CAST(:data AS jsonb))"),
            {"run": run_id, "key": key, "data": __import__("json").dumps(snapshot)},
        )


def receive(app, run_id: int, key: str):
    with app.state.engine.begin() as db:
        return accept_item(db, run_id, key).model_dump(exclude_none=True)


def build_history(admin, app, db):
    auto = source(db, url="https://feeds.example.org/l05-auto", policy="auto")
    review = source(db, url="https://feeds.example.org/l05-review", policy="review", reputation=95)
    failed_source = source(db, url="https://feeds.example.org/l05-failed", policy="auto")

    first = run_row(db, auto, "scheduled/l05-first", created=datetime(2026, 12, 29, 10, tzinfo=timezone.utc))
    second = run_row(db, review, "manual/l05-review", created=datetime(2026, 12, 30, 10, tzinfo=timezone.utc))
    third = run_row(
        db, failed_source, "failed/l05", created=datetime(2026, 12, 31, 10, tzinfo=timezone.utc),
        status="failed", retries=3, failure="读取超时",
    )

    item(db, first, "a-published", {
        "title": "L05独立文章", "originalUrl": "https://example.org/l05/unique",
        "domain": "DB", "boardId": "1",
    })
    item(db, first, "b-linked", {
        "title": "L05别名输入", "originalUrl": "https://example.org/l05/unique?utm_source=l05",
        "domain": "DB", "boardId": "1",
    })
    item(db, first, "c-pending", {
        "title": "L05待审缺链", "domain": "DB", "boardId": "1",
    })
    item(db, second, "review-item", {
        "title": "L05人工审核文章", "originalUrl": "https://example.org/l05/review",
        "domain": "DB", "boardId": "1",
    })
    assert [receive(app, first, key)["outcome"] for key in ("a-published", "b-linked", "c-pending")] == [
        "published", "linked", "pending",
    ]
    pending = receive(app, second, "review-item")
    assert pending["outcome"] == "pending" and pending["candidateId"] == "2"
    return first, second, third, pending


def test_runs_filters_pagination_and_failed_batch(admin, author, app, db, policy):
    first, second, third, pending = build_history(admin, app, db)
    page = check_response(admin.get("/api/v1/harvest-runs"), RUNS, 200)
    assert [entry["run"]["runId"] for entry in page["items"]] == ["3", "2", "1"]
    failed, review_run, completed = page["items"]
    assert failed["run"] == {"runId": "3", "status": "failed"}
    assert failed["sourceId"] == "3" and failed["batchKey"] == "failed/l05"
    assert failed["retries"] == 3 and failed["failure"] == "读取超时"
    assert (failed["added"], failed["duplicates"], failed["pending"], failed["failed"]) == (0, 0, 0, 0)
    assert (review_run["added"], review_run["duplicates"], review_run["pending"], review_run["failed"]) == (0, 0, 1, 0)
    assert (completed["added"], completed["duplicates"], completed["pending"], completed["failed"]) == (1, 1, 1, 0)
    assert "failure" not in completed

    only_review = check_response(
        admin.get("/api/v1/harvest-runs", params={"sourceId": "2"}), RUNS, 200
    )
    assert [entry["run"]["runId"] for entry in only_review["items"]] == ["2"]
    assert admin.get("/api/v1/harvest-runs", params={"sourceId": "999"}).json()["items"] == []

    dated = check_response(
        admin.get(
            "/api/v1/harvest-runs",
            params={"from": "2026-12-30T00:00:00Z", "to": "2026-12-30T23:59:59Z"},
        ),
        RUNS,
        200,
    )
    assert [entry["run"]["runId"] for entry in dated["items"]] == ["2"]
    error(admin.get("/api/v1/harvest-runs", params={"from": "2026-12-30T00:00:00"}), 422, "INVALID_INPUT")

    first_page = check_response(admin.get("/api/v1/harvest-runs", params={"limit": 2}), RUNS, 200)
    assert [entry["run"]["runId"] for entry in first_page["items"]] == ["3", "2"]
    assert first_page["nextCursor"] == "2"
    second_page = check_response(
        admin.get("/api/v1/harvest-runs", params={"limit": 2, "cursor": first_page["nextCursor"]}), RUNS, 200
    )
    assert [entry["run"]["runId"] for entry in second_page["items"]] == ["1"]
    assert "nextCursor" not in second_page
    assert {entry["run"]["runId"] for entry in first_page["items"] + second_page["items"]} == {"1", "2", "3"}

    error(author.get("/api/v1/harvest-runs"), 403, "FORBIDDEN")
    with client_for(app) as guest:
        error(guest.get("/api/v1/harvest-runs"), 401, "SESSION_EXPIRED")
        error(guest.get("/api/v1/harvest-runs/1/items"), 401, "SESSION_EXPIRED")


def test_run_items_trace_initial_and_current_outcome_after_review(admin, author, app, db, policy):
    first, second, third, pending = build_history(admin, app, db)
    empty = check_response(
        admin.get(f"/api/v1/harvest-runs/{third}/items"), RUN_ITEMS, 200
    )
    assert empty == {"items": []}
    error(admin.get("/api/v1/harvest-runs/999/items"), 404, "NOT_FOUND")
    error(author.get(f"/api/v1/harvest-runs/{first}/items"), 403, "FORBIDDEN")

    page = check_response(admin.get(f"/api/v1/harvest-runs/{first}/items"), RUN_ITEMS, 200)
    assert [item["inputKey"] for item in page["items"]] == ["a-published", "b-linked", "c-pending"]
    published, linked, candidate = page["items"]
    assert (published["initialOutcome"], published["receipt"]["outcome"]) == ("published", "published")
    assert linked["initialOutcome"] == "linked" and linked["receipt"]["outcome"] == "linked"
    assert published["receipt"]["postId"] == linked["receipt"]["postId"] == "1"
    assert candidate["initialOutcome"] == "pending" and candidate["candidateId"] == "1"
    assert candidate["receipt"] == {"receiptId": "3", "outcome": "pending", "candidateId": "1"}

    limited = check_response(
        admin.get(f"/api/v1/harvest-runs/{first}/items", params={"limit": 2}), RUN_ITEMS, 200
    )
    assert [item["inputKey"] for item in limited["items"]] == ["a-published", "b-linked"]
    assert limited["nextCursor"] == "b-linked"
    rest = check_response(
        admin.get(f"/api/v1/harvest-runs/{first}/items", params={"limit": 2, "cursor": limited["nextCursor"]}),
        RUN_ITEMS,
        200,
    )
    assert [item["inputKey"] for item in rest["items"]] == ["c-pending"]

    before = check_response(admin.get(f"/api/v1/harvest-runs/{second}/items"), RUN_ITEMS, 200)
    before_item = before["items"][0]
    assert before_item["initialOutcome"] == "pending"
    assert before_item["receipt"] == {"receiptId": "4", "outcome": "pending", "candidateId": "2"}
    approved = check_response(
        admin.post(
            "/api/v1/candidates/2/decision",
            headers=write_headers(admin, "l05-approve"),
            json={"action": "approve", "reason": "L05 核对为独立原文"},
        ),
        "/candidates/{candidateId}/decision",
        200,
    )
    assert approved["outcome"] == "published" and approved["receiptId"] == "4"
    after = check_response(admin.get(f"/api/v1/harvest-runs/{second}/items"), RUN_ITEMS, 200)
    after_item = after["items"][0]
    assert after_item["inputKey"] == before_item["inputKey"] == "review-item"
    assert after_item["initialOutcome"] == "pending"  # first statistics never change
    assert after_item["receipt"]["outcome"] == "published"
    assert after_item["receipt"]["postId"] == approved["postId"]
    assert after_item["candidateId"] == "2"
    runs = check_response(admin.get("/api/v1/harvest-runs", params={"sourceId": "2"}), RUNS, 200)
    assert runs["items"][0]["pending"] == 1
    assert runs["items"][0]["added"] == 0
    assert runs["items"][0]["duplicates"] == 0


def test_empty_run_without_manifest_is_a_deterministic_empty_page(admin, app, db, policy):
    source_id = source(db, url="https://feeds.example.org/l05-empty", policy="review")
    run_id = run_row(db, source_id, "empty/l05", created=datetime(2026, 12, 31, tzinfo=timezone.utc))
    assert check_response(admin.get(f"/api/v1/harvest-runs/{run_id}/items"), RUN_ITEMS, 200) == {"items": []}
    listing = check_response(admin.get("/api/v1/harvest-runs", params={"sourceId": str(source_id)}), RUNS, 200)
    assert listing["items"][0]["run"] == {"runId": str(run_id), "status": "completed"}
    assert (listing["items"][0]["added"], listing["items"][0]["pending"]) == (0, 0)

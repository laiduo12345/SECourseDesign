"""I2-L03/L04 #133/#134: member source suggestions and admin source configuration."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import event, text

from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import client_for, error

SUGGESTIONS = "/source-suggestions"
SOURCES = "/sources"
SOURCE = "/sources/{sourceId}"
Suggestion = {"url": "https://example.org/feed.xml", "reason": "每周发布可复现的工程案例。"}
SourceBody = {
    "name": "工程周刊",
    "feedUrl": "https://example.org/feed.xml",
    "protocol": "rss",
    "domain": "数据库",
    "defaultBoardId": "1",
    "reputation": 80,
    "intervalMinutes": 60,
    "enabled": True,
    "policy": "review",
}


def counts(db):
    return tuple(
        db.scalar(text(f"SELECT count(*) FROM {table}"))
        for table in ("sources", "harvest_runs", "source_suggestions")
    )


def test_harvest_catalog_contract(app):
    assert_contract(
        app,
        [SUGGESTIONS, SOURCES, SOURCE, "/harvest-runs", "/harvest-runs/{runId}/items"],
        ["Suggestion", "Ack", "SourceInput", "NewSource", "Source", "SourcesPage", "RunResult"],
    )


@pytest.mark.parametrize("same", [True, False])
def test_suggestion_concurrent_replay(author, db, same):
    headers = write_headers(author, "simultaneous")
    gate = Barrier(2)

    def send(payload):
        gate.wait(timeout=5)
        return author.post("/api/v1/source-suggestions", headers=headers, json=payload)

    second = Suggestion if same else dict(Suggestion, reason="另一条理由")
    with ThreadPoolExecutor(2) as pool:
        first, other = sorted(pool.map(send, [Suggestion, second]), key=lambda r: r.status_code)
    assert first.status_code == 200 and first.json() == {"accepted": True}
    if same:
        assert other.status_code == 200 and other.json() == first.json()
    else:
        error(other, 409, "IDEMPOTENCY_CONFLICT")
    assert counts(db) == (0, 0, 1)
    assert db.scalar(text("SELECT count(*) FROM request_receipts WHERE operation='suggestSource'")) == 1


def test_update_source_concurrent_url_conflict(admin, author, app, db):
    with db.begin():
        db.execute(text("INSERT INTO member_roles VALUES (1, 'admin')"))
    users = [author, admin]
    urls = ["https://example.org/a", "https://example.org/b"]
    for i, url in enumerate(urls):
        response = admin.post("/api/v1/sources", headers=write_headers(admin, f"new-{i}"),
                              json=dict(SourceBody, feedUrl=url))
        assert response.status_code == 201
    gate = Barrier(2)

    def synchronize(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().startswith("UPDATE sources"):
            gate.wait(timeout=5)

    def change(i):
        return users[i].put(f"/api/v1/sources/{i+1}", headers=write_headers(users[i], "change"),
                            json=SourceBody)

    event.listen(app.state.engine, "before_cursor_execute", synchronize)
    try:
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(change, range(2)))
    finally:
        event.remove(app.state.engine, "before_cursor_execute", synchronize)
    assert sorted(r.status_code for r in responses) == [200, 409]
    for i, response in enumerate(responses):
        if response.status_code == 409:
            error(response, 409, "STATE_CONFLICT")
        else:
            urls[i] = SourceBody["feedUrl"]
    assert db.scalars(text("SELECT feed_url FROM sources ORDER BY id")).all() == urls
    assert db.scalar(text("SELECT count(*) FROM request_receipts WHERE operation='updateSource'")) == 1


def test_submit_suggestion_validation_replay_permissions_and_counts(admin, author, app, db):
    before = counts(db)
    submitted = check_response(
        author.post(
            "/api/v1/source-suggestions",
            headers=write_headers(author, "suggest-1"),
            json=Suggestion,
        ),
        SUGGESTIONS,
        200,
    )
    assert submitted == {"accepted": True}
    assert counts(db) == (0, 0, 1)
    assert db.execute(
        text("SELECT member_id, url, reason FROM source_suggestions")
    ).one() == (1, Suggestion["url"], Suggestion["reason"])
    assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == before[1]

    # Same request key and payload is a replay, not a second suggestion.
    assert check_response(
        author.post(
            "/api/v1/source-suggestions",
            headers=write_headers(author, "suggest-1"),
            json=Suggestion,
        ),
        SUGGESTIONS,
        200,
    ) == submitted
    assert db.scalar(text("SELECT count(*) FROM source_suggestions")) == 1
    error(
        author.post(
            "/api/v1/source-suggestions",
            headers=write_headers(author, "suggest-1"),
            json=dict(Suggestion, reason="换一个理由"),
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert db.scalar(text("SELECT count(*) FROM source_suggestions")) == 1

    with client_for(app) as guest:
        error(
            guest.post(
                "/api/v1/source-suggestions",
                headers={"X-CSRF-Token": "guest", "Idempotency-Key": "guest"},
                json=Suggestion,
            ),
            401,
            "SESSION_EXPIRED",
        )
        error(guest.get("/api/v1/source-suggestions"), 401, "SESSION_EXPIRED")
    error(author.get("/api/v1/source-suggestions"), 403, "FORBIDDEN")
    error(
        author.post(
            "/api/v1/source-suggestions",
            headers={**write_headers(author, "bad-csrf"), "X-CSRF-Token": "wrong"},
            json=Suggestion,
        ),
        403,
        "FORBIDDEN",
    )

    for invalid in (
        {"url": "ftp://example.org/feed.xml", "reason": "非法协议"},
        {"url": "https://example.org/feed.xml", "reason": "   "},
        {"url": "https://example.org/feed.xml"},
        {"url": "https://example.org/feed.xml", "reason": "理由", "extra": 1},
    ):
        error(
            author.post(
                "/api/v1/source-suggestions",
                headers=write_headers(author, "invalid-" + str(len(str(invalid)))),
                json=invalid,
            ),
            422,
            "INVALID_INPUT",
        )
    assert counts(db) == (0, 0, 1)
    assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == before[1]
    assert db.scalar(text("SELECT count(*) FROM sources")) == before[0]


def test_suggestions_admin_page_is_stable_and_paginated(admin, author, app, db):
    for key in ("s1", "s2", "s3"):
        check_response(
            author.post(
                "/api/v1/source-suggestions",
                headers=write_headers(author, key),
                json=dict(Suggestion, reason="理由-" + key),
            ),
            SUGGESTIONS,
            200,
        )
    first = check_response(
        admin.get("/api/v1/source-suggestions", params={"limit": 2}), SUGGESTIONS, 200
    )
    assert [item["suggestion"]["reason"] for item in first["items"]] == ["理由-s3", "理由-s2"]
    assert first["nextCursor"] == first["items"][-1]["id"]
    second = check_response(
        admin.get(
            "/api/v1/source-suggestions",
            params={"limit": 2, "cursor": first["nextCursor"]},
        ),
        SUGGESTIONS,
        200,
    )
    assert [item["suggestion"]["reason"] for item in second["items"]] == ["理由-s1"]
    assert "nextCursor" not in second
    all_ids = [item["id"] for page in (first, second) for item in page["items"]]
    assert all_ids == ["3", "2", "1"]
    assert len(set(all_ids)) == 3 and all(item["memberId"] == "1" for item in first["items"] + second["items"])
    with client_for(app) as guest:
        error(guest.get("/api/v1/source-suggestions"), 401, "SESSION_EXPIRED")
    error(author.get("/api/v1/source-suggestions"), 403, "FORBIDDEN")
    assert db.scalar(text("SELECT count(*) FROM source_suggestions")) == 3
    assert counts(db)[:2] == (0, 0)


def test_new_source_defaults_replay_conflicts_and_admin_permissions(admin, author, app, db):
    check_response(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-source"),
            json=SourceBody,
        ),
        SOURCES,
        201,
    )
    source = check_response(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-source"),
            json=SourceBody,
        ),
        SOURCES,
        201,
    )
    assert source["sourceId"] == "1"
    assert source["config"] == SourceBody
    from datetime import datetime

    datetime.fromisoformat(source["nextRunAt"])
    assert db.scalar(text("SELECT count(*) FROM sources")) == 1
    assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == 0

    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-source"),
            json=dict(SourceBody, name="不同内容"),
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-duplicate-url"),
            json=dict(SourceBody, name="另一个名字"),
        ),
        409,
        "STATE_CONFLICT",
    )
    assert db.scalar(text("SELECT count(*) FROM sources")) == 1

    # A new source without policy starts in review; a supplied auto is invalid.
    defaulted = check_response(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-default-review"),
            json={k: v for k, v in dict(SourceBody, feedUrl="https://example.org/default.xml").items() if k != "policy"},
        ),
        SOURCES,
        201,
    )
    assert defaulted["config"]["policy"] == "review"
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-auto"),
            json=dict(SourceBody, feedUrl="https://example.org/auto.xml", policy="auto"),
        ),
        422,
        "INVALID_INPUT",
    )
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "bad-score"),
            json=dict(SourceBody, feedUrl="https://example.org/score.xml", reputation=101),
        ),
        422,
        "INVALID_INPUT",
    )
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "bad-interval"),
            json=dict(SourceBody, feedUrl="https://example.org/interval.xml", intervalMinutes=0),
        ),
        422,
        "INVALID_INPUT",
    )
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "bad-url"),
            json=dict(SourceBody, feedUrl="ftp://example.org/feed.xml"),
        ),
        422,
        "INVALID_INPUT",
    )
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "bad-board"),
            json=dict(SourceBody, feedUrl="https://example.org/board.xml", defaultBoardId="999"),
        ),
        404,
        "NOT_FOUND",
    )
    error(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "bad-board-format"),
            json=dict(SourceBody, feedUrl="https://example.org/board2.xml", defaultBoardId="0"),
        ),
        422,
        "INVALID_INPUT",
    )
    assert db.scalar(text("SELECT count(*) FROM sources")) == 2
    error(
        author.post(
            "/api/v1/sources",
            headers=write_headers(author, "member-create"),
            json=SourceBody,
        ),
        403,
        "FORBIDDEN",
    )
    error(author.get("/api/v1/sources"), 403, "FORBIDDEN")
    with client_for(app) as guest:
        error(guest.get("/api/v1/sources"), 401, "SESSION_EXPIRED")
        error(
            guest.post(
                "/api/v1/sources",
                headers={"X-CSRF-Token": "guest", "Idempotency-Key": "guest"},
                json=SourceBody,
            ),
            401,
            "SESSION_EXPIRED",
        )


def test_update_source_persists_clear_keep_disable_and_history(admin, author, app, db):
    created = check_response(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-update-source"),
            json=SourceBody,
        ),
        SOURCES,
        201,
    )
    source_id = created["sourceId"]
    # Keep the source row untouched while a run history row exists.
    with db.begin():
        run_id = db.scalar(
            text("""
                INSERT INTO harvest_runs(source_id, batch_key, status)
                VALUES (:source, 'keep-history', 'failed') RETURNING id
            """),
            {"source": int(source_id)},
        )

    changed = dict(
        SourceBody,
        name="改名周刊",
        feedUrl="https://example.org/updated.xml",
        protocol="atom",
        domain="运维",
        reputation=79,
        intervalMinutes=30,
        enabled=False,
        policy="auto",
    )
    updated = check_response(
        admin.put(
            f"/api/v1/sources/{source_id}",
            headers=write_headers(admin, "update-keep-board"),
            json={k: v for k, v in changed.items() if k != "defaultBoardId"},
        ),
        SOURCE,
        200,
    )
    assert updated["sourceId"] == source_id
    assert updated["config"]["defaultBoardId"] == "1"  # omitted preserves
    assert updated["config"] | {"defaultBoardId": "1"} == changed

    cleared = check_response(
        admin.put(
            f"/api/v1/sources/{source_id}",
            headers=write_headers(admin, "update-clear-board"),
            json=dict(changed, defaultBoardId=None),
        ),
        SOURCE,
        200,
    )
    assert cleared["config"]["defaultBoardId"] is None
    assert cleared["config"]["policy"] == "auto"
    assert cleared["config"]["enabled"] is False
    assert db.scalar(text("SELECT count(*) FROM harvest_runs WHERE id = :id"), {"id": run_id}) == 1
    assert db.scalar(text("SELECT source_id FROM harvest_runs WHERE id = :id"), {"id": run_id}) == int(source_id)

    listing = check_response(
        admin.get("/api/v1/sources"), SOURCES, 200
    )
    assert listing["items"][0]["config"]["defaultBoardId"] is None
    assert listing["items"][0]["config"]["name"] == "改名周刊"
    assert listing["items"][0]["config"]["enabled"] is False

    # Same key replay keeps the saved result; a changed payload is rejected.
    assert check_response(
        admin.put(
            f"/api/v1/sources/{source_id}",
            headers=write_headers(admin, "update-clear-board"),
            json=dict(changed, defaultBoardId=None),
        ),
        SOURCE,
        200,
    ) == cleared
    error(
        admin.put(
            f"/api/v1/sources/{source_id}",
            headers=write_headers(admin, "update-clear-board"),
            json=dict(changed, name="again", defaultBoardId=None),
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )

    # Disabled source cannot be manually harvested; re-enabling restores it.
    error(
        admin.post(
            f"/api/v1/sources/{source_id}/runs",
            headers=write_headers(admin, "harvest-disabled"),
        ),
        409,
        "STATE_CONFLICT",
    )
    enabled = check_response(
        admin.put(
            f"/api/v1/sources/{source_id}",
            headers=write_headers(admin, "update-enable"),
            json=dict(changed, enabled=True, defaultBoardId="1"),
        ),
        SOURCE,
        200,
    )
    assert enabled["config"]["enabled"] is True
    assert enabled["config"]["defaultBoardId"] == "1"
    queued = check_response(
        admin.post(
            f"/api/v1/sources/{source_id}/runs",
            headers=write_headers(admin, "harvest-enabled"),
        ),
        "/sources/{sourceId}/runs",
        202,
    )
    assert queued["runId"] == "2" and queued["status"] == "queued"


def test_update_source_rejects_bad_values_and_non_admin(admin, author, app, db):
    created = check_response(
        admin.post(
            "/api/v1/sources",
            headers=write_headers(admin, "create-validation-source"),
            json=SourceBody,
        ),
        SOURCES,
        201,
    )
    source_id = created["sourceId"]
    original = created["config"]
    for key, body, status, code in (
        ("bad-interval", dict(SourceBody, intervalMinutes=0), 422, "INVALID_INPUT"),
        ("large-interval", dict(SourceBody, intervalMinutes=2**31), 422, "INVALID_INPUT"),
        ("bad-url", dict(SourceBody, feedUrl="ftp://example.org/feed.xml"), 422, "INVALID_INPUT"),
        ("bad-score", dict(SourceBody, reputation=101), 422, "INVALID_INPUT"),
        ("bad-board", dict(SourceBody, defaultBoardId="999"), 404, "NOT_FOUND"),
    ):
        error(
            admin.put(
                f"/api/v1/sources/{source_id}",
                headers=write_headers(admin, key),
                json=body,
            ),
            status,
            code,
        )
    with db.begin():
        stored = db.execute(
            text("SELECT name, feed_url, protocol, domain, default_board_id, reputation, interval_minutes, enabled, policy FROM sources WHERE id=:id"),
            {"id": int(source_id)},
        ).one()
    assert tuple(stored) == (
        original["name"], original["feedUrl"], original["protocol"], original["domain"], 1,
        original["reputation"], original["intervalMinutes"], original["enabled"], original["policy"],
    )
    error(
        author.put(
            f"/api/v1/sources/{source_id}",
            headers=write_headers(author, "member-update"),
            json=SourceBody,
        ),
        403,
        "FORBIDDEN",
    )
    error(
        admin.put(
            "/api/v1/sources/999",
            headers=write_headers(admin, "missing-source"),
            json=SourceBody,
        ),
        404,
        "NOT_FOUND",
    )
    assert db.scalar(text("SELECT count(*) FROM sources")) == 1


def test_sources_page_paginates_without_duplicates(admin, db):
    for index in range(3):
        with db.begin():
            db.execute(
                text("""
                    INSERT INTO sources(feed_url, name, protocol, domain, reputation, interval_minutes, default_board_id, policy)
                    VALUES (:url, :name, 'rss', '数据库', 80, 60, 1, 'review')
                """),
                {"url": f"https://example.org/page-{index}.xml", "name": f"源-{index}"},
            )
    first = check_response(admin.get("/api/v1/sources", params={"limit": 2}), SOURCES, 200)
    assert [item["sourceId"] for item in first["items"]] == ["3", "2"]
    second = check_response(
        admin.get("/api/v1/sources", params={"limit": 2, "cursor": first["nextCursor"]}),
        SOURCES,
        200,
    )
    assert [item["sourceId"] for item in second["items"]] == ["1"]
    assert "nextCursor" not in second
    assert [*first["items"], *second["items"]][0]["config"]["defaultBoardId"] == "1"

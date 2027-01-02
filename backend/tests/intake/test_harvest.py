"""I2 #137: schedule and fetch with real PostgreSQL and local feed bytes."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app.harvest import worker
from backend.app.harvest.feed import InvalidFeed, parse_feed
from backend.app.harvest.jobs import schedule
from backend.app.harvest.worker import tick
from backend.app.intake.harvest import accept_item
from backend.samples.i2 import EPOCH, FixtureClock, feed_bytes
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.drafts.helpers import write_headers

ROUTE = "/sources/{sourceId}/runs"
PATH = "/api/v1" + ROUTE.format(sourceId=1)
RSS = "https://feeds.example.org/feed.rss"
ATOM = "https://ops.example.org/feed.atom"


@pytest.fixture
def sources(db):
    with db.begin():
        db.execute(
            text("""
                INSERT INTO sources(feed_url,name,protocol,domain,reputation,enabled,
                                    interval_minutes,next_run_at)
                VALUES (:rss,'weekly','rss','DB',80,true,30,:now),
                       (:atom,'ops','atom','DB',79,true,60,:now + interval '1 hour'),
                       ('https://feeds.example.org/off','off','rss','DB',99,false,10,:now)
            """),
            {"rss": RSS, "atom": ATOM, "now": EPOCH},
        )


def test_manual_contract_and_concurrent_replay(app, author, admin, sources, db):
    assert_contract(app, [ROUTE], ["RunResult"])
    check_response(author.post(PATH, headers=write_headers(author)), ROUTE, 403)
    h = write_headers(admin)
    check_response(admin.post(PATH.replace("sources/1", "sources/3"), headers=h), ROUTE, 409)
    check_response(admin.post(PATH.replace("sources/1", "sources/4"), headers=h), ROUTE, 404)
    check_response(admin.post(PATH, headers={**h, "X-CSRF-Token": "wrong"}), ROUTE, 403)
    check_response(admin.post(PATH, headers={**h, "Idempotency-Key": " "}), ROUTE, 422)

    gate = Barrier(2)

    def trigger(_):
        gate.wait(timeout=5)
        return check_response(admin.post(PATH, headers=h), ROUTE, 202)

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(trigger, range(2))) == [{"runId": "1", "status": "queued"}] * 2
    with db.begin():
        assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == 1
        assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE operator_id=2")) == 1
        db.execute(text("UPDATE sources SET enabled=false WHERE id=1"))
    # A historical receipt remains readable but a new key cannot enqueue another task.
    check_response(admin.post(PATH, headers=h), ROUTE, 202)
    check_response(admin.post(PATH, headers=write_headers(admin, "new")), ROUTE, 409)
    assert tick(app.state.engine, lambda _: pytest.fail("disabled source"), None, now=EPOCH) == 1
    assert check_response(admin.post(PATH, headers=h), ROUTE, 202)["status"] == "failed"
    with db.begin():
        db.execute(text("DELETE FROM member_roles WHERE role_code='admin'"))
    check_response(admin.post(PATH, headers=h), ROUTE, 403)


def test_manual_blocks_distinct_requests_until_source_is_idle(admin, sources, db):
    first = write_headers(admin, "first")
    second = write_headers(admin, "second")
    original = check_response(admin.post(PATH, headers=first), ROUTE, 202)
    check_response(admin.post(PATH, headers=second), ROUTE, 409)
    with db.begin():
        db.execute(text("UPDATE harvest_runs SET status='running' WHERE id=1"))
    check_response(admin.post(PATH, headers=second), ROUTE, 409)
    replay = check_response(admin.post(PATH, headers=first), ROUTE, 202)
    assert replay == dict(original, status="running")
    with db.begin():
        assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == 1
        db.execute(text("UPDATE harvest_runs SET status='completed' WHERE id=1"))
    assert check_response(admin.post(PATH, headers=second), ROUTE, 202)["runId"] == "2"


def test_concurrent_scans_latest_period_and_disable(app, sources, db):
    clock = FixtureClock()
    gate = Barrier(2)

    def scan(_):
        with app.state.engine.begin() as connection:
            gate.wait(timeout=5)
            return schedule(connection, clock.now())

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(scan, range(2))) == [[], [1]]
    with db.begin():
        assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE task_key='harvest/1'")) == 1
        db.execute(text("UPDATE sources SET interval_minutes=45 WHERE id=1"))
        clock.advance(1799)
        assert not schedule(db, clock.now())
        clock.advance(1)
        assert schedule(db, clock.now()) == [2]
        assert db.scalar(text("SELECT next_run_at FROM sources WHERE id=1")) == (
            clock.now() + timedelta(minutes=45)
        )
        db.execute(text("UPDATE sources SET enabled=false WHERE id=1"))
        clock.advance(2700)
        assert schedule(db, clock.now()) == [3]
        assert db.scalars(text("SELECT source_id FROM harvest_runs ORDER BY id")).all() == [1, 1, 2]


def test_manifest_is_committed_before_dispatch_and_not_refetched(app, sources, db):
    engine = app.state.engine
    requests = []

    def fetch(url):
        # Both the source and run are already committed and unlocked.
        with engine.begin() as check:
            check.execute(text("SELECT * FROM sources FOR UPDATE NOWAIT"))
            assert check.scalar(text("SELECT status FROM harvest_runs FOR UPDATE NOWAIT")) == "running"
        requests.append(url)
        return feed_bytes(url)

    assert tick(engine, fetch, None, now=EPOCH) == 1
    assert tick(engine, fetch, None, now=EPOCH) is None
    with db.begin():
        snapshots = db.scalars(text("SELECT snapshot FROM harvest_items")).all()
        assert len(snapshots) == 3
        assert all(i["domain"] == "DB" and i["source"] == "weekly" for i in snapshots)
        assert sum("originalUrl" not in i for i in snapshots) == 1
        db.execute(text("UPDATE sources SET name='updated' WHERE id=1"))
    seen = []

    def accept(conn, run, key):
        with engine.begin() as other:
            assert other.scalar(
                text("SELECT id FROM sources WHERE id=1 FOR UPDATE SKIP LOCKED")
            ) is None
        row = conn.scalar(
            text("SELECT snapshot FROM harvest_items WHERE run_id=:run AND input_key=:key"),
            {"run": run, "key": key},
        )
        assert row["source"] == "weekly"
        seen.append(key)

    assert tick(engine, fetch, accept, now=EPOCH) == 1
    assert requests == [RSS]
    assert len(set(seen)) == 3
    assert db.scalar(text("SELECT status FROM harvest_runs")) == "completed"


@pytest.mark.parametrize("resume", [False, True])
def test_replaced_subscription_cannot_publish_old_items(app, sources, db, resume, caplog):
    engine = app.state.engine
    requests = []
    old_url = RSS + "?token=private-token"
    with db.begin():
        db.execute(text("UPDATE sources SET feed_url=:url WHERE id=1"), {"url": old_url})

    def replace_source():
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE sources SET feed_url=:url, protocol=:protocol, name='replacement',
                                   policy='auto' WHERE id=1
            """), {
                "url": old_url if resume else RSS,
                "protocol": "atom" if resume else "rss",
            })

    def fetch(url):
        requests.append(url)
        if not resume:
            replace_source()
        return feed_bytes(RSS)

    caplog.set_level(logging.INFO)
    if resume:
        assert tick(engine, fetch, None, now=EPOCH) == 1
        replace_source()
    assert tick(engine, fetch, lambda *_: pytest.fail("stale input dispatched"), now=EPOCH) == 1
    assert requests == [old_url]
    assert db.execute(text("SELECT status,failure FROM harvest_runs")).one() == (
        "failed", "订阅地址或协议已变更"
    )
    snapshots = db.scalars(text("SELECT snapshot FROM harvest_items")).all()
    assert len(snapshots) == 3
    assert "private-token" not in str(snapshots) + caplog.text


def test_atom_inherited_author_has_an_aggregate_budget(app, sources, db, monkeypatch):
    with db.begin():
        db.execute(text("UPDATE sources SET protocol='atom' WHERE id=1"))
    monkeypatch.setattr(worker, "MAX_MANIFEST_BYTES", 2048)
    xml = (
        '<feed xmlns="http://www.w3.org/2005/Atom"><author><name>' + "甲" * 400 +
        '</name></author><entry><title>A</title></entry><entry><title>B</title></entry></feed>'
    ).encode()
    assert len(xml) < worker.MAX_MANIFEST_BYTES
    assert len(parse_feed(xml, "atom")) == 2
    assert tick(app.state.engine, lambda _: xml, None, now=EPOCH) == 1
    assert db.scalar(text("SELECT status FROM harvest_runs")) == "failed"
    assert db.scalar(text("SELECT count(*) FROM harvest_items")) == 0


def test_format_failure_and_timeout_are_isolated_and_sanitized(app, sources, db, caplog):
    with db.begin():
        db.execute(
            text("""
                UPDATE sources SET next_run_at=:now WHERE id=2;
            """),
            {"now": EPOCH},
        )
        db.execute(text("""
            INSERT INTO sources(feed_url,name,protocol,domain,reputation,interval_minutes,next_run_at)
            VALUES ('https://feeds.example.org/slow','slow','rss','DB',80,60,:now)
        """), {"now": EPOCH})
    calls = []

    def fetch(url):
        calls.append(url)
        if url == RSS:
            return b"<private-content>"
        if url.endswith("slow"):
            raise TimeoutError("sensitive-query")
        return feed_bytes(url)

    caplog.set_level(logging.INFO)
    for result in (1, 2, 3, 3, 3, 3, None):
        assert tick(app.state.engine, fetch, lambda *_: None, now=EPOCH) == result
    assert calls == [RSS, ATOM] + ["https://feeds.example.org/slow"] * 4
    assert db.execute(text("SELECT status,failure FROM harvest_runs ORDER BY id")).all() == [
        ("failed", "订阅格式错误"), ("completed", None), ("failed", "读取超时")
    ]
    assert db.scalar(text("SELECT count(*) FROM harvest_items WHERE run_id=2")) == 2
    for value in ("sensitive-query", "private-content", "https://"):
        assert value not in caplog.text


def test_two_workers_claim_once_with_empty_feed(app, sources, db):
    gate = Barrier(2)
    calls = []

    def fetch(url):
        calls.append(url)
        return b"<rss><channel/></rss>"

    def work(_):
        gate.wait(timeout=5)
        return tick(app.state.engine, fetch, None, now=EPOCH)

    with ThreadPoolExecutor(2) as pool:
        assert set(pool.map(work, range(2))) == {1, None}
    assert calls == [RSS]
    assert db.scalar(text("SELECT status FROM harvest_runs")) == "completed"


def test_worker_publishes_article_title_instead_of_media_caption(app, db, author, sources):
    with db.begin():
        db.execute(text("UPDATE sources SET policy='auto', default_board_id=1 WHERE id=1"))
    xml = b"""<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item>
      <media:title>Photo caption</media:title><title>Article</title>
      <link>https://example.org/story</link></item></channel></rss>"""
    assert tick(app.state.engine, lambda _: xml, accept_item, now=EPOCH) == 1
    assert db.execute(text("SELECT title, publication_state FROM posts")).one() == ("Article", "public")


def test_feed_adapter_local_inputs_are_stable_and_do_not_expand_entities():
    for url, protocol in ((RSS, "rss"), (ATOM, "atom")):
        parsed = parse_feed(feed_bytes(url), protocol)
        assert parsed == parse_feed(feed_bytes(url), protocol)
        item = next(iter(parsed.values()))
        assert item["authorName"] and item["publishedAt"] == "2026-12-29T08:00:00+00:00"
    for data in (
        b"<!DOCTYPE rss [<!ENTITY test 'x'>]><rss><channel/></rss>",
        b"<rss/>",
        b"<rss><channel><item></item></channel></rss>",
        b"<rss><channel><item><title>a</title><guid>1</guid></item>"
        b"<item><title>b</title><guid>1</guid></item></channel></rss>",
    ):
        with pytest.raises(InvalidFeed):
            parse_feed(data, "rss")

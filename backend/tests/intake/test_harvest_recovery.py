"""IT-02 / #141. Real leases, row locks, dispatch transactions and HTTP handlers."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app.harvest import worker
from backend.app.intake.harvest import accept_item
from backend.samples.i2 import EPOCH, feed_bytes
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.drafts.helpers import write_headers

from .helpers import RECEIPTS, counts
from .test_review_transactions import wait_for_blocked

ROUTE = "/harvest-runs/{runId}/retry"
PATH = "/api/v1" + ROUTE.format(runId=1)
RSS = "https://feeds.example.org/feed.rss"
ATOM = "https://ops.example.org/feed.atom"


@pytest.fixture
def engine(author, db, monkeypatch):
    # In-process Alembic tests disable existing loggers via fileConfig.
    # A real worker starts separately and always has its own enabled logger.
    monkeypatch.setattr(worker.LOG, "disabled", False)
    with db.begin():
        db.execute(text("""
            INSERT INTO sources(feed_url,name,protocol,domain,reputation,policy,
                                interval_minutes,next_run_at,default_board_id)
            VALUES (:rss,'weekly','rss','DB',80,'auto',60,:now,1)
        """), {"rss": RSS, "now": EPOCH})
    return db.engine


def race(action):
    gate = Barrier(2, timeout=10)

    def run():
        gate.wait()
        return action()

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(run) for _ in range(2)]
        return [job.result(timeout=15) for job in jobs]


def state(db):
    return db.execute(text("""
        SELECT status, retry_count, failure, lease_until IS NULL, finished_at IS NOT NULL
          FROM harvest_runs WHERE id=1
    """)).one()


def expire(db):
    return db.scalar(text("""
        UPDATE harvest_runs SET lease_until=clock_timestamp()-interval '1 second'
         WHERE id=1 RETURNING lease_until
    """))


def no_fetch(_):
    pytest.fail("a persisted manifest must never be fetched again")


def stop(run, key):
    raise SystemExit("worker stopped")


def test_timeout_yields_to_healthy_source_and_admin_retries_once(
    app, engine, db, author, admin, caplog
):
    caplog.set_level(logging.INFO)
    assert_contract(app, [ROUTE], ["RunResult"])
    with db.begin():
        db.execute(text("""
            INSERT INTO sources(feed_url,name,protocol,domain,interval_minutes,next_run_at)
            VALUES (:url,'healthy','atom','DB',60,:now)
        """), {"url": ATOM, "now": EPOCH})
    calls = []

    def fetch(url):
        calls.append(url)
        if url == RSS:
            raise TimeoutError("private-token")
        return feed_bytes(url)

    for target in (1, 2, 1, 1, 1, None):
        assert worker.tick(engine, fetch, accept_item, now=EPOCH) == target
    assert calls == [RSS, ATOM, RSS, RSS, RSS]
    assert "private-token" not in caplog.text
    assert "source=1 run=1 status=failed retries=3" in caplog.text
    assert "source=2 run=2 status=completed" in caplog.text
    with db.begin():
        assert state(db) == ("failed", 3, "读取超时", True, True)
        assert db.scalar(text("SELECT count(*) FROM intake_records WHERE run_id=2")) == 2
        original = db.scalar(text("SELECT batch_key FROM harvest_runs WHERE id=1"))
        db.execute(text("UPDATE sources SET enabled=false WHERE id=1"))

    headers = write_headers(admin)
    check_response(author.post(PATH, headers=write_headers(author)), ROUTE, 403)
    check_response(admin.post(PATH, headers=headers), ROUTE, 409)
    check_response(admin.post(PATH.replace("/1/", "/9/"), headers=headers), ROUTE, 404)
    check_response(admin.post(PATH, headers={**headers, "X-CSRF-Token": "bad"}), ROUTE, 403)
    check_response(admin.post(PATH, headers={**headers, "Idempotency-Key": " "}), ROUTE, 422)
    with db.begin():
        db.execute(text("UPDATE sources SET enabled=true WHERE id=1"))

    def retry():
        return check_response(admin.post(PATH, headers=headers), ROUTE, 202)

    assert race(retry) == [{"runId": "1", "status": "queued"}] * 2
    check_response(admin.post(PATH, headers=write_headers(admin, "again")), ROUTE, 409)
    with db.begin():
        assert state(db) == ("queued", 0, None, True, False)
        assert db.execute(text("""
            SELECT operator_id, before_data, after_data FROM audit_logs WHERE action='retry'
        """)).one() == (2, {"status": "failed", "retries": 3}, {"status": "queued", "retries": 0})
    assert worker.tick(engine, feed_bytes, accept_item, now=EPOCH) == 1
    assert retry() == {"runId": "1", "status": "completed"}
    check_response(admin.post(PATH, headers=write_headers(admin, "again")), ROUTE, 409)
    with db.begin():
        assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == 2
        assert db.scalar(text("SELECT batch_key FROM harvest_runs WHERE id=1")) == original
        assert state(db) == ("completed", 0, None, True, True)
        db.execute(text("DELETE FROM member_roles WHERE role_code='admin'"))
    check_response(admin.post(PATH, headers=headers), ROUTE, 403)


def test_fresh_minute_batches_cannot_starve_retries(engine, db):
    with db.begin():
        db.execute(text("""
            INSERT INTO sources(feed_url,name,protocol,domain,interval_minutes,next_run_at)
            VALUES (:url,'healthy','atom','DB',1,:next)
        """), {"url": ATOM, "next": EPOCH + timedelta(minutes=1)})
    calls = []

    def fetch(url):
        calls.append(url)
        if url == RSS:
            raise TimeoutError()
        return b"<feed xmlns='http://www.w3.org/2005/Atom'/>"

    for minute in range(7):
        worker.tick(engine, fetch, accept_item, now=EPOCH + timedelta(minutes=minute))
        if minute == 0:
            # Gaps in identity values must not remove the healthy source's turn.
            with db.begin():
                db.execute(text("SELECT setval(pg_get_serial_sequence('harvest_runs','id'),50)"))
    assert calls == [RSS, ATOM, RSS, ATOM, RSS, ATOM, RSS]
    assert state(db) == ("failed", 3, "读取超时", True, True)


def test_stop_after_first_receipt_reclaim_once_and_reject_stale_writer(
    engine, db, admin, author, caplog
):
    caplog.set_level(logging.INFO)
    with pytest.raises(SystemExit):
        worker.tick(engine, feed_bytes, accept_item, now=EPOCH, after_item=stop)
    with db.begin():
        manifest = db.execute(text("SELECT * FROM harvest_items ORDER BY input_key")).all()
        assert len(manifest) == 3
        first = db.execute(text("SELECT id,input_key,resource_id FROM intake_records")).one()
        old = db.execute(text("""
            SELECT r.*,s.name,s.domain,s.protocol,s.feed_url,s.default_board_id
              FROM harvest_runs r JOIN sources s ON s.id=r.source_id
        """)).one()
        assert state(db) == ("running", 0, None, False, False)
    assert author.get("/api/v1/posts/1").status_code == 200
    assert admin.get(RECEIPTS + str(first.id)).json()["outcome"] == "published"
    check_response(admin.post(PATH, headers=write_headers(admin)), ROUTE, 409)
    assert worker.tick(engine, no_fetch, accept_item, now=EPOCH) is None
    with db.begin():
        expired = expire(db)
    # Even the matching token loses write authority at its deadline, before takeover.
    worker._finish(engine, old, expired, "failed", "obsolete")
    with pytest.raises(worker.LeaseLost):
        worker._save(engine, old, expired, {"extra": {"title": "stale"}})
    seen = []

    def dispatch(conn, run, key):
        seen.append(key)
        return accept_item(conn, run, key)

    assert set(race(lambda: worker.tick(engine, no_fetch, dispatch, now=EPOCH))) == {None, 1}
    assert sorted(seen) == [item.input_key for item in manifest if item.input_key != first.input_key]
    worker._finish(engine, old, old.lease_until, "failed", "obsolete")
    with db.begin():
        assert state(db) == ("completed", 0, None, True, True)
        assert db.execute(text("SELECT * FROM harvest_items ORDER BY input_key")).all() == manifest
        assert db.execute(text("SELECT id,input_key,resource_id FROM intake_records WHERE id=1")).one() == first
        assert counts(db)[:6] == (2, 2, 2, 2, 1, 3)
        candidate = db.scalar(text("SELECT candidate_id FROM intake_records WHERE outcome='pending'"))
    response = admin.post(
        f"/api/v1/candidates/{candidate}/decision", headers=write_headers(admin, "review"),
        json={"action": "return", "reason": "原文缺失"},
    )
    assert response.status_code == 200 and response.json()["outcome"] == "returned"
    assert db.execute(text("""
        SELECT initial_outcome,outcome FROM intake_records WHERE candidate_id IS NOT NULL
    """)).one() == ("pending", "returned")
    assert "'published': 2" in caplog.text and "'pending': 1" in caplog.text


@pytest.mark.parametrize("stop_at", [1, 3])
def test_manual_recovery_of_expired_run_without_refetch(engine, db, admin, stop_at):
    committed = []

    def interrupt(run, key):
        committed.append(key)
        if len(committed) == stop_at:
            stop(run, key)

    with pytest.raises(SystemExit):
        worker.tick(engine, feed_bytes, accept_item, now=EPOCH, after_item=interrupt)
    with db.begin():
        expire(db)
    headers = write_headers(admin)
    check_response(admin.post(PATH, headers=headers), ROUTE, 202)
    seen = []
    assert worker.tick(
        engine, no_fetch, accept_item, now=EPOCH, after_item=lambda _, key: seen.append(key)
    ) == 1
    assert len(seen) == 3 - stop_at and not set(seen).intersection(committed)
    assert check_response(admin.post(PATH, headers=headers), ROUTE, 202)["status"] == "completed"
    assert counts(db)[:6] == (2, 2, 2, 2, 1, 3)


def test_old_worker_cannot_resume_after_new_claim_or_replace_new_result(engine, db):
    def takeover(run, key):
        with db.begin():
            expire(db)
        assert worker.tick(engine, no_fetch, accept_item, now=EPOCH) == 1

    seen = []

    def old_dispatch(conn, run, key):
        seen.append(key)
        accept_item(conn, run, key)

    assert worker.tick(engine, feed_bytes, old_dispatch, now=EPOCH, after_item=takeover) == 1
    assert len(seen) == 1
    assert state(db) == ("completed", 0, None, True, True)
    assert counts(db)[:6] == (2, 2, 2, 2, 1, 3)


def test_loss_during_intake_rolls_back_item_and_receipt(engine, db):
    def delayed(conn, run, key):
        accept_item(conn, run, key)
        expire(conn)

    assert worker.tick(engine, feed_bytes, delayed, now=EPOCH) == 1
    with db.begin():
        assert state(db) == ("running", 0, None, False, False)
        assert counts(db)[:6] == (0, 0, 0, 0, 0, 0)
        expire(db)
    assert worker.tick(engine, no_fetch, accept_item, now=EPOCH) == 1
    assert counts(db)[:6] == (2, 2, 2, 2, 1, 3)


@pytest.mark.parametrize("manual", [False, True])
def test_waiting_on_unchanged_row_rechecks_deadline(engine, db, admin, manual):
    with db.begin():
        old = db.execute(text("""
            INSERT INTO harvest_runs(source_id,batch_key,status,lease_until)
            VALUES (1,'blocked','running',clock_timestamp()+interval '1.5 seconds')
            RETURNING *
        """)).one()
    # A pure row lock causes a wait without a row version change. PostgreSQL
    # does not necessarily re-evaluate the original UPDATE predicate on wake.
    headers = write_headers(admin)
    with ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text("SELECT id FROM harvest_runs FOR UPDATE"))
            if manual:
                finish = pool.submit(admin.post, PATH, headers=headers)
            else:
                finish = pool.submit(worker._finish, engine, old, old.lease_until, "failed", "stale")
            wait_for_blocked(db)
            db.execute(text("""
                SELECT pg_sleep(greatest(0,extract(epoch FROM lease_until-clock_timestamp()))+0.1)
                  FROM harvest_runs
            """))
        result = finish.result(timeout=10)
    if manual:
        check_response(result, ROUTE, 202)
        assert state(db) == ("queued", 0, None, True, False)
    else:
        assert state(db) == ("running", 0, None, False, False)


def test_partial_failure_is_not_a_fetch_retry_and_manual_retry_skips_committed(engine, db, admin):
    dispatched = []

    def fail_second(conn, run, key):
        dispatched.append(key)
        accept_item(conn, run, key)
        if len(dispatched) == 2:
            raise RuntimeError("private input")

    assert worker.tick(engine, feed_bytes, fail_second, now=EPOCH) == 1
    with db.begin():
        assert state(db) == ("failed", 0, "处理采集批次失败", True, True)
        assert db.scalars(text("SELECT input_key FROM intake_records")).all() == dispatched[:1]
    check_response(admin.post(PATH, headers=write_headers(admin)), ROUTE, 202)
    assert worker.tick(engine, no_fetch, fail_second, now=EPOCH) == 1
    assert len(dispatched) == 4 and dispatched[0] not in dispatched[2:]
    assert state(db) == ("completed", 0, None, True, True)
    assert counts(db)[:6] == (2, 2, 2, 2, 1, 3)


def test_active_source_excludes_second_batch_and_delayed_timeout_is_discarded(engine, db):
    def slow_fetch(url):
        with db.begin():
            db.execute(text("INSERT INTO harvest_runs(source_id,batch_key) VALUES (1,'other')"))
        assert worker.tick(engine, no_fetch, accept_item, now=EPOCH) is None
        with db.begin():
            expire(db)
        assert worker.tick(engine, feed_bytes, accept_item, now=EPOCH) == 1
        raise TimeoutError()

    assert worker.tick(engine, slow_fetch, accept_item, now=EPOCH) == 1
    assert state(db) == ("completed", 0, None, True, True)
    assert worker.tick(engine, feed_bytes, accept_item, now=EPOCH) == 2
    assert counts(db)[:6] == (2, 2, 2, 2, 2, 6)

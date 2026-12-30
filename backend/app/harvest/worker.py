"""Separate feed worker. Run with python -m app.harvest.worker in the API image."""

import json
import logging
import os
import signal
import time
from datetime import datetime
from functools import partial
from importlib.util import find_spec

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from ..feed_identity import feed_fingerprint
from . import egress
from .feed import InvalidFeed, parse_feed
from .jobs import schedule

LOG = logging.getLogger(__name__)
MAX_MANIFEST_BYTES = 8 * 1024 * 1024


class SourceChanged(Exception):
    pass


class LeaseLost(Exception):
    pass


def receiver():
    """K03 owns intake and its transaction policy. Do not mask a broken dependency."""
    if find_spec(f"{__package__.rsplit('.', 1)[0]}.intake.harvest") is None:
        return None
    from ..intake.harvest import accept_item

    return accept_item


def _claim(db, can_dispatch):
    run = db.execute(
        text("""
            SELECT r.id, r.source_id, r.retry_count, s.enabled, s.feed_url, s.protocol,
                   s.name, s.domain, s.default_board_id
              FROM harvest_runs r JOIN sources s ON s.id=r.source_id
             WHERE (r.status='queued' OR
                    (r.status='running' AND r.lease_until <= clock_timestamp()) OR
                    (:dispatch AND r.status='running' AND r.lease_until IS NULL AND
                     EXISTS (SELECT 1 FROM harvest_items h WHERE h.run_id=r.id)))
               AND NOT EXISTS (
                   SELECT 1 FROM harvest_runs other
                    WHERE other.source_id=r.source_id AND other.id <> r.id
                      AND ((other.id < r.id AND other.status IN ('queued','running')) OR
                           (other.status='running' AND other.lease_until > clock_timestamp()))
               )
             -- Move one actual queue position per timeout, including already
             -- served positions. Fresh arrivals cannot jump ahead indefinitely.
             ORDER BY CASE WHEN r.retry_count=0 THEN r.id ELSE (
                 SELECT n.id FROM harvest_runs n WHERE n.id >= r.id
                  ORDER BY n.id OFFSET r.retry_count LIMIT 1
             ) END NULLS LAST, r.retry_count, r.id
             LIMIT 1 FOR UPDATE OF r,s SKIP LOCKED
        """),
        {"dispatch": can_dispatch},
    ).one_or_none()
    if run is None:
        return None
    lease = db.scalar(
        text("""
            UPDATE harvest_runs SET status='running', lease_until=clock_timestamp()+interval '5 minutes',
                   failure=NULL, finished_at=NULL WHERE id=:id RETURNING lease_until
        """),
        {"id": run.id},
    )
    manifest = db.execute(
        text("""
            SELECT h.input_key, i.id FROM harvest_items h
              LEFT JOIN intake_records i USING (run_id,input_key)
             WHERE h.run_id=:id ORDER BY h.input_key
        """),
        {"id": run.id},
    ).all()
    # An empty list means all receipts were committed before the interruption.
    # Only an absent manifest (None) permits another network read.
    missing = [key for key, receipt in manifest if receipt is None] if manifest else None
    return run, lease, missing


def _lock(db, run, lease):
    if db.scalar(
        text("""
            SELECT id FROM harvest_runs
            WHERE id=:id AND status='running' AND lease_until=:lease
              AND lease_until > clock_timestamp() FOR UPDATE
        """),
        {"id": run.id, "lease": lease},
    ) is None:
        raise LeaseLost()


def _renew(db, run, lease):
    # The exact DB-issued expiry fences each holder. Check it again after any
    # lock waits in intake so an expired item rolls back with its receipt.
    renewed = db.scalar(
        text("""
            UPDATE harvest_runs SET lease_until=clock_timestamp()+interval '5 minutes'
             WHERE id=:id AND status='running' AND lease_until=:lease
               AND lease_until > clock_timestamp() RETURNING lease_until
        """),
        {"id": run.id, "lease": lease},
    )
    if renewed is None:
        raise LeaseLost()
    return renewed


def _save(engine, run, lease, entries):
    source = {
        "source": run.name, "domain": run.domain,
        "feedFingerprint": feed_fingerprint(run.protocol, run.feed_url),
    }
    if run.default_board_id is not None:
        source["boardId"] = str(run.default_board_id)
    # Atom can repeat a single feed-level author across the entire manifest.
    rows = []
    remaining = MAX_MANIFEST_BYTES
    for key, item in entries.items():
        snapshot = json.dumps({**item, **source}, ensure_ascii=False)
        remaining -= len(snapshot.encode())
        if remaining < 0:
            raise InvalidFeed()
        rows.append({"run": run.id, "key": key, "item": snapshot})
    with engine.begin() as db:
        _lock(db, run, lease)
        db.execute(
            text("""
                INSERT INTO harvest_items(run_id,input_key,snapshot)
                VALUES (:run, :key, CAST(:item AS jsonb))
            """),
            rows,
        )
        lease = _renew(db, run, lease)
    return list(entries), lease


def _check_source(db, run, key):
    # Recheck the saved identity, even when resuming a manifest without a fetch.
    # Hold both rows until intake commits so a replacement source cannot confer trust.
    row = db.execute(
        text("""
            SELECT s.protocol, s.feed_url, h.snapshot->>'feedFingerprint' AS fingerprint
              FROM harvest_items h JOIN harvest_runs r ON r.id=h.run_id
              JOIN sources s ON s.id=r.source_id
             WHERE h.run_id=:run AND h.input_key=:key
             FOR UPDATE OF h FOR SHARE OF s
        """),
        {"run": run.id, "key": key},
    ).one()
    if row.fingerprint != feed_fingerprint(row.protocol, row.feed_url):
        raise SourceChanged()


def _finish(engine, run, lease, status, failure=None):
    retry_count = run.retry_count + int(status == "queued")
    with engine.begin() as db:
        # PostgreSQL can evaluate a time-dependent UPDATE predicate before
        # waiting on an unchanged row. Take the lock first, then check DB time.
        try:
            _lock(db, run, lease)
        except LeaseLost:
            return
        updated = db.scalar(
            text("""
                UPDATE harvest_runs SET status=:status, failure=:failure, lease_until=NULL,
                    retry_count=:retries,
                    finished_at=CASE WHEN :status IN ('failed','completed') THEN clock_timestamp() END
                WHERE id=:id AND status='running' AND lease_until=:lease
                  AND lease_until > clock_timestamp() RETURNING id
            """),
            {"id": run.id, "status": status, "failure": failure, "lease": lease,
             "retries": retry_count},
        )
        if updated is None:
            return
        counts = dict(db.execute(
            text("""
                SELECT initial_outcome, count(*) FROM intake_records
                 WHERE run_id=:run GROUP BY initial_outcome
            """),
            {"run": run.id},
        ).all())
    LOG.info("harvest source=%d run=%d status=%s retries=%d failure=%s initial=%s",
             run.source_id, run.id, status, retry_count, failure, counts)


def tick(engine: Engine, fetch, accept_item, *, now: datetime | None = None,
         parse=parse_feed, after_item=None) -> int | None:
    """Scan due sources and consume at most one job. HTTP and XML never hold a DB lock."""
    with engine.begin() as db:
        schedule(db, now)
        claim = _claim(db, accept_item is not None)
    if claim is None:
        return None
    run, lease, keys = claim
    LOG.info("harvest source=%d run=%d lease=%s retries=%d",
             run.source_id, run.id, lease.isoformat(), run.retry_count)
    if not run.enabled:
        _finish(engine, run, lease, "failed", "来源已停用")
        return run.id
    try:
        if keys is None:
            try:
                data = fetch(run.feed_url)
            except TimeoutError:
                # Yield to fresh work instead of timing out four times in a row.
                status = "queued" if run.retry_count < 3 else "failed"
                _finish(engine, run, lease, status, "读取超时")
                return run.id
            entries = parse(data, run.protocol)
            if not entries:
                _finish(engine, run, lease, "completed")
                return run.id
            keys, lease = _save(engine, run, lease, entries)
        if keys and accept_item is None:
            # The immutable manifest is ready. Only a worker with K03 can resume it.
            _finish(engine, run, lease, "running")
            return run.id
        for key in keys:
            with engine.begin() as db:
                _lock(db, run, lease)
                _check_source(db, run, key)
                accept_item(db, run.id, key)
                lease = _renew(db, run, lease)
            if after_item is not None:
                # DEP-T3 observes a committed receipt with the run still unconfirmed.
                after_item(run.id, key)
    except LeaseLost:
        LOG.info("harvest run=%d lease lost", run.id)
        return run.id
    except SourceChanged:
        failure = "订阅地址或协议已变更"
    except egress.Blocked:
        failure = "订阅地址或响应不符合出口策略"
    except InvalidFeed:
        failure = "订阅格式错误"
    except OSError:
        failure = "读取订阅失败"
    except Exception:
        # Third-party parsers, transports and SQL errors can contain data or credentials.
        failure = "处理采集批次失败"
    else:
        _finish(engine, run, lease, "completed")
        return run.id
    _finish(engine, run, lease, "failed", failure)
    return run.id


def serve(engine, fetch):
    accept_item = receiver()
    while True:
        try:
            if tick(engine, fetch, accept_item) is not None:
                continue
        except SQLAlchemyError:
            LOG.error("harvest database unavailable")
        time.sleep(3)


def _deadline(signum, frame):
    raise TimeoutError()


def _read(url, *, hosts):
    # Bound DNS and the entire redirect chain, including slow trickle responses.
    # This entry point runs in the main thread of the Linux worker container.
    signal.alarm(20)
    try:
        return egress.fetch(url, hosts)
    finally:
        signal.alarm(0)


def main():
    logging.basicConfig(level=logging.INFO)
    hosts = frozenset(
        name.strip().lower() for name in os.getenv("HARVEST_HOSTS", "").split(",") if name.strip()
    )
    if not hosts:
        raise SystemExit("Configure HARVEST_HOSTS before starting worker")
    signal.signal(signal.SIGALRM, _deadline)
    engine = create_engine(
        os.environ["DATABASE_URL"],
        pool_pre_ping=True,
        hide_parameters=True,
        isolation_level="READ COMMITTED",
    )
    try:
        serve(engine, partial(_read, hosts=hosts))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

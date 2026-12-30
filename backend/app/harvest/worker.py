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


def receiver():
    """K03 owns intake and its transaction policy. Do not mask a broken dependency."""
    if find_spec(f"{__package__.rsplit('.', 1)[0]}.intake.harvest") is None:
        return None
    from ..intake.harvest import accept_item

    return accept_item


def _claim(db, can_dispatch):
    run = db.execute(
        text("""
            SELECT r.id, s.enabled, s.feed_url, s.protocol, s.name, s.domain, s.default_board_id
              FROM harvest_runs r JOIN sources s ON s.id=r.source_id
             WHERE r.status='queued' OR
                   (:dispatch AND r.status='running' AND r.lease_until IS NULL AND
                    EXISTS (SELECT 1 FROM harvest_items h WHERE h.run_id=r.id))
             ORDER BY r.id LIMIT 1 FOR UPDATE OF r SKIP LOCKED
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
    keys = db.scalars(
        text("SELECT input_key FROM harvest_items WHERE run_id=:id ORDER BY input_key"),
        {"id": run.id},
    ).all()
    return run, lease, keys


def _lock(db, run, lease):
    db.execute(
        text("""
            SELECT id FROM harvest_runs
            WHERE id=:id AND status='running' AND lease_until=:lease FOR UPDATE
        """),
        {"id": run.id, "lease": lease},
    ).scalar_one()


def _save(engine, run, lease, entries):
    if not entries:
        return []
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
    return list(entries)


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
    with engine.begin() as db:
        updated = db.scalar(
            text("""
                UPDATE harvest_runs SET status=:status, failure=:failure, lease_until=NULL,
                    finished_at=CASE WHEN :status='running' THEN NULL ELSE clock_timestamp() END
                WHERE id=:id AND status='running' AND lease_until=:lease RETURNING id
            """),
            {"id": run.id, "status": status, "failure": failure, "lease": lease},
        )
    if updated is not None:
        LOG.info("harvest run=%d result=%s", run.id, failure or status)


def tick(engine: Engine, fetch, accept_item, *, now: datetime | None = None,
         parse=parse_feed) -> int | None:
    """Scan due sources and consume at most one job. HTTP and XML never hold a DB lock."""
    with engine.begin() as db:
        schedule(db, now)
        claim = _claim(db, accept_item is not None)
    if claim is None:
        return None
    run, lease, keys = claim
    if not run.enabled:
        _finish(engine, run, lease, "failed", "来源已停用")
        return run.id
    try:
        if not keys:
            entries = parse(fetch(run.feed_url), run.protocol)
            keys = _save(engine, run, lease, entries)
        if keys and accept_item is None:
            # The immutable manifest is ready. Only a worker with K03 can resume it.
            _finish(engine, run, lease, "running")
            return run.id
        for key in keys:
            with engine.begin() as db:
                _lock(db, run, lease)
                _check_source(db, run, key)
                accept_item(db, run.id, key)
    except SourceChanged:
        failure = "订阅地址或协议已变更"
    except TimeoutError:
        failure = "读取超时"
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

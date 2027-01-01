"""Live checks. No resets, synthetic HTTP responses or private content in results."""

import http.cookiejar
import json
import time
import urllib.request

from sqlalchemy import text

from backend.app.harvest.feed import parse_feed
from backend.samples.online_seed import FIXED_URL, ORIGIN, marker, password_for
from backend.tools.feed_fixture_server import rss


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_site(key):
    # Never forward a login, session or CSRF token to a redirect or ambient proxy.
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect(),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
    )

    def call(path, *, method="GET", data=None, token=None):
        headers = {"Origin": ORIGIN}
        if token:
            headers.update({"X-CSRF-Token": token, "Content-Type": "application/json"})
        body = json.dumps(data).encode() if data is not None else None
        request = urllib.request.Request(ORIGIN + path, body, headers, method=method)
        with opener.open(request, timeout=10) as response:
            if response.status != (204 if method == "DELETE" else 200):
                raise RuntimeError("HTTP status mismatch")
            if method == "DELETE":
                return
            if path == "/":
                if b'id="app"' not in response.read(1024 * 1024):
                    raise RuntimeError("web index missing")
                return
            return json.load(response)

    call("/")
    session = "/api/v1/session"
    member = call(
        session, method="POST", token=call(session)["csrfToken"],
        data={"login": "reader", "password": password_for(key, "reader")},
    )
    try:
        if not member.get("memberId") or call(session).get("memberId") != member["memberId"]:
            raise RuntimeError("session mismatch")
        post = call("/api/v1/posts?limit=1")["items"][0]
        detail = call("/api/v1/posts/" + str(int(post["id"])))
        if detail["summary"]["id"] != post["id"] or not detail["summary"]["title"]:
            raise RuntimeError("detail mismatch")
    finally:
        call(session, method="DELETE", token=member["csrfToken"])
    return {"login": True, "page": True, "detail": True}


def source_status(db):
    """Use recorded IDs so later edits to a real URL or label never cause re-creation."""
    sources = marker(db)["real"]
    rows = db.execute(text("""
        SELECT s.id AS "sourceId", s.enabled, r.id AS "runId",
               COALESCE(r.status,'none') AS status, COALESCE(r.retry_count,0) AS retries,
               CASE WHEN r.failure IS NULL THEN 0
                    WHEN r.failure='读取超时' THEN 1
                    WHEN r.failure='订阅地址或响应不符合出口策略' THEN 2
                    WHEN r.failure='订阅格式错误' THEN 3
                    WHEN r.failure='读取订阅失败' THEN 4
                    ELSE 5 END AS "failureCode",
               count(i.id) FILTER (WHERE i.initial_outcome='pending') AS pending,
               count(i.id) FILTER (WHERE i.initial_outcome='linked') AS linked,
               count(i.id) FILTER (WHERE i.initial_outcome='published') AS published,
               count(i.id) FILTER (WHERE i.initial_outcome='failed') AS failed
        FROM sources s
        LEFT JOIN LATERAL (
            SELECT id,status,retry_count,failure FROM harvest_runs WHERE source_id=s.id
            ORDER BY id DESC LIMIT 1
        ) r ON true
        LEFT JOIN intake_records i ON i.run_id=r.id
        WHERE s.id=ANY(:ids)
        GROUP BY s.id,r.id,r.status,r.retry_count,r.failure ORDER BY s.id
    """), {"ids": sources}).mappings()
    return [dict(row) for row in rows]


def report_sources(engine, *, wait=0):
    """Allow a short first scan, without making a release depend on a third-party site."""
    deadline = time.monotonic() + wait
    while True:
        with engine.begin() as db:
            rows = source_status(db)
        busy = any(r["enabled"] and r["status"] in ("none", "queued", "running") for r in rows)
        if not busy or time.monotonic() >= deadline:
            return rows
        time.sleep(2)


def _switch(db, source, enabled):
    # Only the reserved test source is rescheduled. A 24h interval prevents a
    # second scheduled batch even if the first one takes longer than a minute.
    result = db.execute(text("""
        UPDATE sources SET enabled=:enabled,
            next_run_at=CASE WHEN :enabled THEN clock_timestamp() ELSE next_run_at END
        WHERE id=:id AND (NOT :enabled OR (
            feed_url=:url AND protocol='rss' AND policy='review'
            AND interval_minutes=1440 AND reputation=0 AND default_board_id IS NULL
        ))
    """), {"id": source, "url": FIXED_URL, "enabled": enabled})
    if result.rowcount != 1:
        raise RuntimeError("reserved source configuration changed")
    db.execute(text("""
        INSERT INTO audit_logs(task_key,target_kind,target_key,action,before_data,after_data,reason)
        VALUES ('deployment/smoke','source',:source,'smoke',
                jsonb_build_object('enabled',CAST(:before AS boolean)),
                jsonb_build_object('enabled',CAST(:after AS boolean)), '部署验收定时采集')
    """), {"source": str(source), "before": not enabled, "after": enabled})


def _check_batch(db, run, previous):
    rows = db.execute(text("""
        SELECT h.input_key, i.initial_outcome, i.outcome, i.candidate_id, i.resource_id,
               i.original_url, c.status
        FROM harvest_items h LEFT JOIN intake_records i USING (run_id,input_key)
        LEFT JOIN candidates c ON c.id=i.candidate_id WHERE h.run_id=:id
    """), {"id": run}).all()
    expected = {k: v["originalUrl"] for k, v in parse_feed(rss(1), "rss").items()}
    if (len(rows) != 2 or {r.input_key: r.original_url for r in rows} != expected
            or len({r.candidate_id for r in rows}) != 2
            or any(r.initial_outcome != "pending" or r.outcome != "pending"
                   or r.status != "pending" or r.resource_id is not None for r in rows)):
        raise RuntimeError("unexpected fixed-feed receipts")
    if any(r.input_key in previous and r.candidate_id != previous[r.input_key] for r in rows):
        raise RuntimeError("pending candidate was duplicated")
    reused = sum(r.input_key in previous for r in rows)
    return {"runId": run, "receipts": len(rows), "published": 0, "reused": reused}


def smoke_feed(engine, *, timeout=210):
    """Commit before waiting for a different process (the real worker) to claim the run."""
    with engine.begin() as db:
        source = marker(db)["fixed"]
        enabled = db.execute(text("SELECT enabled FROM sources WHERE id=:id FOR UPDATE"),
                             {"id": source}).scalar_one()
        if enabled or db.scalar(text("""
            SELECT EXISTS (SELECT FROM harvest_runs WHERE source_id=:s AND status IN ('queued','running'))
        """), {"s": source}):
            raise RuntimeError("reserved source is in use")
        last = db.scalar(text("SELECT coalesce(max(id),0) FROM harvest_runs WHERE source_id=:s"),
                         {"s": source})
        previous = dict(db.execute(text("""
            SELECT i.input_key, i.candidate_id FROM intake_records i
            JOIN candidates c ON c.id=i.candidate_id AND c.status='pending'
            JOIN harvest_runs r ON r.id=i.run_id WHERE r.source_id=:s ORDER BY r.id
        """), {"s": source}).all())
        _switch(db, source, True)
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with engine.begin() as db:
                row = db.execute(text("""
                    SELECT id,status,batch_key FROM harvest_runs
                    WHERE source_id=:s AND id>:last
                """), {"s": source, "last": last}).one_or_none()
                if row and (row.status == "failed" or not row.batch_key.startswith("scheduled/")):
                    raise RuntimeError("unexpected fixed-feed batch")
                if row and row.status == "completed":
                    result = _check_batch(db, row.id, previous)
                    break
            time.sleep(1)
        else:
            raise TimeoutError("no fresh completed scheduled run")
    finally:
        with engine.begin() as db:
            _switch(db, source, False)
    return {**result, "disabled": True}

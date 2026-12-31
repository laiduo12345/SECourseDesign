"""I2-L03/L04/L05: source suggestions, source configuration and harvest history."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Request
from psycopg.errors import UniqueViolation
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from ..community.shared import identifier, recheck_writer, writer
from ..drafts.repository import lock_member
from ..errors import Rejected
from ..identity.guards import forbidden, require_member
from ..intake import records
from ..receipts import Receipt as RequestReceipt
from .jobs import RunResult
from .models import (
    Ack,
    NewSource,
    RunEntry,
    RunItem,
    RunItemsPage,
    RunsPage,
    Source,
    SourceInput,
    SourcesPage,
    Suggestion,
    SuggestionRecord,
    SuggestionsPage,
)


def _require_admin(db: Connection, member: int, *, lock: bool = False) -> None:
    suffix = " FOR SHARE" if lock else ""
    if db.scalar(
        text(
            "SELECT 1 FROM member_roles WHERE member_id = :member "
            "AND role_code = 'admin'" + suffix
        ),
        {"member": member},
    ) is None:
        raise forbidden()


def _cursor(value: str | None) -> int | None:
    return identifier(value) if value is not None else None


def submit_suggestion(request: Request, body: Suggestion, key: str) -> Ack:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        lock_member(db, member)
        recheck_writer(db, member, request)
        receipt = RequestReceipt(member, "suggestSource", "source-suggestions", key)
        payload = body.model_dump()
        prior = receipt.replay(db, payload)
        if prior is not None:
            return Ack(accepted=True)
        db.execute(
            text("""
                INSERT INTO source_suggestions (member_id, url, reason)
                VALUES (:member, :url, :reason)
            """),
            {"member": member, "url": body.url, "reason": body.reason},
        )
        receipt.record(db, payload, {"accepted": True})
        return Ack(accepted=True)


def list_suggestions(
    request: Request, cursor: str | None, limit: int
) -> SuggestionsPage:
    with request.app.state.engine.connect() as db:
        member = require_member(db, request)
        _require_admin(db, member)
        cursor_id = _cursor(cursor)
        rows = db.execute(
            text("""
                SELECT id, member_id, url, reason
                FROM source_suggestions
                WHERE (CAST(:cursor AS bigint) IS NULL OR id < CAST(:cursor AS bigint))
                ORDER BY id DESC LIMIT :size
            """),
            {"cursor": cursor_id, "size": limit + 1},
        ).mappings().all()
        items = [
            SuggestionRecord(
                id=str(row["id"]),
                memberId=str(row["member_id"]),
                suggestion=Suggestion(url=row["url"], reason=row["reason"]),
            )
            for row in rows[:limit]
        ]
        return SuggestionsPage(
            items=items,
            nextCursor=str(rows[limit - 1]["id"]) if len(rows) > limit else None,
        )


SOURCE_COLUMNS = """
    id, name, feed_url, protocol, domain, default_board_id,
    reputation, interval_minutes, enabled, policy, next_run_at
"""


def _source(row) -> Source:
    return Source(
        sourceId=str(row["id"]),
        config=SourceInput(
            name=row["name"],
            feedUrl=row["feed_url"],
            protocol=row["protocol"],
            domain=row["domain"],
            defaultBoardId=str(row["default_board_id"])
            if row["default_board_id"] is not None
            else None,
            reputation=row["reputation"],
            intervalMinutes=row["interval_minutes"],
            enabled=row["enabled"],
            policy=row["policy"],
        ),
        nextRunAt=row["next_run_at"],
    )


def _board_exists(db: Connection, board_id: int | None) -> None:
    if board_id is not None and db.scalar(
        text("SELECT id FROM boards WHERE id = :id"), {"id": board_id}
    ) is None:
        raise Rejected(404, "NOT_FOUND", "板块不存在。")


def list_sources(request: Request, cursor: str | None, limit: int) -> SourcesPage:
    with request.app.state.engine.connect() as db:
        member = require_member(db, request)
        _require_admin(db, member)
        cursor_id = _cursor(cursor)
        rows = db.execute(
            text(f"""
                SELECT {SOURCE_COLUMNS}
                FROM sources
                WHERE (CAST(:cursor AS bigint) IS NULL OR id < CAST(:cursor AS bigint))
                ORDER BY id DESC LIMIT :size
            """),
            {"cursor": cursor_id, "size": limit + 1},
        ).mappings().all()
        return SourcesPage(
            items=[_source(row) for row in rows[:limit]],
            nextCursor=str(rows[limit - 1]["id"]) if len(rows) > limit else None,
        )


def new_source(request: Request, body: NewSource, key: str) -> Source:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        lock_member(db, member)
        _require_admin(db, member, lock=True)
        recheck_writer(db, member, request)
        receipt = RequestReceipt(member, "newSource", "sources", key)
        payload = body.model_dump()
        prior = receipt.replay(db, payload)
        if prior is not None:
            source_id = int(prior["sourceId"])
            row = db.execute(
                text(f"SELECT {SOURCE_COLUMNS} FROM sources WHERE id = :id"),
                {"id": source_id},
            ).mappings().one_or_none()
            if row is None:
                raise Rejected(404, "NOT_FOUND", "来源不存在。")
            return _source(row)

        board_id = identifier(body.defaultBoardId) if body.defaultBoardId is not None else None
        _board_exists(db, board_id)
        row = db.execute(
            text(f"""
                INSERT INTO sources
                    (name, feed_url, protocol, domain, default_board_id,
                     reputation, interval_minutes, enabled, policy)
                VALUES
                    (:name, :feed, :protocol, :domain, :board,
                     :reputation, :interval, :enabled, :policy)
                ON CONFLICT (feed_url) DO NOTHING
                RETURNING {SOURCE_COLUMNS}
            """),
            {
                "name": body.name,
                "feed": body.feedUrl,
                "protocol": body.protocol,
                "domain": body.domain,
                "board": board_id,
                "reputation": body.reputation,
                "interval": body.intervalMinutes,
                "enabled": body.enabled,
                "policy": body.policy,
            },
        ).mappings().one_or_none()
        if row is None:
            raise Rejected(409, "STATE_CONFLICT", "订阅地址已存在。")
        recheck_writer(db, member, request)
        receipt.record(db, payload, {"sourceId": str(row["id"])})
        return _source(row)


def update_source(request: Request, source_id: int, body: SourceInput, key: str) -> Source:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        lock_member(db, member)
        _require_admin(db, member, lock=True)
        row = db.execute(
            text(f"SELECT {SOURCE_COLUMNS} FROM sources WHERE id = :id FOR UPDATE"),
            {"id": source_id},
        ).mappings().one_or_none()
        recheck_writer(db, member, request)
        if row is None:
            raise Rejected(404, "NOT_FOUND", "来源不存在。")
        receipt = RequestReceipt(member, "updateSource", f"sources/{source_id}", key)
        payload = body.model_dump(exclude_unset=True)
        if receipt.replay(db, payload) is not None:
            return _source(row)

        if "defaultBoardId" in body.model_fields_set:
            board_id = (
                identifier(body.defaultBoardId)
                if body.defaultBoardId is not None
                else None
            )
        else:
            board_id = row["default_board_id"]
        _board_exists(db, board_id)
        # Different admins may edit different rows to the same URL concurrently.
        # Let the unique index decide which update wins, including a racing INSERT.
        try:
            row = db.execute(
                text(f"""
                    UPDATE sources
                    SET name = :name, feed_url = :feed, protocol = :protocol,
                        domain = :domain, default_board_id = :board,
                        reputation = :reputation, interval_minutes = :interval,
                        enabled = :enabled, policy = :policy
                    WHERE id = :id
                    RETURNING {SOURCE_COLUMNS}
                """),
                {
                    "id": source_id,
                    "name": body.name,
                    "feed": body.feedUrl,
                    "protocol": body.protocol,
                    "domain": body.domain,
                    "board": board_id,
                    "reputation": body.reputation,
                    "interval": body.intervalMinutes,
                    "enabled": body.enabled,
                    "policy": body.policy,
                },
            ).mappings().one()
        except IntegrityError as exc:
            if not (
                isinstance(exc.orig, UniqueViolation)
                and exc.orig.diag.constraint_name == "sources_feed_url_key"
            ):
                raise
            raise Rejected(409, "STATE_CONFLICT", "订阅地址已存在。") from exc
        recheck_writer(db, member, request)
        receipt.record(db, payload, {"sourceId": str(source_id)})
        return _source(row)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise Rejected(422, "INVALID_INPUT", "起止时间必须包含时区。")
    return value.astimezone(timezone.utc)


def list_runs(
    request: Request,
    *,
    source_id: str | None,
    cursor: str | None,
    limit: int,
    from_: datetime | None,
    to: datetime | None,
) -> RunsPage:
    source = identifier(source_id) if source_id is not None else None
    cursor_id = _cursor(cursor)
    start, end = _aware(from_), _aware(to)
    with request.app.state.engine.connect() as db:
        member = require_member(db, request)
        _require_admin(db, member)
        rows = db.execute(
            text("""
                SELECT r.id, r.status, r.source_id, r.batch_key, r.retry_count, r.failure,
                       COUNT(i.id) FILTER (WHERE i.initial_outcome = 'published') AS added,
                       COUNT(i.id) FILTER (WHERE i.initial_outcome = 'linked') AS duplicates,
                       COUNT(i.id) FILTER (WHERE i.initial_outcome = 'pending') AS pending,
                       COUNT(i.id) FILTER (WHERE i.initial_outcome = 'failed') AS failed
                FROM harvest_runs r
                LEFT JOIN intake_records i ON i.run_id = r.id
                WHERE (CAST(:source AS bigint) IS NULL OR r.source_id = CAST(:source AS bigint))
                  AND (CAST(:cursor AS bigint) IS NULL OR r.id < CAST(:cursor AS bigint))
                  AND (CAST(:from AS timestamptz) IS NULL OR r.created_at >= CAST(:from AS timestamptz))
                  AND (CAST(:to AS timestamptz) IS NULL OR r.created_at <= CAST(:to AS timestamptz))
                GROUP BY r.id
                ORDER BY r.id DESC LIMIT :size
            """),
            {
                "source": source,
                "cursor": cursor_id,
                "from": start,
                "to": end,
                "size": limit + 1,
            },
        ).mappings().all()
        items = [
            RunEntry(
                run=RunResult(runId=str(row["id"]), status=row["status"]),
                sourceId=str(row["source_id"]),
                batchKey=row["batch_key"],
                retries=row["retry_count"],
                added=row["added"],
                duplicates=row["duplicates"],
                pending=row["pending"],
                failed=row["failed"],
                failure=row["failure"],
            )
            for row in rows[:limit]
        ]
        return RunsPage(
            items=items,
            nextCursor=str(rows[limit - 1]["id"]) if len(rows) > limit else None,
        )


def list_run_items(
    request: Request, run_id: int, cursor: str | None, limit: int
) -> RunItemsPage:
    with request.app.state.engine.connect() as db:
        member = require_member(db, request)
        _require_admin(db, member)
        if db.scalar(
            text("SELECT id FROM harvest_runs WHERE id = :id"), {"id": run_id}
        ) is None:
            raise Rejected(404, "NOT_FOUND", "采集任务不存在。")
        rows = db.execute(
            text("""
                SELECT h.input_key, i.id AS receipt_id, i.initial_outcome,
                       COALESCE(i.original_candidate_id, i.candidate_id) AS candidate_id
                FROM harvest_items h
                JOIN intake_records i
                  ON i.run_id = h.run_id AND i.input_key = h.input_key
                WHERE h.run_id = :run
                  AND (CAST(:cursor AS text) IS NULL OR h.input_key > CAST(:cursor AS text))
                ORDER BY h.input_key
                LIMIT :size
            """),
            {"run": run_id, "cursor": cursor, "size": limit + 1},
        ).mappings().all()
        items = [
            RunItem(
                inputKey=row["input_key"],
                candidateId=str(row["candidate_id"])
                if row["candidate_id"] is not None
                else None,
                initialOutcome=row["initial_outcome"],
                receipt=records.read(db, member, row["receipt_id"]),
            )
            for row in rows[:limit]
        ]
        return RunItemsPage(
            items=items,
            nextCursor=rows[limit - 1]["input_key"] if len(rows) > limit else None,
        )

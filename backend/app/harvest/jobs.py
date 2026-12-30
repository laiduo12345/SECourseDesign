"""The scheduler and API share the same per-source queue."""

from datetime import datetime, timezone
from hashlib import sha256
from typing import Literal

from fastapi import Request
from pydantic import BaseModel
from sqlalchemy import Connection, text

from ..community.shared import recheck_writer, writer
from ..drafts.repository import lock_member
from ..errors import Rejected
from ..identity.guards import forbidden
from ..identity.models import Identifier
from ..receipts import Receipt


class RunResult(BaseModel, extra="forbid"):
    runId: Identifier
    status: Literal["queued", "running", "completed", "failed"]


def enqueue(db: Connection, source: int, batch: str, member: int | None = None) -> int:
    run = db.scalar(
        text("""
            INSERT INTO harvest_runs(source_id, batch_key) VALUES (:source, :batch)
            ON CONFLICT (source_id, batch_key) DO NOTHING RETURNING id
        """),
        {"source": source, "batch": batch},
    )
    if run is None:
        return db.execute(
            text("SELECT id FROM harvest_runs WHERE source_id=:source AND batch_key=:batch"),
            {"source": source, "batch": batch},
        ).scalar_one()
    db.execute(
        text("""
            INSERT INTO audit_logs(operator_id,task_key,target_kind,target_key,action,
                                   before_data,after_data,reason)
            VALUES (:member,:task,'harvest',:run,'enqueue','{}',
                    jsonb_build_object('status','queued','sourceId',CAST(:source AS text)),:reason)
        """),
        {
            "member": member, "task": None if member else f"harvest/{run}",
            "run": str(run), "source": source, "reason": "手动采集" if member else "定时采集",
        },
    )
    return run


def manual(request: Request, source: int, key: str) -> RunResult:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        lock_member(db, member)
        if not db.scalar(
            text("SELECT 1 FROM member_roles WHERE member_id=:id AND role_code='admin' FOR SHARE"),
            {"id": member},
        ):
            raise forbidden()
        enabled = db.scalar(
            text("SELECT enabled FROM sources WHERE id=:id FOR SHARE"), {"id": source}
        )
        recheck_writer(db, member, request)
        if enabled is None:
            raise Rejected(404, "NOT_FOUND", "来源不存在。")
        receipt = Receipt(member, "harvest", f"sources/{source}", key)
        prior = receipt.replay(db, {})
        if prior:
            run = int(prior["runId"])
            status = db.scalar(text("SELECT status FROM harvest_runs WHERE id=:id"), {"id": run})
            return RunResult(runId=str(run), status=status)
        if not enabled:
            raise Rejected(409, "STATE_CONFLICT", "停用来源无法采集。")
        batch = f"manual/{member}/{sha256(key.encode()).hexdigest()}"
        run = enqueue(db, source, batch, member)
        result = RunResult(runId=str(run), status="queued")
        receipt.record(db, {}, result.model_dump())
        recheck_writer(db, member, request)
        return result


def schedule(db: Connection, now: datetime | None = None) -> list[int]:
    """Advance from scan time, coalescing missed periods after a long outage."""
    if now is None:
        now = db.scalar(text("SELECT clock_timestamp()"))
    due = db.execute(
        text("""
            SELECT id, next_run_at FROM sources WHERE enabled AND next_run_at <= :now
            ORDER BY next_run_at, id LIMIT 100 FOR UPDATE SKIP LOCKED
        """),
        {"now": now},
    ).all()
    runs = []
    for source, deadline in due:
        batch = "scheduled/" + deadline.astimezone(timezone.utc).isoformat()
        runs.append(enqueue(db, source, batch))
        db.execute(
            text("""
                UPDATE sources SET next_run_at=:now + make_interval(mins => interval_minutes)
                WHERE id=:source
            """),
            {"now": now, "source": source},
        )
    return runs

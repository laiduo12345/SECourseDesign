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


def _admin(db: Connection, request: Request, key: str) -> int:
    member = writer(db, request, key)
    lock_member(db, member)
    if not db.scalar(
        text("SELECT 1 FROM member_roles WHERE member_id=:id AND role_code='admin' FOR SHARE"),
        {"id": member},
    ):
        raise forbidden()
    return member


def manual(request: Request, source: int, key: str) -> RunResult:
    with request.app.state.engine.begin() as db:
        member = _admin(db, request, key)
        enabled = db.scalar(
            text("SELECT enabled FROM sources WHERE id=:id FOR UPDATE"), {"id": source}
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
        # Serialize manual submissions per source, including from different admins.
        # A replay of the original key above must still return the original run.
        if db.scalar(
            text("""
                SELECT 1 FROM harvest_runs
                WHERE source_id=:source AND status IN ('queued', 'running') LIMIT 1
            """),
            {"source": source},
        ):
            raise Rejected(409, "STATE_CONFLICT", "该来源已有排队或进行中的采集任务，请刷新查看。")
        batch = f"manual/{member}/{sha256(key.encode()).hexdigest()}"
        run = enqueue(db, source, batch, member)
        result = RunResult(runId=str(run), status="queued")
        receipt.record(db, {}, result.model_dump())
        recheck_writer(db, member, request)
        return result


def retry(request: Request, run: int, key: str) -> RunResult:
    """Requeue one interrupted or failed batch, without touching its manifest."""
    with request.app.state.engine.begin() as db:
        member = _admin(db, request, key)
        row = db.execute(
            text("""
                SELECT r.status, r.retry_count, r.lease_until, s.enabled
                  FROM harvest_runs r JOIN sources s ON s.id=r.source_id
                 WHERE r.id=:run FOR UPDATE OF r FOR SHARE OF s
            """),
            {"run": run},
        ).one_or_none()
        recheck_writer(db, member, request)
        if row is None:
            raise Rejected(404, "NOT_FOUND", "采集任务不存在。")
        receipt = Receipt(member, "retryHarvest", f"harvest-runs/{run}", key)
        if receipt.replay(db, {}):
            return RunResult(runId=str(run), status=row.status)
        if not row.enabled:
            raise Rejected(409, "STATE_CONFLICT", "停用来源无法重跑。")
        # Evaluate the time after waiting for both row locks.
        if row.status != "failed" and not (
            row.status == "running" and row.lease_until is not None
            and row.lease_until <= db.scalar(text("SELECT clock_timestamp()"))
        ):
            raise Rejected(409, "STATE_CONFLICT", "只能恢复失败或租约过期的采集任务。")
        db.execute(
            text("""
                UPDATE harvest_runs SET status='queued', retry_count=0, failure=NULL,
                       lease_until=NULL, finished_at=NULL WHERE id=:run
            """),
            {"run": run},
        )
        db.execute(
            text("""
                INSERT INTO audit_logs(operator_id,target_kind,target_key,action,
                                       before_data,after_data,reason)
                VALUES (:member,'harvest',:run,'retry',
                        jsonb_build_object('status',CAST(:status AS text),'retries',CAST(:count AS int)),
                        jsonb_build_object('status','queued','retries',0), '管理员恢复原采集批次')
            """),
            {"member": member, "run": str(run), "status": row.status, "count": row.retry_count},
        )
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

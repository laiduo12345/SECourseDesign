"""Receive one persisted snapshot. The worker owns the per-item transaction."""

from datetime import datetime

from sqlalchemy import Connection, text

from ..dedup import UrlDedupPolicy
from ..errors import Rejected
from .models import Receipt
from .records import Submission


def accept_item(db: Connection, run_id: int, input_key: str) -> Receipt:
    """Worker entry point. Neither the source policy nor the payload is caller supplied."""
    from .service import accept_input

    return accept_input(db, input_key, run_id=run_id, policy=UrlDedupPolicy())


def _validate_snapshot(data: dict) -> None:
    """Only normalized fields enter the publishing path. Keep raw JSON for replay."""
    fields = ("title", "originalUrl", "summary", "authorName", "domain", "boardId")
    if not isinstance(data, dict) or any(
        data.get(k) is not None and not isinstance(data[k], str) for k in fields
    ):
        raise Rejected(422, "INVALID_INPUT", "采集条目快照格式无效。")
    if data.get("publishedAt") is not None:
        try:
            if datetime.fromisoformat(data["publishedAt"]).tzinfo is None:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise Rejected(422, "INVALID_INPUT", "原文时间须包含时区。") from exc


def load_submission(db: Connection, run_id: int, key: str) -> Submission:
    # Serialize replays before looking for receipts. A source edit cannot race
    # the eligibility decision or change the board mid-publication.
    source = db.execute(
        text("""
            SELECT i.snapshot, s.id, s.enabled, s.policy, s.reputation,
                   s.domain, s.default_board_id
            FROM harvest_items i JOIN harvest_runs r ON r.id = i.run_id
            JOIN sources s ON s.id = r.source_id
            WHERE i.run_id = :run AND i.input_key = :key
            FOR UPDATE OF i FOR SHARE OF s
        """),
        {"run": run_id, "key": key},
    ).one_or_none()
    if source is None:
        raise Rejected(404, "NOT_FOUND", "批次中没有此采集条目。")
    data = source.snapshot
    _validate_snapshot(data)
    reasons = []
    if not source.enabled:
        reasons.append("来源已停用")
    if source.policy != "auto":
        reasons.append("来源要求人工审核")
    if source.reputation < 80:
        reasons.append("来源信誉不足 80 分")
    if not source.domain.strip() or data.get("domain") != source.domain:
        reasons.append("技术领域缺失或不匹配")
    if source.default_board_id is None or data.get("boardId") != str(
        source.default_board_id
    ):
        reasons.append("默认板块缺失或已变更")
    if not (data.get("title") or "").strip() or data.get("qualityOk", True) is not True:
        reasons.append("标题缺失或质量存疑")
    return Submission(
        None,
        key,
        data,
        run_id=run_id,
        source_id=source.id,
        review_reason="，".join(reasons),
    )

"""Business receipts share the caller's transaction, never publication accounting."""

import json
from dataclasses import dataclass
from hashlib import sha256

from sqlalchemy import Connection, text

from .errors import Rejected


@dataclass(frozen=True)
class Receipt:
    member: int
    operation: str
    target: str
    key: str

    def replay(self, conn: Connection, payload: object) -> dict | None:
        """Call after locking the member and checking the caller's current access."""
        row = conn.execute(
            text("""
                SELECT payload_hash, result_ref FROM request_receipts
                WHERE member_id = :member AND operation = :operation
                  AND target_key = :target AND request_key = :key
            """),
            vars(self),
        ).one_or_none()
        if row is None:
            return None
        if row.payload_hash != _digest(payload):
            raise Rejected(409, "IDEMPOTENCY_CONFLICT", "同一请求键已绑定其他内容。")
        return json.loads(row.result_ref)

    def record(self, conn: Connection, payload: object, result: dict) -> None:
        conn.execute(
            text("""
                INSERT INTO request_receipts
                    (member_id, operation, target_key, request_key, payload_hash, result_ref)
                VALUES (:member, :operation, :target, :key, :digest, :result)
            """),
            {**vars(self), "digest": _digest(payload), "result": json.dumps(result)},
        )


def _digest(payload: object) -> str:
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

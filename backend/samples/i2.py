"""Resettable I2 fixtures. No app startup hook, live feeds or host clock changes."""

import argparse
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from argon2 import PasswordHasher
from sqlalchemy.engine import make_url

from backend.samples.tables import DATA_TABLES

ROOT = Path(__file__).parent / "fixtures" / "i2"
TARGET = ("devforum_i2", "public", "devforum_i2_owner")
MARKER = "DevForum I2 #130 / seed v1"
EPOCH = datetime(2026, 12, 30, tzinfo=timezone.utc)


@dataclass
class FixtureClock:
    """Pass clock.now to a test service. Each scenario starts with its own clock."""

    instant: datetime = EPOCH

    def now(self) -> datetime:
        return self.instant

    def advance(self, seconds: int) -> None:
        self.instant += timedelta(seconds=seconds)


def feed_bytes(url: str) -> bytes:
    """Offline fetch stub for the six sample URLs. Never fall back to a network request."""
    sources = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["sources"]
    for _, _, feed_url, protocol, *_ in sources:
        if url == feed_url:
            return (ROOT / f"feed.{protocol}").read_bytes()
    raise ValueError("未配置该离线订阅源")


def connection_url(value: str) -> str:
    if not value:
        raise RuntimeError("请设置 I2 专用 MIGRATION_DATABASE_URL")
    url = make_url(value)
    if (url.drivername != "postgresql+psycopg" or not url.host or url.query
            or url.database != TARGET[0] or url.username != TARGET[2]):
        raise RuntimeError("仅允许 devforum_i2_owner 连接 devforum_i2，禁止附加连接参数")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def manifest(db):
    """Stable business identifiers only. Never print hashes, request keys or credentials."""
    queries = {
        "members": """
            SELECT m.id,m.login,array_agg(r.role_code ORDER BY r.role_code),
                   extract(epoch FROM m.registered_at)::bigint
            FROM members m JOIN member_roles r ON r.member_id=m.id GROUP BY m.id ORDER BY m.id
        """,
        "grants": "SELECT member_id,board_id FROM board_grants ORDER BY 1,2",
        "restrictions": "SELECT member_id,action FROM account_restrictions ORDER BY 1,2",
        "boards": "SELECT id,name FROM boards ORDER BY id",
        "sources": """
            SELECT id,name,feed_url,protocol,domain,default_board_id,reputation,policy,enabled
            FROM sources ORDER BY id
        """,
        "votes": """
            SELECT post_id,member_id,direction,status,extract(epoch FROM accepted_at)::bigint
            FROM vote_submissions ORDER BY id
        """,
        "publicPosts": """
            SELECT p.id,p.title,p.feature_state,
                   count(*) FILTER (WHERE v.direction='positive'),
                   count(*) FILTER (WHERE v.direction='negative')
            FROM posts p LEFT JOIN vote_submissions v ON v.post_id=p.id AND v.status='effective'
            WHERE p.publication_state='public' GROUP BY p.id ORDER BY p.id
        """,
        "runs": "SELECT id,source_id,status,retry_count FROM harvest_runs ORDER BY id",
        "candidates": "SELECT id,address_id,status,merged_into FROM candidates ORDER BY id",
        "receipts": """
            SELECT id,candidate_id,run_id,member_id,seed_id,initial_outcome,outcome,resource_id
            FROM intake_records ORDER BY id
        """,
        "decisions": "SELECT candidate_id,reviewer_id,outcome,reason FROM intake_decisions ORDER BY 1",
        "featured": "SELECT post_id,action,approval_id,reason FROM featured_decisions ORDER BY id",
        "audit": """
            SELECT target_kind,target_key,operator_id,task_key,action,reason FROM audit_logs ORDER BY id
        """,
    }
    return {key: [list(row) for row in db.execute(query)] for key, query in queries.items()}


def populate(db, password):
    if len(password.strip()) < 8 or "\n" in password or "\r" in password:
        raise RuntimeError("请用 DEVFORUM_SEED_PASSWORD 指定至少 8 位的单行测试口令")
    hasher = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
    with psycopg.ClientCursor(db) as cursor:
        cursor.execute(
            (ROOT / "seed.sql").read_text(encoding="utf-8"),
            {"hash": hasher.hash(password), "t": EPOCH, "marker": MARKER},
        )


def run(db, mode, password=""):
    """Run within a single transaction, including the final comparison."""
    if mode not in {"init", "reset", "verify"}:
        raise ValueError(mode)
    if mode == "verify":
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    db.execute("SET LOCAL lock_timeout = '10s'")
    target = db.execute("SELECT current_database(),current_schema(),current_user").fetchone()
    if target != TARGET:
        raise RuntimeError("数据库、模式或角色不匹配，拒绝操作")
    if db.execute("SELECT to_regclass('alembic_version')").fetchone()[0] is None or (
        db.execute("SELECT version_num FROM alembic_version").fetchall() != [("0004_i2_candidate_review",)]
    ):
        raise RuntimeError("请先升级 I2 数据库")
    if mode != "verify":
        db.execute("SELECT pg_advisory_xact_lock(130, 1)")
        db.execute("LOCK TABLE " + ", ".join(DATA_TABLES) + " IN ACCESS EXCLUSIVE MODE")
    if mode == "init":
        checks = " OR ".join(f"EXISTS (SELECT FROM {table})" for table in DATA_TABLES)
        if db.execute("SELECT " + checks).fetchone()[0]:
            raise RuntimeError("初次装载要求空业务库")
    elif not db.execute("""
        SELECT 1 FROM seed_imports s JOIN members m ON m.id=s.operator_id
        WHERE s.id=1 AND s.reason=%s AND m.login='admin' AND s.created_at=%s
    """, (MARKER, EPOCH - timedelta(hours=1))).fetchone():
        raise RuntimeError("缺少 I2 样本标记，拒绝操作")
    if mode != "verify":
        db.execute("TRUNCATE " + ", ".join(DATA_TABLES) + " RESTART IDENTITY")
        populate(db, password)
    actual = manifest(db)
    expected = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    if actual != expected:
        differences = [key for key in actual if expected.get(key) != actual[key]]
        raise RuntimeError("与初态不一致：" + ", ".join(differences))
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--reset", action="store_true", help="复位有 I2 标记的独立样本库")
    actions.add_argument("--verify", action="store_true", help="只读核对初态")
    args = parser.parse_args()
    mode = "verify" if args.verify else "reset" if args.reset else "init"
    dsn = connection_url(os.getenv("MIGRATION_DATABASE_URL", ""))
    with psycopg.connect(dsn) as db:
        result = run(db, mode, os.getenv("DEVFORUM_SEED_PASSWORD", ""))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

"""Transactional demo initializer. The normal app and test seeds never run this."""

import argparse
import json
import os
import sys
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from backend.app.intake.service import eligible_for_external
from backend.samples.demo_activity import BATCH_REASON, Activity

SQL = Path(__file__).resolve().parents[2] / "db" / "demo"
DATABASE = "devforum_demo"
APP_ROLE = "demo_app"
# Explicit allowlist. No CASCADE, no DDL or truncation of roles / migration history.
DATA_TABLES = [
    "members",
    "profiles",
    "sessions",
    "member_roles",
    "boards",
    "board_grants",
    "account_restrictions",
    "posts",
    "external_drafts",
    "tags",
    "post_tags",
    "comments",
    "answers",
    "adoptions",
    "adoption_requests",
    "publication_actions",
    "bookmarks",
    "browsing_history",
    "follow_authors",
    "follow_tags",
    "request_receipts",
    "sources",
    "source_suggestions",
    "follow_sources",
    "harvest_runs",
    "harvest_items",
    "seed_imports",
    "resources",
    "resource_addresses",
    "resource_versions",
    "candidates",
    "candidate_drafts",
    "candidate_matches",
    "intake_records",
    "intake_decisions",
    "vote_submissions",
    "vote_reviews",
    "personal_filters",
    "featured_candidates",
    "nominations",
    "featured_decisions",
    "featured_lists",
    "placements",
    "reports",
    "moderation_decisions",
    "audit_logs",
    "knowledge_entries",
    "topics",
    "topic_entries",
    "corrections",
    "notification_events",
    "inbox_items",
]


def script(db, name):
    return db.exec_driver_sql(
        (SQL / name).read_text(encoding="utf-8"),
        execution_options={"no_parameters": True},
    )


def verify(db):
    if not marked(db):
        raise RuntimeError("演示批次或导入回执缺失")
    counts = dict(script(db, "verify.sql").mappings().one())
    expected = {
        "roles": 3,
        "accounts": 20,
        "members": 20,
        "distinct_hashes": 20,
        "ordinary_members": 20,
        "staff": {"moderator": "moderator", "admin": "admin"},
        "throttled": 1,
        "scoped_grant": 1,
        "grants": 1,
        "boards": 6,
        "per_board": {
            "前端开发": 10,
            "后端工程": 12,
            "数据库": 12,
            "人工智能": 10,
            "DevOps 与部署": 8,
            "工程实践": 8,
        },
        "tags": 33,
        "public": 60,
        "articles": 20,
        "discussions": 12,
        "questions": 16,
        "external": 12,
        "drafts": 5,
        "incomplete": 1,
        "performance_tag": 29,
        "comments": 106,
        "replies": 48,
        "answers": 29,
        "unanswered": 2,
        "adopted": 7,
        "replaced": 1,
        "originals": 12,
        "aliases": 1,
        "linked": 4,
        "linked_targets": 1,
        "returned": 1,
        "reader_publications": 1,
        "pending": 4,
        "matched": 4,
        "submitted_drafts": 1,
        "reports": 4,
        "open_reports": 2,
        "restorable": 1,
        "notices": 25,
        "reader_states": 3,
    }
    errors = [
        f"{k}={counts[k]} (预期 {v})" for k, v in expected.items() if counts[k] != v
    ]
    for login, eligible in (("reader", True), ("newbie", False), ("restricted", False)):
        member = db.scalar(
            text("SELECT id FROM members WHERE login=:login"), {"login": login}
        )
        if not member or eligible_for_external(db, member) != eligible:
            errors.append(f"{login} 推荐资格异常")
    if errors:
        raise RuntimeError("演示基线校验失败：" + "，".join(errors))
    return counts


def populate(db, password):
    if len(password.strip()) < 8 or "\n" in password or "\r" in password:
        raise RuntimeError(
            "请通过标准输入或 DEVFORUM_SEED_PASSWORD 提供至少 8 位的单行口令"
        )
    script(db, "01_base.sql")
    hasher = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
    logins = db.scalars(text("SELECT login FROM demo_people")).all()
    db.execute(
        text("UPDATE demo_people SET password_hash=:hash WHERE login=:login"),
        [{"hash": hasher.hash(password), "login": login} for login in logins],
    )
    for name in (
        "02_members.sql",
        "03_posts.sql",
        "04_discussions.sql",
        "05_resources.sql",
    ):
        script(db, name)
    Activity(db).run()
    return verify(db)


def marked(db):
    return db.scalar(
        text("""
        SELECT EXISTS (
            SELECT FROM seed_imports b JOIN members m ON b.operator_id=m.id
            JOIN request_receipts r ON r.member_id=m.id
            WHERE b.reason=:reason AND m.login='admin' AND r.operation='importSeed'
            AND r.request_key='reading' AND (r.result_ref::jsonb->>'seedId')=b.id::text
        )
    """),
        {"reason": BATCH_REASON},
    )


def initialize(db, password, *, reset=False):
    db.execute(text("SELECT pg_advisory_xact_lock(114, 1)"))
    if reset:
        if not marked(db):
            raise RuntimeError("未找到演示批次标记，拒绝重置")
        # Also guard callers that already hold a Connection.
        target = db.execute(
            text("SELECT current_database(),current_schema(),current_user")
        ).one()
        if tuple(target) != (DATABASE, "public", "postgres"):
            raise RuntimeError("拒绝在指定演示库之外重置")
        db.exec_driver_sql(
            "TRUNCATE TABLE " + ", ".join(DATA_TABLES) + " RESTART IDENTITY"
        )
        db.exec_driver_sql("SET LOCAL ROLE demo_app")
    elif marked(db):
        return {
            "status": "已初始化，保留现有演示进度和口令。可用 --verify 核对初始状态。"
        }
    elif db.scalar(
        text("SELECT " + " OR ".join(f"EXISTS (SELECT FROM {t})" for t in DATA_TABLES))
    ):
        raise RuntimeError("非空且没有演示标记，拒绝初始化")
    return populate(db, password)


def demo_url(value, role):
    if not value:
        raise RuntimeError("缺少演示库连接配置")
    url = make_url(value)
    if (
        url.drivername != "postgresql+psycopg"
        or url.database != DATABASE
        or url.username != role
        or url.query
    ):
        raise RuntimeError(f"仅允许 {role} 连接独立的 {DATABASE}，不接受连接参数覆盖")
    return url


def run(mode, password=""):
    url = demo_url(os.getenv("DATABASE_URL"), APP_ROLE)
    if mode == "reset":
        admin = demo_url(os.getenv("MIGRATION_DATABASE_URL"), "postgres")
        if (admin.host, admin.port) != (url.host, url.port):
            raise RuntimeError("迁移连接与应用连接指向不同实例")
        url = admin
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as db:
            if mode == "verify":
                db.exec_driver_sql(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                )
            db.exec_driver_sql("SET LOCAL search_path = public")
            db.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            target = db.execute(
                text("SELECT current_database(),current_schema(),current_user")
            ).one()
            if tuple(target) != (DATABASE, "public", url.username):
                raise RuntimeError("实际数据库、模式或角色不匹配")
            if not db.scalar(text("SELECT to_regclass('public.alembic_version')")):
                raise RuntimeError("请先运行 Alembic 迁移")
            if mode == "verify":
                return verify(db)
            return initialize(db, password, reset=mode == "reset")
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ("init", "verify", "reset"):
        group.add_argument("--" + mode, action="store_const", dest="mode", const=mode)
    args = parser.parse_args()
    password = ""
    if args.mode != "verify":
        password = os.getenv("DEVFORUM_SEED_PASSWORD", "")
        if not password and not sys.stdin.isatty():
            password = sys.stdin.buffer.read().decode("utf-8").rstrip("\r\n")
    try:
        result = run(args.mode or "init", password)
    except RuntimeError as exc:
        parser.error(str(exc))
    except SQLAlchemyError as exc:
        parser.error(
            f"数据库操作失败，未提交。请检查连接、权限和迁移。{type(exc).__name__}"
        )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

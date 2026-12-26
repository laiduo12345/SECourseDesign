"""Replayable, synthetic I1 development sample for DevForum.

Run after ``alembic upgrade head`` with DATABASE_URL pointing at the restricted
application role::

    python -m backend.samples.i1
    python -m backend.samples.i1 --verify

The script never creates tables or roles.  It uses natural keys (login, board
name, tag name, author/kind/title and normalized URL) to update the same sample
rows on replay, so rerunning it does not add duplicate accounts or posts.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import psycopg
from argon2 import PasswordHasher
from sqlalchemy.engine import make_url

SAMPLE_VERSION = "i1-db-sample-2026.12-v1"
DEMO_PASSWORD = "DevForum-Demo-Only-2026!"
PASSWORD_ENV = "DEVFORUM_SEED_PASSWORD"
SEED_LOCK_ID = 20261231

SAMPLE_TITLE_PREFIX = "样本："

# The sample deliberately spans the four account states from SRS §3.4.
ACCOUNTS = {
    "jia": {
        "nickname": "甲（数据库作者）",
        "bio": "样本成员：甲的公开复盘和私有草稿用于隔离验收。",
        "tech_stack": "PostgreSQL / SQL",
        "hours_ago": 24 * 30,
        "roles": ("member",),
        "boards": (),
    },
    "yi": {
        "nickname": "乙（后端读者）",
        "bio": "样本成员：乙用于验证跨账号草稿隔离和公开检索。",
        "tech_stack": "FastAPI / Python",
        "hours_ago": 24 * 27,
        "roles": ("member",),
        "boards": (),
    },
    "newbie": {
        "nickname": "新号（注册未满 7 天）",
        "bio": "样本账号：注册未满 7×24 小时，可留存个人评价，不增加有效票。",
        "tech_stack": "",
        "hours_ago": 12,
        "roles": ("member",),
        "boards": (),
    },
    "qualified": {
        "nickname": "合资格账号（刚满 7 天）",
        "bio": "样本账号：注册刚满 7×24 小时，无生效处置，可作合资格评价。",
        "tech_stack": "PostgreSQL",
        "hours_ago": 7 * 24 + 1,
        "roles": ("member",),
        "boards": (),
    },
    "restricted": {
        "nickname": "受限账号（生效限流中）",
        "bio": "样本账号：有一条当前生效的 throttle 处置，发布与计票受限。",
        "tech_stack": "Python",
        "hours_ago": 24 * 60,
        "roles": ("member",),
        "boards": (),
    },
    "moderator": {
        "nickname": "版主（仅数据库板块）",
        "bio": "样本版主：仅获数据库板块授权，不能处置后端工程板块。",
        "tech_stack": "PostgreSQL / 审核",
        "hours_ago": 24 * 60,
        "roles": ("member", "moderator"),
        "boards": ("数据库",),
    },
    "admin": {
        "nickname": "管理员（全站）",
        "bio": "样本管理员：全站内容、账号和角色处置。",
        "tech_stack": "DevForum / 运营",
        "hours_ago": 24 * 90,
        "roles": ("member", "admin"),
        "boards": (),
    },
}

ROLES = (
    ("member", "普通成员"),
    ("moderator", "版主"),
    ("admin", "管理员"),
)
BOARDS = ("数据库", "后端工程")
TAGS = ("PostgreSQL", "FastAPI", "索引")

PUBLIC_DATABASE_TITLE = "样本：甲公开复盘（PostgreSQL 索引）"
PUBLIC_BACKEND_TITLE = "样本：乙公开讨论（FastAPI 依赖注入）"
PUBLIC_QUESTION_TITLE = "样本：乙公开提问（迁移后序列权限）"
PUBLIC_EXTERNAL_TITLE = "样本：外链原文（主地址与别名）"
PUBLIC_QUALIFIED_TITLE = "样本：合资格账号的公开复盘"
DRAFT_JIA_TITLE = "样本：甲的私有草稿（PostgreSQL 索引）"
DRAFT_YI_TITLE = "样本：乙的私有草稿（FastAPI 事务）"
DRAFT_EXTERNAL_TITLE = "样本：甲的外链草稿（未提交）"

EXTERNAL_PRIMARY_URL = "https://example.org/seed/article?id=7"
EXTERNAL_ALIAS_URL = "https://example.org/seed/mirror?id=7"
EXTERNAL_DRAFT_URL = "https://example.org/seed/draft-article?utm_source=seed#top"
EXTERNAL_FINGERPRINT = "i1-sample-external-v1"
RESTRICTION_REASON = "样本：受限账号的生效限流"


def _dsn(database_url: str) -> str:
    url = make_url(database_url)
    if url.drivername not in {"postgresql+psycopg", "postgresql", "postgres"}:
        raise ValueError("Expected a PostgreSQL URL")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def _upsert_reference(conn, sql_text: str, params: tuple):
    return conn.execute(sql_text, params).fetchone()[0]


def _insert_post(
    conn,
    *,
    author_id: int,
    board_id: int,
    kind: str,
    title: str,
    body: str,
    state: str,
    now: datetime,
    age_hours: int,
    resource_id: int | None = None,
    public_revision: int | None = None,
    tags: tuple[str, ...] = (),
) -> int:
    existing = conn.execute(
        "SELECT id FROM posts WHERE author_id = %s AND kind = %s AND title = %s ORDER BY id LIMIT 1",
        (author_id, kind, title),
    ).fetchone()
    created_at = now - timedelta(hours=age_hours + 24)
    updated_at = now - timedelta(hours=max(1, age_hours // 2))
    published_at = now - timedelta(hours=age_hours) if state == "public" else None
    values = (
        board_id,
        title,
        body,
        state,
        "normal",
        resource_id,
        public_revision,
        created_at,
        published_at,
        updated_at,
    )
    if existing:
        post_id = existing[0]
        conn.execute(
            """
            UPDATE posts
            SET board_id = %s, title = %s, body_markdown = %s,
                publication_state = %s, feature_state = %s,
                locked = false, pinned = false,
                resource_id = %s, public_revision = %s,
                created_at = %s, published_at = %s, updated_at = %s,
                draft_version = 1, post_version = 1
            WHERE id = %s
            """,
            values + (post_id,),
        )
    else:
        post_id = conn.execute(
            """
            INSERT INTO posts (
                author_id, board_id, kind, title, body_markdown,
                publication_state, feature_state, locked, pinned,
                resource_id, public_revision,
                created_at, published_at, updated_at, draft_version, post_version
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, false, false, %s, %s, %s, %s, %s, 1, 1)
            RETURNING id
            """,
            (
                author_id,
                board_id,
                kind,
                title,
                body,
                state,
                "normal",
                resource_id,
                public_revision,
                created_at,
                published_at,
                updated_at,
            ),
        ).fetchone()[0]

    conn.execute("DELETE FROM post_tags WHERE post_id = %s", (post_id,))
    for tag in tags:
        tag_id = _upsert_reference(conn, "SELECT id FROM tags WHERE name = %s", (tag,))
        conn.execute(
            "INSERT INTO post_tags (post_id, tag_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (post_id, tag_id),
        )
    return post_id


def _upsert_resource(
    conn,
    *,
    primary_url: str,
    alias_url: str,
    title: str,
    summary: str,
    author_name: str,
    now: datetime,
) -> int:
    existing = conn.execute(
        "SELECT resource_id, address_role FROM resource_addresses WHERE normalized_url = %s",
        (primary_url,),
    ).fetchone()
    if existing:
        if existing[1] != "primary":
            raise RuntimeError(
                f"Sample primary URL {primary_url!r} is already registered as a non-primary address"
            )
        resource_id = existing[0]
        conn.execute("UPDATE resources SET source_id = NULL WHERE id = %s", (resource_id,))
    else:
        resource_id = conn.execute(
            "INSERT INTO resources (source_id, created_at) VALUES (NULL, %s) RETURNING id",
            (now - timedelta(days=6),),
        ).fetchone()[0]

    for url, role in ((primary_url, "primary"), (alias_url, "alias")):
        owner = conn.execute(
            "SELECT resource_id, address_role FROM resource_addresses WHERE normalized_url = %s",
            (url,),
        ).fetchone()
        if owner and owner[0] != resource_id:
            raise RuntimeError(
                f"Sample address {url!r} is already assigned to resource {owner[0]}, not {resource_id}"
            )
        conn.execute(
            """
            INSERT INTO resource_addresses (normalized_url, resource_id, address_role)
            VALUES (%s, %s, %s)
            ON CONFLICT (normalized_url) DO UPDATE
            SET resource_id = EXCLUDED.resource_id, address_role = EXCLUDED.address_role
            """,
            (url, resource_id, role),
        )

    conn.execute(
        """
        INSERT INTO resource_versions (
            resource_id, revision, fingerprint, title, summary, author_name, published_at
        )
        VALUES (%s, 1, %s, %s, %s, %s, %s)
        ON CONFLICT (resource_id, revision) DO UPDATE
        SET fingerprint = EXCLUDED.fingerprint, title = EXCLUDED.title,
            summary = EXCLUDED.summary, author_name = EXCLUDED.author_name,
            published_at = EXCLUDED.published_at
        """,
        (resource_id, EXTERNAL_FINGERPRINT, title, summary, author_name, now - timedelta(days=4)),
    )
    return resource_id


def _upsert_external_draft(
    conn, post_id: int, original_url: str, source_name: str, reason: str
) -> None:
    conn.execute(
        """
        INSERT INTO external_drafts (post_id, original_url, source_name, reason)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (post_id) DO UPDATE
        SET original_url = EXCLUDED.original_url,
            source_name = EXCLUDED.source_name,
            reason = EXCLUDED.reason
        """,
        (post_id, original_url, source_name, reason),
    )


def run_seed(database_url: str, password: str | None = None) -> dict:
    """Create or refresh the I1 sample in one transaction.

    Returns a small manifest (IDs and counts) without any password or hash.
    """
    password = password or os.environ.get(PASSWORD_ENV) or DEMO_PASSWORD
    now = datetime.now(timezone.utc)
    password_hash = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1).hash(password)
    member_ids: dict[str, int] = {}
    board_ids: dict[str, int] = {}
    tag_ids: dict[str, int] = {}

    with psycopg.connect(_dsn(database_url)) as conn:
        with conn.transaction():
            if conn.execute("SELECT to_regclass('posts')").fetchone()[0] is None:
                raise RuntimeError("Database schema is missing; run `alembic upgrade head` first")
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (SEED_LOCK_ID,))

            for code, name in ROLES:
                conn.execute(
                    """
                    INSERT INTO roles (code, name) VALUES (%s, %s)
                    ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name
                    """,
                    (code, name),
                )
            for board in BOARDS:
                board_ids[board] = conn.execute(
                    """
                    INSERT INTO boards (name) VALUES (%s)
                    ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """,
                    (board,),
                ).fetchone()[0]
            for tag in TAGS:
                tag_ids[tag] = conn.execute(
                    """
                    INSERT INTO tags (name) VALUES (%s)
                    ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """,
                    (tag,),
                ).fetchone()[0]

            for login, spec in ACCOUNTS.items():
                member_id = conn.execute(
                    """
                    INSERT INTO members (login, password_hash, registered_at)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (login) DO UPDATE
                    SET password_hash = EXCLUDED.password_hash,
                        registered_at = EXCLUDED.registered_at
                    RETURNING id
                    """,
                    (login, password_hash, now - timedelta(hours=spec["hours_ago"])),
                ).fetchone()[0]
                member_ids[login] = member_id
                conn.execute(
                    """
                    INSERT INTO profiles (member_id, nickname, avatar_url, bio, tech_stack)
                    VALUES (%s, %s, NULL, %s, %s)
                    ON CONFLICT (member_id) DO UPDATE
                    SET nickname = EXCLUDED.nickname, avatar_url = NULL,
                        bio = EXCLUDED.bio, tech_stack = EXCLUDED.tech_stack
                    """,
                    (member_id, spec["nickname"], spec["bio"], spec["tech_stack"]),
                )
                # Sample accounts are reset to their documented roles/grants.
                conn.execute("DELETE FROM member_roles WHERE member_id = %s", (member_id,))
                for role in spec["roles"]:
                    conn.execute(
                        "INSERT INTO member_roles (member_id, role_code) VALUES (%s, %s)",
                        (member_id, role),
                    )
                conn.execute("DELETE FROM board_grants WHERE member_id = %s", (member_id,))
                for board in spec["boards"]:
                    conn.execute(
                        "INSERT INTO board_grants (member_id, board_id) VALUES (%s, %s)",
                        (member_id, board_ids[board]),
                    )

            # External resource with a primary URL and a confirmed alias.
            external_summary = "样本外链摘要：验证主地址与别名归并到同一原文。"
            resource_id = _upsert_resource(
                conn,
                primary_url=EXTERNAL_PRIMARY_URL,
                alias_url=EXTERNAL_ALIAS_URL,
                title=PUBLIC_EXTERNAL_TITLE,
                summary=external_summary,
                author_name="示例原文作者（样本）",
                now=now,
            )

            jia = member_ids["jia"]
            yi = member_ids["yi"]
            qualified = member_ids["qualified"]
            db = board_ids["数据库"]
            backend = board_ids["后端工程"]

            jia_public_id = _insert_post(
                conn,
                author_id=jia,
                board_id=db,
                kind="article",
                title=PUBLIC_DATABASE_TITLE,
                body="样本正文 SAMPLE_I1_JIA_PUBLIC：PostgreSQL 执行计划与索引选择。\n\n```sql\nEXPLAIN (ANALYZE, BUFFERS) SELECT * FROM sample_events WHERE id = 1;\n```",
                state="public",
                now=now,
                age_hours=48,
                tags=("PostgreSQL", "索引"),
            )
            yi_public_id = _insert_post(
                conn,
                author_id=yi,
                board_id=backend,
                kind="discussion",
                title=PUBLIC_BACKEND_TITLE,
                body="样本正文 SAMPLE_I1_YI_PUBLIC：FastAPI 依赖注入与事务边界的讨论。",
                state="public",
                now=now,
                age_hours=72,
                tags=("FastAPI",),
            )
            yi_question_id = _insert_post(
                conn,
                author_id=yi,
                board_id=db,
                kind="question",
                title=PUBLIC_QUESTION_TITLE,
                body="样本正文 SAMPLE_I1_YI_QUESTION：迁移后如何核对应用角色的序列权限？",
                state="public",
                now=now,
                age_hours=24,
                tags=("PostgreSQL",),
            )
            qualified_public_id = _insert_post(
                conn,
                author_id=qualified,
                board_id=backend,
                kind="article",
                title=PUBLIC_QUALIFIED_TITLE,
                body="样本正文 SAMPLE_I1_QUALIFIED：合资格账号的公开贡献，可用于贡献归属检查。",
                state="public",
                now=now,
                age_hours=120,
                tags=("FastAPI",),
            )
            external_post_id = _insert_post(
                conn,
                author_id=jia,
                board_id=db,
                kind="external",
                title=PUBLIC_EXTERNAL_TITLE,
                body="样本外链摘要：这篇原文有一个主地址和一个已确认别名，公开帖只应有一篇。",
                state="public",
                now=now,
                age_hours=96,
                resource_id=resource_id,
                public_revision=1,
                tags=("PostgreSQL",),
            )
            _upsert_external_draft(
                conn,
                external_post_id,
                EXTERNAL_PRIMARY_URL,
                "示例来源（样本）",
                "样本推荐理由：验证主地址与别名共用同一原文。",
            )

            jia_draft_id = _insert_post(
                conn,
                author_id=jia,
                board_id=db,
                kind="article",
                title=DRAFT_JIA_TITLE,
                body="样本私稿 SAMPLE_I1_JIA_DRAFT：只应由甲读取；乙按稿号读取必须失败。",
                state="draft",
                now=now,
                age_hours=5,
            )
            yi_draft_id = _insert_post(
                conn,
                author_id=yi,
                board_id=backend,
                kind="article",
                title=DRAFT_YI_TITLE,
                body="样本私稿 SAMPLE_I1_YI_DRAFT：只应由乙读取；甲按稿号读取必须失败。",
                state="draft",
                now=now,
                age_hours=4,
            )
            external_draft_id = _insert_post(
                conn,
                author_id=jia,
                board_id=db,
                kind="external",
                title=DRAFT_EXTERNAL_TITLE,
                body="样本外链私稿 SAMPLE_I1_JIA_EXTERNAL_DRAFT：尚未提交推荐。",
                state="draft",
                now=now,
                age_hours=3,
            )
            _upsert_external_draft(
                conn,
                external_draft_id,
                EXTERNAL_DRAFT_URL,
                "示例来源（样本）",
                "样本外链草稿理由：保留原始地址，尚未规范化或提交。",
            )

            # One active throttle restriction for the restricted sample account.
            restriction = conn.execute(
                """
                SELECT id FROM account_restrictions
                WHERE member_id = %s AND action = 'throttle' AND reason = %s
                ORDER BY id LIMIT 1
                """,
                (member_ids["restricted"], RESTRICTION_REASON),
            ).fetchone()
            restriction_values = (
                member_ids["admin"],
                now - timedelta(hours=1),
                now + timedelta(days=2),
            )
            if restriction:
                conn.execute(
                    """
                    UPDATE account_restrictions
                    SET operator_id = %s, starts_at = %s, ends_at = %s
                    WHERE id = %s
                    """,
                    restriction_values + (restriction[0],),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO account_restrictions
                        (member_id, operator_id, action, reason, starts_at, ends_at)
                    VALUES (%s, %s, 'throttle', %s, %s, %s)
                    """,
                    (
                        member_ids["restricted"],
                        restriction_values[0],
                        RESTRICTION_REASON,
                        restriction_values[1],
                        restriction_values[2],
                    ),
                )

            _assert_sample(conn)

        counts = _sample_counts(conn)

    return {
        "sample_version": SAMPLE_VERSION,
        "members": member_ids,
        "boards": board_ids,
        "posts": {
            "jia_public": jia_public_id,
            "yi_public": yi_public_id,
            "yi_question": yi_question_id,
            "qualified_public": qualified_public_id,
            "jia_external": external_post_id,
            "jia_draft": jia_draft_id,
            "yi_draft": yi_draft_id,
            "jia_external_draft": external_draft_id,
        },
        "resource_id": resource_id,
        "counts": counts,
    }


def _sample_counts(conn) -> dict:
    return {
        "members": conn.execute("SELECT count(*) FROM members").fetchone()[0],
        "posts": conn.execute("SELECT count(*) FROM posts").fetchone()[0],
        "sample_members": conn.execute(
            "SELECT count(*) FROM members WHERE login = ANY(%s)",
            (list(ACCOUNTS),),
        ).fetchone()[0],
        "sample_posts": conn.execute(
            "SELECT count(*) FROM posts WHERE title LIKE %s",
            (SAMPLE_TITLE_PREFIX + "%",),
        ).fetchone()[0],
    }


def _assert_sample(conn) -> None:
    """Raise AssertionError when the documented sample cannot be located."""
    for login, spec in ACCOUNTS.items():
        row = conn.execute(
            "SELECT id FROM members WHERE login = %s", (login,)
        ).fetchone()
        assert row is not None, f"missing sample member {login}"
        member_id = row[0]
        roles = {
            r[0]
            for r in conn.execute(
                "SELECT role_code FROM member_roles WHERE member_id = %s", (member_id,)
            ).fetchall()
        }
        assert roles == set(spec["roles"]), (login, roles)
        boards = {
            r[0]
            for r in conn.execute(
                """
                SELECT b.name FROM board_grants bg
                JOIN boards b ON b.id = bg.board_id
                WHERE bg.member_id = %s
                """,
                (member_id,),
            ).fetchall()
        }
        assert boards == set(spec["boards"]), (login, boards)

    jia = _member_id(conn, "jia")
    yi = _member_id(conn, "yi")
    qualified = _member_id(conn, "qualified")
    newbie = _member_id(conn, "newbie")
    restricted = _member_id(conn, "restricted")

    # Registration-time boundaries used by the SRS qualification table.
    for login, member_id, at_least, at_most in (
        ("newbie", newbie, 0, 7 * 24),
        ("qualified", qualified, 7 * 24, 7 * 24 + 2),
    ):
        hours = conn.execute(
            "SELECT extract(epoch FROM (clock_timestamp() - registered_at)) / 3600 FROM members WHERE id = %s",
            (member_id,),
        ).fetchone()[0]
        assert at_least <= hours <= at_most, (login, hours)

    active = conn.execute(
        """
        SELECT count(*) FROM account_restrictions
        WHERE member_id = %s AND action = 'throttle'
          AND starts_at <= clock_timestamp()
          AND (ends_at IS NULL OR ends_at > clock_timestamp())
        """,
        (restricted,),
    ).fetchone()[0]
    assert active == 1, "restricted sample account has no active throttle"

    for author_id, state in ((jia, "public"), (yi, "public"), (jia, "draft"), (yi, "draft")):
        count = conn.execute(
            "SELECT count(*) FROM posts WHERE author_id = %s AND publication_state = %s",
            (author_id, state),
        ).fetchone()[0]
        assert count >= 1, (author_id, state)

    for title in (
        PUBLIC_DATABASE_TITLE,
        PUBLIC_BACKEND_TITLE,
        PUBLIC_QUESTION_TITLE,
        PUBLIC_EXTERNAL_TITLE,
        PUBLIC_QUALIFIED_TITLE,
        DRAFT_JIA_TITLE,
        DRAFT_YI_TITLE,
        DRAFT_EXTERNAL_TITLE,
    ):
        count = conn.execute("SELECT count(*) FROM posts WHERE title = %s", (title,)).fetchone()[0]
        assert count == 1, (title, count)

    addresses = conn.execute(
        "SELECT normalized_url, resource_id, address_role FROM resource_addresses WHERE normalized_url = ANY(%s)",
        ([EXTERNAL_PRIMARY_URL, EXTERNAL_ALIAS_URL],),
    ).fetchall()
    assert {r[0] for r in addresses} == {EXTERNAL_PRIMARY_URL, EXTERNAL_ALIAS_URL}, addresses
    assert {r[1] for r in addresses} == {addresses[0][1]}, addresses
    assert {r[2] for r in addresses} == {"primary", "alias"}, addresses
    external = conn.execute(
        "SELECT id, resource_id, public_revision FROM posts WHERE title = %s",
        (PUBLIC_EXTERNAL_TITLE,),
    ).fetchone()
    assert external and external[1] == addresses[0][1] and external[2] == 1, external

    duplicates = conn.execute(
        """
        SELECT count(*) FROM (
            SELECT author_id, kind, title FROM posts
            WHERE title LIKE %s
            GROUP BY author_id, kind, title HAVING count(*) > 1
        ) AS duplicate
        """,
        (SAMPLE_TITLE_PREFIX + "%",),
    ).fetchone()[0]
    assert duplicates == 0, "duplicate sample posts found"


def _member_id(conn, login: str) -> int:
    row = conn.execute("SELECT id FROM members WHERE login = %s", (login,)).fetchone()
    if row is None:
        raise AssertionError(f"missing sample member {login}")
    return row[0]


def verify_seed(database_url: str) -> None:
    with psycopg.connect(_dsn(database_url)) as conn:
        with conn.transaction():
            _assert_sample(conn)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DATABASE_URL"),
        help="application-role PostgreSQL URL (default: DATABASE_URL)",
    )
    parser.add_argument("--verify", action="store_true", help="only assert the sample; do not write")
    args = parser.parse_args(argv)
    if not args.database_url:
        parser.error("Set DATABASE_URL or pass --database-url")
    if args.verify:
        verify_seed(args.database_url)
        print(f"{SAMPLE_VERSION}: sample assertions PASS")
        return 0
    manifest = run_seed(args.database_url)
    print(f"{SAMPLE_VERSION}: seed PASS")
    print("accounts: " + ", ".join(f"{key}#{value}" for key, value in manifest["members"].items()))
    print("counts: " + json.dumps(manifest["counts"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

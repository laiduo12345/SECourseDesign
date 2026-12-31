"""I1-03: baseline migration adoption/replay and synthetic sample checks.

These tests use the dedicated TEST_DATABASE_URL database and a random schema;
they never touch the development database.
"""

from __future__ import annotations

import os
import secrets
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from alembic import command
from psycopg import sql
from sqlalchemy.engine import make_url

from backend.samples.i1 import run_seed, verify_seed
from backend.tests.db.helpers import dsn, migration_config, upgrade

ROOT = Path(__file__).resolve().parents[3]
HEAD = "0005_i2_placement_approval"
BASELINE_TABLES = {
    "members", "profiles", "sessions", "roles", "member_roles", "boards",
    "board_grants", "account_restrictions", "posts", "external_drafts", "tags",
    "post_tags", "comments", "answers", "adoptions", "adoption_requests",
    "publication_actions", "bookmarks", "browsing_history", "follow_authors",
    "follow_tags", "request_receipts", "sources", "source_suggestions",
    "follow_sources", "harvest_runs", "harvest_items", "seed_imports", "resources",
    "resource_addresses", "resource_versions", "candidates", "candidate_drafts",
    "candidate_matches", "intake_records", "intake_decisions", "vote_submissions",
    "vote_reviews", "personal_filters", "featured_candidates", "nominations",
    "featured_decisions", "featured_lists", "placements", "reports",
    "moderation_decisions", "audit_logs", "knowledge_entries", "topics",
    "topic_entries", "corrections", "notification_events", "inbox_items",
}


def _catalog(schema: str):
    """Return table/column and constraint catalog rows for a test schema."""
    admin_url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(dsn(admin_url), autocommit=True) as conn:
        conn.execute(
            "SET search_path TO " + sql.Identifier(schema).as_string(conn)
        )
        columns = conn.execute(
            """
            SELECT table_name, column_name, udt_name, is_nullable, is_identity,
                   column_default
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = ANY(%s)
            ORDER BY 1, 2
            """,
            (schema, list(BASELINE_TABLES)),
        ).fetchall()
        constraints = conn.execute(
            """
            SELECT c.relname, con.contype, pg_get_constraintdef(con.oid)
            FROM pg_constraint con
            JOIN pg_class c ON c.oid = con.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = %s
            ORDER BY 1, 2, 3
            """,
            (schema,),
        ).fetchall()
        constraints = [row for row in constraints if row[0] != "alembic_version"]
        indexes = conn.execute(
            """
            SELECT tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = %s
            ORDER BY 1, 2
            """,
            (schema,),
        ).fetchall()
        indexes = [
            (table, name, definition.replace(schema, "<schema>"))
            for table, name, definition in indexes
            if table != "alembic_version"
        ]
    return columns, constraints, indexes


def test_head_creates_the_reviewed_schema(database_url, monkeypatch):
    raw = os.environ["TEST_DATABASE_URL"]
    url = make_url(raw)
    schema = "devforum_mig_" + secrets.token_hex(8)
    admin = psycopg.connect(dsn(raw), autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        migrated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
        upgrade(migrated_url.render_as_string(hide_password=False), monkeypatch)

        with psycopg.connect(dsn(migrated_url.render_as_string(hide_password=False))) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = %s AND table_type = 'BASE TABLE'",
                    (schema,),
                ).fetchall()
            }
            assert tables == BASELINE_TABLES | {"alembic_version"}
            versions = [row[0] for row in conn.execute("SELECT version_num FROM alembic_version")]
            assert versions == [HEAD]
            roles = [row[0] for row in conn.execute("SELECT code FROM roles ORDER BY code")]
            assert roles == ["admin", "member", "moderator"]

        # The migration's schema must match the schema.sql path used by tests.
        with psycopg.connect(dsn(database_url)) as conn:
            schema_sql = conn.execute("SELECT current_schema()").fetchone()[0]
        migrated_catalog = _catalog(schema)
        schema_sql_catalog = _catalog(schema_sql)
        assert migrated_catalog == schema_sql_catalog
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()


@pytest.fixture
def legacy_url(empty_database_url):
    # Freeze the unversioned I1 layout independently of the current schema.sql.
    ddl = ROOT / "backend/migrations/sql/0001_i1_baseline.sql"
    with psycopg.connect(dsn(empty_database_url)) as conn:
        conn.execute(ddl.read_text(encoding="utf-8"))
    return empty_database_url


def test_baseline_adopts_existing_schema_without_data_loss(legacy_url, monkeypatch):
    database_url = legacy_url
    with psycopg.connect(dsn(database_url)) as conn:
        member_id = conn.execute(
            "INSERT INTO members (login, password_hash) VALUES ('existing-marker', 'x') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO posts (author_id, kind, title) VALUES (%s, 'article', 'existing marker')",
            (member_id,),
        )
        conn.commit()
        before = conn.execute("SELECT id FROM posts WHERE title = 'existing marker'").fetchone()[0]

    upgrade(database_url, monkeypatch)

    with psycopg.connect(dsn(database_url)) as conn:
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        marker = conn.execute("SELECT id FROM posts WHERE title = 'existing marker'").fetchone()
        tables = conn.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'"
        ).fetchone()[0]
        roles = [row[0] for row in conn.execute("SELECT code FROM roles ORDER BY code")]
    assert version == HEAD
    assert marker and marker[0] == before
    assert tables == len(BASELINE_TABLES) + 1  # plus alembic_version
    assert roles == ["admin", "member", "moderator"]


def test_baseline_upgrades_pre_67_74_schema(legacy_url, monkeypatch):
    database_url = legacy_url
    # Simulate a development database created before #67/#74: same tables, but
    # the two later version columns and the draft index are absent.
    with psycopg.connect(dsn(database_url)) as conn:
        conn.execute("DROP INDEX ix_author_drafts")
        conn.execute("ALTER TABLE posts DROP COLUMN post_version")
        conn.execute("ALTER TABLE posts DROP COLUMN draft_version")
        conn.execute("INSERT INTO members (login, password_hash) VALUES ('legacy-marker', 'x')")
        conn.execute(
            "INSERT INTO posts (author_id, kind, title) "
            "SELECT id, 'article', 'legacy marker' FROM members WHERE login = 'legacy-marker'"
        )
        conn.commit()

    upgrade(database_url, monkeypatch)

    with psycopg.connect(dsn(database_url)) as conn:
        columns = {
            row[0]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'posts'"
            ).fetchall()
        }
        assert {"draft_version", "post_version"} <= columns
        index = conn.execute(
            "SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() AND indexname = 'ix_author_drafts'"
        ).fetchone()
        marker = conn.execute("SELECT count(*) FROM posts WHERE title = 'legacy marker'").fetchone()[0]
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert index is not None
    assert marker == 1
    assert version == HEAD


def test_seed_replay_is_idempotent_and_verifiable(database_url):
    first = run_seed(database_url, password="test-only-synthetic-password")
    second = run_seed(database_url, password="test-only-synthetic-password")
    assert first["sample_version"] == "i1-db-sample-2026.12-v1"
    assert first["members"] == second["members"]
    assert first["boards"] == second["boards"]
    assert first["posts"] == second["posts"]
    assert first["resource_id"] == second["resource_id"]
    assert first["counts"] == second["counts"]
    assert first["counts"]["sample_members"] == 7
    assert first["counts"]["sample_posts"] == 8
    verify_seed(database_url)


def test_versioned_i1_upgrade_is_atomic_and_repeatable(empty_database_url, monkeypatch):
    url = empty_database_url
    upgrade(url, monkeypatch, "0001_i1_baseline")
    with psycopg.connect(dsn(url)) as db:
        source = db.execute("""
            INSERT INTO sources(feed_url,name,protocol,domain,reputation,interval_minutes)
            VALUES ('https://example.org/feed','legacy','rss','internal',101,60)
            RETURNING id
        """).fetchone()[0]
    with pytest.raises(RuntimeError, match=f"source IDs: {source}"):
        upgrade(url, monkeypatch)
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == ("0001_i1_baseline",)
        assert db.execute("SELECT reputation FROM sources").fetchone() == (101,)
        assert "default_board_id" not in [c.name for c in db.execute("SELECT * FROM sources").description]
        db.execute("UPDATE sources SET reputation=80")
    upgrade(url, monkeypatch)
    upgrade(url, monkeypatch)
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,)
        assert db.execute("SELECT id,domain,reputation,default_board_id FROM sources").fetchall() == [
            (source, "internal", 80, None)
        ]
        with pytest.raises(psycopg.errors.ForeignKeyViolation), db.transaction():
            db.execute("UPDATE sources SET default_board_id=123")
        for score in (-1, 101):
            with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
                db.execute("UPDATE sources SET reputation=%s", (score,))


def test_placement_upgrade_keeps_history_and_rejects_unrelated_approval(
    empty_database_url, monkeypatch
):
    url = empty_database_url
    config = migration_config(url, monkeypatch)
    command.upgrade(config, "0004_i2_candidate_review")
    with psycopg.connect(dsn(url)) as db:
        db.execute("INSERT INTO members(login,password_hash) VALUES ('reviewer','x')")
        db.execute(
            "INSERT INTO posts(author_id,kind,title) VALUES (1,'article','A'),(1,'article','B')"
        )
        db.execute("""
            INSERT INTO featured_decisions(post_id,operator_id,action,reason)
            VALUES (1,1,'approve','approved')
        """)
        db.execute(
            "INSERT INTO featured_lists(publish_key,local_day,is_first) VALUES ('old',current_date,true)"
        )
        db.execute("INSERT INTO placements VALUES (1,1,1,'regular')")

    command.upgrade(config, "head")
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT * FROM placements").fetchall() == [
            (1, 1, 1, "regular", None)
        ]
        with pytest.raises(psycopg.errors.ForeignKeyViolation), db.transaction():
            db.execute("INSERT INTO placements VALUES (1,2,2,'regular',1)")
        db.execute("UPDATE placements SET approval_id=1")
    command.downgrade(config, "0004_i2_candidate_review")
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT * FROM placements").fetchall() == [
            (1, 1, 1, "regular")
        ]
    command.upgrade(config, "head")
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT approval_id FROM placements").fetchone() == (None,)


def test_match_upgrade_preserves_unversioned_evidence(empty_database_url, monkeypatch):
    url = empty_database_url
    config = migration_config(url, monkeypatch)
    command.upgrade(config, "0002_i2_sources")
    with psycopg.connect(dsn(url)) as db:
        db.execute("INSERT INTO resources DEFAULT VALUES")
        db.execute("""
            INSERT INTO resource_versions(resource_id, revision, fingerprint, title)
            VALUES (1, 1, 'a', 'first'), (1, 2, 'b', 'latest')
        """)
        db.execute("INSERT INTO candidates(review_reason) VALUES ('4/5')")
        db.execute("INSERT INTO candidate_matches VALUES (1, 1, 0.8)")
    command.upgrade(config, "head")
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT matched_revision FROM candidate_matches").fetchone() == (None,)
        assert db.execute("""
            SELECT review_version, review_board_id, review_source, attribution, review_reason
            FROM candidates
        """).fetchone() == (1, None, None, None, "4/5")
        with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
            db.execute("UPDATE candidates SET review_version = 0")
        with pytest.raises(psycopg.errors.ForeignKeyViolation), db.transaction():
            db.execute("UPDATE candidate_matches SET matched_revision = 3")
        db.execute("UPDATE candidate_matches SET matched_revision = 1")
    command.downgrade(config, "0002_i2_sources")
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT * FROM candidate_matches").fetchone() == (1, 1, Decimal("0.8"))
    command.upgrade(config, "head")
    with psycopg.connect(dsn(url)) as db:
        assert db.execute("SELECT matched_revision FROM candidate_matches").fetchone() == (None,)
        assert db.execute("""
            SELECT review_version, review_board_id, review_source, attribution, review_reason
            FROM candidates
        """).fetchone() == (1, None, None, None, "4/5")
        with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
            db.execute("UPDATE candidates SET review_version = 0")

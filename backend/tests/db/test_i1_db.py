"""I1-03: baseline migration adoption/replay and synthetic sample checks.

These tests use the dedicated TEST_DATABASE_URL database and a random schema;
they never touch the development database.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url

from backend.samples.i1 import run_seed, verify_seed

ROOT = Path(__file__).resolve().parents[3]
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


def _dsn(url) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def _upgrade(url, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    # ConfigParser interpolation requires literal percent signs to be escaped.
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")


def _catalog(schema: str):
    """Return table/column and constraint catalog rows for a test schema."""
    admin_url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(_dsn(admin_url), autocommit=True) as conn:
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


def test_baseline_creates_the_reviewed_schema(database_url, monkeypatch):
    raw = os.environ["TEST_DATABASE_URL"]
    url = make_url(raw)
    schema = "devforum_mig_" + secrets.token_hex(8)
    admin = psycopg.connect(_dsn(raw), autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        migrated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
        _upgrade(migrated_url.render_as_string(hide_password=False), monkeypatch)

        with psycopg.connect(_dsn(migrated_url.render_as_string(hide_password=False))) as conn:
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
            assert versions == ["0001_i1_baseline"]
            roles = [row[0] for row in conn.execute("SELECT code FROM roles ORDER BY code")]
            assert roles == ["admin", "member", "moderator"]

        # The migration's schema must match the schema.sql path used by tests.
        with psycopg.connect(_dsn(database_url)) as conn:
            schema_sql = conn.execute("SELECT current_schema()").fetchone()[0]
        migrated_catalog = _catalog(schema)
        schema_sql_catalog = _catalog(schema_sql)
        assert migrated_catalog == schema_sql_catalog
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()


def test_baseline_adopts_existing_schema_without_data_loss(database_url, monkeypatch):
    # The database_url fixture has already created the baseline from schema.sql
    # but has not created alembic_version.  This is the legacy-dev-database path.
    with psycopg.connect(_dsn(database_url)) as conn:
        member_id = conn.execute(
            "INSERT INTO members (login, password_hash) VALUES ('existing-marker', 'x') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO posts (author_id, kind, title) VALUES (%s, 'article', 'existing marker')",
            (member_id,),
        )
        conn.commit()
        before = conn.execute("SELECT id FROM posts WHERE title = 'existing marker'").fetchone()[0]

    _upgrade(database_url, monkeypatch)

    with psycopg.connect(_dsn(database_url)) as conn:
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        marker = conn.execute("SELECT id FROM posts WHERE title = 'existing marker'").fetchone()
        tables = conn.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'"
        ).fetchone()[0]
        roles = [row[0] for row in conn.execute("SELECT code FROM roles ORDER BY code")]
    assert version == "0001_i1_baseline"
    assert marker and marker[0] == before
    assert tables == len(BASELINE_TABLES) + 1  # plus alembic_version
    assert roles == ["admin", "member", "moderator"]


def test_baseline_upgrades_pre_67_74_schema(database_url, monkeypatch):
    # Simulate a development database created before #67/#74: same tables, but
    # the two later version columns and the draft index are absent.
    with psycopg.connect(_dsn(database_url)) as conn:
        conn.execute("DROP INDEX ix_author_drafts")
        conn.execute("ALTER TABLE posts DROP COLUMN post_version")
        conn.execute("ALTER TABLE posts DROP COLUMN draft_version")
        conn.execute("INSERT INTO members (login, password_hash) VALUES ('legacy-marker', 'x')")
        conn.execute(
            "INSERT INTO posts (author_id, kind, title) "
            "SELECT id, 'article', 'legacy marker' FROM members WHERE login = 'legacy-marker'"
        )
        conn.commit()

    _upgrade(database_url, monkeypatch)

    with psycopg.connect(_dsn(database_url)) as conn:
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
    assert version == "0001_i1_baseline"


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

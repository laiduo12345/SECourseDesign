import os
import secrets
from pathlib import Path

import psycopg
import pytest
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.engine import make_url

from backend.app.config import Settings
from backend.app.factory import create_app
from backend.app.identity.guards import require_write_member

from .helpers import ORIGIN, client_for

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def database_url():
    raw = os.getenv("TEST_DATABASE_URL")
    if not raw:
        pytest.fail("Set TEST_DATABASE_URL to a dedicated PostgreSQL 18 database ending in _test")
    url = make_url(raw)
    if url.drivername != "postgresql+psycopg" or not (url.database or "").endswith("_test"):
        pytest.fail("Expected postgresql+psycopg and a database name ending in _test")
    if {"dbname", "service", "options"} & url.query.keys():
        pytest.fail("The test connection may not override the database or search path")

    schema = "identity_" + secrets.token_hex(12)
    ddl = (ROOT / "db/schema.sql").read_text(encoding="utf-8")
    directive = "SET LOCAL search_path = public;"
    assert ddl.count(directive) == 1
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, autocommit=True) as admin:
        assert admin.execute("SELECT current_database()").fetchone()[0] == url.database
        admin.execute(f"CREATE SCHEMA {schema}")
        try:
            admin.execute(ddl.replace(directive, f"SET LOCAL search_path = {schema};"))
            admin.execute(f"INSERT INTO {schema}.roles VALUES ('member','普通成员')")
            test_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
            yield test_url.render_as_string(hide_password=False)
        finally:
            if admin.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                admin.rollback()
            admin.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def app(database_url):
    settings = Settings(
        database_url=database_url,
        public_origin=ORIGIN,
        csrf_secret=secrets.token_hex(32),
        session_hours=8,
        rate_window_seconds=600,
        registration_limit=10,
        login_limit=5,
        login_ip_limit=50,
    )
    application = create_app(settings)
    yield application
    application.state.engine.dispose()


@pytest.fixture
def protected(app):
    # This probe is mounted on this fixture only. It uses real PostgreSQL locks
    # and a real draft to distinguish an accepted write from a no-op.
    @app.post("/test/write")
    def write(request: Request):
        with app.state.engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout = '10s'"))
            member = require_write_member(conn, request)
            conn.execute(text("SELECT id FROM members WHERE id = :id FOR UPDATE"), {"id": member})
            rechecked = require_write_member(conn, request)
            assert member == rechecked
            conn.execute(
                text("INSERT INTO posts (author_id, kind) VALUES (:id, 'article')"), {"id": member}
            )
            return {"memberId": str(member)}

    return app


@pytest.fixture
def client(app):
    with client_for(app) as browser:
        yield browser


@pytest.fixture
def db(app):
    with app.state.engine.connect() as conn:
        yield conn

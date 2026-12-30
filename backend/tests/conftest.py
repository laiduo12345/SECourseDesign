import os
import secrets
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

from backend.app.config import Settings
from backend.app.factory import create_app
from backend.tests.identity.helpers import ORIGIN, client_for

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def empty_database_url():
    raw = os.getenv("TEST_DATABASE_URL")
    if not raw:
        pytest.fail("Set TEST_DATABASE_URL to a dedicated PostgreSQL 18 database ending in _test")
    url = make_url(raw)
    if url.drivername != "postgresql+psycopg" or not (url.database or "").endswith("_test"):
        pytest.fail("Expected postgresql+psycopg and a database name ending in _test")
    if {"dbname", "service", "options"} & url.query.keys():
        pytest.fail("The test connection may not override the database or search path")

    schema = "devforum_" + secrets.token_hex(12)
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, autocommit=True) as admin:
        assert admin.execute("SELECT current_database()").fetchone()[0] == url.database
        admin.execute(f"CREATE SCHEMA {schema}")
        try:
            test_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
            yield test_url.render_as_string(hide_password=False)
        finally:
            if admin.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                admin.rollback()
            admin.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def database_url(empty_database_url):
    url = make_url(empty_database_url)
    ddl = (ROOT / "db/schema.sql").read_text(encoding="utf-8")
    directive = "SET LOCAL search_path = public;"
    assert ddl.count(directive) == 1
    with psycopg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False)) as db:
        # The fixture connection already points only at its randomly named schema.
        db.execute(ddl.replace(directive, ""))
        db.execute("INSERT INTO roles VALUES ('member','普通成员')")
    return empty_database_url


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
def client(app):
    with client_for(app) as browser:
        yield browser


@pytest.fixture
def db(app):
    with app.state.engine.connect() as conn:
        yield conn

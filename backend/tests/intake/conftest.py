import pytest
from sqlalchemy import text

from backend.app.intake import Match
from backend.tests.identity.helpers import client_for, login, register

from .helpers import ITEM, URL, VARIANT


class FixedPolicy:
    """Only fixture inputs have a decision. This is not a URL or similarity algorithm."""

    def __init__(self):
        self.comparisons = []

    def normalize(self, raw_url):
        return URL if raw_url == VARIANT else raw_url

    def lookup(self, db, normalized_url):
        return db.scalar(
            text("SELECT id FROM resource_addresses WHERE normalized_url = :url"),
            {"url": normalized_url},
        )

    def matches(self, db, title, summary):
        self.comparisons.append((title, summary))
        # Model #73 returning a 4/5 match only when the other input is committed.
        if title in (ITEM["title"], "ABCDEF"):
            other = "ABCDEF" if title == ITEM["title"] else ITEM["title"]
            reference = db.scalar(
                text("SELECT resource_id FROM resource_versions WHERE title = :other"),
                {"other": other},
            )
            if reference is not None:
                return [Match(reference, 4, 5)]
        return []


@pytest.fixture
def policy(app):
    app.state.intake_policy = FixedPolicy()
    return app.state.intake_policy


@pytest.fixture
def author(client, db):
    register(client)
    login(client)
    with db.begin():
        db.execute(
            text("""
            INSERT INTO boards(name) VALUES ('sample');
            UPDATE members SET registered_at = clock_timestamp() - interval '168 hours'
        """)
        )
    return client


@pytest.fixture
def other(app, author, db):
    with client_for(app, "192.0.2.2") as browser:
        bob = {"login": "bob", "password": "bob-only"}
        register(browser, bob)
        login(browser, bob)
        with db.begin():
            db.execute(
                text("""
                UPDATE members SET registered_at = clock_timestamp() - interval '8 days'
                WHERE login = 'bob'
            """)
            )
        yield browser


@pytest.fixture
def batch(other, db):
    with db.begin():
        db.execute(
            text("""
            INSERT INTO roles VALUES ('admin', 'admin');
            INSERT INTO member_roles VALUES (2, 'admin');
            INSERT INTO seed_imports(operator_id, reason) VALUES (2, 'selected by team')
        """)
        )
    return 1

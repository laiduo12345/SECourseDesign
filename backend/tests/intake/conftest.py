import pytest
from sqlalchemy import text

from backend.app.dedup import UrlDedupPolicy
from backend.tests.identity.helpers import client_for, login, register


class RecordingPolicy(UrlDedupPolicy):
    """Count calls without replacing the real comparison or address lookup."""

    def __init__(self):
        self.comparisons = []

    def matches(self, db, title, summary):
        self.comparisons.append((title, summary))
        return super().matches(db, title, summary)


@pytest.fixture
def policy(app):
    app.state.intake_policy = RecordingPolicy()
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


@pytest.fixture
def admin(other, db):
    """The `other` browser is bob (member id 2); grant only the admin role."""
    with db.begin():
        db.execute(
            text("""
                INSERT INTO roles(code, name) VALUES ('admin', '管理员')
                ON CONFLICT (code) DO NOTHING
            """)
        )
        db.execute(
            text("""
                INSERT INTO member_roles(member_id, role_code) VALUES (2, 'admin')
                ON CONFLICT DO NOTHING
            """)
        )
    return other

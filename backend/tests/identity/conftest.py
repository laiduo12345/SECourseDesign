import pytest
from fastapi import Request
from sqlalchemy import text

from backend.app.identity.guards import require_write_member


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

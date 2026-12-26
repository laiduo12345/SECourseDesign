import pytest
from sqlalchemy import text

from backend.tests.identity.helpers import login, register


@pytest.fixture
def engine(app):
    """Domain tests share dev's per-test schema, with deterministic IDs."""
    with app.state.engine.begin() as db:
        db.execute(
            text("""
            INSERT INTO members(login,password_hash)
            VALUES ('owner','unused'),('reader','unused'),('other','unused');
            INSERT INTO boards(name) VALUES ('sample');
            INSERT INTO posts(author_id,board_id,kind,title,body_markdown)
            VALUES (1,1,'question','Q','body'),(1,1,'article','T','body'),
                   (1,1,'question','R','body')
        """)
        )
    return app.state.engine


@pytest.fixture
def author(client, db):
    register(client)
    login(client)
    with db.begin():
        db.execute(text("INSERT INTO boards(name) VALUES ('sample')"))
    return client

import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text


@pytest.fixture
def engine():
    db = create_engine(os.environ["TEST_DATABASE_URL"])
    assert db.url.database.endswith("_test")
    schema = "case_" + uuid4().hex
    ddl = (Path(__file__).parents[2] / "db/schema.sql").read_text(encoding="utf8")
    assert "SET LOCAL search_path = public;" in ddl
    with db.begin() as conn:
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
    try:
        with db.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(ddl.replace("search_path = public", f"search_path = {schema}"))
        isolated = create_engine(db.url, connect_args={"options": f"-csearch_path={schema}"})
        with isolated.begin() as conn:
            conn.execute(text("""INSERT INTO members(login,password_hash)
                VALUES ('owner','unused'),('reader','unused'),('other','unused');
                INSERT INTO boards(name) VALUES ('sample');
                INSERT INTO posts(author_id,board_id,kind,title,body_markdown)
                VALUES (1,1,'question','Q','body'),(1,1,'article','T','body'),
                (1,1,'question','R','body')"""))
        yield isolated
    finally:
        if "isolated" in locals():
            isolated.dispose()
        with db.begin() as conn:
            conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        db.dispose()

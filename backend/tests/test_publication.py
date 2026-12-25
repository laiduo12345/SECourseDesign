from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.community import publish, Rejected


@pytest.mark.parametrize("keys,expected", [(("a","a"),[200,200]), (("a","b"),[200,409])])
def test_publication_race(engine, keys, expected):
    barrier = Barrier(2)

    def send(key):
        try:
            with engine.begin() as db:
                barrier.wait(timeout=10)
                assert publish(db, 1, 1, key) == {"postId": "1"}
            return 200
        except Rejected as exc:
            return exc.status

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, keys)) == expected
    with engine.connect() as db:
        for table in ("request_receipts", "publication_actions"):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1


def test_atomic_failure(engine):
    with engine.begin() as db:
        db.exec_driver_sql("ALTER TABLE publication_actions ADD CONSTRAINT fail CHECK(false)")
    with pytest.raises(IntegrityError), engine.begin() as db:
        publish(db, 1, 1, "retry")
    with engine.begin() as db:
        assert db.scalar(text("SELECT publication_state FROM posts WHERE id=1")) == "draft"
        assert db.scalar(text("SELECT count(*) FROM request_receipts")) == 0
        db.exec_driver_sql("ALTER TABLE publication_actions DROP CONSTRAINT fail")
        assert publish(db, 1, 1, "retry") == {"postId": "1"}

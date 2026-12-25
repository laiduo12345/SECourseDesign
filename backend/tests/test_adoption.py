from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.community import ANSWERS, AnswerInput, Rejected, adopt, contribute, page, publish


def prepare(db):
    publish(db, 1, 1, "q")
    publish(db, 1, 3, "other")
    for member in (2, 3):
        contribute(db, member, 1, "a", AnswerInput(body=str(member)))
    contribute(db, 2, 3, "b", AnswerInput(body="only one"))


def test_replay(engine):
    with engine.begin() as db:
        prepare(db)
        first = adopt(db, 1, 1, "k1", 1)
        adopt(db, 1, 1, "k2", 2)
        assert not adopt(db, 1, 1, "k3", 2)["changed"]
        assert adopt(db, 1, 1, "k1", 1) == first
        for actor, question, key, status in [(2,1,"k4",403),(1,3,"k5",404),(1,1,"k1",409)]:
            with pytest.raises(Rejected) as exc:
                adopt(db, actor, question, key, 2)
            assert exc.value.status == status
        assert [a["adopted"] for a in page(db, 1, ANSWERS, 0, 20)["items"]] == [False, True]
        assert db.scalar(text("SELECT count(*) FROM adoptions")) == 2
        assert db.scalar(text("SELECT count(*) FROM notification_events")) == 2


def test_competing_choices(engine):
    with engine.begin() as db:
        prepare(db)
    barrier = Barrier(2)

    def choose(number):
        with engine.begin() as db:
            barrier.wait(timeout=10)
            return adopt(db, 1, 1, str(number), number)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(choose, [1, 2]))
    assert all(item["changed"] for item in results)
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM adoptions WHERE ended_at IS NULL")) == 1

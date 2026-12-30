from contextlib import ExitStack

import psycopg
import pytest

from backend.app.curation import VoteHooks
from backend.samples import i2
from backend.tests.db.helpers import dsn
from backend.tests.identity.helpers import client_for, login

PASSWORD = "synthetic-example-only"


@pytest.fixture
def clock(app, database_url):
    with psycopg.connect(dsn(database_url)) as db:
        db.execute("INSERT INTO roles VALUES ('moderator','版主'),('admin','管理员')")
        i2.populate(db, PASSWORD)
    clock = i2.FixtureClock()
    app.state.vote_hooks = VoteHooks(clock=clock.now)
    return clock


@pytest.fixture
def member(app, clock):
    with ExitStack() as stack:

        def start(name):
            client = stack.enter_context(client_for(app))
            login(client, {"login": name, "password": PASSWORD})
            return client

        yield start

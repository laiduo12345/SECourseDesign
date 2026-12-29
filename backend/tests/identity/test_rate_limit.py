from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app.errors import Rejected
from backend.app.identity.rate_limit import RateLimiter

from .helpers import CREDS, MEMBERS, SESSION, client_for, error, headers, register


@pytest.fixture
def clock(app):
    class Clock:
        now = 1740000000.0

        def __call__(self):
            return self.now

    value = Clock()
    app.state.limiter = RateLimiter(app.state.settings, clock=value)
    return value


def rejected(response, retry_at):
    error(response, 429, "RATE_LIMITED")
    assert datetime.fromisoformat(response.json()["retryAt"]).timestamp() == retry_at


def test_registration_window_and_client_address(client, db, clock, app):
    token = headers(client)
    for i in range(10):
        result = client.post(MEMBERS, headers=token, json=dict(CREDS, login=f"name{i}"))
        assert result.status_code == 201
    retry = clock.now + 600
    spoofed = {**token, "X-Forwarded-For": "192.0.2.99"}
    rejected(client.post(MEMBERS, headers=spoofed, json=CREDS), retry)
    assert db.scalar(text("SELECT count(*) FROM members")) == 10

    with client_for(app, "192.0.2.2") as other:
        register(other, dict(CREDS, login="other"))
    clock.now = retry - 0.01
    rejected(client.post(MEMBERS, headers=token, json=CREDS), retry)
    clock.now = retry
    assert client.post(MEMBERS, headers=token, json=CREDS).status_code == 201


def test_login_pair_and_network_have_independent_limits(client, clock, app, db):
    register(client)
    register(client, dict(CREDS, login="bob"))
    token = headers(client)

    def attempt(name, password="wrong"):
        return client.post(SESSION, headers=token, json={"login": name, "password": password})

    for _ in range(5):
        error(attempt("alice"), 401, "INVALID_CREDENTIALS")
    retry = clock.now + 600
    rejected(attempt("alice", CREDS["password"]), retry)
    assert db.scalar(text("SELECT count(*) FROM sessions")) == 0
    with client_for(app) as bob:
        assert (
            bob.post(SESSION, headers=headers(bob), json=dict(CREDS, login="bob")).status_code
            == 200
        )
    with client_for(app, "192.0.2.3") as other:
        assert other.post(SESSION, headers=headers(other), json=CREDS).status_code == 200

    clock.now += 10
    for i in range(45):
        error(attempt(f"u{i // 5}"), 401, "INVALID_CREDENTIALS")
    rejected(attempt("bob", CREDS["password"]), retry)
    # The last group remains at its own limit even after the IP quota recovers.
    rejected(attempt("u8"), retry + 10)
    register(client, dict(CREDS, login="unrelated"))
    clock.now = retry
    rejected(attempt("u8"), retry + 10)
    assert attempt("alice", CREDS["password"]).status_code == 200
    assert db.scalar(text("SELECT count(*) FROM sessions")) == 3


def test_concurrent_last_slot(app, clock):
    def attempt(barrier=None):
        with client_for(app) as browser:
            token = headers(browser)
            if barrier:
                barrier.wait(timeout=5)
            return browser.post(SESSION, headers=token, json=CREDS).status_code

    for _ in range(4):
        assert attempt() == 401
    start = Barrier(2)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, [start, start])) == [401, 429]


def test_capacity_and_cleanup(app, clock):
    limiter = RateLimiter(app.state.settings, clock=clock, max_keys=2)
    limiter.register("first")
    limiter.register("second")
    with pytest.raises(Rejected) as caught:
        limiter.register("third")
    assert caught.value.status == 429
    clock.now += 600
    limiter.register("third")
    assert len(limiter.windows) == 1


def test_invalid_requests_and_success_do_not_consume_login_failures(app, clock, client):
    app.state.limiter = RateLimiter(
        app.state.settings.model_copy(update={"login_limit": 1}), clock=clock
    )
    register(client)
    for _ in range(3):
        error(client.post(SESSION, json=CREDS), 403, "FORBIDDEN")
        assert client.post(SESSION, headers=headers(client), json=CREDS).status_code == 200

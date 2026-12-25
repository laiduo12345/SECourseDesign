from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from argon2 import PasswordHasher
from sqlalchemy import text

from .helpers import (
    CREDS,
    MEMBERS,
    ORIGIN,
    SESSION,
    client_for,
    error,
    headers,
    register,
)


def test_guest_and_registration(client, db):
    client.headers.pop("origin")
    guest = client.get(SESSION)
    assert guest.status_code == 200 and set(guest.json()) == {"csrfToken"}
    assert guest.headers["cache-control"] == "no-store"
    assert "df_session" not in client.cookies
    assert db.scalar(text("SELECT count(*) FROM sessions")) == 0
    client.headers["Origin"] = ORIGIN

    member = register(client)
    assert member.isdecimal()
    assert client.get(SESSION).json() == guest.json()
    error(client.post(MEMBERS, headers=headers(client), json=CREDS), 409, "LOGIN_TAKEN")
    assert db.execute(text("SELECT member_id, role_code FROM member_roles")).all() == [
        (int(member), "member")
    ]
    assert db.scalar(text("SELECT count(*) FROM members")) == 1
    register(client, dict(CREDS, login="bob"))
    a, b = db.scalars(text("SELECT password_hash FROM members"))
    assert a != b
    for encoded in (a, b):
        assert encoded.startswith("$argon2id$")
        assert PasswordHasher().verify(encoded, CREDS["password"])


def test_concurrent_duplicate(app, db):
    ready = Barrier(2, timeout=10)

    def attempt():
        with client_for(app) as browser:
            token = headers(browser)
            ready.wait()
            return browser.post(MEMBERS, headers=token, json=CREDS)

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(lambda _: attempt(), range(2)), key=lambda r: r.status_code)
    assert results[0].status_code == 201
    error(results[1], 409, "LOGIN_TAKEN")
    assert db.scalar(text("SELECT count(*) FROM members")) == 1
    assert db.scalar(text("SELECT count(*) FROM member_roles")) == 1


def test_missing_role_rolls_back_account(client, db, caplog):
    db.execute(text("DELETE FROM roles"))
    db.commit()
    response = client.post(MEMBERS, headers=headers(client), json=CREDS)
    error(response, 503, "UNAVAILABLE")
    assert db.scalar(text("SELECT count(*) FROM members")) == 0
    assert CREDS["password"] not in response.text + caplog.text
    assert "password_hash" not in response.text + caplog.text


@pytest.mark.parametrize("path", [MEMBERS, SESSION])
def test_anonymous_origin_and_csrf(app, client, db, path):
    valid = headers(client)
    with client_for(app) as other:
        foreign = headers(other)
    for candidate in (
        {},
        foreign,
        {"X-CSRF-Token": "invalid"},
        {**valid, "Origin": "https://forum.example.org.invalid"},
        {**valid, "Origin": "null"},
    ):
        error(client.post(path, headers=candidate, json=CREDS), 403, "FORBIDDEN")
    client.headers.pop("origin")
    error(client.post(path, headers=valid, json=CREDS), 403, "FORBIDDEN")
    assert db.scalar(text("SELECT count(*) FROM members")) == 0
    assert db.scalar(text("SELECT count(*) FROM sessions")) == 0


def test_validation_is_redacted(client, db, caplog):
    for bad in (
        {"password": CREDS["password"]},
        dict(CREDS, login="  "),
        dict(CREDS, login="a\x00b"),
        dict(CREDS, roles=["admin"]),
        dict(CREDS, password=""),
        dict(CREDS, password={"bad": CREDS["password"]}),
    ):
        for path in (MEMBERS, SESSION):
            result = client.post(path, headers=headers(client), json=bad)
            error(result, 422, "INVALID_INPUT")
            assert CREDS["password"] not in result.text + caplog.text
    assert db.scalar(text("SELECT count(*) FROM members")) == 0

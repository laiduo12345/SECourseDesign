import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
from time import monotonic, sleep

import pytest
from sqlalchemy import text

from .helpers import CREDS, SESSION, client_for, error, headers, login, register


def test_wrong_credentials_and_refresh(client, db, caplog):
    caplog.set_level(logging.INFO)
    member = register(client)
    guest = headers(client)
    guest_id = client.cookies["__Host-df_guest"]
    for bad in (dict(CREDS, login="absent"), dict(CREDS, password="wrong")):
        error(client.post(SESSION, headers=guest, json=bad), 401, "INVALID_CREDENTIALS")
        assert headers(client) == guest
        assert "df_session" not in client.cookies
    assert db.scalar(text("SELECT count(*) FROM sessions")) == 0

    db.execute(text("INSERT INTO roles VALUES ('moderator', '版主')"))
    db.execute(text("INSERT INTO member_roles VALUES (:member, 'moderator')"), {"member": member})
    board = db.scalar(text("INSERT INTO boards (name) VALUES ('A') RETURNING id"))
    db.execute(
        text("INSERT INTO board_grants VALUES (:member, :board)"),
        {"member": member, "board": board},
    )
    db.commit()
    result = login(client)
    cookie = next(
        value for value in result.headers.get_list("set-cookie") if value.startswith("df_session=")
    )
    for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
        assert flag in cookie
    assert "__Host-df_guest" not in client.cookies
    token = client.cookies["df_session"]
    data = result.json()
    assert data["memberId"] == member
    assert data["roles"] == ["member", "moderator"]
    assert data["grantedBoards"] == [str(board)]
    assert data["csrfToken"] != guest["X-CSRF-Token"]
    assert client.get(SESSION).json() == data
    record = db.execute(text("SELECT * FROM sessions")).mappings().one()
    assert record["token_hash"] == sha256(token.encode()).hexdigest()
    assert record["expires_at"] - record["created_at"] == timedelta(hours=8)
    assert record["expires_at"] == datetime.fromisoformat(data["expiresAt"])
    assert record["revoked_at"] is None
    error(client.delete(SESSION, headers=guest), 403, "FORBIDDEN")
    assert client.post(SESSION, headers=guest, json=CREDS).status_code == 403
    assert client.delete(SESSION, headers=headers(client)).status_code == 204
    for secret in (CREDS["password"], token, guest_id, data["csrfToken"], guest["X-CSRF-Token"]):
        assert secret not in caplog.text
        assert secret not in str(record)


def test_two_devices_and_logout_replay(protected, client, db):
    member = register(client)
    error(client.post("/test/write", headers=headers(client)), 401, "SESSION_EXPIRED")
    login(client)
    laptop = headers(client)
    token = client.cookies["df_session"]
    with client_for(protected) as phone:
        login(phone)
        mobile = headers(phone)
        assert phone.cookies["df_session"] != token
        assert mobile != laptop
        for invalid in ({}, mobile, {**laptop, "Origin": "https://other.example.org"}):
            error(client.post("/test/write", headers=invalid), 403, "FORBIDDEN")
            error(client.delete(SESSION, headers=invalid), 403, "FORBIDDEN")
        assert db.scalar(text("SELECT count(*) FROM posts")) == 0
        assert db.scalar(text("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")) == 2
        response = client.delete(SESSION, headers=laptop)
        assert response.status_code == 204 and not response.content
        assert "df_session" not in client.cookies
        assert "Max-Age=0" in response.headers["set-cookie"]
        assert set(client.get(SESSION).json()) == {"csrfToken"}
        replay = {**laptop, "Cookie": "df_session=" + token}
        error(client.post("/test/write", headers=replay), 401, "SESSION_EXPIRED")
        error(client.delete(SESSION, headers=replay), 401, "SESSION_EXPIRED")
        assert db.scalar(text("SELECT count(*) FROM posts")) == 0
        assert db.scalar(text("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")) == 1
        assert phone.post("/test/write", headers=mobile).json() == {"memberId": member}
        assert db.scalars(text("SELECT author_id FROM posts")).all() == [int(member)]


def test_relogin_replaces_only_presented_session(protected, client, db):
    register(client)
    login(client)
    old = client.cookies["df_session"]
    token = headers(client)
    login(client)
    assert client.cookies["df_session"] != old
    assert db.scalar(text("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")) == 1
    error(client.post("/test/write", headers=token), 403, "FORBIDDEN")
    error(
        client.post("/test/write", headers={**token, "Cookie": "df_session=" + old}),
        401,
        "SESSION_EXPIRED",
    )


@pytest.mark.parametrize("seconds", [0, -60])
def test_expiry_and_guest_fallback(protected, client, db, seconds):
    register(client)
    login(client)
    current = headers(client)
    db.execute(
        text("""
        UPDATE sessions SET created_at=clock_timestamp()-interval '8 hours',
            expires_at=clock_timestamp()+make_interval(secs => :delta)
    """),
        {"delta": seconds},
    )
    db.commit()
    error(client.post("/test/write", headers=current), 401, "SESSION_EXPIRED")
    error(client.delete(SESSION, headers=current), 401, "SESSION_EXPIRED")
    data = client.get(SESSION).json()
    assert set(data) == {"csrfToken"}
    assert data["csrfToken"] != current["X-CSRF-Token"]
    assert "df_session" not in client.cookies
    assert db.scalar(text("SELECT count(*) FROM posts")) == 0


@pytest.mark.parametrize("reason", ["logout", "expire"])
def test_session_rechecked_after_real_lock_wait(protected, client, db, reason):
    register(client)
    login(client)
    token = headers(client)
    replay = {**token, "Cookie": "df_session=" + client.cookies["df_session"]}
    with client_for(protected) as writer, ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text("SELECT id FROM members FOR UPDATE"))
            future = pool.submit(writer.post, "/test/write", headers=replay)
            deadline = monotonic() + 5
            while not db.scalar(
                text("""
                SELECT EXISTS (SELECT 1 FROM pg_locks
                    WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
            """)
            ):
                assert monotonic() < deadline, "Writer did not wait for member lock"
                sleep(0.01)
            if reason == "logout":
                assert client.delete(SESSION, headers=token).status_code == 204
            else:
                # The waiting transaction began before this expiry timestamp.
                with protected.state.engine.begin() as other:
                    other.execute(text("UPDATE sessions SET expires_at=clock_timestamp()"))
        error(future.result(timeout=5), 401, "SESSION_EXPIRED")
    assert db.scalar(text("SELECT count(*) FROM posts")) == 0

from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from uuid import uuid4

import pytest
from sqlalchemy import text

from backend.tests.identity.helpers import client_for, register, login
from backend.tests.drafts.helpers import write_headers
from .helpers import question, check_response

API = "/api/v1"


@pytest.fixture
def actors(author, app, db):
    with (
        client_for(app, "192.0.2.2") as reader,
        client_for(app, "192.0.2.3") as mod,
        client_for(app, "192.0.2.4") as other,
    ):
        for i, client in enumerate((reader, mod, other), 2):
            creds = dict(login=f"user{i}", password="synthetic-test-only")
            register(client, creds)
            login(client, creds)
        with db.begin():
            db.execute(
                text("""INSERT INTO roles VALUES ('moderator','版主');
              INSERT INTO member_roles(member_id,role_code) VALUES(3,'moderator'),(4,'moderator');
              INSERT INTO board_grants(member_id,board_id) VALUES (3,1),(4,1);
              INSERT INTO boards(name) VALUES('other')""")
            )
        yield author, reader, mod, other


def send(client, path, data, key=None, code=200):
    call = client.put if path.endswith("/adoption") else client.post
    res = call(
        API + path, json=data, headers=write_headers(client, key or str(uuid4()))
    )
    assert res.status_code == code, res.text
    if (
        path == "/reports"
        or path.startswith("/inbox/")
        or path == "/moderation-decisions"
    ):
        return check_response(res, path, code)
    if path.endswith("/closure"):
        return check_response(res, "/reports/{reportId}/closure", code)
    if path.endswith("/restoration"):
        return check_response(
            res, "/moderation-decisions/{decisionId}/restoration", code
        )
    return res.json()


def get(client, path, code=200):
    res = client.get(API + path)
    assert res.status_code == code, res.text
    endpoint = path.split("?")[0]
    if endpoint.startswith("/reports/"):
        endpoint = "/reports/{reportId}"
    if endpoint in {"/inbox", "/reports", "/reports/{reportId}", "/audit"}:
        return check_response(res, endpoint, code)
    return res.json()


def test_closure_and_restoration(actors, db):
    owner, reader, mod, other = actors
    pid = question(owner)
    url = f"/posts/{pid}/comments"
    cid = send(reader, url, dict(body="广告原文"), code=201)["commentId"]
    data = dict(commentId=cid, category="广告", description="无关链接")
    report = send(owner, "/reports", data, "report", 201)
    assert send(owner, "/reports", data, "report", 201) == report
    case = "/reports/" + report["reportId"]
    get(reader, case, 403)
    get(reader, "/reports", 403)
    assert get(mod, "/reports")["items"][0]["evidence"] == "广告原文"

    def close(client):
        return client.post(
            API + case + "/closure",
            json=dict(action="hide_comment", reason="内部核查"),
            headers=write_headers(client, "close"),
        )

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(close, [mod, other]))
    assert sorted(r.status_code for r in responses) == [200, 409]
    decision = next(r.json() for r in responses if r.status_code == 200)
    assert get(owner, case) == dict(report, status="closed", resolution="回复已隐藏")
    assert get(owner, url)["items"] == []
    for client in (reader, owner):
        assert sum(x["kind"] == "closed" for x in get(client, "/inbox")["items"]) == 1
    send(
        other,
        "/moderation-decisions/" + decision["decisionId"] + "/restoration",
        dict(reason="复核"),
    )
    assert get(reader, url)["items"][0]["commentId"] == cid
    assert get(owner, case)["status"] == "closed"
    with db.begin():
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM audit_logs WHERE action IN ('hide_comment','restore')"
                )
            )
            == 2
        )


def test_scope_and_stale_decision(actors, db):
    owner, reader, mod, other = actors
    pid = question(owner)
    with db.begin():
        db.execute(text("UPDATE board_grants SET board_id=2 WHERE member_id=4"))
    data = dict(postId=pid, action="hide_post", reason="违规")
    path = "/moderation-decisions"
    send(other, path, data, code=403)
    get(reader, "/posts/" + pid)
    with db.begin():
        db.execute(
            text("UPDATE posts SET pinned=true,feature_state='featured' WHERE id=:id"),
            {"id": int(pid)},
        )
    first = send(mod, path, data, "hide")
    for query in ("entry=board&boardId=1", "q=Q"):
        assert not get(reader, "/posts?" + query)["items"]
    assert send(mod, path, data, "hide") == first
    get(reader, "/posts/" + pid, 404)
    get(reader, "/posts/" + pid + "/comments", 404)
    send(
        reader,
        "/reports",
        dict(postId=pid, category="广告", description="test"),
        code=404,
    )
    restore = path + "/" + first["decisionId"] + "/restoration"
    send(other, restore, dict(reason="越权"), code=403)
    send(mod, restore, dict(reason="复核"))
    get(reader, "/posts/" + pid)
    for query in ("entry=board&boardId=1", "q=Q"):
        assert get(reader, "/posts?" + query)["items"][0]["id"] == pid
    get(mod, "/audit", 403)
    with db.begin():
        db.execute(
            text(
                "INSERT INTO roles VALUES ('admin','管理员'); INSERT INTO member_roles VALUES(4,'admin')"
            )
        )
    history = get(other, "/audit?targetKey=post/" + pid)["items"]
    assert [r["action"] for r in history] == ["restore", "hide_post"]
    send(mod, path, data)
    send(mod, restore, dict(reason="旧决定"), code=409)
    get(reader, "/posts/" + pid, 404)


def test_delivery_budget(actors):
    owner, reader, mod, _ = actors
    pid = question(owner)
    path = "/posts/" + pid

    def verify(client, kind, start, count):
        items = get(client, "/inbox?limit=100")["items"]
        assert len({i["eventKey"] for i in items if i["kind"] == kind}) == count
        elapsed = monotonic() - start
        print(f"{kind},{count},{elapsed * 1000:.2f}")
        assert elapsed < 10

    for n in range(1, 11):
        data = dict(body=f"reply {n}")
        t = monotonic()
        comment = send(reader, path + "/comments", data, str(n), 201)
        verify(owner, "reply", t, n)
        assert send(reader, path + "/comments", data, str(n), 201) == comment
        send(reader, path + "/answers", data, code=201)
        t = monotonic()
        send(owner, f"/questions/{pid}/adoption", dict(answerNo=n), str(n))
        verify(reader, "adoption", t, n)
        send(owner, f"/questions/{pid}/adoption", dict(answerNo=n), str(n))
        case = send(
            owner,
            "/reports",
            dict(
                commentId=comment["commentId"], category="广告", description="垃圾内容"
            ),
            code=201,
        )
        url = "/reports/" + case["reportId"] + "/closure"
        t = monotonic()
        action = dict(action="hide_comment", reason="广告")
        send(mod, url, action, "closure")
        verify(reader, "closed", t, n)
        send(mod, url, action, "closure")
    inbox = get(reader, "/inbox?limit=100")
    assert inbox["unread"] == len(inbox["items"]) == 20
    event = next(i["eventKey"] for i in inbox["items"] if i["kind"] == "adoption")
    send(owner, "/inbox/actions", dict(eventKey=event, action="read"), code=404)
    assert (
        send(reader, "/inbox/actions", dict(eventKey=event, action="read"))["unread"]
        == 19
    )
    assert send(reader, "/inbox/actions", dict(action="read_all"))["unread"] == 0
    send(reader, "/inbox/actions", dict(eventKey=event, action="archive"))
    assert [
        item["eventKey"] for item in get(reader, "/inbox?archived=true")["items"]
    ] == [event]
    send(reader, "/inbox/actions", dict(eventKey=event, action="unarchive"))
    assert get(reader, "/inbox")["unread"] == 0
    first = get(reader, "/inbox?limit=5")
    second = get(reader, "/inbox?limit=5&cursor=" + first["nextCursor"])
    assert len({i["eventKey"] for i in first["items"] + second["items"]}) == 10


def test_replayed_event_does_not_reset_read_state(actors, db):
    from backend.app.delivery import deliver

    owner, reader, _, _ = actors
    pid = question(owner)
    reply = send(reader, f"/posts/{pid}/comments", {"body": "追问"}, code=201)
    event = reply["commentId"]

    def replay():
        with db.begin():
            deliver(db, "reply", event, f"post/{pid}", [1])

    replay()
    first = get(owner, "/inbox")
    assert first["unread"] == len(first["items"]) == 1
    send(owner, "/inbox/actions", dict(action="read", eventKey=f"reply/{event}"))
    replay()
    final = get(owner, "/inbox")
    assert final["unread"] == 0
    assert final["items"] == [dict(first["items"][0], read=True)]

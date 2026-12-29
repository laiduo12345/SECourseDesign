from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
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
    pending = get(mod, "/reports?closed=false")
    assert pending["pendingCount"] == 1 and pending["closedCount"] == 0
    assert get(mod, "/reports?closed=true")["items"] == []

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
    assert get(mod, "/reports?closed=false")["items"] == []
    closed = get(mod, "/reports?closed=true")
    assert closed["closedCount"] == 1 and closed["pendingCount"] == 0
    assert closed["items"][0]["report"]["decision"]["decisionId"] == decision["decisionId"]
    assert get(owner, case) == dict(report, status="closed", resolution="回复已隐藏")
    assert get(owner, url)["items"] == []
    for client in (reader, owner):
        assert sum(x["kind"] == "closed" for x in get(client, "/inbox")["items"]) == 1
    assert "objectKey" not in get(reader, "/inbox")["items"][0]
    assert get(owner, "/inbox")["items"][0]["objectKey"] == "report/" + report["reportId"]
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


def test_report_counts_ignore_cursor_and_respect_moderator_boards(actors, db):
    owner, reader, mod, other = actors
    pid = question(owner)
    for body in ("第一条", "第二条"):
        comment = send(reader, f"/posts/{pid}/comments", dict(body=body), code=201)
        send(owner, "/reports", dict(commentId=comment["commentId"], category="广告", description=body), code=201)
    first = get(mod, "/reports?closed=false&limit=1")
    second = get(mod, "/reports?closed=false&limit=1&cursor=" + first["nextCursor"])
    assert first["pendingCount"] == second["pendingCount"] == 2
    assert first["items"][0]["report"] != second["items"][0]["report"]
    with db.begin():
        db.execute(text("UPDATE board_grants SET board_id=2 WHERE member_id=4"))
    assert get(other, "/reports?closed=false") == dict(items=[], pendingCount=0, closedCount=0)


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
    restored = next(i for i in get(owner, "/inbox")["items"] if i["kind"] == "restore")
    assert "postTitle" not in restored and "postId" not in restored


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
    page = get(reader, "/inbox?unreadOnly=true&limit=2")
    assert page["total"] == 19 and len(page["items"]) == 2
    rest = get(reader, "/inbox?unreadOnly=true&cursor=" + page["nextCursor"])
    assert len(rest["items"]) == 17
    assert all(not item["read"] for item in page["items"] + rest["items"])
    adopted = next(i for i in inbox["items"] if i["kind"] == "adoption")
    assert adopted["postId"] and adopted["postTitle"]
    assert send(reader, "/inbox/actions", dict(action="read_all"))["unread"] == 0
    assert get(reader, "/inbox?unreadOnly=true")["items"] == []
    send(reader, "/inbox/actions", dict(eventKey=event, action="archive"))
    assert [
        item["eventKey"] for item in get(reader, "/inbox?archived=true")["items"]
    ] == [event]
    send(reader, "/inbox/actions", dict(eventKey=event, action="unarchive"))
    assert get(reader, "/inbox")["unread"] == 0
    first = get(reader, "/inbox?limit=5")
    second = get(reader, "/inbox?limit=5&cursor=" + first["nextCursor"])
    assert len({i["eventKey"] for i in first["items"] + second["items"]}) == 10


def test_inbox_resolves_full_bigint_range_without_linking_missing_adoptions(actors, db):
    from backend.app.delivery import deliver

    owner, reader, _, _ = actors
    with db.begin():
        db.exec_driver_sql("ALTER TABLE posts ALTER COLUMN id RESTART WITH 1000000000000000001")
    pid = question(owner)
    send(reader, f"/posts/{pid}/comments", {"body": "回复"}, code=201)
    with db.begin():
        deliver(db, "adoption", 99, pid, [1])
        deliver(db, "reply", 100, "post/9223372036854775808", [1])
    page = get(owner, "/inbox")
    assert page["total"] == page["unread"] == 3
    assert [row["postId"] for row in page["items"] if "postId" in row] == [pid]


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
    assert first["items"][0]["postId"] == str(pid)
    assert first["unread"] == len(first["items"]) == 1
    send(owner, "/inbox/actions", dict(action="read", eventKey=f"reply/{event}"))
    replay()
    final = get(owner, "/inbox")
    assert final["unread"] == 0
    assert final["items"] == [dict(first["items"][0], read=True)]


def test_external_post_uses_only_the_reported_public_revision(actors, db):
    owner, reader, mod, _ = actors
    with db.begin():
        db.execute(text("""
            INSERT INTO sources(feed_url,name,protocol,domain,interval_minutes)
            VALUES ('internal','周刊','atom','example.org',5);
            INSERT INTO resources(source_id) VALUES (1);
            INSERT INTO resource_versions(resource_id,revision,fingerprint,title,summary)
            VALUES (1,1,'a','原文','公开摘要'), (1,2,'b','原文','待审摘要');
            INSERT INTO resource_addresses(normalized_url,resource_id,address_role)
            VALUES ('https://example.org/a',1,'primary');
            INSERT INTO posts(board_id,kind,title,body_markdown,publication_state,
                              published_at,resource_id,public_revision)
            VALUES (1,'external','外链','草稿笔记','public',now(),1,1);
        """))
    assert get(reader, "/posts/1")["bodyMarkdown"] == "公开摘要"
    url = "/posts/1/comments"
    body = dict(body="站内评论")
    comment = send(reader, url, body, "comment", 201)
    assert send(reader, url, body, "comment", 201) == comment
    assert get(reader, url)["items"] == [comment]
    with db.begin():
        assert db.scalar(text("SELECT count(*) FROM notification_events")) == 0
    send(owner, url, dict(body="追问", parentId=comment["commentId"]), code=201)
    assert get(reader, "/inbox")["items"][0]["kind"] == "reply"
    send(reader, "/reports", dict(postId="1", category="其他", description="内容"), code=201)
    with db.begin():
        db.execute(text("UPDATE posts SET public_revision=2 WHERE id=1"))
    assert get(mod, "/reports")["items"][0]["evidence"] == "外链\n公开摘要"


def test_reciprocal_comments_commit_with_notifications(actors, monkeypatch):
    from backend.app.community import discussion

    owner, reader, _, _ = actors
    first, second = question(owner), question(reader)
    ready = Barrier(2, timeout=10)
    lock = discussion.lock_post

    def synchronized_lock(*args, **kwargs):
        row = lock(*args, **kwargs)
        ready.wait()  # Both writers hold their own member and a different post.
        return row

    monkeypatch.setattr(discussion, "lock_post", synchronized_lock)
    with ThreadPoolExecutor(2) as pool:
        jobs = [
            pool.submit(send, client, f"/posts/{pid}/comments", dict(body="回复"), code=201)
            for client, pid in ((owner, second), (reader, first))
        ]
        replies = [job.result(timeout=15) for job in jobs]
    for recipient, reply in zip((reader, owner), replies):
        inbox = get(recipient, "/inbox")
        assert inbox["unread"] == 1
        assert inbox["items"][0]["eventKey"] == "reply/" + reply["commentId"]


@pytest.mark.parametrize("comment", [True, False])
def test_independent_reports_share_one_hide_until_restored(actors, db, comment):
    owner, reader, mod, other = actors
    pid = question(owner)
    url = f"/posts/{pid}/comments"
    if comment:
        cid = send(owner, url, dict(body="广告"), code=201)["commentId"]
        target, action = dict(commentId=cid), "hide_comment"
    else:
        target, action = dict(postId=pid), "hide_post"
    decisions = []
    reporters = (reader, other)
    data = dict(target, category="广告", description="推广")
    cases = []
    for reporter in reporters:
        case = send(reporter, "/reports", data, "file", 201)
        assert send(reporter, "/reports", data, "file", 201) == case
        cases.append("/reports/" + case["reportId"])
        inbox = get(reporter, "/inbox")
        assert inbox["unread"] == len(inbox["items"]) == 1
        assert inbox["items"][0]["eventKey"] == "accepted/" + case["reportId"]
        assert "已受理" in inbox["items"][0]["message"]
    body = dict(action=action, reason="确认推广")
    for case, reporter in zip(cases, reporters):
        path = case + "/closure"
        decision = send(mod, path, body, "close")
        assert send(mod, path, body, "close") == decision
        decisions.append(decision["decisionId"])
        assert get(reporter, case)["status"] == "closed"
        assert [i["kind"] for i in get(reporter, "/inbox")["items"]] == [
            "closed", "accepted"
        ]
    assert get(owner, "/inbox")["unread"] == 2
    with db.begin():
        assert db.scalar(text("SELECT post_version FROM posts")) == (1 if comment else 2)
        audit = db.scalar(text("SELECT after_data FROM audit_logs ORDER BY id DESC LIMIT 1"))
        assert audit["effectiveDecisionId"] == decisions[0]
    direct = "/moderation-decisions"
    send(mod, direct, dict(target, **body), code=409)
    # Either decision in this hide period is valid, but neither survives a restore.
    paths = [f"{direct}/{d}/restoration" for d in decisions]
    send(mod, paths[0 if comment else 1], dict(reason="复核"))
    assert get(reader, f"/posts/{pid}")["summary"]["id"] == pid
    if comment:
        assert get(reader, url)["items"][0]["commentId"] == cid
    send(mod, direct, dict(target, **body))
    for path in paths:
        send(mod, path, dict(reason="旧决定"), code=409)

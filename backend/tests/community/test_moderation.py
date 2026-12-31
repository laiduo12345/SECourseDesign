"""I2-K09. Real sessions, per-test PostgreSQL schemas and board grants."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

from backend.app import governance
from backend.app.featured_lists import publish_list
from backend.tests.drafts.helpers import write_headers

from .helpers import (
    assert_contract,
    assert_logout_while_waiting,
    check_response,
    question,
)
from .test_governance import API, get, send
from .test_governance import actors as actors  # noqa: PLC0414 - register the shared pytest fixture

DIRECT = "/moderation-decisions"
HANDLING = "/reports/{reportId}/handling"


@pytest.fixture
def staff(actors, db):
    with db.begin():
        db.execute(
            text("""
          INSERT INTO roles VALUES ('admin','管理员');
          INSERT INTO member_roles VALUES (4,'admin');
          UPDATE members SET registered_at=clock_timestamp()-interval '10 days'
        """)
        )
    return actors


def file_report(reader, post, **target):
    body = target or {"postId": post}
    report = send(
        reader,
        "/reports",
        {**body, "category": "广告", "description": "无关内容"},
        code=201,
    )
    return "/reports/" + report["reportId"]


def handle(actor, case, action, key=None, code=200):
    response = actor.put(
        API + case + "/handling",
        headers=write_headers(actor, key or action),
        json={"action": action},
    )
    if code == 200:
        assert response.headers["cache-control"] == "no-store"
    return check_response(response, HANDLING, code)


def close(actor, case, action="hide_post", *, key="close", code=200):
    return send(
        actor, case + "/closure", {"action": action, "reason": "经核对"}, key, code
    )


def direct(actor, post, action, code=200, *, key=None):
    return send(
        actor,
        DIRECT,
        {"postId": post, "action": action, "reason": "公开核对结果"},
        key,
        code,
    )


def restore(actor, decision, key="review", code=200):
    return send(
        actor,
        DIRECT + "/" + decision["decisionId"] + "/restoration",
        {"reason": "复查属实"},
        key,
        code,
    )


def test_handling_contract_and_csrf(staff, app):
    assert_contract(app, [HANDLING], ["ReportStep", "ReportResult"])
    owner, reader, mod, _ = staff
    case = file_report(reader, question(owner))
    response = mod.put(
        API + case + "/handling",
        headers={"Idempotency-Key": "click"},
        json={"action": "verify"},
    )
    check_response(response, HANDLING, 403)
    handle(mod, case, "invalid", code=422)
    assert get(reader, case)["status"] == "accepted"


def test_verify_escalate_and_handler_exclusivity(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    case = file_report(reader, post)
    handle(reader, case, "verify", code=403)
    handle(reader, case, "escalate", code=403)
    handle(mod, case, "take_over", code=403)
    handle(admin, case, "take_over", code=409)
    first = handle(mod, case, "verify")
    assert first == {"reportId": "1", "status": "verifying", "handlerId": "3"}
    assert get(admin, case) == get(mod, "/reports")["items"][0]["report"] == first
    assert get(reader, case) == {"reportId": "1", "status": "verifying"}
    close(admin, case, code=403)
    handle(mod, case, "verify", "new", 409)
    handle(mod, case, "escalate", "verify", 409)
    escalated = handle(mod, case, "escalate")
    assert escalated == {"reportId": "1", "status": "escalated"}
    assert handle(mod, case, "verify") == first and get(admin, case) == escalated
    close(mod, case, code=409)
    close(admin, case, code=409)
    taken = handle(admin, case, "take_over")
    assert taken["handlerId"] == "4"
    assert taken["takenOver"] is True
    assert get(admin, case) == taken
    handle(admin, case, "take_over", "new", 409)
    close(mod, case, code=403)
    handle(mod, case, "escalate", "again", 403)
    result = close(admin, case)
    assert close(admin, case) == result
    assert handle(admin, case, "take_over") == taken
    handle(admin, case, "verify", "after", 409)
    assert get(admin, case)["status"] == "closed"
    assert get(admin, case)["handlerId"] == "4"
    assert "handlerId" not in get(reader, case)
    entries = get(admin, "/audit?targetKey=report/1")["items"]
    assert [
        (e["action"], e["operatorId"], e["after"]["handlerId"]) for e in entries
    ] == [("take_over", "4", "4"), ("escalate", "3", None), ("verify", "3", "3")]
    assert (
        db.scalar(text("SELECT count(*) FROM moderation_decisions WHERE report_id=1"))
        == 1
    )


def test_out_of_scope_only_forwards_and_never_receives_evidence(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    reply = send(reader, f"/posts/{post}/comments", {"body": "证据片段"}, code=201)
    case = file_report(owner, post, commentId=reply["commentId"])
    with db.begin():
        db.execute(text("UPDATE board_grants SET board_id=2 WHERE member_id=3"))
    get(mod, case, 403)
    assert not get(mod, "/reports")["items"]
    handle(mod, case, "verify", code=403)
    close(mod, case, "hide_comment", code=403)
    for action in ("hide_post", "pin", "lock", "nominate"):
        direct(mod, post, action, 403)
    assert db.scalar(text("SELECT count(*) FROM audit_logs")) == 0
    assert handle(mod, case, "escalate") == {"reportId": "1", "status": "escalated"}
    get(mod, case, 403)
    handle(admin, case, "take_over")
    close(admin, case, "hide_comment")
    assert not get(owner, f"/posts/{post}/comments")["items"]
    assert get(reader, "/posts/" + post)["summary"]["id"] == post


def test_taken_over_case_still_requires_admin_at_closure(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    case = file_report(reader, post)
    handle(mod, case, "escalate")
    taken = handle(admin, case, "take_over")
    with db.begin():
        # The handler retains their moderator role and the grant for this board.
        db.execute(
            text("DELETE FROM member_roles WHERE member_id=4 AND role_code='admin'")
        )
        db.execute(text("INSERT INTO member_roles VALUES (1,'admin')"))

    close(admin, case, code=403)
    assert get(owner, case) == taken
    assert get(admin, "/reports")["items"][0]["report"]["takenOver"] is True
    assert get(reader, case) == {"reportId": "1", "status": "verifying"}
    assert get(reader, "/posts/" + post)["summary"]["id"] == post
    assert db.scalar(text("SELECT count(*) FROM moderation_decisions")) == 0

    handle(admin, case, "escalate")
    handle(owner, case, "take_over")
    close(owner, case)
    assert get(owner, case)["status"] == "closed"
    assert get(owner, case)["handlerId"] == "1"


def test_two_administrators_cannot_take_over_the_same_case(staff, db):
    owner, reader, mod, admin = staff
    case = file_report(reader, question(owner))
    handle(mod, case, "escalate")
    with db.begin():
        db.execute(text("INSERT INTO member_roles VALUES (1,'admin')"))
    gate = Barrier(2)

    def claim(actor):
        h = write_headers(actor, "claim")
        gate.wait(timeout=10)
        return actor.put(
            API + case + "/handling", headers=h, json={"action": "take_over"}
        )

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(claim, [owner, admin]))
    assert sorted(r.status_code for r in results) == [200, 409]
    winner, loser = (owner, admin) if results[0].status_code == 200 else (admin, owner)
    close(loser, case, code=403)
    close(winner, case, "dismiss")
    assert (
        db.scalar(text("SELECT count(*) FROM audit_logs WHERE action='take_over'")) == 1
    )
    assert db.scalar(text("SELECT count(*) FROM moderation_decisions")) == 1


def test_queued_handling_rechecks_session(staff, app, db):
    owner, reader, mod, _ = staff
    case = file_report(reader, question(owner))
    assert_logout_while_waiting(
        app,
        mod,
        db,
        "PUT",
        API + case + "/handling",
        {"action": "verify"},
        lock_sql="SELECT id FROM reports FOR UPDATE",
    )
    assert get(reader, case)["status"] == "accepted"


def test_handler_loses_scope_after_transfer_and_must_escalate(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    case = file_report(reader, post)
    handle(mod, case, "verify")
    with db.begin():
        db.execute(
            text("UPDATE posts SET board_id=2 WHERE id=:post"), {"post": int(post)}
        )
    get(mod, case, 403)
    close(mod, case, code=403)
    handle(mod, case, "verify", code=403)
    handle(mod, case, "escalate")
    handle(admin, case, "take_over")
    close(admin, case, "lock")
    assert get(reader, "/posts/" + post)["summary"]["locked"]
    assert get(reader, case)["resolution"] == "帖子已锁定"


def test_competing_closures_have_one_effect_and_one_delivery_per_recipient(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    case = file_report(reader, post)
    gate = Barrier(2)

    def submit(actor, action):
        headers = write_headers(actor, "competing")
        gate.wait(timeout=10)
        return actor.post(
            API + case + "/closure",
            headers=headers,
            json={"action": action, "reason": "经核对"},
        )

    with ThreadPoolExecutor(2) as pool:
        jobs = [
            pool.submit(submit, mod, "hide_post"),
            pool.submit(submit, admin, "withdraw"),
        ]
        outcomes = [job.result(timeout=15) for job in jobs]
    assert sorted(r.status_code for r in outcomes) == [200, 409]
    winning = next(r.json() for r in outcomes if r.status_code == 200)
    action = winning["action"]
    actor = mod if action == "hide_post" else admin
    assert close(actor, case, action, key="competing") == winning
    assert db.execute(
        text("""
        SELECT publication_state,
            (SELECT count(*) FROM moderation_decisions WHERE report_id=1),
            (SELECT count(*) FROM audit_logs WHERE action IN ('withdraw','hide_post')),
            (SELECT count(*) FROM notification_events WHERE kind='closed'),
            (SELECT count(*) FROM inbox_items WHERE event_key='closed/1')
        FROM posts
    """)
    ).one() == ("hidden" if action == "hide_post" else "withdrawn", 1, 1, 1, 2)


def test_case_validates_target_and_admin_actions_before_mutation(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    case = file_report(reader, post)
    close(mod, case, "delete", code=403)
    close(mod, case, "withdraw", code=403)
    close(mod, case, "hide_comment", code=422)
    close(admin, case, "unpin", code=409)
    assert get(reader, case)["status"] == "accepted"
    assert db.scalar(text("SELECT count(*) FROM moderation_decisions")) == 0
    direct(mod, post, "pin")
    close(mod, case, "unpin")
    assert not get(reader, "/posts/" + post)["summary"]["pinned"]


def test_board_pagination_and_locking(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    latest = question(reader)
    for action in ("withdraw", "delete", "feature"):
        direct(mod, post, action, 403)
    direct(reader, post, "nominate", 403)
    direct(reader, post, "feature", 403)
    assert db.scalar(text("SELECT count(*) FROM audit_logs")) == 0
    first = direct(mod, post, "pin", key="pin")
    assert direct(mod, post, "pin", key="pin") == first
    direct(mod, post, "pin", 409)
    base = "/posts?entry=board&boardId=1&limit=1"
    page = get(reader, base)
    assert page["items"][0]["id"] == post and page["items"][0]["pinned"]
    second = reader.get(
        API + base,
        params={
            "entry": "board",
            "boardId": 1,
            "limit": 1,
            "cursor": page["nextCursor"],
        },
    )
    assert second.json()["items"][0]["id"] == latest
    assert get(reader, base + "&page=2")["items"][0]["id"] == latest
    assert get(reader, "/posts?entry=latest")["items"][0]["id"] == latest
    direct(mod, post, "unpin")
    assert get(reader, base)["items"][0]["id"] == latest
    comments = f"/posts/{post}/comments"
    parent = send(reader, comments, {"body": "原讨论"}, code=201)
    direct(mod, post, "lock")
    assert get(reader, "/posts/" + post)["summary"]["locked"]
    for path, body in [
        (comments, {"body": "new"}),
        (comments, {"body": "child", "parentId": parent["commentId"]}),
        (f"/posts/{post}/answers", {"body": "answer"}),
    ]:
        send(reader, path, body, code=403)
    assert len(get(reader, comments)["items"]) == 1
    direct(mod, post, "unlock")
    send(reader, comments, {"body": "继续"}, code=201)
    events = get(admin, "/audit?targetKey=post/" + post)["items"]
    assert [e["action"] for e in events] == ["unlock", "lock", "unpin", "pin"]
    assert events[0]["before"]["locked"] and not events[0]["after"]["locked"]


@pytest.mark.parametrize("action", ["hide_post", "withdraw"])
def test_effective_removal_replay_and_visibility(staff, db, action):
    owner, reader, mod, admin = staff
    post = question(owner)
    tool = admin if action == "withdraw" else mod
    direct(mod, post, "pin")
    direct(mod, post, "nominate")
    assert get(reader, "/posts/" + post)["summary"]["quality"] == "candidate"
    approval = direct(admin, post, "feature", key="feature")
    assert direct(admin, post, "feature", key="feature") == approval
    with db.begin():
        db.execute(text("INSERT INTO follow_authors VALUES (2,1)"))
        publish_list(db, "before-hide")
    paths = [
        "entry=latest",
        "entry=board&boardId=1",
        "q=Body",
        "entry=questions",
        "entry=featured",
        "entry=following",
        "authorId=1",
    ]

    def visible(expected):
        for query in paths:
            page = get(reader, "/posts?page=1&" + query)
            assert page["total"] == len(page["items"]) == int(expected), query
        message = next(
            x for x in get(owner, "/inbox")["items"] if x["kind"] == "featured"
        )
        assert ("postId" in message) == ("postTitle" in message) == expected

    visible(True)
    first = direct(tool, post, action, key="H1")
    visible(False)
    for path in ("", "/comments", "/answers"):
        get(reader, "/posts/" + post + path, 404)
    assert direct(tool, post, action, key="H1") == first
    if action == "withdraw":
        restore(mod, first, code=403)
    review = restore(tool, first, "R1")
    detail = get(reader, "/posts/" + post)["summary"]
    assert (
        detail["id"] == post and detail["quality"] == "normal" and not detail["pinned"]
    )
    assert (
        "featureReason" not in detail
        and not get(reader, "/posts?entry=featured")["items"]
    )
    assert direct(admin, post, "feature", key="feature") == approval
    assert get(reader, "/posts/" + post)["summary"]["quality"] == "normal"
    second = direct(tool, post, action, key="H2")
    assert restore(tool, first, "R1") == review
    restore(tool, first, "stale", 409)
    visible(False)
    restore(tool, second, "R2")
    assert get(reader, "/posts/" + post)["summary"]["quality"] == "normal"
    assert db.scalars(
        text(
            "SELECT prior_id FROM moderation_decisions WHERE kind='restore' ORDER BY id"
        )
    ).all() == [int(first["decisionId"]), int(second["decisionId"])]
    assert (
        db.scalar(
            text("SELECT count(*) FROM featured_decisions WHERE action='approve'")
        )
        == 1
    )
    assert (
        db.scalar(text("SELECT count(*) FROM notification_events WHERE kind='restore'"))
        == 2
    )


def test_admin_deletion_is_terminal_and_closes_candidate(staff, db):
    owner, reader, mod, admin = staff
    post = question(owner)
    direct(mod, post, "nominate")
    hidden = direct(mod, post, "hide_post")
    deletion = direct(admin, post, "delete")
    for prior in (hidden, deletion):
        restore(admin, prior, code=409)
    direct(mod, post, "pin", 409)
    get(reader, "/posts/" + post, 404)
    assert db.scalar(text("SELECT publication_state FROM posts")) == "deleted"
    assert not db.scalar(
        text("SELECT count(*) FROM featured_candidates WHERE closed_at IS NULL")
    )


def test_closure_rollback_and_archived_notifications(staff, db, monkeypatch):
    owner, reader, mod, admin = staff
    post = question(owner)
    direct(admin, post, "feature")
    direct(mod, post, "pin")
    case = file_report(reader, post)
    handle(admin, case, "verify")

    def snapshot():
        return db.execute(
            text("""
            SELECT publication_state,feature_state,pinned,post_version,
                (SELECT status FROM reports),(SELECT count(*) FROM moderation_decisions),
                (SELECT count(*) FROM audit_logs),(SELECT count(*) FROM request_receipts),
                (SELECT count(*) FROM notification_events),(SELECT count(*) FROM inbox_items)
            FROM posts
        """)
        ).one()

    before = snapshot()

    def fail(conn, kind, *_):
        assert kind == "closed"
        assert conn.scalar(text("SELECT publication_state FROM posts")) == "withdrawn"
        assert conn.scalar(text("SELECT status FROM reports")) == "closed"
        assert (
            conn.scalar(text("SELECT count(*) FROM audit_logs WHERE action='withdraw'"))
            == 1
        )
        raise RuntimeError("before notification")

    with monkeypatch.context() as patch:
        patch.setattr(governance, "deliver", fail)
        with pytest.raises(RuntimeError, match="before notification"):
            close(admin, case, "withdraw")
    assert snapshot() == before
    assert before[:3] == ("public", "featured", True)
    decision = close(admin, case, "withdraw")
    assert snapshot()[:3] == ("withdrawn", "normal", False)
    assert get(reader, case)["resolution"] == "帖子已下架"
    key = "closed/1"
    for actor in (reader, owner):
        item = next(i for i in get(actor, "/inbox")["items"] if i["eventKey"] == key)
        assert "已下架" in item["message"] and "postId" not in item
        assert ("objectKey" in item) == (actor == reader)
        send(actor, "/inbox/actions", {"action": "archive", "eventKey": key})
    saved = snapshot()
    inboxes = [get(a, "/inbox") for a in (reader, owner)]
    assert close(admin, case, "withdraw") == decision
    assert snapshot() == saved
    for actor, original in zip((reader, owner), inboxes, strict=True):
        assert get(actor, "/inbox") == original
        assert [i["eventKey"] for i in get(actor, "/inbox?archived=true")["items"]] == [
            key
        ]
    restore(admin, decision)
    assert get(reader, case)["status"] == "closed"
    assert get(reader, "/posts/" + post)["summary"]["quality"] == "normal"

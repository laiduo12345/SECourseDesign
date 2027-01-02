"""K08. Published lists, UC-11 preferences and UC-13 review on PostgreSQL 18."""

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from time import monotonic, sleep

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.app.featured_lists import main, publish_list
from backend.app.reading.models import VoteResult
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.contract import PREFIX
from backend.tests.curation.test_features import (
    VOTE,
    decide,
    nominate,
    queue,
    summary,
    write,
)
from backend.tests.drafts.helpers import write_headers

FILTER = "/me/filters/{postId}"


def test_vote_receipt_is_stable_across_database_time_zones():
    def receipt(timestamp):
        return VoteResult.model_validate(
            {"status": "effective", "acceptedAt": timestamp}
        ).model_dump(mode="json")

    assert receipt("2026-12-30T08:00:00+08:00") == receipt("2026-12-30T00:00:00Z")


def publish(db, clock, key="first", limit=None):
    with db.engine.begin() as conn:
        return publish_list(conn, key, now=clock.now(), limit=limit)


def slots(db, list_id):
    return db.execute(
        text("""
        SELECT post_id,slot FROM placements WHERE list_id=:list ORDER BY position
    """),
        {"list": list_id},
    ).all()


def posts(actor, entry="featured", status=200, **params):
    response = actor.get(PREFIX + "/posts", params={"entry": entry, **params})
    return check_response(response, "/posts", status)


def ids(page):
    return [int(p["id"]) for p in page["items"]]


def ignore(actor, post, key="hide", *, undo=False):
    url = PREFIX + FILTER.format(postId=post)
    method = actor.delete if undo else actor.put
    response = method(url, headers=write_headers(actor, key))
    assert response.headers["cache-control"] == "no-store"
    if undo:
        assert response.status_code == 204 and not response.content
    else:
        assert check_response(response, FILTER, 200) == {"accepted": True}


def approve(admin, post):
    nominate(admin, post)
    return decide(admin, post)


def wait_for_blocked(db):
    deadline = monotonic() + 8
    while not db.scalar(
        text("""SELECT EXISTS (
        SELECT FROM pg_locks WHERE NOT granted AND pg_backend_pid()=ANY(pg_blocking_pids(pid))
    )""")
    ):
        assert monotonic() < deadline
        sleep(0.01)


def test_cli_can_publish_and_replay_an_empty_list(
    monkeypatch, database_url, db, capsys
):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr(sys, "argv", ["featured_lists", "daily", "--limit", "1"])
    main()
    main()
    assert capsys.readouterr().out.splitlines() == ["featured list 1"] * 2
    assert db.execute(
        text("SELECT publish_key,is_first FROM featured_lists")
    ).all() == [("daily", True)]


def test_first_list_ranking_history_and_replay(member, client, db, clock):
    admin = member("admin")
    # #3 has three positives and was restored two hours ago, but approved two days ago.
    # #5 has no trustworthy approval. A fresh candidate alone is ineligible.
    approve(admin, 1)
    approve(admin, 2)
    decide(admin, 4)
    assert ids(posts(client)) == []
    first = publish(db, clock)
    assert slots(db, first) == [
        (1, "explore"),
        (3, "regular"),
        (4, "regular"),
        (2, "regular"),
    ]
    assert ids(posts(client, sort="rank")) == [1, 3, 4, 2]
    assert summary(client, 3)["featureReason"] == "步骤完整，实验可复现。"
    assert "featureReason" not in summary(client, 5)
    db.execute(
        text("UPDATE posts SET updated_at=updated_at+interval '1 hour' WHERE id=2")
    )
    db.commit()
    second = publish(db, clock, "second")
    assert slots(db, second) == [
        (3, "regular"),
        (1, "regular"),
        (2, "regular"),
        (4, "regular"),
    ]
    assert publish(db, clock, "first", 1) == first
    assert ids(posts(client)) == [3, 1, 2, 4]
    # Shanghai midnight, same UTC date. Both previous slot types count as seen.
    clock.advance(16 * 3600)
    third = publish(db, clock, "third")
    assert slots(db, third) == slots(db, second)
    assert db.execute(
        text("SELECT local_day,is_first FROM featured_lists ORDER BY id")
    ).all() == [
        (date(2026, 12, 30), True),
        (date(2026, 12, 30), False),
        (date(2026, 12, 31), True),
    ]
    assert db.scalar(text("SELECT count(*) FROM placements")) == 12


def test_rolling_window_excludes_old_and_restored_approval(member, db, clock):
    admin = member("admin")
    approve(admin, 2)
    clock.advance(86400)
    first = publish(db, clock, "day2")
    assert slots(db, first) == [(3, "regular"), (2, "regular")]


def test_concurrent_publish_and_failure_does_not_consume_first(member, db, clock):
    approve(member("admin"), 2)
    with db.begin():
        db.execute(
            text(
                "ALTER TABLE placements ADD CONSTRAINT inject CHECK (slot <> 'explore')"
            )
        )
    with pytest.raises(IntegrityError):
        publish(db, clock, "same", 1)
    with db.begin():
        assert not db.scalar(text("SELECT count(*) FROM featured_lists"))
        db.execute(text("ALTER TABLE placements DROP CONSTRAINT inject"))
    gate = Barrier(3)

    def submit(key):
        gate.wait(timeout=8)
        return publish(db, clock, key, 1)

    with ThreadPoolExecutor(3) as pool:
        a, b, c = pool.map(submit, ["same", "second", "same"])
    assert a == c != b
    assert db.execute(
        text("""
        SELECT l.is_first,p.post_id,p.slot FROM featured_lists l JOIN placements p ON l.id=p.list_id
        ORDER BY l.id
    """)
    ).all() == [(True, 2, "explore"), (False, 3, "regular")]


def test_reselect_explorer_when_first_choice_disappears_during_lock_wait(
    member, db, clock
):
    admin = member("admin")
    approve(admin, 1)
    approve(admin, 2)
    with ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text("SELECT id FROM posts WHERE id=1 FOR UPDATE"))
            job = pool.submit(publish, db, clock, "race", 1)
            wait_for_blocked(db)
            db.execute(
                text(
                    "UPDATE posts SET publication_state='hidden',feature_state='normal' WHERE id=1"
                )
            )
        published = job.result(timeout=10)
    assert slots(db, published) == [(2, "explore")]


def test_filter_contract_visibility_and_replay(app, client, member, db, clock):
    assert_contract(app, [FILTER], ["Ack"])
    a, b, admin = member("reader1"), member("reader2"), member("admin")
    url = PREFIX + FILTER.format(postId=1)
    check_response(client.put(url, headers=write_headers(client)), FILTER, 401)
    check_response(a.put(url, headers={"Idempotency-Key": "wrong"}), FILTER, 403)
    check_response(
        a.put(PREFIX + "/me/filters/999", headers=write_headers(a)), FILTER, 404
    )
    write(member("reader3"), VOTE, 1, "third", direction="positive")
    decide(admin, 1)
    publish(db, clock)
    with db.begin():
        db.execute(text("INSERT INTO follow_authors VALUES (3,9),(4,9)"))
    page = posts(a, page=1, limit=1)
    assert ids(page) == [1] and page["total"] == 2
    posts(b, limit=1, cursor=page["nextCursor"], status=422)
    ignore(a, 1)
    ignore(a, 1)
    ignore(a, 1, "also")
    assert db.scalar(text("SELECT count(*) FROM personal_filters")) == 1
    last = posts(a, page=2, limit=1)
    assert ids(last) == [3] and last["total"] == 1
    assert ids(posts(a, "following")) == [3]
    assert set(ids(posts(b, "following"))) == {1, 3}
    assert ids(posts(b, page=1)) == ids(posts(client)) == [1, 3]
    assert ids(posts(a, "latest", q="窗口外两票")) == [1]
    assert summary(a, 1)["myFilter"] and not summary(b, 1)["myFilter"]
    assert summary(a, 1)["positiveVotes"] == summary(b, 1)["positiveVotes"] == 3
    ignore(a, 1, "undo", undo=True)
    ignore(a, 1)  # replay of the earlier PUT cannot undo the DELETE
    assert ids(posts(a, page=1)) == [1, 3]
    ignore(a, 1, "new")
    ignore(a, 1, "undo", undo=True)
    assert ids(posts(a)) == [3]
    publish(db, clock, "next")
    posts(a, limit=1, cursor=page["nextCursor"], status=422)


def test_ignore_candidate_before_approval(member, client, db, clock):
    a, b, admin = member("reader1"), member("reader2"), member("admin")
    assert (
        write(member("limited"), VOTE, 1, "mine", direction="positive")["status"]
        == "personal"
    )
    assert summary(a, 1)["positiveVotes"] == 2
    voter = member("reader3")
    third = write(voter, VOTE, 1, "third", direction="positive")
    assert write(voter, VOTE, 1, "third", direction="positive") == third
    assert summary(b, 1)["quality"] == "candidate"
    ignore(a, 1)
    assert 1 not in ids(posts(b))
    decide(admin, 1)
    publish(db, clock)
    assert ids(posts(a)) == [3] and ids(posts(b)) == ids(posts(client)) == [1, 3]
    assert summary(a, 1)["positiveVotes"] == 3


def test_legacy_placements_keep_old_approvals_but_not_new_ones(member, db, clock):
    admin = member("admin")
    with db.begin():
        db.execute(
            text("""INSERT INTO featured_lists(publish_key,local_day,is_first,published_at)
                    VALUES ('legacy', :day, true, :now)"""),
            {"day": clock.now().date(), "now": clock.now()},
        )
        db.execute(
            text("""INSERT INTO placements(list_id,position,post_id,slot)
                           VALUES (1,1,3,'regular'), (1,2,5,'regular')""")
        )
    # Post 3 has a traceable earlier approval. Post 5 lacks old decision logs.
    assert ids(posts(admin)) == [3, 5]
    db.execute(
        text("""INSERT INTO featured_decisions(post_id,operator_id,action,reason,decided_at)
                VALUES (5,1,'approve','reapproved',:now)"""),
        {"now": clock.now()},
    )
    db.commit()
    assert ids(posts(admin)) == [3]


@pytest.mark.parametrize("elapsed", [0, 60])
def test_new_approval_does_not_reuse_pre_moderation_placement(
    member, db, clock, elapsed
):
    admin = member("admin")
    original = publish(db, clock)
    hidden = write(
        admin,
        "/moderation-decisions",
        3,
        "hide",
        postId="3",
        action="hide_post",
        reason="版务",
    )
    response = admin.post(
        PREFIX + "/moderation-decisions/" + hidden["decisionId"] + "/restoration",
        headers=write_headers(admin, "restore"),
        json={"reason": "误判"},
    )
    assert response.status_code == 200
    clock.advance(elapsed)
    approved = approve(admin, 3)
    assert slots(db, original) == [(3, "regular")]
    assert posts(admin, page=1) == {"items": [], "total": 0}
    publish(db, clock, "new-approval")
    assert ids(posts(admin)) == [3]
    assert db.scalars(
        text("SELECT approval_id FROM placements WHERE post_id=3 ORDER BY list_id")
    ).all() == [1, int(approved["decisionId"])]


def low(actor, post=3, key="negative"):
    return write(actor, VOTE, post, key, direction="negative")


def downrank(member, post=3):
    for name in ("moderator", "boundary", "admin"):
        assert low(member(name), post)["status"] == "effective"


@pytest.mark.parametrize(
    "action,state",
    [
        ("restore_featured", "featured"),
        ("restore_normal", "normal"),
        ("maintain_downrank", "downranked"),
    ],
)
def test_downrank_review_and_read_visibility(member, client, db, clock, action, state):
    admin, reader = member("admin"), member("reader3")
    listing = publish(db, clock)
    with db.begin():
        db.execute(
            text("INSERT INTO comments(post_id,author_id,body) VALUES (3,4,'讨论保留')")
        )
    assert slots(db, listing) == [(3, "regular")]
    assert low(member("limited"))["status"] == "personal"
    low(member("moderator"))
    low(member("boundary"))
    before = summary(client, 3)
    assert (before["positiveVotes"], before["negativeVotes"]) == (3, 2)
    assert ids(posts(client)) == [3]
    ignore(reader, 3)
    third = low(admin)
    assert low(admin) == low(admin, key="again") == third
    ignore(reader, 3, "undo", undo=True)
    for viewer in (client, reader):
        assert posts(viewer, page=1) == {"items": [], "total": 0}
        assert 3 in ids(posts(viewer, "latest"))
        assert summary(viewer, 3)["quality"] == "downranked"
    assert "讨论保留" in client.get(PREFIX + "/posts/3/comments").text
    (check,) = queue(admin, state="downranked")["items"]
    assert check["positiveVotes"] == check["negativeVotes"] == 3
    history = check["decisionHistory"]
    assert [d["action"] for d in history] == [
        "downrank",
        "restore_featured",
        "downrank",
        "approve",
    ]
    assert db.execute(
        text("""
        SELECT approval_id,operator_id FROM featured_decisions
        WHERE id=:id
    """),
        {"id": history[0]["decisionId"]},
    ).one() == (1, None)
    assert (
        db.scalar(text("SELECT count(*) FROM audit_logs WHERE action='downrank'")) == 1
    )
    decide(reader, 3, action, status=403)
    decide(admin, 3, action, status=422, reason=" ")
    result = decide(admin, 3, action, reason="复核内部备注")
    assert result["featureState"] == state
    assert decide(admin, 3, action, reason="复核内部备注") == result
    decide(admin, 3, action, key="another", status=409)
    assert not queue(admin, state="downranked")["items"]
    assert db.execute(
        text("""
        SELECT action,operator_id,approval_id,reason FROM featured_decisions WHERE id=:id
    """),
        {"id": result["decisionId"]},
    ).one() == (action, 1, 1 if state == "featured" else None, "复核内部备注")
    assert db.scalar(text("SELECT count(*) FROM notification_events")) == 0
    assert slots(db, listing) == [(3, "regular")]
    assert ids(posts(client)) == ([3] if state == "featured" else [])
    detail = summary(client, 3)
    assert detail["quality"] == state and "复核内部备注" not in str(detail)
    if state == "featured":
        assert detail["featureReason"] == before["featureReason"]
        assert low(member("trusted"), key="fourth")["status"] == "effective"
        assert summary(client, 3)["quality"] == "featured"
        assert slots(db, publish(db, clock, "second")) == [(3, "regular")]
    else:
        assert "featureReason" not in detail
    assert "讨论保留" in client.get(PREFIX + "/posts/3/comments").text


def test_no_old_approval_after_hide_and_moderation_restore(member, db, clock):
    admin = member("admin")
    publish(db, clock)
    downrank(member)
    result = decide(admin, 3, "restore_featured", key="first")
    hidden = write(
        admin,
        "/moderation-decisions",
        3,
        "hide",
        postId="3",
        action="hide_post",
        reason="版务",
    )
    decide(admin, 3, "restore_featured", key="first", status=404)
    assert ids(posts(admin)) == []
    response = admin.post(
        PREFIX + "/moderation-decisions/" + hidden["decisionId"] + "/restoration",
        headers=write_headers(admin, "restore"),
        json={"reason": "误判"},
    )
    assert response.status_code == 200
    assert decide(admin, 3, "restore_featured", key="first") == result
    assert summary(admin, 3)["quality"] == "normal"
    assert ids(posts(admin)) == []
    # Re-cross the threshold on the now-normal article. The old approval is spent.
    write(admin, VOTE, 3, "withdraw", direction="withdraw")
    low(admin, key="third-again")
    decide(admin, 3, "restore_featured", key="stale", status=409)
    assert summary(admin, 3)["quality"] == "downranked"
    assert (
        db.scalar(
            text("SELECT approval_id FROM featured_decisions ORDER BY id DESC LIMIT 1")
        )
        is None
    )
    assert decide(admin, 3, "restore_normal")["featureState"] == "normal"


def test_hidden_while_restore_waits(member, db, clock):
    admin = member("admin")
    publish(db, clock)
    downrank(member)
    with ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text("SELECT id FROM posts WHERE id=3 FOR UPDATE"))
            future = pool.submit(decide, admin, 3, "restore_featured", status=404)
            wait_for_blocked(db)
            db.execute(
                text(
                    "UPDATE posts SET publication_state='hidden',feature_state='normal' WHERE id=3"
                )
            )
        future.result(timeout=8)
    assert (
        db.scalar(
            text("SELECT action FROM featured_decisions ORDER BY id DESC LIMIT 1")
        )
        == "downrank"
    )
    assert ids(posts(admin)) == [] and not queue(admin, state="downranked")["items"]


def test_downrank_and_vote_roll_back_together(member, db):
    low(member("moderator"))
    low(member("boundary"))
    admin = member("admin")
    with db.begin():
        db.execute(
            text(
                "ALTER TABLE audit_logs ADD CONSTRAINT fail_audit CHECK (action<>'downrank')"
            )
        )
    response = admin.put(
        PREFIX + VOTE.format(postId=3),
        headers=write_headers(admin, "negative"),
        json={"direction": "negative"},
    )
    assert response.status_code == 503 and response.json()["code"] == "UNAVAILABLE"
    with db.begin():
        assert (
            db.scalar(text("SELECT count(*) FROM featured_decisions WHERE post_id=3"))
            == 3
        )
        assert (
            db.scalar(
                text(
                    "SELECT count(*) FROM request_receipts WHERE member_id=1 AND operation='vote'"
                )
            )
            == 0
        )
        db.execute(text("ALTER TABLE audit_logs DROP CONSTRAINT fail_audit"))
    assert summary(admin, 3)["negativeVotes"] == 2
    assert summary(admin, 3)["quality"] == "featured"
    low(admin)
    assert summary(admin, 3)["quality"] == "downranked"


def test_competing_admins_consume_review_only_once(member, db):
    downrank(member)
    with db.begin():
        db.execute(text("INSERT INTO member_roles VALUES (3,'admin')"))
    admins = [member("admin"), member("reader1")]
    barrier = Barrier(2)

    def submit(i):
        actor = admins[i]
        headers = write_headers(actor, "review")
        barrier.wait(timeout=8)
        return actor.post(
            PREFIX + "/posts/3/feature-decisions",
            headers=headers,
            json={
                "action": ["maintain_downrank", "restore_featured"][i],
                "reason": "核对",
            },
        )

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(submit, range(2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert not queue(admins[0], state="downranked")["items"]
    assert (
        db.scalar(text("SELECT count(*) FROM featured_decisions WHERE post_id=3")) == 5
    )
    assert (
        db.scalar(
            text("""SELECT count(*) FROM audit_logs
                           WHERE target_kind='post' AND target_key='3'
                             AND action IN ('maintain_downrank','restore_featured')""")
        )
        == 1
    )

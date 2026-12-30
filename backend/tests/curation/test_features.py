"""UC-12 via authenticated HTTP and the I2 clock, using independent DB sessions."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from time import monotonic, sleep

import pytest
from sqlalchemy import text

from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.contract import PREFIX, SPEC, shape
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import SESSION, headers

QUEUE = "/feature-candidates"
NOMINATE = "/posts/{postId}/nominations"
DECIDE = "/posts/{postId}/feature-decisions"
VOTE = "/posts/{postId}/vote"


def write(actor, route, post, key, status=200, **data):
    method = actor.put if route == VOTE else actor.post
    response = method(
        PREFIX + route.format(postId=post), headers=write_headers(actor, key), json=data
    )
    if status == 200:
        assert response.headers["cache-control"] == "no-store"
    return check_response(response, route, status)


def nominate(actor, post, key="nominate", status=200, reason="复现了文中步骤"):
    return write(actor, NOMINATE, post, key, status, reason=reason)


def decide(
    actor, post, action="approve", key="decide", status=200, reason="实测可复现"
):
    return write(actor, DECIDE, post, key, status, action=action, reason=reason)


def queue(actor, status=200, **params):
    response = actor.get(PREFIX + QUEUE, params=params)
    if status == 200:
        assert response.headers["cache-control"] == "no-store"
    return check_response(response, QUEUE, status)


def summary(actor, post):
    return actor.get(f"{PREFIX}/posts/{post}").json()["summary"]


def inbox(actor, **params):
    return check_response(actor.get(PREFIX + "/inbox", params=params), "/inbox", 200)


def test_contract_permissions_and_validation(app, client, member, db):
    assert_contract(
        app,
        [NOMINATE, QUEUE, DECIDE],
        [
            "Restore",
            "NominationResult",
            "FeatureDecision",
            "FeatureResult",
            "DecisionResult",
        ],
    )
    schemas = app.openapi()["components"]["schemas"]
    page = deepcopy(schemas["FeatureQueuePage"])
    page["properties"]["items"]["items"] = schemas["QueueItem"]
    assert shape(page) == shape(SPEC["components"]["schemas"]["FeatureQueuePage"])
    queue(client, 401)
    for path in (NOMINATE, DECIDE):
        data = {"reason": "核验通过"}
        if path == DECIDE:
            data["action"] = "approve"
        write(client, path, 4, "guest", 401, **data)
    admin = member("admin")
    for actor in ("reader1", "trusted", "moderator"):
        other = member(actor)
        queue(other, 403)
        decide(other, 4, status=403)
    for path in (NOMINATE, DECIDE):
        data = {"reason": "核验通过"}
        if path == DECIDE:
            data["action"] = "approve"
        url = PREFIX + path.format(postId=4)
        check_response(admin.post(url, headers=headers(admin), json=data), path, 422)
        check_response(
            admin.post(url, headers={"Idempotency-Key": "k"}, json=data), path, 403
        )
        write(admin, path, 4, "spoof", 422, memberId="1", **data)
        for invalid in (" ", "\x00"):
            write(admin, path, 4, "blank", 422, **{**data, "reason": invalid})
        write(admin, path, 999, "missing", 404, **data)
    queue(admin, 422, state="featured")
    queue(admin, 422, cursor="invalid")
    queue(admin, 422, limit=101)
    decide(admin, 2, status=409)  # Admin selection must first create a candidate.
    decide(admin, 4, action="restore_featured", status=409)
    assert not db.scalar(text("SELECT count(*) FROM request_receipts"))
    assert db.scalar(text("SELECT count(*) FROM featured_candidates")) == 2


def test_nomination_rights_queue_and_stable_replays(member, db):
    for name in ("rookie", "limited", "muted", "banned", "reader1", "boundary"):
        nominate(member(name), 2, status=403)
    admin, mod, trusted = member("admin"), member("moderator"), member("trusted")
    nominate(mod, 2, status=403)
    first = nominate(mod, 1)
    assert nominate(mod, 1) == nominate(mod, 1, "retry") == first
    assert (
        nominate(mod, 1, reason="不同理由", status=409)["code"]
        == "IDEMPOTENCY_CONFLICT"
    )
    assert nominate(trusted, 1, reason="有现场依据") == first
    second = nominate(trusted, 2)
    assert nominate(admin, 2, reason="遴选意见") == second != first
    nominate(admin, 3, status=409)
    nominate(admin, 6)
    page = queue(admin, state="candidate", limit=2)
    assert [i["post"]["id"] for i in page["items"]] == ["1", "2"]
    item, other = page["items"]
    assert (item["positiveVotes"], item["negativeVotes"]) == (2, 0)
    assert "授权版主" in item["basis"] and "有现场依据" in item["basis"]
    assert "高信誉成员" in other["basis"] and "遴选意见" in other["basis"]
    assert item["decisionHistory"] == []
    next_page = queue(admin, state="candidate", limit=2, cursor=page["nextCursor"])
    assert [i["post"]["id"] for i in next_page["items"]] == ["4", "6"]
    assert "管理员遴选" in next_page["items"][-1]["basis"]
    assert "nextCursor" not in next_page
    queue(admin, 422, state="downranked", cursor=page["nextCursor"])
    assert queue(admin, state="downranked") == {"items": []}
    assert db.execute(
        text("""
        SELECT count(*), count(DISTINCT post_id) FROM featured_candidates
        WHERE closed_at IS NULL
    """)
    ).one() == (4, 4)
    assert db.scalar(text("SELECT count(*) FROM nominations")) == 6


def test_third_vote_retries_approve_inbox_and_visibility(member, client, db, clock):
    admin, voter, owner = member("admin"), member("reader3"), member("trusted")
    write(member("limited"), VOTE, 1, "limited", direction="positive")
    assert summary(client, 1)["positiveVotes"] == 2
    vote = write(voter, VOTE, 1, "up", direction="positive")
    for key in ("up", "retry"):
        assert write(voter, VOTE, 1, key, direction="positive") == vote
    candidate = queue(admin)["items"][0]
    assert candidate["post"]["id"] == "1" and candidate["positiveVotes"] == 3
    assert candidate["post"]["quality"] == "candidate"
    assert client.get(PREFIX + "/posts?entry=featured").json()["items"] == []
    assert "featureReason" not in summary(client, 1)
    assert not inbox(owner)["items"]
    clock.advance(7)
    approved = decide(admin, 1)
    assert approved["featureState"] == "featured"
    assert summary(client, 1)["featureReason"] == "实测可复现"
    assert summary(client, 3)["featureReason"] == "步骤完整，实验可复现。"
    assert "featureReason" not in summary(client, 5)
    assert [i["post"]["id"] for i in queue(admin)["items"]] == ["4"]
    assert not inbox(voter)["items"]
    event = "featured/" + approved["decisionId"]
    notice = inbox(owner)
    assert notice["unread"] == notice["total"] == 1
    item = notice["items"][0]
    assert item["eventKey"] == event and item["kind"] == "featured"
    assert item["postId"] == "1" and item["postTitle"] == "窗口外两票"
    assert "入选" in item["message"]
    for action in ("read", "archive"):
        write(owner, "/inbox/actions", 1, action, eventKey=event, action=action)
    assert decide(admin, 1) == approved
    decide(admin, 1, action="return", status=409)
    decide(admin, 1, key="other", status=409)
    assert inbox(owner)["unread"] == 0
    archived = inbox(owner, archived=True)
    assert archived["total"] == 1 and archived["items"][0]["read"]
    assert db.execute(
        text("""
        SELECT c.closed_at, d.decided_at, d.operator_id, d.action, d.reason
        FROM featured_candidates c JOIN featured_decisions d ON d.candidate_id=c.id
        WHERE c.post_id=1
    """)
    ).one() == (clock.now(), clock.now(), 1, "approve", "实测可复现")
    assert (
        db.scalar(text("SELECT count(*) FROM featured_candidates WHERE post_id=1")) == 1
    )
    assert db.scalar(text("SELECT count(*) FROM notification_events")) == 1
    assert not db.scalar(text("SELECT count(*) FROM placements"))
    audit = db.execute(
        text("""
        SELECT * FROM audit_logs WHERE target_kind='post' AND target_key='1'
    """)
    ).one()
    assert audit.before_data["positiveVotes"] == 3
    assert (
        audit.before_data["featureState"] == "candidate"
        and audit.after_data == approved
    )
    assert audit.reason == "实测可复现" and audit.occurred_at == clock.now()
    write(
        admin,
        "/moderation-decisions",
        1,
        "hide",
        postId="1",
        action="hide_post",
        reason="核实",
    )
    hidden = inbox(owner, archived=True)["items"][0]
    assert "postId" not in hidden and "postTitle" not in hidden


def test_return_readable_history_and_new_round(member, client, db):
    admin, owner = member("admin"), member("reader2")
    original = nominate(admin, 4, reason="额外遴选意见")
    returned = decide(admin, 4, action="return", reason="内部退回理由")
    assert returned["featureState"] == "normal"
    assert summary(client, 4)["quality"] == "normal"
    assert "内部退回理由" not in client.get(PREFIX + "/posts").text
    assert not inbox(owner)["items"]
    assert queue(admin) == {"items": []}
    assert nominate(admin, 4, reason="额外遴选意见") == original
    assert queue(admin) == {"items": []}
    assert nominate(admin, 4, "fresh") != original
    assert decide(admin, 4, action="return", reason="内部退回理由") == returned
    new = queue(admin)["items"][0]
    assert "额外遴选意见" not in new["basis"]
    (prior,) = new["decisionHistory"]
    assert prior["decisionId"] == returned["decisionId"]
    assert prior["reason"] == "内部退回理由" and prior["action"] == "return"
    assert decide(admin, 4, key="new")["featureState"] == "featured"
    assert inbox(owner)["unread"] == 1
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE target_key='4' AND target_kind='post'"
            )
        )
        == 2
    )


def test_only_current_evidence_counts_and_low_votes_block_approval(member, db):
    admin, voter, trusted = member("admin"), member("reader3"), member("trusted")
    write(voter, VOTE, 1, "up", direction="positive")
    write(voter, VOTE, 1, "withdraw", direction="withdraw")
    assert summary(admin, 1)["quality"] == "normal"
    decide(admin, 1, status=409)
    write(voter, VOTE, 1, "up2", direction="positive")
    nominate(trusted, 1)
    write(voter, VOTE, 1, "switch", direction="negative")
    assert summary(admin, 1)["quality"] == "candidate"
    assert decide(admin, 1, key="valid")["featureState"] == "featured"
    # Once the nominator's single qualifying contribution loses its third vote,
    # the seeded nomination on post 4 is no longer sufficient evidence.
    write(voter, VOTE, 3, "down", direction="withdraw")
    decide(admin, 4, status=409)
    nominate(trusted, 4, status=403)
    nominate(admin, 4)
    for actor in (member("reader1"), member("reader2"), voter):
        write(actor, VOTE, 4, "negative", direction="negative")
    assert summary(admin, 4)["quality"] == "downranked"
    decide(admin, 4, key="decline", status=409)
    decide(admin, 4, action="return", status=409)
    assert decide(admin, 4, action="restore_normal")["featureState"] == "normal"
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM featured_decisions WHERE post_id=4 AND action='approve'"
            )
        )
        == 0
    )
    assert db.scalar(text("SELECT count(*) FROM inbox_items WHERE member_id=4")) == 0


def test_qualification_rechecked_at_168_hours_and_after_restriction(member, clock, db):
    admin, rookie = member("admin"), member("rookie")
    with db.begin():
        db.execute(text("UPDATE posts SET author_id=6 WHERE id=3"))
    nominate(rookie, 2, status=403)
    clock.advance(1)
    original = nominate(rookie, 2)
    with db.begin():
        db.execute(
            text("""
            INSERT INTO account_restrictions(member_id,operator_id,action,reason,starts_at,ends_at)
            VALUES (6,1,'throttle','test',:at,:at + interval '2 seconds')
        """),
            {"at": clock.now()},
        )
    nominate(rookie, 2, status=403)
    decide(admin, 2, status=409)
    clock.advance(2)
    assert nominate(rookie, 2) == original
    assert decide(admin, 2)["featureState"] == "featured"


def test_board_authority_and_hidden_then_restored_evidence(member, db):
    admin, mod = member("admin"), member("moderator")
    original = nominate(mod, 1)
    with db.begin():
        db.execute(text("DELETE FROM board_grants WHERE member_id=2"))
    nominate(mod, 1, status=403)
    decide(admin, 1, status=409)
    nominate(admin, 1)
    hidden = write(
        admin,
        "/moderation-decisions",
        1,
        "hide",
        postId="1",
        action="hide_post",
        reason="版务",
    )
    nominate(admin, 1, status=404)
    decide(admin, 1, status=404)
    assert [item["post"]["id"] for item in queue(admin)["items"]] == ["4"]
    response = admin.post(
        PREFIX + "/moderation-decisions/" + hidden["decisionId"] + "/restoration",
        json={"reason": "核实"},
        headers=write_headers(admin, "restore"),
    )
    assert response.status_code == 200
    assert summary(admin, 1)["quality"] == "normal"
    decide(admin, 1, status=409)
    assert nominate(admin, 1, "new") != original
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM featured_candidates WHERE post_id=1 AND closed_at IS NULL"
            )
        )
        == 1
    )
    assert not db.scalar(
        text("SELECT count(*) FROM featured_decisions WHERE post_id=1")
    )


def test_deleted_candidate_is_closed_and_external_without_owner_has_no_inbox(
    member, db
):
    admin, owner = member("admin"), member("reader2")
    response = owner.delete(
        PREFIX + "/posts/4", headers={**write_headers(owner), "X-Post-Version": "1"}
    )
    assert response.status_code == 204
    decide(admin, 4, status=404)
    assert not queue(admin)["items"]
    nominate(admin, 6)
    approved = decide(admin, 6)
    assert db.scalar(text("SELECT closed_at FROM featured_candidates WHERE post_id=4"))
    assert (
        db.scalar(text("SELECT event_key FROM notification_events"))
        == "featured/" + approved["decisionId"]
    )
    assert not db.scalar(text("SELECT count(*) FROM inbox_items"))


def test_concurrent_third_vote_nominations_and_administrators(member, db):
    with db.begin():
        db.execute(text("INSERT INTO member_roles VALUES (3,'admin')"))
    mod, trusted, voter = member("moderator"), member("trusted"), member("reader3")
    admins = [member("admin"), member("reader1")]
    start = Barrier(3)

    def submit(i):
        start.wait(timeout=10)
        if i == 2:
            return write(voter, VOTE, 1, "third", direction="positive")
        return nominate([mod, trusted][i], 1)

    with ThreadPoolExecutor(3) as pool:
        first, second, vote = pool.map(submit, range(3))
    assert first == second and vote["status"] == "effective"
    assert nominate(mod, 1, "new-key") == first
    assert queue(admins[0])["items"][0]["positiveVotes"] == 3
    race = Barrier(2)

    def approve(actor):
        auth = write_headers(actor, "concurrent")
        race.wait(timeout=10)
        return actor.post(
            PREFIX + DECIDE.format(postId=1),
            headers=auth,
            json={"action": "approve", "reason": "已核对"},
        )

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(approve, admins))
    assert sorted(r.status_code for r in responses) == [200, 409]
    winner = next(i for i, r in enumerate(responses) if r.status_code == 200)
    assert (
        decide(admins[winner], 1, key="concurrent", reason="已核对")
        == responses[winner].json()
    )
    assert db.execute(
        text("""
        SELECT (SELECT count(*) FROM featured_candidates WHERE post_id=1),
               (SELECT count(*) FROM nominations WHERE candidate_id=:id),
               (SELECT count(*) FROM featured_decisions WHERE post_id=1),
               (SELECT count(*) FROM audit_logs WHERE action='approve'),
               (SELECT count(*) FROM request_receipts WHERE operation='decideFeature'),
               (SELECT count(*) FROM notification_events),
               (SELECT count(*) FROM inbox_items WHERE member_id=9)
    """),
        {"id": int(first["candidateId"])},
    ).one() == (1, 2, 1, 1, 1, 1, 1)


@pytest.mark.parametrize("change", ["logout", "role", "nomination"])
def test_decision_rechecks_access_and_evidence_after_waiting_for_post(
    member, db, change
):
    actor = member("admin")
    auth = write_headers(actor, "queued")
    with ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text("SELECT id FROM posts WHERE id=4 FOR UPDATE"))
            pending = pool.submit(
                actor.post,
                PREFIX + DECIDE.format(postId=4),
                headers=auth,
                json={"action": "approve", "reason": "通过"},
            )
            deadline = monotonic() + 10
            while not db.scalar(
                text("""
                SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted
                     AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
            """)
            ):
                assert monotonic() < deadline, "decision did not reach the post lock"
                sleep(0.01)
            if change == "role":
                db.execute(
                    text(
                        "DELETE FROM member_roles WHERE member_id=1 AND role_code='admin'"
                    )
                )
            elif change == "nomination":
                db.execute(
                    text(
                        "UPDATE vote_submissions SET status='excluded' WHERE post_id=3 AND member_id=3"
                    )
                )
            else:
                assert actor.delete(SESSION, headers=headers(actor)).status_code == 204
        response = pending.result(timeout=10)
    check_response(
        response, DECIDE, {"logout": 401, "role": 403, "nomination": 409}[change]
    )
    assert db.scalar(text("SELECT feature_state FROM posts WHERE id=4")) == "candidate"
    assert not db.scalar(
        text("SELECT count(*) FROM featured_decisions WHERE post_id=4")
    )
    assert not db.scalar(
        text("SELECT count(*) FROM request_receipts WHERE operation='decideFeature'")
    )
    assert not db.scalar(text("SELECT count(*) FROM notification_events"))


def test_inbox_failure_rolls_back_entire_decision_then_replays_once(member, db):
    admin, owner = member("admin"), member("reader2")
    with db.begin():
        db.execute(
            text("""
            CREATE FUNCTION reject_delivery() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'injected'; END $$;
            CREATE TRIGGER fail_inbox AFTER INSERT ON inbox_items
            FOR EACH ROW EXECUTE FUNCTION reject_delivery()
        """)
        )
    failed = admin.post(
        PREFIX + DECIDE.format(postId=4),
        headers=write_headers(admin, "decide"),
        json={"action": "approve", "reason": "实测可复现"},
    )
    assert failed.status_code == 503 and "injected" not in failed.text
    with db.begin():
        assert db.execute(
            text("""
            SELECT p.feature_state, c.closed_at,
                (SELECT count(*) FROM featured_decisions WHERE post_id=4),
                (SELECT count(*) FROM audit_logs WHERE action='approve'),
                (SELECT count(*) FROM request_receipts WHERE operation='decideFeature'),
                (SELECT count(*) FROM notification_events),
                (SELECT count(*) FROM inbox_items)
            FROM posts p JOIN featured_candidates c ON p.id=c.post_id WHERE p.id=4
        """)
        ).one() == ("candidate", None, 0, 0, 0, 0, 0)
        db.execute(text("DROP TRIGGER fail_inbox ON inbox_items"))
    assert decide(admin, 4) == decide(admin, 4)
    assert inbox(owner)["unread"] == 1
    assert (
        db.scalar(text("SELECT count(*) FROM featured_decisions WHERE post_id=4")) == 1
    )

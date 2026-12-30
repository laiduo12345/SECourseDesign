"""Real HTTP requests against the isolated I2 PostgreSQL fixtures."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Barrier
from time import monotonic, sleep

import psycopg
import pytest
from sqlalchemy import text

from backend.app.curation import VoteHooks, VoteTotals, effective_totals
from backend.samples import i2
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.db.helpers import dsn
from backend.tests.drafts.helpers import write_headers
from backend.tests.identity.helpers import SESSION, client_for, headers, login

PASSWORD = "synthetic-example-only"
POSTS = "/api/v1/posts"
VOTE = "/posts/{postId}/vote"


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


def vote(client, direction, key, post=2, status=200):
    response = client.put(
        f"{POSTS}/{post}/vote",
        headers=write_headers(client, key),
        json={"direction": direction},
    )
    if status == 200:
        assert response.headers["cache-control"] == "no-store"
    return check_response(response, VOTE, status)


def read(client, post=2):
    response = client.get(f"{POSTS}/{post}")
    assert response.headers["cache-control"] == "no-store"
    return check_response(response, "/posts/{postId}", 200)


def counts(summary):
    return summary["positiveVotes"], summary["negativeVotes"]


def test_http_contract_and_i2_examples(app, member, client):
    assert_contract(app, [VOTE], ["Vote", "VoteResult"])
    examples = json.loads(
        (i2.ROOT.parents[3] / "api/examples/i2/votes.json").read_text("utf-8")
    )
    actors = {
        name: member(name) for name in {case["actor"] for case in examples.values()}
    }
    for name, case in examples.items():
        actor, expected = actors[case["actor"]], case["response"]
        post = case["params"]["postId"]
        if case["operationId"] == "vote":
            actual = vote(actor, case["body"]["direction"], name, post, case["status"])
            assert actual == expected
        else:
            actual = read(actor, post)
            assert actual["version"] == expected["version"]
            assert actual["summary"].items() >= expected["summary"].items()
            assert actual.get("myVote") == expected.get("myVote")
            assert "myVote" not in read(client, post)

    rookie = actors["rookie"]
    # Even a stale, correctly formed cookie may no longer retrieve a private choice.
    token = rookie.cookies["df_session"]
    assert rookie.delete(SESSION, headers=headers(rookie)).status_code == 204
    client.cookies.set("df_session", token)
    assert "myVote" not in read(client)


def test_idempotency_history_and_withdrawal(member, clock, db):
    reader = member("reader1")
    first = vote(reader, "positive", "a")
    clock.advance(31)
    assert vote(reader, "positive", "a") == vote(reader, "positive", "b") == first
    assert vote(reader, "negative", "a", status=409)["code"] == "IDEMPOTENCY_CONFLICT"
    assert counts(read(reader)["summary"]) == (1, 0)
    changed = vote(reader, "negative", "c")
    assert changed["submissionId"] != first["submissionId"]
    assert vote(reader, "positive", "b") == first
    assert read(reader)["myVote"] == changed
    page = reader.get(POSTS).json()["items"]
    assert counts(next(row for row in page if row["id"] == "2")) == (0, 1)
    assert all("myVote" not in row for row in page)
    clock.advance(1)
    assert vote(reader, "withdraw", "d") == {"status": "inactive"}
    assert vote(reader, "withdraw", "d") == {"status": "inactive"}
    assert vote(reader, "withdraw", "e") == {"status": "none"}
    assert vote(reader, "negative", "c") == changed
    detail = read(reader)
    assert "myVote" not in detail and counts(detail["summary"]) == (0, 0)
    history = db.execute(
        text("""
        SELECT status,accepted_at,ended_at FROM vote_submissions WHERE post_id=2 ORDER BY id
    """)
    ).all()
    assert len(history) == 2 and all(row.status == "inactive" for row in history)
    assert history[0].accepted_at == i2.EPOCH
    assert (
        history[0].ended_at
        == history[1].accepted_at
        < history[1].ended_at
        == clock.now()
    )
    assert (
        db.scalar(text("SELECT count(*) FROM request_receipts WHERE operation='vote'"))
        == 5
    )


def test_personal_boundary_and_contribution_snapshots(member, clock, db):
    rookie = member("rookie")
    personal = vote(rookie, "positive", "early")
    assert personal["status"] == "personal"
    assert vote(member("boundary"), "negative", "boundary")["status"] == "effective"
    assert vote(member("trusted"), "positive", "trusted")["status"] == "effective"
    assert counts(read(rookie)["summary"]) == (1, 1)
    clock.advance(1)
    assert vote(rookie, "positive", "same") == personal
    assert vote(rookie, "negative", "change")["status"] == "effective"
    assert counts(read(rookie)["summary"]) == (1, 2)
    assert db.execute(
        text("""
        SELECT member_id,eligibility,status FROM vote_submissions WHERE post_id=2 ORDER BY id
    """)
    ).all() == [
        (6, "personal", "inactive"),
        (7, "regular", "effective"),
        (9, "trusted", "effective"),
        (6, "regular", "effective"),
    ]


def test_flip_excludes_the_replaced_vote_from_author_trust(member, db):
    # reader1 owns post 2. Their own positive vote brings it to exactly three.
    author = member("reader1")
    for reader in ("reader2", "reader3"):
        vote(member(reader), "positive", "up")
    vote(author, "positive", "up")
    assert counts(read(author)["summary"]) == (3, 0)
    vote(author, "positive", "other", post=5)
    vote(author, "negative", "flip")
    assert counts(read(author)["summary"]) == (2, 1)
    assert db.execute(
        text("""
            SELECT post_id, eligibility, status FROM vote_submissions
            WHERE member_id=3 AND post_id IN (2, 5) ORDER BY id
        """)
    ).all() == [
        (2, "regular", "inactive"),
        (5, "trusted", "effective"),
        (2, "regular", "effective"),
    ]


def test_third_vote_and_reconciliation(app, member, clock, db):
    changes = []
    app.state.vote_hooks = VoteHooks(
        clock.now, lambda conn, post, totals: changes.append((post, totals))
    )
    limited, reader = member("limited"), member("reader3")
    assert vote(limited, "positive", "p", 1)["status"] == "personal"
    assert counts(read(limited, 1)["summary"]) == (2, 0)
    assert vote(limited, "withdraw", "w", 1)["status"] == "inactive"
    assert not changes
    first = vote(reader, "positive", "p", 1)
    assert (
        vote(reader, "positive", "p", 1)
        == vote(reader, "positive", "again", 1)
        == first
    )
    assert changes == [(1, VoteTotals(3, 0))]
    post = read(reader, 1)["summary"]
    assert counts(post) == (3, 0) and post["quality"] == "normal"
    assert not db.scalar(
        text("SELECT count(*) FROM featured_candidates WHERE post_id=1")
    )
    vote(reader, "negative", "n", 1)
    vote(reader, "withdraw", "w", 1)
    assert changes[1:] == [(1, VoteTotals(2, 1)), (1, VoteTotals(2, 0))]


def test_required_session_csrf_request_key_and_visible_target(member, client, db):
    reader = member("reader1")
    vote(client, "positive", "guest", status=401)
    for actor in ("muted", "banned"):
        vote(member(actor), "positive", "blocked", status=403)
    path = f"{POSTS}/2/vote"
    valid = write_headers(reader, "key")
    for fields, body, error in [
        ({"Idempotency-Key": "key"}, {"direction": "positive"}, 403),
        (headers(reader), {"direction": "positive"}, 422),
        (valid, {"direction": "positive", "memberId": "5"}, 422),
        (valid, {"direction": "upvote"}, 422),
    ]:
        check_response(reader.put(path, headers=fields, json=body), VOTE, error)
    vote(reader, "positive", "x", 9999, 404)
    first = vote(reader, "positive", "key")
    for state in ("draft", "pending", "hidden", "withdrawn", "deleted"):
        with db.begin():
            db.execute(
                text("UPDATE posts SET publication_state=:state WHERE id=2"),
                {"state": state},
            )
        vote(reader, "positive", "key", status=404)
        vote(reader, "negative", "new", status=404)
        assert reader.get(f"{POSTS}/2").status_code == 404
    with db.begin():
        db.execute(text("UPDATE posts SET publication_state='public' WHERE id=2"))
    assert read(reader)["myVote"] == first
    assert db.scalar(text("SELECT count(*) FROM vote_submissions WHERE post_id=2")) == 1


def test_temporal_restrictions_cover_replay_and_direction_change(member, db, clock):
    reader = member("reader1")
    vote(reader, "positive", "first")
    with db.begin():
        db.execute(
            text("""
                INSERT INTO account_restrictions(member_id,operator_id,action,reason,starts_at,ends_at)
                VALUES (3,1,'throttle','test',:at,:at + interval '2 seconds'),
                       (3,1,'mute','test',:at,:at + interval '1 second')
            """),
            {"at": clock.now()},
        )
    vote(reader, "positive", "first", status=403)
    vote(reader, "withdraw", "mute", status=403)
    clock.advance(1)
    assert vote(reader, "negative", "limited")["status"] == "personal"
    assert counts(read(reader)["summary"]) == (0, 0)
    clock.advance(1)
    assert vote(reader, "positive", "regular")["status"] == "effective"
    assert counts(read(reader)["summary"]) == (1, 0)


def test_concurrent_flips_retries_and_two_members(member, app, db):
    # Real database clock and independently authenticated sessions, including
    # three racing requests from one member and a second vote on the same post.
    app.state.vote_hooks = VoteHooks()
    with db.begin():
        db.execute(
            text("""
            UPDATE members SET registered_at=clock_timestamp() - interval '8 days'
            WHERE login IN ('reader1','reader2')
        """)
        )
    clients = [member("reader1") for _ in range(3)] + [member("reader2")]
    barrier = Barrier(4)

    def submit(i):
        direction = "positive" if i != 2 else "negative"
        key = "flip" if i == 2 else "same"
        fields = write_headers(clients[i], key)
        barrier.wait(timeout=10)
        response = clients[i].put(
            f"{POSTS}/2/vote", headers=fields, json={"direction": direction}
        )
        return check_response(response, VOTE, 200)

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(submit, range(4)))
    assert results[0] == results[1]
    assert len({result["submissionId"] for result in results}) == 3
    history = db.execute(
        text("""
        SELECT id, member_id, direction, status, accepted_at, ended_at
        FROM vote_submissions WHERE post_id=2 ORDER BY member_id,id
    """)
    ).all()
    old, current, other = history
    assert old.member_id == current.member_id == 3 and other.member_id == 4
    assert old.status == "inactive" and old.ended_at == current.accepted_at
    assert current.status == other.status == "effective"
    detail = read(clients[0])
    assert detail["myVote"]["submissionId"] == str(current.id)
    assert read(clients[-1])["myVote"] == results[3]
    totals = VoteTotals(2, 0) if current.direction == "positive" else VoteTotals(1, 1)
    assert counts(detail["summary"]) == effective_totals(db, 2) == totals


def test_only_current_effective_votes_count_for_contribution_and_reading(member, db):
    reader, contributor = member("reader1"), member("trusted")
    with db.begin():
        db.execute(
            text("""
            UPDATE vote_submissions SET status='pending' WHERE post_id=3 AND member_id=3;
            UPDATE vote_submissions SET status='excluded' WHERE post_id=3 AND member_id=4;
            INSERT INTO vote_submissions(post_id,member_id,direction,eligibility,status)
            VALUES (3,6,'positive','personal','personal')
        """)
        )
    detail = read(reader, 3)
    assert detail["myVote"]["status"] == "pending" and counts(detail["summary"]) == (
        1,
        0,
    )
    assert vote(contributor, "positive", "regular")["status"] == "effective"
    assert (
        db.scalar(text("SELECT eligibility FROM vote_submissions WHERE post_id=2"))
        == "regular"
    )


@pytest.mark.parametrize("revoke", [False, True])
def test_clock_and_session_rechecked_after_post_lock(member, app, db, clock, revoke):
    rookie = member("rookie")
    fields = write_headers(rookie, "queued")
    fields["Cookie"] = "df_session=" + rookie.cookies["df_session"]
    with client_for(app) as writer, ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text("SELECT id FROM posts WHERE id=2 FOR UPDATE"))
            job = pool.submit(
                writer.put,
                f"{POSTS}/2/vote",
                headers=fields,
                json={"direction": "positive"},
            )
            deadline = monotonic() + 10
            while not db.scalar(
                text("""
                SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted
                    AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
            """)
            ):
                assert monotonic() < deadline, "vote did not reach post lock"
                sleep(0.01)
            clock.advance(1)
            if revoke:
                assert (
                    rookie.delete(SESSION, headers=headers(rookie)).status_code == 204
                )
        response = job.result(timeout=10)
    if revoke:
        check_response(response, VOTE, 401)
        assert not db.scalar(
            text("SELECT count(*) FROM vote_submissions WHERE post_id=2")
        )
        assert not db.scalar(
            text("SELECT count(*) FROM request_receipts WHERE operation='vote'")
        )
    else:
        result = check_response(response, VOTE, 200)
        assert (
            result["status"] == "effective"
            and result["acceptedAt"] == "2026-12-30T00:00:01Z"
        )


def test_late_failure_rolls_back_old_new_votes_reconciliation_and_receipt(
    app, member, clock, db
):
    reader = member("reader1")
    initial = vote(reader, "positive", "first")
    clock.advance(1)

    def reconcile(conn, post, totals):
        assert totals == VoteTotals(0, 1)
        conn.execute(
            text(
                "INSERT INTO featured_candidates(post_id,basis) VALUES (:post,'test hook')"
            ),
            {"post": post},
        )

    app.state.vote_hooks = VoteHooks(clock.now, reconcile)
    with db.begin():
        db.execute(
            text("""
            CREATE FUNCTION fail_receipt() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'injected'; END $$;
            CREATE TRIGGER fail_receipt AFTER INSERT ON request_receipts
            FOR EACH ROW EXECUTE FUNCTION fail_receipt()
        """)
        )
    response = reader.put(
        f"{POSTS}/2/vote",
        headers=write_headers(reader, "flip"),
        json={"direction": "negative"},
    )
    assert response.status_code == 503 and "injected" not in response.text
    assert read(reader)["myVote"] == initial
    with db.begin():
        assert effective_totals(db, 2) == (1, 0)
        assert (
            db.scalar(text("SELECT count(*) FROM vote_submissions WHERE post_id=2"))
            == 1
        )
        assert not db.scalar(
            text("SELECT count(*) FROM featured_candidates WHERE post_id=2")
        )
        assert not db.scalar(
            text("SELECT count(*) FROM request_receipts WHERE request_key='flip'")
        )
        db.execute(text("DROP TRIGGER fail_receipt ON request_receipts"))
    assert vote(reader, "negative", "flip")["status"] == "effective"
    assert effective_totals(db, 2) == (0, 1)
    assert (
        db.scalar(text("SELECT count(*) FROM featured_candidates WHERE post_id=2")) == 1
    )

"""No network or shared demo database. Use the random PostgreSQL test schema."""

import json
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree

import psycopg
import pytest

from backend.samples import i2
from backend.samples.i1 import run_seed, verify_seed
from backend.tests.db.helpers import dsn, upgrade
from backend.tests.identity.helpers import client_for, login

PASSWORD = "synthetic-example-only"


@pytest.fixture
def database_url(empty_database_url, monkeypatch):
    upgrade(empty_database_url, monkeypatch)
    with psycopg.connect(dsn(empty_database_url)) as db:
        target = db.execute("SELECT current_database(),current_schema(),current_user").fetchone()
        assert target[0].endswith("_test") and target[1].startswith("devforum_")
        monkeypatch.setattr(i2, "TARGET", target)
    return empty_database_url


def execute(url, mode):
    with psycopg.connect(dsn(url)) as db:
        return i2.run(db, mode, PASSWORD)


def test_reset_twice_and_rollback(database_url, monkeypatch):
    first = execute(database_url, "init")
    for _ in range(2):
        with psycopg.connect(dsn(database_url)) as db:
            db.execute("UPDATE sources SET reputation=31")
        with pytest.raises(RuntimeError, match="sources"):
            execute(database_url, "verify")
        assert execute(database_url, "reset") == execute(database_url, "verify") == first

    def fail(db, password):
        raise RuntimeError("injected after truncate")

    monkeypatch.setattr(i2, "populate", fail)
    with pytest.raises(RuntimeError, match="injected"):
        execute(database_url, "reset")
    assert execute(database_url, "verify") == first


def test_no_reset_of_i1_or_unmarked_data(database_url):
    before = run_seed(database_url, password=PASSWORD)
    with pytest.raises(RuntimeError, match="空业务库"):
        execute(database_url, "init")
    with pytest.raises(RuntimeError, match="标记"):
        execute(database_url, "reset")
    verify_seed(database_url)
    assert run_seed(database_url, password=PASSWORD)["posts"] == before["posts"]


def test_refuse_wrong_target_or_missing_migration(empty_database_url, monkeypatch):
    with pytest.raises(RuntimeError, match="不匹配"):
        execute(empty_database_url, "reset")
    with psycopg.connect(dsn(empty_database_url)) as db:
        target = db.execute("SELECT current_database(),current_schema(),current_user").fetchone()
        monkeypatch.setattr(i2, "TARGET", target)
    with pytest.raises(RuntimeError, match="升级"):
        execute(empty_database_url, "init")
    upgrade(empty_database_url, monkeypatch, "0001_i1_baseline")
    with pytest.raises(RuntimeError, match="升级"):
        execute(empty_database_url, "reset")
    upgrade(empty_database_url, monkeypatch, "0002_i2_sources")
    with pytest.raises(RuntimeError, match="升级"):
        execute(empty_database_url, "init")


@pytest.mark.parametrize("target", [
    "devforum_i2_owner@localhost/devforum_demo",
    "postgres@localhost/devforum_i2",
    "devforum_i2_owner@localhost/devforum_i2?dbname=devforum_demo",
    "devforum_i2_owner@localhost/devforum_i2?options=-csearch_path%3Dother",
])
def test_reject_url_overrides(target):
    with pytest.raises(RuntimeError):
        i2.connection_url("postgresql+psycopg://" + target)


def test_offline_feeds_and_time_boundaries(database_url):
    rss = ElementTree.fromstring(i2.feed_bytes("https://feeds.example.org/feed.rss")).findall("channel/item")
    atom = ElementTree.fromstring(i2.feed_bytes("https://ops.example.org/feed.atom")).findall("{*}entry")
    with pytest.raises(ValueError):
        i2.feed_bytes("https://unknown.example.org/feed")
    assert rss[0].findtext("link") == atom[0].find("{*}link").get("href")
    assert rss[-1].find("link") is None
    execute(database_url, "init")
    clock = i2.FixtureClock()
    with psycopg.connect(dsn(database_url)) as db:
        dates = dict(db.execute("SELECT login,registered_at FROM members"))
        age = timedelta(days=7)
        assert dates["boundary"] + age == clock.now() < dates["rookie"] + age
        times = db.execute("SELECT accepted_at FROM vote_submissions WHERE post_id=1").fetchall()
        assert len(times) == 2 and all(t < clock.now() - timedelta(seconds=60) for t, in times)
        clock.advance(1)
        assert dates["rookie"] + age == clock.now()
        urls = {row[0] for row in db.execute("SELECT normalized_url FROM resource_addresses WHERE resource_id=1")}
        assert urls == {rss[1].findtext("link"), atom[1].find("{*}link").get("href")}


def test_admin_trace_matches_frontend_examples(database_url, app):
    execute(database_url, "init")
    examples = json.loads((i2.ROOT.parents[3] / "api/examples/i2/intake.json").read_text("utf-8"))
    with client_for(app) as admin:
        login(admin, {"login": "admin", "password": PASSWORD})
        for name, path in [("linked", "candidates"), ("decision", "audit"), ("automatic", "audit")]:
            case = examples[name]
            result = admin.get("/api/v1/" + path, params=case["params"])
            assert result.status_code == 200
            actual = result.json()
            if path == "audit":
                for row in actual["items"]:
                    timestamp = datetime.fromisoformat(row["occurredAt"])
                    assert timestamp.tzinfo is not None
                    row["occurredAt"] = timestamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            assert actual == case["response"]
        pending = admin.get("/api/v1/candidates?status=pending").json()["items"]
        assert pending[0]["inputs"] == [{"kind": "seed", "receiptId": "6", "seedId": "1"}]
        assert "originalUrl" not in pending[1]
    with client_for(app) as member:
        login(member, {"login": "reader1", "password": PASSWORD})
        assert member.get("/api/v1/candidates").status_code == 403
        assert member.get("/api/v1/audit").status_code == 403
        assert member.get("/api/v1/receipts/1").status_code == 404
        own = member.get("/api/v1/receipts/3").json()
        assert own == {"receiptId": "3", "outcome": "linked", "postId": "6"}

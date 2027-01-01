"""Only temporary PostgreSQL schemas and in-process HTTP. No public requests."""

from io import BytesIO
import json
import secrets
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from backend.app.harvest import worker
from backend.app.intake.harvest import accept_item
from backend.samples import online, online_seed as seed, online_smoke as smoke
from backend.tools.feed_fixture_server import atom, rss


@pytest.fixture
def installed(db):
    key = secrets.token_hex(32).encode()
    with db.begin():
        db.execute(text("INSERT INTO roles VALUES ('admin','管理员'), ('moderator','版主')"))
        assert seed.initialize(db, key)
    return key


def test_online_preserves_data_and_credentials(db, installed):
    assert db.scalar(text("SELECT count(*) FROM members")) == 20
    assert db.scalar(text("SELECT count(*) FROM boards")) == 6
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state='public'")) == 60
    assert db.scalar(text("SELECT count(*) FROM placements WHERE approval_id IS NOT NULL")) == 2
    assert db.scalar(text("SELECT count(*) FROM posts WHERE feature_state='candidate'")) == 1
    assert db.scalar(text("SELECT count(*) FROM vote_submissions")) == 9
    assert db.scalar(text("SELECT count(*) FROM sessions")) == 0
    passwords = dict(db.execute(text("SELECT login,password_hash FROM members")).all())
    assert len({seed.password_for(installed, name) for name in passwords}) == 20
    marker = seed.marker(db)
    assert not db.scalar(text("SELECT enabled FROM sources WHERE id=:s"), {"s": marker["fixed"]})
    assert set(db.scalars(text("SELECT outcome FROM intake_records WHERE run_id=:run"),
                          {"run": marker["sampleRun"]})) == {"pending", "returned"}
    assert db.scalar(text("SELECT count(*) FROM harvest_runs")) == 1
    assert len(smoke.source_status(db)) == 6
    assert set(db.execute(text("""
        SELECT s.name,b.name,s.protocol,s.feed_url FROM sources s JOIN boards b
          ON b.id=s.default_board_id
        WHERE s.enabled AND s.policy='review' AND s.interval_minutes=1440
    """)).all()) == set(seed.FEEDS)
    db.execute(text("UPDATE sources SET enabled=false WHERE id=:id"), {"id": marker["real"][0]})
    db.execute(text("INSERT INTO tags(name) VALUES ('上线后创建')"))
    db.commit()
    with db.begin():
        assert not seed.initialize(db, secrets.token_hex(32).encode())
        assert seed.marker(db) == marker
        assert not smoke.source_status(db)[0]["enabled"]
        assert db.scalar(text("SELECT count(*) FROM tags WHERE name='上线后创建'")) == 1
        assert dict(db.execute(text("SELECT login,password_hash FROM members")).all()) == passwords


def test_no_reset_and_failed_first_install_is_atomic(db, monkeypatch):
    key = secrets.token_hex(32).encode()
    with db.begin():
        db.execute(text("INSERT INTO roles VALUES ('admin','管理员'), ('moderator','版主')"))

    def fail(*args):
        raise RuntimeError("cancel before marker")

    monkeypatch.setattr(seed, "publish_list", fail)
    with pytest.raises(RuntimeError, match="cancel before marker"), db.begin():
        seed.initialize(db, key)
    assert seed.marker(db) is None
    for table in ("members", "harvest_runs", "posts", "audit_logs", "intake_records"):
        assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
    db.execute(text("INSERT INTO tags(name) VALUES ('既有数据')"))
    with pytest.raises(RuntimeError, match="非空"):
        seed.initialize(db, key)
    assert db.scalar(text("SELECT name FROM tags")) == "既有数据"


def test_fetch_schedule_deduplication_and_cleanup(installed, db, monkeypatch):
    feeds = {url: protocol for _, _, protocol, url in seed.FEEDS}

    def fetch(url):
        if url == seed.FIXED_URL:
            return rss(1)
        if url == seed.FEEDS[0][-1]:
            raise OSError("offline")
        sample = atom(2) if feeds[url] == "atom" else rss(2)
        return sample.replace(b"articles.example.invalid", f"fixture-{list(feeds).index(url)}.invalid".encode())

    db.execute(text("UPDATE sources SET next_run_at=clock_timestamp() WHERE enabled"))
    db.commit()
    for _ in feeds:
        assert worker.tick(db.engine, fetch, accept_item) is not None
    first = smoke.source_status(db)
    assert first[0]["status"] == "failed" and first[0]["failureCode"] == 4
    assert all(r["status"] == "completed" and r["pending"] == 2 for r in first[1:])
    db.execute(text("UPDATE sources SET next_run_at=clock_timestamp() WHERE enabled"))
    db.commit()
    for _ in feeds:
        worker.tick(db.engine, fetch, accept_item)
    assert all(r["published"] == 0 for r in smoke.source_status(db))
    # The second Atom item has no URL. Only valid article links can be
    # deduplicated across different scheduled runs.
    assert tuple(db.execute(text("""
        SELECT count(DISTINCT i.candidate_id) FILTER (WHERE i.address_id IS NOT NULL),
               count(DISTINCT i.candidate_id) FILTER (WHERE i.address_id IS NULL)
        FROM intake_records i
        JOIN harvest_runs r ON r.id=i.run_id JOIN sources s ON s.id=r.source_id
        WHERE s.enabled
    """)).one()) == (9, 2)
    db.commit()

    def poll(seconds):
        assert worker.tick(db.engine, fetch, accept_item) is not None

    monkeypatch.setattr(smoke, "time", SimpleNamespace(sleep=poll, monotonic=lambda: 0))
    one = smoke.smoke_feed(db.engine)
    two = smoke.smoke_feed(db.engine)
    assert one["runId"] != two["runId"]
    assert one["reused"] == 0 and two["reused"] == two["receipts"] == 2
    assert two["published"] == 0 and two["disabled"]
    assert db.scalar(text("SELECT count(*) FROM posts WHERE publication_state='public'")) == 60
    assert db.scalar(text("SELECT count(*) FROM harvest_runs WHERE source_id=:s"),
                     {"s": seed.marker(db)["fixed"]}) == 2
    with pytest.raises(TimeoutError):
        smoke.smoke_feed(db.engine, timeout=0)
    assert not db.scalar(text("SELECT enabled FROM sources WHERE feed_url=:u"), {"u": seed.FIXED_URL})
    # An otherwise valid response with different articles must not certify this deployment.
    monkeypatch.setattr(smoke.time, "sleep",
                        lambda _: worker.tick(db.engine, lambda url: rss(2), accept_item))
    with pytest.raises(RuntimeError, match="receipts"):
        smoke.smoke_feed(db.engine)
    assert not db.scalar(text("SELECT enabled FROM sources WHERE feed_url=:u"), {"u": seed.FIXED_URL})
    db.execute(text("UPDATE sources SET policy='auto' WHERE feed_url=:u"), {"u": seed.FIXED_URL})
    db.commit()
    with pytest.raises(RuntimeError, match="configuration"):
        smoke.smoke_feed(db.engine)
    assert not db.scalar(text("SELECT enabled FROM sources WHERE feed_url=:u"), {"u": seed.FIXED_URL})


def test_https_session_and_read_contract(app, installed, db, monkeypatch):
    app.state.settings.public_origin = seed.ORIGIN
    with TestClient(app, base_url=seed.ORIGIN) as client:
        def serve(request, timeout):
            assert request.full_url.startswith(seed.ORIGIN + "/")
            assert request.get_header("Origin") == seed.ORIGIN
            if request.full_url == seed.ORIGIN + "/":
                result = BytesIO(b'<div id="app"></div>')
                result.status = 200
                return result
            response = client.request(request.get_method(), request.full_url,
                                      headers=dict(request.header_items()), content=request.data)
            result = BytesIO(response.content)
            result.status = response.status_code
            return result

        monkeypatch.setattr(smoke.urllib.request, "build_opener", lambda *args: SimpleNamespace(open=serve))
        assert smoke.read_site(installed) == {"login": True, "page": True, "detail": True}
    assert db.scalar(text("SELECT count(*) FROM sessions WHERE revoked_at IS NULL")) == 0


@pytest.mark.parametrize("target", [
    "app@db/devforum_test", "app@db/devforum?options=-csearch_path%3Ddefault",
    "postgres@db/devforum", "app@other/devforum", "app@db:6000/devforum", "app@db:0/devforum",
])
def test_online_database_restrictions(target):
    with pytest.raises(ValueError):
        online.online_url("postgresql+psycopg://" + target)


def test_online_cli_has_no_secret_or_content_output(monkeypatch, capsys):
    key = secrets.token_hex(32).encode()
    assert online.read_key(BytesIO(key + b"\r\n")) == key
    for bad in (b"", b"short", key + b" " + key, key + b"\n" + key):
        with pytest.raises(ValueError):
            online.read_key(BytesIO(bad))

    def fail(*args):
        raise RuntimeError("never display " + str(key))

    monkeypatch.setattr(online, "run", fail)
    monkeypatch.setattr(online.sys, "argv", ["online", "smoke"])
    monkeypatch.setattr(online.sys, "stdin", SimpleNamespace(buffer=BytesIO(key), isatty=lambda: False))
    with pytest.raises(SystemExit):
        online.main()
    assert json.loads(capsys.readouterr().out) == {"ok": False, "action": "smoke", "error": "RuntimeError"}
    with pytest.raises(RuntimeError, match="interactive"):
        online.show_password("admin")

"""Exercise the demo on the existing random-schema PostgreSQL test fixture."""

import secrets

import pytest
from sqlalchemy import text

from backend.app.dedup import UrlDedupPolicy
from backend.samples import demo
from backend.tests.identity.helpers import client_for, headers, login


@pytest.mark.parametrize(
    "target",
    [
        "demo_app@db/devforum",
        "demo_app@db/devforum_test",
        "app@db/devforum_demo",
        "demo_app@db/devforum_demo?dbname=devforum",
        "demo_app@db/devforum_demo?options=-csearch_path%3Dother",
    ],
)
def test_url_must_target_dedicated_database(target):
    with pytest.raises(RuntimeError, match="独立"):
        demo.demo_url("postgresql+psycopg://" + target, "demo_app")


def test_no_reset_without_marker_or_import_over_existing_data(db):
    db.execute(text("INSERT INTO tags VALUES (DEFAULT, '已有内容')"))
    with pytest.raises(RuntimeError, match="演示批次标记"):
        demo.initialize(db, "unused", reset=True)
    with pytest.raises(RuntimeError, match="非空"):
        demo.initialize(db, "unused")
    assert db.scalar(text("SELECT name FROM tags")) == "已有内容"


def prepare(db):
    db.execute(
        text("INSERT INTO roles VALUES ('admin','管理员'), ('moderator','版主')")
    )


def test_verification_failure_rolls_back_all_scenarios(db, monkeypatch):
    def fail(conn):
        assert demo.marked(conn)
        raise RuntimeError("模拟校验失败")

    prepare(db)
    db.commit()
    monkeypatch.setattr(demo, "verify", fail)
    with pytest.raises(RuntimeError, match="模拟校验失败"), db.begin():
        demo.initialize(db, secrets.token_urlsafe(16))
    for table in (
        "members",
        "posts",
        "intake_records",
        "audit_logs",
        "reports",
        "inbox_items",
    ):
        assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0


def test_demo_can_be_explored_and_replayed(app, db):
    password = secrets.token_urlsafe(16)
    prepare(db)
    baseline = demo.initialize(db, password)
    db.commit()
    assert not db.scalar(text("SELECT count(*) FROM sessions"))
    assert db.scalar(text("SELECT count(DISTINCT password_hash) FROM members")) == 20
    assert "status" in demo.initialize(db, secrets.token_urlsafe(16))
    assert demo.verify(db) == baseline
    with pytest.raises(RuntimeError, match="演示库之外"):
        demo.initialize(db, password, reset=True)
    db.commit()

    app.state.intake_policy = UrlDedupPolicy()
    with client_for(app) as client:

        def switch(name):
            login(client, {"login": name, "password": password})

        def read(path, **params):
            response = client.get("/api/v1/" + path, params=params)
            assert response.status_code == 200
            return response.json()["items"]

        params = {"q": "性能"}
        first = client.get("/api/v1/posts", params=params).json()
        second = read("posts", **params, cursor=first["nextCursor"])
        assert len(first["items"]) == 20
        assert len({p["id"] for p in first["items"] + second}) == 29
        assert (
            len(read("posts", **params, boardId="3", tag="索引", kind="question")) == 2
        )
        switch("author")
        draft = next(
            d for d in read("drafts") if d["content"]["title"].startswith("雾松游标")
        )
        switch("reader")
        assert client.get("/api/v1/drafts/" + draft["draftId"]).status_code == 404
        assert not read("posts", q="雾松游标")
        assert {r["outcome"] for r in read("receipts")} == {
            "published",
            "linked",
            "pending",
            "returned",
        }
        assert read("inbox", archived=True)
        assert client.get("/api/v1/reports").status_code == 403

        data = {
            "originalUrl": "https://www.postgresql.org/docs/18/using-explain.html#top",
            "title": "查询计划",
            "boardId": "3",
            "source": "PostgreSQL",
            "reason": "对照版本",
        }
        for user, expected in (("newbie", 403), ("restricted", 403), ("reader", 200)):
            switch(user)
            result = client.post(
                "/api/v1/recommendations",
                json=data,
                headers={**headers(client), "Idempotency-Key": user},
            )
            assert result.status_code == expected
        assert result.json()["outcome"] == "linked"

        switch("moderator")
        assert len(read("reports")) == 3
        assert client.get("/api/v1/reports?boardId=2").status_code == 403
        assert client.get("/api/v1/candidates").status_code == 403
        switch("admin")
        assert len(read("reports")) == 4
        candidates = read("candidates", status="pending")
        assert len(candidates) == 4
        assert all(c["matches"][0]["similarity"] >= 0.8 for c in candidates)

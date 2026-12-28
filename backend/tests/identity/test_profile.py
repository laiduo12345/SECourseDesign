from sqlalchemy import text

from .helpers import client_for, error, headers, login, register

EDIT = "/api/v1/me/profile"


def write(browser, data, key):
    return browser.put(EDIT, json=data, headers={**headers(browser), "Idempotency-Key": key})


def test_public_profile_update_is_bound_to_the_session(app, client):
    owner = register(client)
    owner_url = f"/api/v1/members/{owner}"
    login(client)
    data = {"nickname": "  林舟  ", "avatarUrl": "https://example.org/avatar.png",
            "bio": "技术实践", "techStack": "Python / SQL"}
    saved = write(client, data, "first")
    assert saved.status_code == 200
    assert saved.json()["profile"] == dict(data, nickname="林舟")
    assert write(client, data, "first").json() == saved.json()
    error(write(client, {"nickname": "另一个昵称"}, "first"), 409, "IDEMPOTENCY_CONFLICT")
    error(write(client, {"nickname": "   "}, "blank"), 422, "INVALID_INPUT")
    error(write(client, {"nickname": "林舟", "avatarUrl": "file:///sample.png"}, "url"), 422, "INVALID_INPUT")
    error(client.put(EDIT, json=data, headers={"Idempotency-Key": "no-csrf"}), 403, "FORBIDDEN")

    with client_for(app, "192.0.2.2") as visitor:
        assert visitor.get(owner_url).json() == saved.json()
        error(write(visitor, {"nickname": "访客"}, "guest"), 401, "SESSION_EXPIRED")
        credentials = {"login": "other-profile", "password": "synthetic-example-only"}
        other = register(visitor, credentials)
        assert visitor.get(f"/api/v1/members/{other}").json()["profile"] == {"nickname": f"成员 {other}"}
        login(visitor, credentials)
        error(write(visitor, {"memberId": owner, "nickname": "伪造目标"}, "spoof"), 422, "INVALID_INPUT")
        assert write(visitor, {"nickname": "另一成员"}, "own").json()["memberId"] == other
        assert visitor.get(owner_url).json() == saved.json()

    cleared = write(client, {"nickname": "林舟"}, "clear")
    assert cleared.json()["profile"] == {"nickname": "林舟"}
    assert client.get(owner_url).json() == cleared.json()


def test_profile_counts_only_public_contributions(client, db):
    owner = register(client)
    db.execute(text("INSERT INTO boards(name) VALUES ('Profile test')"))
    db.execute(
        text("""
            INSERT INTO posts (author_id, board_id, kind, title, body_markdown, publication_state, published_at)
            SELECT :owner, (SELECT id FROM boards LIMIT 1),
                CASE WHEN state = 'pending' THEN 'external' ELSE 'article' END,
                state, state, state,
                CASE WHEN state IN ('public','hidden','deleted') THEN now() END
            FROM unnest(ARRAY['public','draft','pending','hidden','deleted']) AS state
        """),
        {"owner": int(owner)},
    )
    resource = db.scalar(text("INSERT INTO resources DEFAULT VALUES RETURNING id"))
    db.execute(
        text("""
            INSERT INTO resource_versions(resource_id, revision, fingerprint, title, summary)
            VALUES (:resource, 1, 'approved', '原文', '公开摘要'),
                   (:resource, 2, 'review', '原文', '待审摘要')
        """),
        {"resource": resource},
    )
    db.execute(
        text("""
            INSERT INTO posts (author_id, board_id, kind, title, body_markdown,
                               publication_state, published_at, resource_id, public_revision)
            VALUES (:owner, (SELECT id FROM boards LIMIT 1), 'external', '公开推荐', '私有笔记',
                    'public', now(), :resource, 1)
        """),
        {"owner": int(owner), "resource": resource},
    )
    db.commit()
    assert client.get(f"/api/v1/members/{owner}").json()["publicCount"] == 2
    page = client.get("/api/v1/posts", params={"authorId": owner, "entry": "latest"})
    assert {(item["title"], item["excerpt"]) for item in page.json()["items"]} == {
        ("public", "public"), ("公开推荐", "公开摘要")
    }
    assert "私有笔记" not in page.text and "待审摘要" not in page.text
    error(client.get("/api/v1/members/999999"), 404, "NOT_FOUND")

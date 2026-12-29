import pytest
from sqlalchemy import text

from backend.app.reading.models import Post
from backend.tests.community.helpers import assert_contract, check_response
from backend.tests.contract import SPEC, shape
from backend.tests.identity.helpers import login, register

POSTS = "/api/v1/posts"


@pytest.fixture
def data(client, db):
    register(client)
    with db.begin():
        db.execute(
            text("""
            INSERT INTO boards(name) VALUES ('数据库'), ('开发');
            INSERT INTO profiles(member_id,nickname) VALUES (1,'作者');
            INSERT INTO posts(author_id,board_id,kind,title,body_markdown,publication_state,published_at)
            VALUES (1,1,'article','标题命中','100%_ok','public',now()),
                   (1,2,'discussion','调试','正文命中','public',now()),
                   (1,1,'question','提问','代码','public',now()),
                   (1,1,'article','私有词','保密','draft',null),
                   (1,1,'article','私有词','保密','hidden',now()),
                   (1,1,'article','私有词','保密','pending',null),
                   (1,1,'article','私有词','保密','deleted',now()),
                   (1,1,'article','私有词','保密','withdrawn',now());
            INSERT INTO tags(name) VALUES ('命中一'),('命中二'),('仅私稿');
            INSERT INTO post_tags VALUES (3,1),(3,2),(4,3);
            INSERT INTO sources(feed_url,name,protocol,domain,interval_minutes)
            VALUES ('internal','技术周刊','atom','example.org',5);
        """)
        )
    return client


def ids(client, **params):
    response = client.get(POSTS, params=params)
    return [item["id"] for item in check_response(response, "/posts", 200)["items"]]


def test_contract(app, client):
    assert_contract(
        app,
        ["/posts", "/posts/{postId}"],
        ["PostSummary", "PostPage", "VoteResult"],
        methods=["get"],
    )
    # The hand-written contract inlines Correction and Option, FastAPI reuses references.
    schemas = app.openapi()["components"]["schemas"]
    for name, fields in [
        ("Post", ["corrections"]),
        ("Catalog", ["boards", "tags", "sources"]),
    ]:
        actual = shape(schemas[name])
        for field in fields:
            data = actual["properties"][field]
            data["items"] = shape(schemas[data["items"]["$ref"].split("/")[-1]])
        assert actual == shape(SPEC["components"]["schemas"][name])
    Post.model_validate(SPEC["components"]["schemas"]["Post"]["examples"][0])
    catalog = app.openapi()["paths"]["/api/v1/catalog"]["get"]
    assert {} in catalog["security"] and catalog["operationId"] == "catalog"
    for param in [
        "entry",
        "kind",
        "quality",
        "sort",
        "cursor",
        "boardId",
        "authorId",
        "limit",
    ]:
        assert client.get(POSTS, params={param: "invalid"}).status_code == 422
    for params in [
        {"limit": 101},
        {"q": "\x00"},
        {"boardId": str(2**63)},
        {"sort": "rank"},
    ]:
        assert client.get(POSTS, params=params).status_code == 422


def test_numbered_pages_and_visible_count(data):
    def read(**params):
        return check_response(data.get(POSTS, params=params), "/posts", 200)

    assert "total" not in read(limit=1)
    middle = read(page=2, limit=1, q="命中")
    assert middle["total"] == 3 and [p["id"] for p in middle["items"]] == ["2"]
    assert ids(data, cursor=middle["nextCursor"], limit=1, q="命中") == ["1"]
    last = read(page=123, limit=1, boardId=1)
    assert last["total"] == 2 and last["items"][0]["id"] == "1"
    assert read(page=1, q="私有词") == {"total": 0, "items": []}
    for params in [{"page": 0}, {"page": 1, "cursor": middle["nextCursor"]}]:
        assert data.get(POSTS, params=params).status_code == 422


def test_catalog_visibility_and_literal_search(data):
    catalog = check_response(data.get("/api/v1/catalog"), "/catalog", 200)
    assert {t["name"] for t in catalog["tags"]} == {"命中一", "命中二"}
    assert catalog["sources"] == [{"id": "1", "name": "技术周刊"}]
    assert ids(data, q="命中") == ["3", "2", "1"]
    assert ids(data, q="正文") == ["2"]
    assert ids(data, q="标题") == ["1"]
    assert ids(data, q="%_") == ["1"]
    assert ids(data, q="_") == ["1"]
    assert ids(data, entry="questions") == ["3"]
    assert ids(
        data,
        entry="board",
        q="命中",
        tag="命中一",
        kind="question",
        authorId="1",
        boardId="1",
        quality="normal",
        sort="updated",
    ) == ["3"]
    assert not ids(data, tag="命中一", boardId="2")
    assert not ids(data, quality="candidate")
    assert not ids(data, authorId="2")
    assert not ids(data, q="私有词")
    for key in range(4, 9):
        assert data.get(f"{POSTS}/{key}").status_code == 404
    login(data)
    assert not ids(data, q="私有词")
    assert data.get(POSTS + "/4").status_code == 404


def test_ties_cursor_and_new_visibility(data, db):
    params = {"q": "命中", "limit": 1}
    found = []
    for _ in range(3):
        page = data.get(POSTS, params=params).json()
        found.extend(row["id"] for row in page["items"])
        if "nextCursor" in page:
            params["cursor"] = page["nextCursor"]
    assert found == ["3", "2", "1"] and "nextCursor" not in page
    assert data.get(POSTS, params={**params, "q": "改条件"}).status_code == 422
    response = data.get(POSTS + "/1")
    assert response.headers["Cache-Control"] == "no-store"
    detail = check_response(response, "/posts/{postId}", 200)
    assert (
        detail["bodyMarkdown"] == "100%_ok"
        and detail["summary"]["authorName"] == "作者"
    )
    with db.begin():
        db.execute(text("UPDATE posts SET publication_state='hidden' WHERE id=1"))
    assert data.get(POSTS + "/1").status_code == 404
    assert not ids(data, q="标题")


def test_published_revision_only(data, db):
    with db.begin():
        db.execute(
            text("""
            INSERT INTO resources(source_id) VALUES (1);
            INSERT INTO resource_versions(resource_id,revision,fingerprint,title,summary,author_name)
            VALUES (1,1,'a','原文','公开摘要','原作者'), (1,2,'b','原文','待审摘要','未知');
            INSERT INTO resource_addresses(normalized_url,resource_id,address_role)
            VALUES ('https://example.org/a',1,'primary');
            INSERT INTO posts(board_id,kind,title,body_markdown,publication_state,published_at,
                              resource_id,public_revision)
            VALUES (1,'external','外链','草稿笔记','public',now(),1,1);
        """)
        )
    assert ids(data, q="公开摘要", source="技术周刊") == ["9"]
    assert not ids(data, q="草稿笔记") and not ids(data, q="待审摘要")
    detail = check_response(data.get(POSTS + "/9"), "/posts/{postId}", 200)
    assert detail["originalUrl"] == "https://example.org/a"
    assert detail["attribution"] == "原作者" and detail["bodyMarkdown"] == "公开摘要"


def test_other_entries_use_the_same_visibility(data, db):
    assert data.get(POSTS, params={"entry": "following"}).status_code == 401
    login(data)
    with db.begin():
        db.execute(
            text("""
            INSERT INTO follow_authors VALUES (1,1);
            INSERT INTO follow_tags VALUES (1,1);
            INSERT INTO knowledge_entries(post_id,added_by) VALUES (2,1),(5,1);
            UPDATE posts SET feature_state='featured' WHERE id IN (1,3);
            INSERT INTO featured_lists(publish_key,local_day,is_first) VALUES ('k',current_date,true);
            INSERT INTO placements VALUES (1,1,1,'regular'),(1,2,3,'regular');
        """)
        )
    assert ids(data, entry="following") == ["3", "2", "1"]
    assert ids(data, entry="library") == ["2"]
    assert ids(data, entry="featured", sort="rank") == ["1", "3"]

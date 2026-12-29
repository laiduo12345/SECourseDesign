from sqlalchemy import text

from backend.app.intake import SeedItem, accept_input
from backend.tests.community.helpers import check_response
from backend.tests.drafts.helpers import create, write_headers

PATH = "/api/v1/recommendations"
RECEIPTS = "/api/v1/receipts/"
URL = "https://example.org/A?id=7"
VARIANT = "https://EXAMPLE.org/A?id=7&utm_source=feed#p"
ITEM = {
    "originalUrl": URL,
    "title": "ABCDE",
    "source": "原站",
    "boardId": "1",
    "reason": "可复现的性能实验",
}
SIMILAR = dict(ITEM, originalUrl="https://example.org/B", title="ABCDEF")


def submit(client, item=ITEM, key="first", version=None):
    return client.post(PATH, headers=write_headers(client, key, version), json=item)


def recommend(client, item=ITEM, key="first", version=None):
    return check_response(submit(client, item, key, version), "/recommendations", 200)


def draft(client, item=ITEM):
    content = dict(item, kind="external", bodyMarkdown="private notes", tags=["API"])
    path = create(client, content)
    return path, dict(item, draftId=path.split("/")[-1])


def seed(db, policy, batch, key="row-1", item=ITEM):
    fields = {k: item[k] for k in SeedItem.model_fields}
    result = accept_input(db, key, SeedItem(**fields), seed_id=batch, policy=policy)
    return result.model_dump(exclude_none=True)


def counts(db):
    return db.execute(
        text("""
        SELECT (SELECT count(*) FROM resource_addresses),
               (SELECT count(*) FROM resources),
               (SELECT count(*) FROM resource_versions),
               (SELECT count(*) FROM posts WHERE publication_state = 'public'),
               (SELECT count(*) FROM candidates),
               (SELECT count(*) FROM intake_records),
               (SELECT count(*) FROM publication_actions),
               (SELECT count(*) FROM audit_logs)
    """)
    ).one()


def seed_payload(reason="团队遴选：数据库案例"):
    return {
        "reason": reason,
        "items": [
            {
                "rowKey": "row-1",
                "originalUrl": "https://example.org/seed/alpha",
                "title": "种子文章甲",
                "source": "团队资料",
                "boardId": "1",
            },
            {
                "rowKey": "row-2",
                "originalUrl": "https://example.org/seed/beta",
                "title": "种子文章乙",
                "source": "团队资料",
                "boardId": "1",
            },
        ],
    }

from backend.tests.identity.helpers import headers

DRAFTS = "/api/v1/drafts"
ARTICLE = {"kind": "article", "bodyMarkdown": "半篇复盘\n\n```python\nprint(42)\n```\n"}
EXTERNAL = {
    "kind": "external",
    "title": "私有标题",
    "bodyMarkdown": "私有正文",
    "source": "原站",
    "originalUrl": "https://example.org/draft?q=1#part",
    "reason": "私有推荐理由",
    "tags": ["API", "SQL"],
}


def write_headers(client, key="first", version=None):
    result = {**headers(client), "Idempotency-Key": key}
    if version is not None:
        result["X-Draft-Version"] = str(version)
    return result


def create(client, content=ARTICLE, key="first"):
    response = client.post(DRAFTS, headers=write_headers(client, key), json=content)
    assert response.status_code == 201, response.text
    assert response.json()["version"] == 1
    return DRAFTS + "/" + response.json()["draftId"]

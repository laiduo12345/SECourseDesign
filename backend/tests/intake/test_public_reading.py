from backend.tests.drafts.helpers import write_headers


def test_read_accepted_recommendation_without_linked_input(author, policy):
    item = {
        "title": "技术手记",
        "source": "团队博客",
        "originalUrl": "https://example.org/article",
        "boardId": "1",
        "reason": "附完整步骤",
        "summary": "定位慢查询",
    }
    url = "/api/v1/recommendations"
    initial = author.post(url, json=item, headers=write_headers(author, "first"))
    assert initial.status_code == 200
    post = initial.json()["postId"]
    linked = author.post(
        url,
        json={**item, "reason": "其他输入", "summary": "未发布内容"},
        headers=write_headers(author, "second"),
    )
    assert linked.json()["outcome"] == "linked"
    hits = author.get("/api/v1/posts", params={"q": "慢查询", "source": "团队博客"})
    assert [v["id"] for v in hits.json()["items"]] == [post]
    data = author.get(f"/api/v1/posts/{post}").json()
    assert data["reason"] == item["reason"] and data["bodyMarkdown"] == item["summary"]
    assert data["attribution"] == item["source"]
    assert not author.get("/api/v1/posts", params={"q": "未发布内容"}).json()["items"]

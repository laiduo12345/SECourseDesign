"""Double-account acceptance for #72. Only invoked on the runner's private stack."""

import hashlib
import json
import secrets
from contextlib import ExitStack
from uuid import uuid4

from playwright.sync_api import expect

API = "/api/v1"


def field(page, name):
    return page.locator(f':is(input, textarea, select)[id$="-{name}"]')


def button(page, label):
    return page.get_by_role("button", name=label, exact=True)


def sign_in(page, credentials, *, register):
    page.goto("/register" if register else "/login")
    for path in ["/login", "/"] if register else ["/"]:
        page.locator('input[autocomplete="username"]').fill(credentials[0])
        page.locator('input[type="password"]').fill(credentials[1])
        page.locator("form button").click()
        page.wait_for_url(path)
    expect(button(page, "账号菜单")).to_be_visible()


def logout(page):
    button(page, "账号菜单").click()
    with page.expect_response(
        lambda r: r.url.endswith("/session") and r.request.method == "DELETE"
    ) as event:
        button(page, "退出").click()
    assert event.value.status == 204
    expect(page.locator('nav a[href="/login"]')).to_be_visible()
    assert "memberId" not in get(page, "/session")


def get(page, path):
    response = page.request.get(API + path)
    assert response.status == 200, (path, response.status)
    return response.json()


def write_headers(page, origin, version=None):
    headers = {
        "Origin": origin,
        "Idempotency-Key": str(uuid4()),
        "X-CSRF-Token": get(page, "/session")["csrfToken"],
    }
    if version is not None:
        headers["X-Draft-Version"] = str(version)
    return headers


def snapshot(draft):
    data = json.dumps(draft["content"], sort_keys=True, ensure_ascii=False)
    return {
        "draft": draft["draftId"],
        "version": draft["version"],
        "state": draft["state"],
        "content_sha256": hashlib.sha256(data.encode()).hexdigest(),
    }


def search(page, keyword, tag=None):
    page.goto("/")
    if tag:
        button(page, "筛选").click()
        page.locator('select[aria-label="标签"]').select_option(tag)
        button(page, "应用筛选").click()
        expect(page.locator(".chips")).to_contain_text(tag)
    page.locator('input[type="search"]').fill(keyword)
    with page.expect_response(lambda r: "/api/v1/posts?" in r.url and keyword in r.url) as event:
        button(page, "搜索").click()
    response = event.value
    assert response.status == 200
    if tag:
        assert "tag=" + tag in response.url
    return response.json()["items"]


def lose_response_once(page, draft_id):
    path = API + "/drafts/" + draft_id + "/publication"
    requests = []

    def intercept(route):
        headers = route.request.headers
        requests.append((headers["idempotency-key"], headers["x-draft-version"]))
        if len(requests) == 1:
            # Forward the real request; discard only the response after commit.
            response = route.fetch()
            assert response.status == 200 and response.json() == {"postId": draft_id}
            route.abort("failed")
        else:
            route.continue_()

    page.route("**" + path, intercept)
    button(page, "发布帖子").press("Enter")
    expect(button(page, "重试发布")).to_be_visible()
    return path, requests


def exercise(pw, browser, stack, width, out, info):
    origin = stack.origin
    errors = []
    with ExitStack() as resources:

        def tab():
            context = browser.new_context(
                base_url=origin, ignore_https_errors=True, viewport={"width": width, "height": 900}
            )
            resources.callback(context.close)
            page = context.new_page()
            page.set_default_timeout(12000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            return page

        def shot(page, label):
            assert page.evaluate("document.documentElement.scrollWidth") <= width, label
            page.screenshot(path=out / f"{width}-{label}.png", full_page=True)

        a, b, guest = tab(), tab(), tab()
        nonce = secrets.token_hex(4)
        alice = ("author" + nonce, secrets.token_urlsafe(18))
        bob = ("reader" + nonce, secrets.token_urlsafe(18))
        keyword = "trace" + nonce
        tag = "log" + nonce
        title = "连接池超时复盘 " + keyword
        code = "def retry(n):\n    return min(2 ** n, 30)\n"
        fence = chr(96) * 3
        body = f"复现记录 {keyword}。并发请求在连接池耗尽后超时。\n\n{fence}python\n{code}{fence}"
        final = body + "\n\n复测结果：限制并发后，连接池等待时间恢复正常。"
        info.update(keyword=keyword, tag=tag)
        baseline = stack.count("members")
        sign_in(a, alice, register=True)
        duplicate = guest.request.post(
            API + "/members",
            headers=write_headers(guest, origin),
            data={"login": alice[0], "password": alice[1]},
        )
        assert duplicate.status == 409 and duplicate.json()["code"] == "LOGIN_TAKEN"
        assert stack.count("members") == baseline + 1
        sign_in(b, bob, register=True)
        assert stack.count("members") == baseline + 2
        assert get(a, "/session")["memberId"] != get(b, "/session")["memberId"]
        info.update(member_counts=[baseline, baseline + 1, baseline + 2], duplicate=409)
        board = get(a, "/catalog")["boards"][0]["id"]
        public = stack.count("posts", "publication_state='public'")
        initial_actions = stack.count("publication_actions", "kind='post'")
        initial_receipts = stack.count("request_receipts", "operation='publish'")
        a.goto("/submit")
        field(a, "title").fill(title)
        field(a, "tags").fill(tag)
        field(a, "bodyMarkdown").fill(body)
        with a.expect_response("**/api/v1/drafts") as saved:
            button(a, "保存草稿").press("Enter")
        assert saved.value.status == 201
        did = saved.value.json()["draftId"]
        path = "/drafts/" + did
        expect(a.locator("main [role=status]")).to_contain_text("已保存")
        before = get(a, path)
        assert before["content"]["bodyMarkdown"] == body and before["content"]["tags"] == [tag]
        assert "boardId" not in before["content"] and before["state"] == "draft"
        info["draft_before"] = snapshot(before)
        shot(a, "author-saved")
        anonymous = guest.request.post(
            API + path + "/publication", headers=write_headers(guest, origin, before["version"])
        )
        assert anonymous.status == 401
        assert stack.count("posts", "publication_state='public'") == public
        assert b.request.get(API + path).status == 404
        rejected = b.request.put(
            API + path,
            headers=write_headers(b, origin, before["version"]),
            data={"kind": "article", "title": "覆盖测试", "bodyMarkdown": "无权限"},
        )
        assert rejected.status == 404
        assert b.request.get(API + "/posts/" + did).status == 404
        b.goto(path)
        b.locator("main [role=alert]").wait_for()
        assert not b.locator("textarea").count() and keyword not in b.locator("main").inner_text()
        assert not search(b, keyword)
        expect(b.locator(".message")).to_contain_text("没有找到匹配的帖子")
        shot(b, "reader-private")
        assert get(a, path) == before
        info.update(
            guest_publish=401, reader_get=404, reader_put=404, public_link=404, private_hits=0
        )
        logout(a)
        print(f"[{width}] privacy PASS, restarting PostgreSQL and recreating API + Web", flush=True)
        info["persistence"] = stack.restart()
        sign_in(a, alice, register=False)
        a.goto("/drafts")
        a.locator(f'.draft-list a[href="{path}"]').click()
        expect(field(a, "bodyMarkdown")).to_have_value(body)
        expect(field(a, "tags")).to_have_value(tag)
        after = get(a, path)
        assert before == after
        info["draft_after"] = snapshot(after)
        shot(a, "author-restored")
        button(a, "发布帖子").press("Enter")
        expect(field(a, "boardId")).to_be_focused()
        expect(a.locator('[id$="-boardId-error"]')).to_contain_text("请选择板块")
        expect(field(a, "bodyMarkdown")).to_have_value(body)
        shot(a, "missing-board")
        invalid = a.request.post(
            API + path + "/publication", headers=write_headers(a, origin, after["version"])
        )
        assert invalid.status == 422 and get(a, path) == before
        assert stack.count("posts", "publication_state='public'") == public
        info["missing_board"] = 422
        field(a, "bodyMarkdown").fill(final)
        field(a, "boardId").select_option(board)
        publication, requests = lose_response_once(a, did)
        shot(a, "response-lost")
        with a.expect_response("**" + publication) as event:
            button(a, "重试发布").press("Enter")
        assert event.value.status == 200 and event.value.json() == {"postId": did}
        assert len(requests) == 2 and requests[0] == requests[1]
        assert int(requests[0][1]) == before["version"] + 1
        a.wait_for_url("/posts/" + did)
        expect(a.locator(".article pre code")).to_have_count(1)
        actions = stack.count("publication_actions", "kind='post'") - initial_actions
        receipts = stack.count("request_receipts", "operation='publish'") - initial_receipts
        assert actions == receipts == 1
        assert stack.count("posts", "publication_state='public'") == public + 1
        matches = search(b, keyword, tag)
        assert [item["id"] for item in matches] == [did] and tag in matches[0]["tags"]
        expect(b.locator(".results > li")).to_have_count(1)
        expect(b.locator(".message")).to_contain_text("已显示全部 1 篇帖子")
        shot(b, "reader-search")
        b.locator("#post-" + did).click()
        b.wait_for_url("/posts/" + did)
        b.locator(".article pre code").wait_for()
        assert b.locator(".article pre code").text_content() == code
        assert get(b, "/posts/" + did)["bodyMarkdown"] == final
        shot(b, "reader-detail")
        info.update(
            post=did,
            publish_statuses=[200, 200],
            published_version=int(requests[0][1]),
            same_key=True,
            new_actions=actions,
            new_receipts=receipts,
            public_hits=1,
            code_intact=True,
        )
        print(
            f"[{width}] one post after lost response and retry, testing revoked session", flush=True
        )
        # Use a complete, unpublished control draft too, so a false positive
        # cannot be caused by the first draft having already been published.
        control = a.request.post(
            API + "/drafts",
            headers=write_headers(a, origin),
            data={
                "kind": "article",
                "title": "退出后应保留的私稿",
                "bodyMarkdown": "仅验证会话撤销",
                "boardId": board,
            },
        )
        assert control.status == 201
        control_id = control.json()["draftId"]
        replay = pw.request.new_context(
            base_url=origin, ignore_https_errors=True, storage_state=a.context.storage_state()
        )
        resources.callback(replay.dispose)
        assert replay.get(API + "/drafts/" + control_id).status == 200
        old_headers = write_headers(a, origin, control.json()["version"])
        retry_headers = {
            **old_headers,
            "Idempotency-Key": requests[0][0],
            "X-Draft-Version": requests[0][1],
        }
        logout(a)
        assert replay.post(publication, headers=retry_headers).status == 401
        assert (
            replay.post(API + "/drafts/" + control_id + "/publication", headers=old_headers).status
            == 401
        )
        assert stack.count("posts", "publication_state='public'") == public + 1
        assert stack.count("publication_actions", "kind='post'") == initial_actions + 1
        assert stack.count("posts", f"id={int(control_id)} AND publication_state='draft'") == 1
        assert not errors, errors
        info.update(
            revoked_retry=401,
            revoked_new_publish=401,
            control_still_private=True,
            public_counts=[public, public + 1, public + 1],
        )

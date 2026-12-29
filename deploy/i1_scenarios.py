"""Exercise I1 using only a throwaway demo database and generated credentials."""

import argparse
import datetime as dt
import json
import os
import secrets
import tempfile
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import expect, sync_playwright

from .i1_browser import API, button, field, get, sign_in, write_headers
from .i1_demo import Stack, run


def start_demo(stack):
    # Keep the random loopback port, isolated volume and TLS directory of Stack.
    stack.env["DATABASE_URL"] = stack.env["DATABASE_URL"].replace("//app:", "//demo_app:") + "_demo"
    stack.env["MIGRATION_DATABASE_URL"] += "_demo"
    with (stack.root / "local.yaml").open("a", encoding="utf-8") as config:
        config.write(
            "  db:\n    environment:\n      POSTGRES_DB: devforum_demo\n"
            "    healthcheck:\n      test: [CMD, pg_isready, -h, 127.0.0.1, -U, postgres, -d, devforum_demo]\n"
        )
    stack.compose("up", "-d", "--build", "--wait")
    password = secrets.token_urlsafe(24)
    seed = ("exec", "-T", "-w", "/srv", "api", "python", "-m", "backend.samples.demo")
    stack.env["DEVFORUM_SEED_PASSWORD"] = password
    stack.compose(*seed[:2], "-e", "DEVFORUM_SEED_PASSWORD", *seed[2:], "--init")
    del stack.env["DEVFORUM_SEED_PASSWORD"]
    return password, json.loads(stack.compose(*seed, "--verify"))


def pagination(page):
    page.goto("/")
    expect(page.locator(".pager .count")).to_have_text("共 60 条")
    links = page.locator(".results h2 a")
    expect(links).to_have_count(10)
    first = links.evaluate_all("rows => rows.map(a => a.id)")
    button(page, "下一页").click()
    expect(page.locator('.pager [aria-current="page"]')).to_have_text("2")
    second = links.evaluate_all("rows => rows.map(a => a.id)")
    assert len(set(first + second)) == 20
    links.nth(4).click()
    page.locator("#post-start > h1").wait_for()
    page.go_back()
    expect(page.locator("#" + second[4])).to_be_focused()
    expect(page.locator('.pager [aria-current="page"]')).to_have_text("2")
    page.get_by_role("searchbox").fill("性能")
    button(page, "搜索").click()
    expect(page.locator(".pager .count")).to_have_text("共 29 条")
    expect(page.locator('.pager [aria-current="page"]')).to_have_text("1")
    return {"distinct_first_two_pages": 20, "restored_focus": second[4], "search_total": 29}


def adoption(asker, reader, origin):
    (question,) = get(asker, "/posts?q=" + quote("游标该怎么写"))["items"]
    post = question["id"]
    path = API + "/questions/" + post + "/adoption"
    asker.goto("/posts/" + post)
    expect(asker.locator("#answer-1 mark")).to_be_visible()
    for n in (3, 2):
        with asker.expect_response("**" + path) as event:
            button(asker.locator(f"#answer-{n}"), "采纳此答案").click()
        assert event.value.ok and event.value.json()["answerNo"] == n
        if n == 3:
            key = event.value.request.headers["idempotency-key"]
            receipt = event.value.json()
        expect(asker.locator(f"#answer-{n} mark")).to_be_visible()
        expect(asker.locator("#answers mark")).to_have_count(1)
    rejected = reader.request.put(path, headers=write_headers(reader, origin), data={"answerNo": 1})
    assert rejected.status == 403
    headers = write_headers(asker, origin)
    headers["Idempotency-Key"] = key
    replay = asker.request.put(path, headers=headers, data={"answerNo": 3})
    assert replay.ok and replay.json() == receipt
    asker.reload()
    expect(asker.locator("#answer-2 mark")).to_be_visible()
    expect(asker.locator("#answers mark")).to_have_count(1)
    return {"question": post, "choices": [1, 3, 2], "other_member": 403, "replay": 3, "current": 2}


def recommend(page, url):
    page.goto("/submit")
    page.get_by_label("稿件类型").select_option("external")
    field(page, "boardId").select_option(label="数据库")
    field(page, "title").fill("用 EXPLAIN 读懂 PostgreSQL 的查询执行计划")
    field(page, "source").fill("PostgreSQL")
    field(page, "originalUrl").fill(url)
    field(page, "reason").fill("核对查询计划中的行数估算与实际耗时。")
    with page.expect_response("**/api/v1/recommendations") as event:
        button(page, "提交外链推荐").click()
    assert event.value.ok, event.value.status
    result = event.value.json()
    assert result["outcome"] == "linked"
    expect(page.locator(".receipt-summary strong")).to_have_text("已关联已有原文")
    page.reload()
    expect(page.locator(".receipt-summary strong")).to_have_text("已关联已有原文")
    expect(page.locator(".receipt-summary a")).to_have_attribute(
        "href", "/posts/" + result["postId"]
    )
    return result["postId"]


def intake(reader, admin):
    base = "https://www.postgresql.org/docs/"
    linked = recommend(reader, base + "current/using-explain.html?utm_source=forum#top")
    assert recommend(reader, base + "18/using-explain.html") == linked
    assert get(reader, "/posts?page=1")["total"] == 60
    admin.goto("/admin/intake")
    queue = admin.locator(".candidate")
    expect(queue).to_have_count(4)
    outcomes = {}
    for index, (keyword, action, expected) in enumerate(
        [
            ("CSS", "link", "linked"),
            ("PyTorch", "approve", "published"),
            ("asyncio", "return", "returned"),
        ]
    ):
        queue.filter(has_text=keyword).click()
        expect(admin.locator("#decision-heading")).to_contain_text(keyword)
        if action == "link":
            button(admin, "选择关联").click()
        else:
            admin.locator("form.review select").select_option(action)
        admin.locator("form.review textarea").fill(
            "复验原文归属与版本差异，退回项需补充语言版本说明。"
        )
        button(admin, "核对裁定").click()
        with admin.expect_response("**/candidates/*/decision") as result:
            button(admin, "确认裁定").click()
        assert result.value.ok and result.value.json()["outcome"] == expected
        expect(queue).to_have_count(3 - index)
        outcomes[keyword] = expected
    reader.goto("/receipts")
    returned = reader.locator("main li").filter(has_text="asyncio")
    expect(returned).to_contain_text("已退回")
    returned.locator("a").first.click()
    reader.get_by_text("查看已保存的草稿").click()
    expect(field(reader, "title")).to_be_editable()
    assert get(reader, "/posts?page=1")["total"] == 61
    return {
        "linked_post": linked,
        "reviews": outcomes,
        "draft_editable": True,
        "public": [60, 60, 61],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to keep assertions enabled")
    sha = run("git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}")
    args.out.mkdir(exist_ok=False, parents=True)
    report = {"commit": sha, "started": dt.datetime.now().astimezone().isoformat(), "passed": False}
    with tempfile.TemporaryDirectory(prefix="i1-recheck-") as folder, sync_playwright() as pw:
        stack = Stack(Path(folder), sha)
        print("Isolated demo", stack.project, sha, flush=True)
        try:
            password, report["seed"] = start_demo(stack)
            browser = pw.chromium.launch(headless=True, executable_path=os.getenv("I1_CHROMIUM"))
            report["chromium"] = browser.version
            errors = []

            def member(login, width):
                page = browser.new_page(
                    base_url=stack.origin,
                    ignore_https_errors=True,
                    viewport={"width": width, "height": 900},
                )
                page.set_default_timeout(12000)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                sign_in(page, (login, password), register=False)
                return page

            reader = member("reader", 360)
            asker = member("asker", 1280)
            admin = member("admin", 1280)
            report["pagination"] = {360: pagination(reader), 1280: pagination(asker)}
            print("Pagination PASS", flush=True)
            report["adoption"] = adoption(asker, reader, stack.origin)
            asker.locator("#answers").screenshot(path=args.out / "adoption.png")
            print("Adoption PASS", flush=True)
            report["intake"] = intake(reader, admin)
            admin.screenshot(path=args.out / "review.png", full_page=True)
            print("Intake PASS", flush=True)
            assert not errors, errors
            browser.close()
            report["passed"] = True
        finally:
            stack.compose("down", "--volumes", "--rmi", "local")
            report["cleanup"] = True
            report["finished"] = dt.datetime.now().astimezone().isoformat()
            (args.out / "scenarios.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )


if __name__ == "__main__":
    main()

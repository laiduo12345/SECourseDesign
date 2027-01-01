"""Recent demo interactions run through the application's own write paths."""

from contextlib import nullcontext
from secrets import token_urlsafe
from types import SimpleNamespace

from fastapi import Request
from pydantic import SecretStr
from sqlalchemy import text

from backend.app import governance, inbox
from backend.app.community.adoption import adopt
from backend.app.community.discussion import CommentInput, contribute
from backend.app.dedup import UrlDedupPolicy
from backend.app.drafts import repository as drafts
from backend.app.drafts.models import Draft
from backend.app.identity import guards, repository
from backend.app.intake import review
from backend.app.intake.models import IntakeDecision, Recommendation, SeedBatch, SeedRow
from backend.app.intake.service import accept_input
from backend.app.tags import replace_tags

BATCH_REASON = "DevForum 演示库 · 工程实践入门读物"


class Activity:
    def __init__(self, db):
        self.db = db
        self.people = dict(db.execute(text("SELECT login,id FROM members")).all())
        self.posts = dict(db.execute(text("SELECT slug,post_id FROM demo_posts")).all())
        self.tokens = {}
        # HTTP handlers open their own contexts. Join them to the seed transaction
        # so a failed verification also rolls back receipts, sessions and audit.
        self.state = SimpleNamespace(
            engine=SimpleNamespace(begin=lambda: nullcontext(db)),
            intake_policy=UrlDedupPolicy(),
            settings=SimpleNamespace(
                public_origin="https://localhost",
                csrf_secret=SecretStr(token_urlsafe(32)),
            ),
        )

    def request(self, login, key):
        if login not in self.tokens:
            self.tokens[login] = token_urlsafe(32)
            repository.issue(self.db, self.people[login], self.tokens[login], 1)
        token = self.tokens[login]
        headers = [
            (b"origin", self.state.settings.public_origin.encode()),
            (b"idempotency-key", key.encode()),
            (b"cookie", f"{guards.SESSION}={token}".encode()),
        ]
        request = Request({"type": "http", "app": self, "headers": headers})
        headers.append(
            (b"x-csrf-token", guards.csrf(request, guards.SESSION, token).encode())
        )
        return request

    def run(self):
        self.links()
        self.discussions()
        self.close_sessions()

    def close_sessions(self):
        # Temporary sessions must never survive the import.
        for token in self.tokens.values():
            self.db.execute(
                text("DELETE FROM sessions WHERE token_hash=:digest"),
                {"digest": repository.digest(token)},
            )

    def recommend(self, login, key, item, expected, *, draft=False):
        version = None
        if draft:
            content = Draft(
                kind="external",
                **item.model_dump(exclude={"summary"}, exclude_none=True),
            )
            saved = drafts.save(self.db, self.people[login], None, content)
            item.draftId, version = saved.draftId, saved.version
        receipt = accept_input(
            self.db,
            key,
            item,
            policy=self.state.intake_policy,
            request=self.request(login, key),
            draft_version=version,
        )
        if receipt.outcome != expected:
            raise RuntimeError(f"{key} 应为 {expected}，实际为 {receipt.outcome}")
        return receipt

    def links(self):
        rows = self.db.execute(
            text("""
            SELECT d.*, b.id AS board_id,
                   now()-make_interval(days=>age_days, mins=>mod(hashtext(slug),480)) AS stamp
            FROM demo_links d
            JOIN boards b ON b.name=d.board ORDER BY slug
        """)
        ).all()
        items = {
            r.slug: {
                "boardId": str(r.board_id),
                "source": r.source,
                "title": r.title,
                "originalUrl": r.url,
            }
            for r in rows
        }
        batch = SeedBatch(
            reason=BATCH_REASON,
            items=[
                SeedRow(rowKey=r.slug, **items[r.slug]) for r in rows if not r.login
            ],
        )
        review.import_seed_batch(self.request("admin", "reading"), "reading", batch)
        for row in rows:
            if row.login:
                item = Recommendation(
                    **items[row.slug], summary=row.summary, reason=row.summary
                )
                self.recommend(row.login, row.slug, item, "published")
            # Keep historical posts spread across the feed. Audit time is the import time.
            post = self.db.execute(
                text("""
                UPDATE posts SET created_at=:stamp, published_at=:stamp, updated_at=:stamp
                WHERE title=:title AND kind='external' AND publication_state='public'
                RETURNING id
            """),
                {"title": row.title, "stamp": row.stamp},
            ).scalar_one()
            replace_tags(self.db, post, row.tags.split(","))

        for row in self.db.execute(text("SELECT * FROM demo_reviews ORDER BY slug")):
            data = items[row.slug].copy()
            data.update(originalUrl=row.url, title=data["title"] + row.suffix)
            item = Recommendation(**data, reason=row.note)
            receipt = self.recommend(
                "reader",
                "review-" + row.slug,
                item,
                "pending",
                draft=row.slug == "tasks",
            )
            if row.decision:
                decision = {"action": row.decision, "reason": row.note}
                if row.decision == "link":
                    rid = self.db.execute(
                        text("""
                        SELECT resource_id FROM resource_addresses WHERE normalized_url=:url
                    """),
                        {"url": items[row.slug]["originalUrl"]},
                    ).scalar_one()
                    decision["resourceId"] = str(rid)
                key = "decision-" + row.slug
                review.decide(
                    self.request("admin", key),
                    int(receipt.candidateId),
                    IntakeDecision.model_validate(decision),
                    key,
                )

        plan = items["plan"]
        alias = self.db.scalar(text("SELECT url FROM demo_reviews WHERE slug='plan'"))
        for key, url in (
            ("repeat", plan["originalUrl"]),
            ("tracking", plan["originalUrl"] + "?utm_source=forum#top"),
            ("alias", alias),
        ):
            item = Recommendation(
                **{**plan, "originalUrl": url}, reason="补充执行计划的阅读材料。"
            )
            self.recommend("reader", key, item, "linked")

    def discussions(self):
        for slug in ("db7", "db9", "fe6", "fe7", "be8", "ops5", "ai6"):
            post = self.posts[slug]
            author = self.db.scalar(
                text("SELECT author_id FROM posts WHERE id=:p"), {"p": post}
            )
            if slug == "db7":
                adopt(self.db, author, post, "initial", 2)
            adopt(self.db, author, post, "choose", 1)

        def comment(slug, login, body):
            return contribute(
                self.db,
                self.people[login],
                self.posts[slug],
                f"recent-{slug}-{login}",
                CommentInput(body=body),
            )["commentId"]

        ad = comment("db1", "sun", "代做整套课程项目，私信领取报价。")
        hidden = comment("db5", "river", "限时推广，加入群聊即可领取付费课程兑换码。")
        comment(
            "db1", "reader", "按这个顺序调整后，我在计划里也找不到额外的排序节点了。"
        )
        comment("db7", "maple", "记得测最后一页只有一条的情况。")
        comment("db7", "reader", "我试了相同时间的五篇文章，用复合游标就能完整翻完。")
        comment("be1", "expert", "幂等键过期时间要覆盖客户端的重试窗口。")
        comment("be1", "reader", "我的表单现在会在提交成功后才清空原来的键。")
        comment("fe4", "moss", "手动加载还有一个好处，屏幕阅读器可以播报新增条数。")
        comment("fe3", "author", "我会把校验失败的字段名记下来，排查起来方便。")
        comment("ai6", "kite", "可以再试试让同一来源在第一屏最多出现两次。")

        def report(key, data, action=None, reason=None):
            result = governance.report(self.request("reader", key), key, data)
            if action:
                key = "close-" + key
                governance.close(
                    self.request("moderator", key),
                    key,
                    result["reportId"],
                    governance.Close(action=action, reason=reason),
                )

        report(
            "spam",
            governance.CommentReport(
                commentId=ad,
                category="广告",
                description="回复在招揽代写业务，与索引讨论无关。",
            ),
        )
        report(
            "off-topic",
            governance.PostReport(
                postId=str(self.posts["be7"]),
                category="板块归属",
                description="是否更适合工程实践板块？",
            ),
        )
        report(
            "promo",
            governance.CommentReport(
                commentId=hidden,
                category="广告",
                description="在技术讨论里推广付费群聊。",
            ),
            "hide_comment",
            "推广内容与索引讨论无关，隐藏该回复。",
        )
        report(
            "review",
            governance.PostReport(
                postId=str(self.posts["db2"]),
                category="内容疑问",
                description="示例会不会阻塞其他连接？",
            ),
            "dismiss",
            "正文说明了独立实验与回滚步骤，保留讨论。",
        )

        events = self.db.scalars(
            text("""
            SELECT event_key FROM inbox_items WHERE member_id=:id
            ORDER BY delivered_at, event_key LIMIT 2
        """),
            {"id": self.people["reader"]},
        ).all()
        for action, event in zip(("archive", "read"), events, strict=True):
            inbox.mark(
                self.request("reader", action),
                action,
                inbox.Single(eventKey=event, action=action),
            )

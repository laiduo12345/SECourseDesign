"""First installation only. The caller owns the complete database transaction."""

from base64 import urlsafe_b64encode
import hmac
import json

from sqlalchemy import text

from backend.app import curation, features
from backend.app.featured_lists import publish_list
from backend.app.feed_identity import feed_fingerprint
from backend.app.harvest import catalog
from backend.app.harvest.models import NewSource
from backend.app.intake.harvest import accept_item
from backend.app.intake.models import IntakeDecision
from backend.app.intake.review import decide
from backend.samples import demo
from backend.samples.demo_activity import Activity
from backend.samples.tables import DATA_TABLES

ORIGIN = "https://devforum.wyrnm.top"
FIXED_URL = ORIGIN + "/health/feed.rss"
SAMPLE_URL = "https://sample.example.invalid/i2/feed.rss"
MARKER = "devforum/online/i2/v1"
FEEDS = (
    ("美团技术团队", "工程实践", "rss", "https://tech.meituan.com/rss.xml"),
    ("Go 官方博客", "后端工程", "atom", "https://go.dev/blog/feed.atom"),
    ("web.dev", "前端开发", "rss", "https://web.dev/static/blog/feed.xml"),
    ("PingCAP TiDB", "数据库", "rss", "https://www.pingcap.com/blog/feed/"),
    ("Docker 官方博客", "DevOps 与部署", "rss", "https://www.docker.com/feed/"),
    ("Microsoft Research", "人工智能", "rss", "https://www.microsoft.com/en-us/research/feed/"),
)


def password_for(key: bytes, login: str) -> str:
    """Use an independent domain per account, with a master key stored off-database."""
    payload = ("devforum/online/password/v1/" + login).encode("ascii")
    return urlsafe_b64encode(hmac.digest(key, payload, "sha256")).decode("ascii").rstrip("=")


def marker(db):
    return db.execute(
        text("""
            SELECT after_data FROM audit_logs
            WHERE task_key=:key AND target_kind='deployment' AND action='initialize'
        """),
        {"key": MARKER},
    ).scalar_one_or_none()


def _source(activity, key, name, board, protocol, url, *, enabled):
    board_id = activity.db.execute(
        text("SELECT id FROM boards WHERE name=:board"), {"board": board}
    ).scalar_one()
    config = NewSource(
        name=name, feedUrl=url, protocol=protocol, domain=board,
        defaultBoardId=str(board_id) if url != FIXED_URL else None,
        reputation=0, intervalMinutes=1440, policy="review", enabled=enabled,
    )
    return int(catalog.new_source(activity.request("admin", key), config, key).sourceId)


def _example_batch(activity):
    """Two synthetic inputs, with no request to a real subscription or the smoke feed."""
    db = activity.db
    source = _source(
        activity, "online-example", "演示样本（离线）", "工程实践",
        "rss", SAMPLE_URL, enabled=False,
    )
    run = db.execute(
        text("""
            INSERT INTO harvest_runs (source_id, batch_key, status)
            VALUES (:source, 'demo/i2/first', 'running') RETURNING id
        """),
        {"source": source},
    ).scalar_one()
    board = db.scalar(text("SELECT default_board_id FROM sources WHERE id=:id"), {"id": source})
    for slug, title in (("replay", "演示样本 · 如何比对重放前后的回执"),
                        ("broken", "演示样本 · 缺少复现步骤的排查记录")):
        snapshot = {
            "title": title, "originalUrl": "https://sample.example.invalid/i2/" + slug,
            "domain": "工程实践", "boardId": str(board), "source": "演示样本（离线）",
            "feedFingerprint": feed_fingerprint("rss", SAMPLE_URL),
        }
        db.execute(
            text("""
                INSERT INTO harvest_items(run_id,input_key,snapshot)
                VALUES (:run,:key,CAST(:data AS jsonb))
            """),
            {"run": run, "key": slug, "data": json.dumps(snapshot)},
        )
        receipt = accept_item(db, run, slug)
        if receipt.outcome != "pending":
            raise RuntimeError("演示条目未进入审核队列")
        if slug == "broken":
            key = "online-return"
            decide(activity.request("admin", key), int(receipt.candidateId),
                   IntakeDecision.model_validate({"action": "return", "reason": "请补充复现步骤。"}), key)
    db.execute(
        text("UPDATE harvest_runs SET status='completed', finished_at=clock_timestamp() WHERE id=:run"),
        {"run": run},
    )
    return run


def _curate(activity):
    activity.state.vote_hooks = curation.VoteHooks()
    for slug, reason in (
        ("be1", "从请求重试到数据库唯一约束，给出了可复现的防重复发布步骤。"),
        ("fe2", "用窄屏与键盘操作验证布局，便于读者在项目中复验。"),
        ("ai1", None),
    ):
        post = activity.posts[slug]
        for login in ("maple", "reader", "pine"):
            key = f"online-vote-{slug}"
            curation.change_vote(
                activity.db, activity.people[login], post, key,
                curation.Vote(direction="positive"), hooks=activity.state.vote_hooks,
                request=activity.request(login, key),
            )
        if reason:
            key = f"online-feature-{slug}"
            features.decide_feature(
                str(post), features.FeatureDecision(action="approve", reason=reason),
                key, activity.request("admin", key),
            )
    publish_list(activity.db, MARKER)


def initialize(db, key: bytes) -> bool:
    db.execute(text("SELECT pg_advisory_xact_lock(145, 1)"))
    if marker(db) is not None:
        return False
    # The public API must not accept its first registration during the empty check.
    db.exec_driver_sql("LOCK TABLE members, boards, sources, tags IN SHARE ROW EXCLUSIVE MODE")
    if db.scalar(text("SELECT " + " OR ".join(f"EXISTS (SELECT FROM {t})" for t in DATA_TABLES))):
        raise RuntimeError("拒绝初始化无线上标记的非空库")
    demo.populate_accounts(db, lambda login: password_for(key, login))
    activity = Activity(db)
    sample = _example_batch(activity)
    _curate(activity)
    fixed = _source(activity, "online-fixed", "部署验收（固定测试源）", "工程实践",
                    "rss", FIXED_URL, enabled=False)
    real = [
        _source(activity, f"online-feed-{index}", *feed, enabled=True)
        for index, feed in enumerate(FEEDS)
    ]
    # Let the first fixed check go through before slow third-party fetches.
    # Further scans follow the standard scheduler and the configured interval.
    db.execute(
        text("UPDATE sources SET next_run_at=clock_timestamp()+interval '30 seconds' WHERE id=ANY(:ids)"),
        {"ids": real},
    )
    activity.close_sessions()
    checks = db.execute(text("""
        SELECT (SELECT count(*) FROM posts WHERE publication_state='public'),
               (SELECT count(*) FROM vote_submissions WHERE status='effective'),
               (SELECT count(*) FROM placements),
               (SELECT count(*) FROM intake_records WHERE run_id=:run AND initial_outcome='pending'),
               (SELECT count(*) FROM sources WHERE enabled AND policy='review' AND interval_minutes=1440),
               (SELECT count(*) FROM sessions)
    """), {"run": sample}).one()
    if tuple(checks) != (60, 9, 2, 2, len(FEEDS), 0):
        raise RuntimeError("线上演示数据校验失败")
    db.execute(
        text("""
            INSERT INTO audit_logs(task_key,target_kind,target_key,action,before_data,after_data,reason)
            VALUES (:key,'deployment','i2','initialize','{}',CAST(:data AS jsonb),
                    '首次装载线上演示数据，离线样本与真实采集分开记录')
        """),
        {"key": MARKER, "data": json.dumps({"sampleRun": sample, "fixed": fixed, "real": real})},
    )
    return True

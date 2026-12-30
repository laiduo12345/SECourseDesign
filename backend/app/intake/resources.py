"""Address and candidate changes share the caller's READ COMMITTED transaction."""

from decimal import Decimal

from sqlalchemy import Connection, text

from .. import community
from ..drafts import repository
from ..drafts.models import Draft
from ..errors import Rejected
from . import versions
from .policy import DedupPolicy, Match
from .records import Submission

# Leave room for tuple overhead in the unique B-tree on 8 KiB PostgreSQL pages.
MAX_NORMALIZED_URL_BYTES = 2600


def lock_address(
    db: Connection, policy: DedupPolicy, raw: str
) -> tuple[int, int | None]:
    try:
        url = policy.normalize(raw)
    except ValueError as exc:
        raise Rejected(422, "INVALID_INPUT", "请提供有效的 HTTP(S) 原文地址。") from exc
    if len(url.encode("utf-8")) > MAX_NORMALIZED_URL_BYTES:
        raise Rejected(
            422,
            "INVALID_INPUT",
            f"规范化后的原文地址不能超过 {MAX_NORMALIZED_URL_BYTES} 个 UTF-8 字节。",
        )
    address = policy.lookup(db, url)
    if address is None:
        db.execute(
            text("""
                INSERT INTO resource_addresses (normalized_url) VALUES (:url)
                ON CONFLICT (normalized_url) DO NOTHING
            """),
            {"url": url},
        )
    # A concurrent INSERT may have won. Only the next statement sees its commit.
    row = db.execute(
        text("""
            SELECT id, resource_id FROM resource_addresses
            WHERE normalized_url = :url FOR UPDATE
        """),
        {"url": url},
    ).one_or_none()
    if row is None or (address is not None and address != row.id):
        raise Rejected(503, "DEDUP_UNAVAILABLE", "地址归属已变化，请重试。")
    return row.id, row.resource_id


def compare_for_publication(
    db: Connection, policy: DedupPolicy | None, title: str, summary: str | None
) -> list[Match]:
    """Every new resource holds this lock from the final scan through commit."""
    if policy is None:
        raise Rejected(503, "DEDUP_UNAVAILABLE", "外链查重暂不可用，请稍后重试。")
    # Take a fresh READ COMMITTED snapshot in the query *after* the lock.
    db.execute(text("SELECT pg_advisory_xact_lock(78, 1)"))
    matches = policy.matches(db, title, summary)
    if matches is None or any(not 0 < m.intersection <= m.union for m in matches):
        raise Rejected(503, "DEDUP_UNAVAILABLE", "查重结果无效，请稍后重试。")
    return matches


def pending_candidate(
    db: Connection, policy: DedupPolicy, address: int | None, submission: Submission
) -> int | None:
    candidate = db.scalar(
        text("""
            SELECT id FROM candidates WHERE address_id = :address AND status = 'pending'
            FOR UPDATE
        """),
        {"address": address},
    )
    if candidate is None:
        matches = compare_for_publication(
            db,
            policy,
            submission.data.get("title") or "",
            submission.data.get("summary"),
        )
        reasons = [
            "待补有效原文链接" if address is None else "",
            submission.review_reason,
            match_evidence(matches),
        ]
        if not any(reasons):
            return None
        candidate = _create_candidate(
            db, address, submission, "，".join(filter(None, reasons))
        )
        if matches:
            record_matches(db, candidate, matches)
    else:
        # A reviewer who saw fewer inputs must refresh before a batch decision.
        db.execute(
            text("UPDATE candidates SET review_version = review_version + 1 WHERE id = :id"),
            {"id": candidate},
        )
    if submission.draft_id is not None:
        params = {"candidate": candidate, "draft": submission.draft_id}
        db.execute(
            text("""
                INSERT INTO candidate_drafts (candidate_id, draft_id) VALUES (:candidate, :draft)
            """),
            params,
        )
        db.execute(
            text("""
                UPDATE posts SET publication_state = 'pending', draft_version = draft_version + 1,
                    updated_at = clock_timestamp() WHERE id = :draft
            """),
            params,
        )
    return candidate


def match_evidence(matches: list[Match]) -> str:
    return "，".join(
        f"原文 {m.resource_id} 命中 {m.intersection}/{m.union}" for m in matches
    )


def _create_candidate(
    db: Connection, address: int | None, submission: Submission, reason: str
) -> int:
    return db.execute(
        text("""
            INSERT INTO candidates
                (address_id, origin_draft_id, origin_source_id, title, summary, review_reason)
            VALUES (:address, :draft, :source, :title, :summary, :reason) RETURNING id
        """),
        {
            "address": address,
            "draft": submission.draft_id,
            "source": submission.source_id,
            "title": submission.data.get("title") or None,
            "summary": submission.data.get("summary"),
            "reason": reason,
        },
    ).scalar_one()


def record_matches(db: Connection, candidate: int, matches: list[Match]) -> None:
    db.execute(
        text("""
            INSERT INTO candidate_matches (candidate_id, resource_id, similarity, matched_revision)
            VALUES (:candidate, :resource, :similarity, :revision)
        """),
        [
            {
                "candidate": candidate,
                "resource": m.resource_id,
                "similarity": Decimal(m.intersection) / m.union,
                "revision": m.revision,
            }
            for m in matches
        ],
    )


def publish_new(db: Connection, submission: Submission, address: int) -> int:
    data = submission.data
    title = data["title"]
    resource = versions.create(db, submission.source_id, data)
    db.execute(
        text("""
            UPDATE resource_addresses SET resource_id = :resource, address_role = 'primary'
            WHERE id = :address
        """),
        {"resource": resource, "address": address},
    )
    if submission.seed_id is not None or submission.run_id is not None:
        community.publish_seed(db, int(data["boardId"]), title, resource)
    else:
        draft = submission.draft_id
        if draft is None:
            # A direct submission needs a post only for the published outcome.
            content = Draft(
                kind="external",
                title=title,
                boardId=data["boardId"],
                originalUrl=data["originalUrl"],
                source=data["source"],
                reason=data["reason"],
            )
            draft = int(repository.save(db, submission.operator, None, content).draftId)
        community.publish(
            db, submission.operator, draft, submission.key, external=(resource, 1)
        )
    return resource

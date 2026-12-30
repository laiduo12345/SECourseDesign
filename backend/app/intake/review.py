"""Administrator seed batches and the shared single-candidate review transaction.

Seed rows reuse :func:`app.intake.service.accept_input`; review decisions update
the candidate, address, drafts, receipts, decision and audit row in one
transaction.  All queries use the caller-owned connection; no function commits.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import Connection, bindparam, text
from sqlalchemy.engine import RowMapping

from .. import community
from ..community.shared import identifier, recheck_writer, writer
from ..drafts import repository
from ..drafts.models import Draft
from ..drafts.repository import lock_member
from ..errors import Rejected
from ..feed_identity import feed_fingerprint
from ..identity.guards import forbidden, require_member
from ..receipts import Receipt as RequestReceipt
from . import records, resources, versions
from .models import (
    ApproveReturn,
    BatchResult,
    Candidate,
    CandidateInput,
    CandidateMatch,
    CandidatesPage,
    HarvestInput,
    IntakeDecision,
    LinkDecision,
    MemberInput,
    SeedBatch,
    SeedInput,
    SeedItem,
)
from .models import Receipt as IntakeReceipt
from .policy import DedupPolicy
from .service import accept_input, eligible_for_external


def _require_admin(db: Connection, member: int, *, lock: bool = False) -> None:
    suffix = " FOR SHARE" if lock else ""
    if db.scalar(
        text(
            "SELECT 1 FROM member_roles WHERE member_id = :member "
            "AND role_code = 'admin'" + suffix
        ),
        {"member": member},
    ) is None:
        raise forbidden()


def _validate_seed_batch(db: Connection, request: Request, batch: SeedBatch) -> None:
    policy = request.app.state.intake_policy
    if policy is None:
        raise Rejected(503, "DEDUP_UNAVAILABLE", "外链查重暂不可用，请稍后重试。")
    board_ids: set[int] = set()
    for row in batch.items:
        try:
            canonical = policy.normalize(row.originalUrl)
        except ValueError as exc:
            raise Rejected(422, "INVALID_INPUT", "请提供有效的 HTTP(S) 原文地址。") from exc
        if len(canonical.encode("utf-8")) > resources.MAX_NORMALIZED_URL_BYTES:
            raise Rejected(
                422,
                "INVALID_INPUT",
                f"规范化后的原文地址不能超过 {resources.MAX_NORMALIZED_URL_BYTES} 个 UTF-8 字节。",
            )
        board_ids.add(identifier(row.boardId))
    for board_id in sorted(board_ids):
        if db.scalar(text("SELECT id FROM boards WHERE id = :id"), {"id": board_id}) is None:
            raise Rejected(404, "NOT_FOUND", "板块不存在。")


def _ensure_seed_batch(
    db: Connection, member: int, key: str, batch: SeedBatch
) -> int:
    """Create or replay the batch row; the request key is bound to the batch id."""
    receipt = RequestReceipt(member, "importSeed", "seed-imports", key)
    payload = batch.model_dump()
    prior = receipt.replay(db, payload)
    if prior is not None:
        seed_id = int(prior["seedId"])
        owner = db.scalar(
            text("SELECT operator_id FROM seed_imports WHERE id = :id"),
            {"id": seed_id},
        )
        if owner != member:
            raise Rejected(409, "STATE_CONFLICT", "种子批次归属已变化。")
        return seed_id

    seed_id = db.execute(
        text("""
            INSERT INTO seed_imports (operator_id, reason)
            VALUES (:member, :reason) RETURNING id
        """),
        {"member": member, "reason": batch.reason},
    ).scalar_one()
    receipt.record(db, payload, {"seedId": str(seed_id)})
    return seed_id


def import_seed_batch(request: Request, key: str, batch: SeedBatch) -> BatchResult:
    """Create/reuse one batch, then let every row commit in its own transaction."""
    state = request.app.state
    with state.engine.begin() as db:
        member = writer(db, request, key)
        _require_admin(db, member)
        _validate_seed_batch(db, request, batch)
        lock_member(db, member)
        _require_admin(db, member, lock=True)
        recheck_writer(db, member, request)
        batch_id = _ensure_seed_batch(db, member, key, batch)
        recheck_writer(db, member, request)

    receipts = []
    for row in batch.items:
        item = SeedItem(**row.model_dump(exclude={"rowKey"}))
        with state.engine.begin() as db:
            # The batch transaction released its locks. Each row verifies the
            # admin grant in accept_input and the session again after waiting.
            lock_member(db, member)
            recheck_writer(db, member, request)
            receipt = accept_input(
                db,
                row.rowKey,
                item,
                seed_id=batch_id,
                policy=state.intake_policy,
            )
            recheck_writer(db, member, request)
        receipts.append(receipt)
    return BatchResult(receipts=receipts)


def list_candidates(
    db: Connection,
    *,
    source_id: int | None,
    status: str | None,
    q: str | None,
    cursor: int | None,
    limit: int,
    candidate_id: int | None = None,
) -> CandidatesPage:
    if q and "\x00" in q:
        raise Rejected(422, "INVALID_INPUT", "搜索关键词无效。")
    rows = db.execute(
        text("""
            WITH first_input AS (
                SELECT DISTINCT ON (COALESCE(original_candidate_id, candidate_id))
                       COALESCE(original_candidate_id, candidate_id) AS candidate_id,
                       original_url, submitted_data
                FROM intake_records
                WHERE candidate_id IS NOT NULL
                ORDER BY COALESCE(original_candidate_id, candidate_id), id
            )
            SELECT c.id, c.status, c.title, c.summary, c.review_reason,
                   c.merged_into, c.origin_source_id, c.address_id,
                   c.review_version, c.review_source,
                   CASE WHEN c.origin_source_id IS NOT NULL OR c.review_board_id IS NOT NULL
                        THEN ra.normalized_url ELSE COALESCE(fi.original_url, ra.normalized_url)
                   END AS original_url,
                   CASE WHEN c.review_board_id IS NOT NULL THEN c.review_board_id::text
                        WHEN fi.submitted_data->>'boardId' ~ '^[1-9][0-9]*$'
                        THEN fi.submitted_data->>'boardId' END AS board_id,
                   COALESCE(c.attribution, NULLIF(fi.submitted_data->>'authorName', '')) AS attribution,
                   CASE WHEN c.origin_source_id IS NULL
                        THEN NULLIF(fi.submitted_data->>'reason', '') END AS submitted_reason
            FROM candidates c
            LEFT JOIN first_input fi ON fi.candidate_id = c.id
            LEFT JOIN resource_addresses ra ON ra.id = c.address_id
            WHERE (CAST(:candidate AS bigint) IS NULL OR c.id = :candidate)
              AND (CAST(:source AS bigint) IS NULL OR c.origin_source_id = CAST(:source AS bigint))
              AND (CAST(:status AS text) IS NULL OR c.status = CAST(:status AS text))
              AND (
                    CAST(:q AS text) IS NULL
                    OR strpos(lower(c.title), lower(CAST(:q AS text))) > 0
                    OR strpos(lower(c.summary), lower(CAST(:q AS text))) > 0
                  )
              AND (CAST(:cursor AS bigint) IS NULL OR c.id < CAST(:cursor AS bigint))
            ORDER BY c.id DESC
            LIMIT :size
        """),
        {
            "candidate": candidate_id,
            "source": source_id,
            "status": status,
            "q": q,
            "cursor": cursor,
            "size": limit + 1,
        },
    ).mappings().all()

    page_rows = rows[:limit]
    ids = [row["id"] for row in page_rows]
    matches: dict[int, list[CandidateMatch]] = {}
    inputs: dict[int, list[CandidateInput]] = {}
    if ids:
        match_rows = db.execute(
            text("""
                SELECT cm.candidate_id, cm.resource_id, cm.similarity,
                       COALESCE(rv.title, '历史匹配未记录版本') AS title
                FROM candidate_matches cm
                LEFT JOIN resource_versions rv
                    ON (rv.resource_id, rv.revision) = (cm.resource_id, cm.matched_revision)
                WHERE cm.candidate_id IN :ids
                ORDER BY cm.candidate_id, cm.resource_id
            """).bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        ).mappings().all()
        for row in match_rows:
            matches.setdefault(row["candidate_id"], []).append(
                CandidateMatch(
                    resourceId=str(row["resource_id"]),
                    title=row["title"] or "无标题原文",
                    similarity=float(row["similarity"]),
                )
            )
        receipt_rows = db.execute(
            text("""
                SELECT c.id AS candidate_id, i.id, i.member_id, i.seed_id, i.run_id,
                       r.source_id, s.name AS source_name
                FROM candidates c
                JOIN intake_records i ON c.id IN (i.candidate_id, i.original_candidate_id)
                LEFT JOIN harvest_runs r ON r.id = i.run_id
                LEFT JOIN sources s ON s.id = r.source_id
                WHERE c.id IN :ids ORDER BY c.id, i.id
            """).bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        ).mappings().all()
        for row in receipt_rows:
            receipt_id = str(row["id"])
            if row["run_id"] is not None:
                item = HarvestInput(
                    kind="harvest", receiptId=receipt_id, runId=str(row["run_id"]),
                    sourceId=str(row["source_id"]), sourceName=row["source_name"],
                )
            elif row["member_id"] is not None:
                item = MemberInput(kind="member", receiptId=receipt_id, memberId=str(row["member_id"]))
            else:
                item = SeedInput(kind="seed", receiptId=receipt_id, seedId=str(row["seed_id"]))
            inputs.setdefault(row["candidate_id"], []).append(item)

    items = [
        Candidate(
            candidateId=str(row["id"]),
            version=row["review_version"],
            source=row["review_source"],
            status=row["status"],
            title=row["title"],
            summary=row["summary"],
            originalUrl=row["original_url"],
            sourceId=str(row["origin_source_id"]) if row["origin_source_id"] is not None else None,
            boardId=row["board_id"],
            attribution=row["attribution"],
            reason=row["review_reason"] or "待人工复核",
            submittedReason=row["submitted_reason"],
            matches=matches.get(row["id"], []),
            mergedInto=str(row["merged_into"]) if row["merged_into"] is not None else None,
            receiptIds=[item.receiptId for item in inputs.get(row["id"], [])],
            inputs=inputs.get(row["id"], []),
        )
        for row in page_rows
    ]
    return CandidatesPage(
        items=items,
        nextCursor=str(page_rows[-1]["id"]) if len(rows) > limit else None,
    )


def _primary_receipt(db: Connection, candidate_id: int, viewer: int) -> IntakeReceipt:
    receipt_id = db.scalar(
        text("""
            SELECT id FROM intake_records
            WHERE candidate_id = :candidate ORDER BY original_candidate_id IS NOT NULL, id LIMIT 1
        """),
        {"candidate": candidate_id},
    )
    if receipt_id is None:
        raise Rejected(409, "STATE_CONFLICT", "候选缺少输入回执。")
    return records.read(db, viewer, receipt_id)


def _draft_authors(db: Connection, candidate_id: int) -> dict[int, int]:
    """Snapshot membership before locking, then verify it under the candidate lock."""
    return dict(
        db.execute(
            text("""
                SELECT id, author_id FROM posts WHERE id IN (
                    SELECT draft_id FROM candidate_drafts WHERE candidate_id = :candidate
                    UNION
                    SELECT origin_draft_id FROM candidates WHERE id = :candidate
                )
            """),
            {"candidate": candidate_id},
        ).all()
    )


def _lock_drafts(db: Connection, ids: list[int]) -> list[RowMapping]:
    if not ids:
        return []
    return list(
        db.execute(
            text("""
                SELECT id, author_id, board_id, title, publication_state
                FROM posts WHERE id IN :ids ORDER BY id FOR UPDATE
            """).bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        ).mappings()
    )


def _save_audit(
    db: Connection,
    *,
    reviewer: int,
    candidate_id: int,
    action: str,
    reason: str,
    before: dict,
    after: dict,
) -> None:
    db.execute(
        text("""
            INSERT INTO audit_logs
                (operator_id, target_kind, target_key, action, before_data, after_data, reason)
            VALUES
                (:reviewer, 'candidate', :target, :action,
                 CAST(:before AS jsonb), CAST(:after AS jsonb), :reason)
        """),
        {
            "reviewer": reviewer,
            "target": str(candidate_id),
            "action": action,
            "before": json.dumps(before),
            "after": json.dumps(after),
            "reason": reason,
        },
    )


def _decision_parts(decision: IntakeDecision):
    payload = decision.root
    if isinstance(payload, LinkDecision):
        return "link", "linked", identifier(payload.resourceId), payload.reason
    assert isinstance(payload, ApproveReturn)
    if payload.action == "approve":
        return "approve", "published", None, payload.reason
    return "return", "returned", None, payload.reason


def _require_candidate_address(address: RowMapping | None) -> RowMapping:
    if address is None or address["resource_id"] is not None:
        raise Rejected(409, "STATE_CONFLICT", "候选地址已变化，请刷新后重试。")
    return address


def _refresh_matches(
    db: Connection, candidate: RowMapping, policy: DedupPolicy | None
) -> bool:
    """Hold the publication lock and preserve any evidence the reviewer missed."""
    if not (candidate["title"] or "").strip():
        raise Rejected(422, "INVALID_INPUT", "候选缺少标题，不能发布。")
    matches = resources.compare_for_publication(
        db, policy, candidate["title"], candidate["summary"]
    )
    known = dict(
        db.execute(
            text("""
                SELECT resource_id, matched_revision
                FROM candidate_matches WHERE candidate_id = :id
            """),
            {"id": candidate["id"]},
        ).all()
    )
    # A legacy match without a pinned revision cannot establish a version change.
    additional = [
        m for m in matches
        if m.resource_id not in known or known[m.resource_id] not in (None, m.revision)
    ]
    if not additional:
        return False
    # A newly preferred revision of a known article is also unseen evidence.
    db.execute(
        text("""
            DELETE FROM candidate_matches WHERE candidate_id = :id AND resource_id IN :ids
        """).bindparams(bindparam("ids", expanding=True)),
        {"id": candidate["id"], "ids": [m.resource_id for m in additional]},
    )
    resources.record_matches(db, candidate["id"], additional)
    db.execute(
        text("""
            UPDATE candidates SET review_version = review_version + 1,
                review_reason = review_reason || '，' || :evidence
            WHERE id = :id
        """),
        {"id": candidate["id"], "evidence": resources.match_evidence(additional)},
    )
    return True


def _publish_new_post(
    db: Connection, candidate: RowMapping, inputs: list[RowMapping], resource_id: int, board_id: int, title: str
) -> int:
    """Create the one public post for a candidate that has no origin draft."""
    first = inputs[0] if inputs else None
    member_id = first["member_id"] if first is not None else None
    if member_id is None:
        return community.publish_seed(db, board_id, title, resource_id)

    data = first["submitted_data"] or {}
    draft_data = {"kind": "external", "title": title, "boardId": str(board_id)}
    original_url = first["original_url"] or data.get("originalUrl")
    if original_url:
        draft_data["originalUrl"] = original_url
    for field in ("source", "reason"):
        if data.get(field):
            draft_data[field] = data[field]
    draft = Draft(**draft_data)
    created = repository.save(db, int(member_id), None, draft)
    published = community.publish(
        db,
        int(member_id),
        int(created.draftId),
        f"candidate-{candidate['id']}",
        external=(resource_id, 1),
    )
    return int(published["postId"])


def _restore_drafts(
    db: Connection, drafts: list[RowMapping], *, keep_public: int | None = None
) -> list[str]:
    restored: list[str] = []
    for draft in drafts:
        if keep_public is not None and int(draft["id"]) == keep_public:
            continue
        result = db.execute(
            text("""
                UPDATE posts
                SET publication_state = 'draft', draft_version = draft_version + 1,
                    updated_at = clock_timestamp()
                WHERE id = :id AND publication_state = 'pending'
            """),
            {"id": draft["id"]},
        )
        if result.rowcount != 1:
            raise Rejected(409, "STATE_CONFLICT", "送审稿状态已变化，请刷新后重试。")
        restored.append(str(draft["id"]))
    return restored


@dataclass
class ReviewParties:
    pre: RowMapping
    authors: dict[int, int]
    first_member: int | None
    drafts: list[RowMapping]


def lock_parties(db: Connection, candidate_id: int, reviewer: int) -> ReviewParties:
    pre = db.execute(
        text("""
            SELECT address_id, origin_draft_id, origin_source_id
            FROM candidates WHERE id = :id
        """),
        {"id": candidate_id},
    ).mappings().one_or_none()
    if pre is None:
        raise Rejected(404, "NOT_FOUND", "候选不存在。")

    # Lock order mirrors accept_input: members -> drafts -> address -> candidate.
    # A reviewer can also be a contributing author. Never lock them separately.
    authors = _draft_authors(db, candidate_id)
    member_ids = {reviewer}
    member_ids.update(author for author in authors.values() if author is not None)
    first_member = db.scalar(
        text("""
            SELECT member_id FROM intake_records
            WHERE candidate_id = :candidate
            ORDER BY original_candidate_id IS NOT NULL, id LIMIT 1
        """),
        {"candidate": candidate_id},
    )
    if first_member is not None:
        member_ids.add(int(first_member))
    for member_id in sorted(member_ids):
        lock_member(db, member_id)
    _require_admin(db, reviewer, lock=True)
    drafts = _lock_drafts(db, list(authors))

    return ReviewParties(pre, authors, first_member, drafts)


def review_inputs(
    db: Connection, candidate: RowMapping, parties: ReviewParties
) -> list[RowMapping]:
    candidate_id = candidate["id"]
    pre, authors = parties.pre, parties.authors
    drafts, first_member = parties.drafts, parties.first_member
    # An input may have joined while we waited. Do not take additional member
    # or draft locks after the address lock, which would reverse lock order.
    if (
        candidate["origin_draft_id"] != pre["origin_draft_id"]
        or _draft_authors(db, candidate_id) != authors
    ):
        raise Rejected(409, "STATE_CONFLICT", "送审稿归属已变化，请刷新后重试。")
    if any(draft["publication_state"] != "pending" for draft in drafts):
        raise Rejected(409, "STATE_CONFLICT", "送审稿状态已变化，请刷新后重试。")
    inputs = list(
        db.execute(
            text("""
                SELECT id, member_id, seed_id, run_id, original_url,
                       submitted_data, outcome, resource_id
                FROM intake_records WHERE candidate_id = :candidate
                ORDER BY original_candidate_id IS NOT NULL, id
            """),
            {"candidate": candidate_id},
        ).mappings()
    )

    if inputs and inputs[0]["member_id"] != first_member:
        raise Rejected(409, "STATE_CONFLICT", "候选提交人已变化，请刷新后重试。")

    return inputs


def decide_candidate(
    db: Connection,
    *,
    request: Request,
    candidate_id: int,
    reviewer: int,
    decision: IntakeDecision,
    version: int | None = None,
) -> IntakeReceipt | None:
    """Return None only when new match evidence needs to commit before a 409."""
    action, outcome, target_resource, reason = _decision_parts(decision)

    parties = lock_parties(db, candidate_id, reviewer)
    pre, drafts, first_member = parties.pre, parties.drafts, parties.first_member

    # Match harvest intake's source -> address -> candidate lock order.
    source = None
    if action == "approve" and pre["origin_source_id"] is not None:
        source = db.execute(
            text("SELECT enabled, protocol, feed_url FROM sources WHERE id = :source FOR SHARE"),
            {"source": pre["origin_source_id"]},
        ).one()

    address = None
    if pre["address_id"] is not None:
        address = db.execute(
            text("""
                SELECT id, resource_id, address_role, normalized_url
                FROM resource_addresses WHERE id = :id FOR UPDATE
            """),
            {"id": pre["address_id"]},
        ).mappings().one_or_none()
        if address is None:
            raise Rejected(409, "STATE_CONFLICT", "候选地址不存在，请刷新后重试。")

    candidate = db.execute(
        text("SELECT * FROM candidates WHERE id = :id FOR UPDATE"),
        {"id": candidate_id},
    ).mappings().one()
    recheck_writer(db, reviewer, request)
    if (candidate["address_id"], candidate["origin_source_id"]) != (
        pre["address_id"], pre["origin_source_id"]
    ):
        raise Rejected(409, "STATE_CONFLICT", "候选地址或来源已变化，请重试。")

    if version is not None and version != candidate["review_version"]:
        raise Rejected(409, "STATE_CONFLICT", "候选已更新，请刷新后重新核对。")

    existing = db.execute(
        text("""
            SELECT reviewer_id, outcome, reason, decided_at
            FROM intake_decisions WHERE candidate_id = :candidate
        """),
        {"candidate": candidate_id},
    ).mappings().one_or_none()

    if candidate["status"] != "pending":
        expected_status = {"approve": "published", "return": "returned", "link": "linked"}[action]
        same = (
            existing is not None
            and candidate["status"] == expected_status
            and existing["outcome"] == action
            and existing["reason"] == reason
            and (action != "link" or candidate["resolved_resource_id"] == target_resource)
        )
        if same:
            return _primary_receipt(db, candidate_id, reviewer)
        raise Rejected(409, "STATE_CONFLICT", "候选已由其他管理员裁定。")
    if existing is not None:
        raise Rejected(409, "STATE_CONFLICT", "候选状态不一致，请刷新后重试。")

    inputs = review_inputs(db, candidate, parties)
    before = {
        "status": candidate["status"],
        "version": candidate["review_version"],
        "resourceId": str(candidate["resolved_resource_id"])
        if candidate["resolved_resource_id"] is not None
        else None,
        "draftStates": {str(d["id"]): d["publication_state"] for d in drafts},
    }

    if action == "link":
        if address is None:
            raise Rejected(422, "INVALID_INPUT", "候选缺少原文链接，不能关联。")
        _require_candidate_address(address)
        if db.scalar(
            text("SELECT id FROM resources WHERE id = :id FOR KEY SHARE"),
            {"id": target_resource},
        ) is None:
            raise Rejected(404, "NOT_FOUND", "目标原文不存在。")
        if db.execute(
            text("""
                UPDATE resource_addresses
                SET resource_id = :resource, address_role = 'alias'
                WHERE id = :address AND resource_id IS NULL
            """),
            {"resource": target_resource, "address": address["id"]},
        ).rowcount != 1:
            raise Rejected(409, "STATE_CONFLICT", "候选地址已被其他操作占用。")
        new_status = "linked"
        new_resource = target_resource
        post_id = None
        restored = _restore_drafts(db, drafts)
    elif action == "return":
        new_status = "returned"
        new_resource = None
        post_id = None
        restored = _restore_drafts(db, drafts)
    else:
        if source is not None and not source.enabled:
            raise Rejected(409, "STATE_CONFLICT", "采集来源已停用，不能发布。")
        if address is None:
            raise Rejected(422, "INVALID_INPUT", "候选缺少原文链接，不能发布。")
        _require_candidate_address(address)
        origin_draft_id = int(candidate["origin_draft_id"]) if candidate["origin_draft_id"] is not None else None
        origin = next((d for d in drafts if int(d["id"]) == origin_draft_id), None) if origin_draft_id else None
        if origin_draft_id is not None and origin is None:
            raise Rejected(409, "STATE_CONFLICT", "发起稿不存在，请刷新后重试。")
        if origin is not None:
            board_id = candidate["review_board_id"] or origin["board_id"]
            if board_id is None:
                raise Rejected(422, "INVALID_INPUT", "发起稿缺少板块，不能发布。")
            post_title = candidate["title"] or origin["title"]
        else:
            first = inputs[0] if inputs else None
            if first is None:
                raise Rejected(422, "INVALID_INPUT", "候选缺少送审资料，不能发布。")
            data = first["submitted_data"] or {}
            if source is not None and "feedFingerprint" in data:
                # K01 fixtures and older inputs have no subscription fingerprint.
                if data["feedFingerprint"] != feed_fingerprint(source.protocol, source.feed_url):
                    raise Rejected(409, "STATE_CONFLICT", "采集来源已变更，不能发布旧条目。")
            board_value = candidate["review_board_id"] or data.get("boardId")
            if not board_value:
                raise Rejected(422, "INVALID_INPUT", "候选缺少板块，不能发布。")
            board_id = identifier(str(board_value))
            post_title = candidate["title"] or data.get("title")
            if not post_title or not post_title.strip():
                raise Rejected(422, "INVALID_INPUT", "候选缺少标题，不能发布。")
        if not post_title or not post_title.strip():
            raise Rejected(422, "INVALID_INPUT", "候选缺少标题，不能发布。")
        if db.scalar(text("SELECT id FROM boards WHERE id = :id"), {"id": board_id}) is None:
            raise Rejected(422, "INVALID_INPUT", "候选板块不存在，不能发布。")

        if _refresh_matches(db, candidate, request.app.state.intake_policy):
            return None
        # The comparison lock can outlive the author's original eligibility.
        author = origin["author_id"] if origin is not None else first_member
        if author is not None and not eligible_for_external(db, author):
            raise Rejected(409, "STATE_CONFLICT", "投稿人当前不具备外链发布资格。")

        version_data = {"title": candidate["title"], "summary": candidate["summary"]}
        if candidate["origin_source_id"] is not None:
            submitted = inputs[0]["submitted_data"]
            version_data.update(
                authorName=submitted.get("authorName"), publishedAt=submitted.get("publishedAt")
            )
        if candidate["attribution"]:
            version_data["authorName"] = candidate["attribution"]
        new_resource = versions.create(db, candidate["origin_source_id"], version_data)
        if candidate["review_source"]:
            db.execute(
                text("UPDATE resources SET approved_source = :name WHERE id = :id"),
                {"name": candidate["review_source"], "id": new_resource},
            )
        if db.execute(
            text("""
                UPDATE resource_addresses
                SET resource_id = :resource, address_role = 'primary'
                WHERE id = :address AND resource_id IS NULL
            """),
            {"resource": new_resource, "address": address["id"]},
        ).rowcount != 1:
            raise Rejected(409, "STATE_CONFLICT", "候选地址已被其他操作占用。")

        if origin is not None:
            if candidate["review_board_id"] is not None:
                # Apply approved metadata only when publishing, never edit a private draft.
                db.execute(
                    text("UPDATE posts SET board_id=:board, title=:title WHERE id=:id"),
                    {"board": board_id, "title": post_title, "id": origin["id"]},
                )
            published = community.publish(
                db,
                int(origin["author_id"]),
                int(origin["id"]),
                f"candidate-{candidate_id}",
                external=(new_resource, 1),
            )
            post_id = int(published["postId"])
            restored = _restore_drafts(db, drafts, keep_public=int(origin["id"]))
        else:
            post_id = _publish_new_post(
                db, candidate, inputs, new_resource, board_id, post_title
            )
            restored = _restore_drafts(db, drafts)
        new_status = "published"

    db.execute(
        text("""
            INSERT INTO intake_decisions (candidate_id, reviewer_id, outcome, reason)
            VALUES (:candidate, :reviewer, :outcome, :reason)
        """),
        {
            "candidate": candidate_id,
            "reviewer": reviewer,
            "outcome": action,
            "reason": reason,
        },
    )
    db.execute(
        text("""
            UPDATE candidates
            SET status = :status, resolved_resource_id = :resource,
                review_version = review_version + 1
            WHERE id = :candidate AND status = 'pending'
        """),
        {"status": new_status, "resource": new_resource, "candidate": candidate_id},
    )
    db.execute(
        text("""
            UPDATE intake_records
            SET outcome = :outcome, resource_id = :resource
            WHERE candidate_id = :candidate
        """),
        {"outcome": outcome, "resource": new_resource, "candidate": candidate_id},
    )
    # A draft is attached to a current review only while the candidate is
    # pending. After any decision it may be edited and submitted again, so the
    # old candidate must no longer own it.
    db.execute(
        text("DELETE FROM candidate_drafts WHERE candidate_id = :candidate"),
        {"candidate": candidate_id},
    )
    _save_audit(
        db,
        reviewer=reviewer,
        candidate_id=candidate_id,
        action=action,
        reason=reason,
        before=before,
        after={
            "status": new_status,
            "version": candidate["review_version"] + 1,
            "resourceId": str(new_resource) if new_resource is not None else None,
            "postId": str(post_id) if post_id is not None else None,
            "restoredDraftIds": restored,
            "runIds": [str(r["run_id"]) for r in inputs if r["run_id"] is not None],
        },
    )
    return _primary_receipt(db, candidate_id, reviewer)


def get_candidates(request: Request, *, source_id, status, q, cursor, limit) -> CandidatesPage:
    with request.app.state.engine.connect() as db:
        # The version must describe the same inputs and matches as the list row.
        db.execution_options(isolation_level="REPEATABLE READ")
        member = require_member(db, request)
        _require_admin(db, member)
        return list_candidates(
            db,
            source_id=source_id,
            status=status,
            q=q,
            cursor=cursor,
            limit=limit,
        )


def decide(request: Request, candidate_id: int, decision: IntakeDecision, key: str) -> IntakeReceipt:
    with request.app.state.engine.begin() as db:
        member = writer(db, request, key)
        _require_admin(db, member)
        receipt = decide_candidate(
            db,
            request=request,
            candidate_id=candidate_id,
            reviewer=member,
            decision=decision,
        )
        recheck_writer(db, member, request)
    if receipt is None:
        raise Rejected(409, "STATE_CONFLICT", "发现新的相似原文，请核对更新后的匹配依据再裁定。")
    return receipt

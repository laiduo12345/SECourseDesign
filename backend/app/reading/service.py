"""Only the published revision is searchable, including for the post's author."""

import json
from datetime import datetime
from hashlib import sha256

from fastapi import Request
from sqlalchemy import text

from ..community.shared import identifier
from ..curation import TOTALS
from ..errors import Rejected
from ..feature_candidates import APPROVAL_JOIN
from ..identity.guards import SESSION, cookie, require_member
from ..identity.repository import active_member
from .models import Catalog, Post, PostPage, PostSummary, VoteResult


def catalog(request: Request) -> Catalog:
    with request.app.state.engine.connect() as db:

        def options(sql):
            return [
                {"id": str(row.id), "name": row.name} for row in db.execute(text(sql))
            ]

        return Catalog(
            boards=options("SELECT id, name FROM boards WHERE name <> '' ORDER BY id"),
            # A private draft may be the sole user of a tag.
            tags=options("""
                SELECT t.id, t.name FROM tags t WHERE t.name <> '' AND EXISTS (
                    SELECT 1 FROM post_tags pt JOIN posts p ON p.id = pt.post_id
                    WHERE pt.tag_id = t.id AND p.publication_state = 'public'
                ) ORDER BY t.name
            """),
            sources=options(
                "SELECT id, name FROM sources WHERE enabled AND name <> '' ORDER BY id"
            ),
        )


# External draft bodies can contain private notes. Only the approved revision's
# summary is publishable. Do not join a candidate or another member's linked input.
BODY = "CASE WHEN p.kind = 'external' THEN v.summary ELSE p.body_markdown END"
SOURCE = """COALESCE(r.approved_source, s.name, ed.source_name, (
    SELECT ir.submitted_data->>'source' FROM intake_records ir
    WHERE ir.resource_id = p.resource_id AND ir.outcome = 'published'
    ORDER BY ir.original_candidate_id IS NOT NULL, ir.id LIMIT 1
))"""
EXTERNAL = """
    LEFT JOIN resource_versions v ON (v.resource_id, v.revision) = (p.resource_id, p.public_revision)
    LEFT JOIN resources r ON r.id = p.resource_id
    LEFT JOIN sources s ON s.id = r.source_id
    LEFT JOIN external_drafts ed ON ed.post_id = p.id AND p.kind = 'external'
"""
FIELDS = f"""
    p.id, p.title, p.kind, p.board_id, p.author_id, p.published_at, p.updated_at,
    p.feature_state, p.locked, p.pinned, p.post_version, k.outdated,
    votes.positive, votes.negative,
    NULLIF(approval.reason, '') AS feature_reason,
    NULLIF(pr.nickname, '') AS nickname,
    ARRAY(SELECT t.name FROM post_tags pt JOIN tags t ON t.id = pt.tag_id
          WHERE pt.post_id = p.id ORDER BY t.name) AS tags,
    CASE WHEN p.kind = 'external' THEN {SOURCE} END AS source,
    v.author_name, a.normalized_url, ed.reason
"""
JOINS = (
    EXTERNAL
    + APPROVAL_JOIN
    + f"""
    CROSS JOIN LATERAL ({TOTALS.format(post="p.id")}) votes
    LEFT JOIN resource_addresses a ON a.resource_id = p.resource_id AND a.address_role = 'primary'
    LEFT JOIN profiles pr ON pr.member_id = p.author_id
    LEFT JOIN knowledge_entries k ON k.post_id = p.id
"""
)


FILTERED = """EXISTS (SELECT 1 FROM personal_filters pf
                      WHERE pf.member_id=:viewer AND pf.post_id=p.id)"""


def summary(row, *, my_filter=None) -> PostSummary:
    author = str(row.author_id) if row.author_id else None
    name = row.nickname or (f"成员 {author}" if author else None)
    return PostSummary(
        id=str(row.id),
        boardId=str(row.board_id),
        title=row.title,
        kind=row.kind,
        publishedAt=row.published_at,
        updatedAt=row.updated_at,
        tags=row.tags,
        authorId=author,
        authorName=name,
        source=row.source or None,
        quality=row.feature_state,
        myFilter=my_filter,
        featureReason=row.feature_reason,
        positiveVotes=row.positive,
        negativeVotes=row.negative,
        pinned=row.pinned,
        locked=row.locked,
        excerpt=row.body[:180] if row.body else None,
        outdated=row.outdated,
        externalUrl=row.normalized_url,
        externalAuthor=row.author_name or None,
        recommendedBy=name if row.kind == "external" else None,
    )


def invalid():
    return Rejected(422, "INVALID_INPUT", "筛选条件或分页游标无效，请重新查询。")


def after(cursor, scope, numeric):
    try:
        token, value, key = cursor.split("/")
        if token != scope:
            raise invalid()
        if numeric:
            # The only numeric order key is the negated position in a ranked list.
            if not value.startswith("-"):
                raise invalid()
            return -identifier(value[1:]), identifier(key)
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise invalid()
        return stamp, identifier(key)
    except (ValueError, OverflowError):
        raise invalid() from None


def posts(
    request,
    *,
    entry,
    q,
    board,
    kind,
    tag,
    quality,
    source,
    sort,
    cursor,
    limit,
    author,
    page_number=None,
):
    if page_number is not None and cursor:
        raise invalid()
    if any("\x00" in field for field in (q, tag, source) if field):
        raise invalid()
    conditions = ["p.publication_state = 'public'"]
    params = {"size": limit + 1}
    joins = ""
    # Pinning only changes board order. Both pagination paths use the same
    # (pinned, time, id) tuple, including the jump to the first unpinned post.
    pin_order = "p.pinned DESC," if entry == "board" else ""
    order = "p.updated_at" if sort == "updated" else "p.published_at"
    if entry == "questions":
        conditions.append("p.kind = 'question'")
    if entry == "library":
        joins += " JOIN knowledge_entries lib ON lib.post_id = p.id"
        if sort != "updated":
            order = "lib.added_at"
    if entry == "featured":
        joins += (
            """ JOIN placements pl ON pl.post_id = p.id AND pl.list_id = :list_id
                     JOIN featured_lists fl ON fl.id = pl.list_id """
            + APPROVAL_JOIN
        )
        conditions.append("p.feature_state = 'featured'")
        # Same-time approvals are distinct. Only legacy slots lack a binding.
        # Keep those if there is no log or the approval predates publication.
        conditions.append("""(
            pl.approval_id = approval.id OR (
                pl.approval_id IS NULL AND
                (last_decision.id IS NULL OR approval.decided_at < fl.published_at)
            )
        )""")
        order = "(-pl.position)"
    elif sort == "rank":
        raise invalid()

    for column, value in (
        ("board_id", board),
        ("author_id", author),
        ("kind", kind),
        ("feature_state", quality),
    ):
        if value:
            conditions.append(f"p.{column} = :{column}")
            params[column] = identifier(value) if column.endswith("_id") else value
    if tag:
        conditions.append("""EXISTS (SELECT 1 FROM post_tags pt JOIN tags t ON t.id = pt.tag_id
                             WHERE pt.post_id = p.id AND t.name = :tag)""")
        params["tag"] = tag
    if q or source or entry == "following":
        joins += EXTERNAL
    if source:
        conditions.append(f"p.kind = 'external' AND {SOURCE} = :source")
        params["source"] = source
    if q:
        # strpos is literal, including %, _ and backslashes.
        conditions.append(f"""(strpos(lower(p.title), lower(:q)) > 0
            OR strpos(lower({BODY}), lower(:q)) > 0
            OR EXISTS (SELECT 1 FROM post_tags pt JOIN tags t ON t.id = pt.tag_id
                WHERE pt.post_id = p.id AND strpos(lower(t.name), lower(:q)) > 0))""")
        params["q"] = q

    with request.app.state.engine.connect() as db:
        if page_number is not None or entry == "featured":
            # Count and page must describe the same visible set, including follows.
            db.execution_options(isolation_level="REPEATABLE READ")
        if entry == "featured":
            params["list_id"] = db.scalar(
                text(
                    "SELECT id FROM featured_lists ORDER BY published_at DESC,id DESC LIMIT 1"
                )
            )
        if entry == "following":
            viewer = require_member(db, request)
            conditions.append("""(
                EXISTS (SELECT 1 FROM follow_authors WHERE member_id = :viewer AND author_id = p.author_id)
                OR EXISTS (SELECT 1 FROM follow_tags f JOIN post_tags pt USING(tag_id)
                           WHERE f.member_id = :viewer AND pt.post_id = p.id)
                OR EXISTS (SELECT 1 FROM follow_sources WHERE member_id = :viewer AND source_id = r.source_id)
            )""")
        else:
            token = cookie(request, SESSION)
            viewer = active_member(db, token) if token else None
        if entry in ("featured", "following") and viewer is not None:
            params["viewer"] = viewer
            conditions.append(f"NOT {FILTERED}")
        scope = sha256(
            json.dumps([entry, sort, params], sort_keys=True).encode()
        ).hexdigest()[:24]
        if cursor:
            if pin_order:
                flag, _, cursor = cursor.partition("/")
                if flag not in ("0", "1"):
                    raise invalid()
                params["pinned"] = flag == "1"
            params["stamp"], params["key"] = after(cursor, scope, entry == "featured")
            if pin_order:
                conditions.append(
                    f"(p.pinned, {order}, p.id) < (:pinned, :stamp, :key)"
                )
            else:
                conditions.append(f"({order}, p.id) < (:stamp, :key)")

        total = None
        params["viewer"] = viewer
        params["skip"] = 0
        if page_number is not None:
            total = db.scalar(
                text(
                    f"SELECT count(*) FROM posts p {joins} WHERE {' AND '.join(conditions)}"
                ),
                params,
            )
            params["skip"] = min(page_number - 1, max(total - 1, 0) // limit) * limit

        # Select keys first so neither multi-tag matches nor rendering fields change pagination.
        rows = db.execute(
            text(f"""
            WITH page AS (
                SELECT p.id, {order} AS sort_key FROM posts p {joins}
                WHERE {" AND ".join(conditions)}
                ORDER BY {pin_order} sort_key DESC, p.id DESC LIMIT :size OFFSET :skip
            )
            SELECT {FIELDS}, left({BODY}, 180) AS body, page.sort_key, {FILTERED} AS filtered
            FROM page JOIN posts p ON p.id = page.id {JOINS}
            ORDER BY {pin_order} page.sort_key DESC, page.id DESC
        """),
            params,
        ).all()

    page = PostPage(
        items=[
            summary(row, my_filter=row.filtered if viewer else None)
            for row in rows[:limit]
        ],
        total=total,
    )
    if len(rows) > limit:
        last = rows[limit - 1]
        value = last.sort_key if entry == "featured" else last.sort_key.isoformat()
        prefix = f"{int(last.pinned)}/" if pin_order else ""
        page.nextCursor = f"{prefix}{scope}/{value}/{last.id}"
    return page


def read_post(request: Request, post_id: str) -> Post:
    with request.app.state.engine.connect() as db:
        # Invalid or revoked cookies still permit anonymous public reading.
        token = cookie(request, SESSION)
        viewer = active_member(db, token) if token else None
        row = db.execute(
            text(f"""
            SELECT {FIELDS}, {BODY} AS body, {FILTERED} AS filtered, mine.id AS vote_id,
                   mine.direction, mine.status, mine.accepted_at
            FROM posts p {JOINS}
            LEFT JOIN vote_submissions mine
                ON mine.post_id=p.id AND mine.member_id=:viewer AND mine.ended_at IS NULL
            WHERE p.id = :id AND p.publication_state = 'public'
        """),
            {"id": identifier(post_id), "viewer": viewer},
        ).one_or_none()
    if row is None:
        raise Rejected(404, "POST_NOT_FOUND", "帖子不存在或不可见。")
    return Post(
        version=row.post_version,
        summary=summary(row, my_filter=row.filtered if viewer else None),
        myVote=VoteResult(
            submissionId=str(row.vote_id),
            status=row.status,
            direction=row.direction,
            acceptedAt=row.accepted_at,
        )
        if row.vote_id is not None
        else None,
        bodyMarkdown=row.body or None,
        originalUrl=row.normalized_url,
        attribution=row.author_name or row.source or None,
        reason=row.reason or None,
        outdated=row.outdated,
    )

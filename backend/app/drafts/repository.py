"""PostgreSQL operations. All reads of a draft and its associations share one snapshot."""

from datetime import datetime

from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping

from ..errors import Rejected
from .models import Draft, DraftResult, DraftView

_VIEW = """
    SELECT p.id, p.draft_version, p.updated_at, p.publication_state,
           p.kind, p.title, p.body_markdown, p.board_id,
           x.original_url, x.source_name, x.reason,
           ARRAY(SELECT t.name FROM post_tags pt JOIN tags t ON t.id = pt.tag_id
                 WHERE pt.post_id = p.id ORDER BY t.name) AS tags
    FROM posts p LEFT JOIN external_drafts x ON x.post_id = p.id
    WHERE p.author_id = :member AND p.publication_state IN ('draft', 'pending')
"""


def _view(row: RowMapping) -> DraftView:
    fields = {
        "kind": row["kind"],
        "title": row["title"],
        "bodyMarkdown": row["body_markdown"],
        "boardId": str(row["board_id"]) if row["board_id"] is not None else None,
        "tags": row["tags"] or None,
        "originalUrl": row["original_url"],
        "source": row["source_name"],
        "reason": row["reason"],
    }
    return DraftView(
        draftId=str(row["id"]),
        version=row["draft_version"],
        updatedAt=row["updated_at"],
        state=row["publication_state"],
        content=Draft.model_validate({k: v for k, v in fields.items() if v is not None}),
    )


def find(conn: Connection, member: int, draft_id: int) -> DraftView | None:
    row = (
        conn.execute(text(_VIEW + " AND p.id = :id"), {"member": member, "id": draft_id})
        .mappings()
        .one_or_none()
    )
    return _view(row) if row else None


def page(
    conn: Connection, member: int, cursor: tuple[datetime, int] | None, limit: int
) -> list[DraftView]:
    query = _VIEW
    params: dict[str, object] = {"member": member, "limit": limit}
    if cursor is not None:
        query += " AND (p.updated_at, p.id) < (:updated, :id)"
        params["updated"], params["id"] = cursor
    query += " ORDER BY p.updated_at DESC, p.id DESC LIMIT :limit"
    return [_view(row) for row in conn.execute(text(query), params).mappings()]


def lock_member(conn: Connection, member: int) -> None:
    conn.execute(text("SELECT id FROM members WHERE id = :member FOR UPDATE"), {"member": member})


def lock_owned(conn: Connection, member: int, draft_id: int) -> RowMapping | None:
    # Include tombstones so that the owner can replay a successful DELETE.
    return (
        conn.execute(
            text("""
            SELECT id, kind, publication_state, draft_version FROM posts
            WHERE id = :id AND author_id = :member FOR UPDATE
        """),
            {"id": draft_id, "member": member},
        )
        .mappings()
        .one_or_none()
    )


def restricted(conn: Connection, member: int) -> bool:
    return conn.scalar(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM account_restrictions
                WHERE member_id = :member AND action IN ('mute', 'ban')
                  AND starts_at <= statement_timestamp()
                  AND (ends_at IS NULL OR ends_at > statement_timestamp())
            )
        """),
        {"member": member},
    )


def save(conn: Connection, member: int, draft_id: int | None, draft: Draft) -> DraftResult:
    params = {
        "member": member,
        "id": draft_id,
        "kind": draft.kind,
        "board": draft.boardId,
        "title": draft.title,
        "body": draft.bodyMarkdown,
    }
    if draft.boardId is not None and not conn.scalar(
        text("SELECT id FROM boards WHERE id = :board FOR KEY SHARE"), params
    ):
        raise Rejected(404, "NOT_FOUND", "资源不存在或不可见。")

    if draft_id is None:
        query = """
            INSERT INTO posts (author_id, kind, board_id, title, body_markdown)
            VALUES (:member, :kind, :board, :title, :body)
        """
    else:
        # The caller holds the owned row lock through the receipt write.
        query = """
            UPDATE posts SET kind = :kind, board_id = :board, title = :title,
                body_markdown = :body, updated_at = clock_timestamp(),
                draft_version = draft_version + 1
            WHERE id = :id AND author_id = :member AND publication_state = 'draft'
        """
    row = conn.execute(text(query + " RETURNING id, draft_version, updated_at"), params).one()
    if draft_id is not None:
        conn.execute(text("DELETE FROM post_tags WHERE post_id = :id"), params)
        conn.execute(text("DELETE FROM external_drafts WHERE post_id = :id"), params)
    if draft.tags:
        # Use the same order across authors. A new statement sees rows committed
        # by a concurrent creator while INSERT ... ON CONFLICT was waiting.
        tags = {"id": row.id, "names": draft.tags}
        conn.execute(
            text("""
                INSERT INTO tags (name)
                SELECT name FROM unnest(CAST(:names AS text[])) AS names(name)
                ORDER BY name ON CONFLICT (name) DO NOTHING
            """),
            tags,
        )
        conn.execute(
            text("""
                INSERT INTO post_tags (post_id, tag_id)
                SELECT :id, id FROM tags WHERE name = ANY(:names)
            """),
            tags,
        )
    if draft.kind == "external":
        conn.execute(
            text("""
                INSERT INTO external_drafts (post_id, original_url, source_name, reason)
                VALUES (:id, :url, :source, :reason)
            """),
            {
                "id": row.id,
                "url": draft.originalUrl,
                "source": draft.source,
                "reason": draft.reason,
            },
        )
    return DraftResult(draftId=str(row.id), version=row.draft_version, updatedAt=row.updated_at)


def remove(conn: Connection, member: int, draft_id: int) -> None:
    # Keep the post identity referenced by candidates and intake_records.
    conn.execute(
        text("""
            UPDATE posts SET publication_state = 'deleted', updated_at = clock_timestamp(),
                draft_version = draft_version + 1
            WHERE id = :id AND author_id = :member AND publication_state = 'draft'
            RETURNING id
        """),
        {"id": draft_id, "member": member},
    ).one()

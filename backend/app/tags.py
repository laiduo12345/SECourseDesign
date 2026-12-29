"""Drafts and published posts share one tag set per post."""

from sqlalchemy import Connection, text


def normalize_tags(names: list[str]) -> list[str]:
    if any("\x00" in name or not name.strip() for name in names):
        raise ValueError("invalid tag")
    return sorted(set(names))


def replace_tags(conn: Connection, post_id: int, names: list[str]) -> None:
    params = {"id": post_id, "names": names}
    conn.execute(text("DELETE FROM post_tags WHERE post_id = :id"), params)
    if not names:
        return
    # Use the same order across authors. A new statement sees rows committed
    # by a concurrent creator while INSERT ... ON CONFLICT was waiting.
    conn.execute(
        text("""
            INSERT INTO tags (name)
            SELECT name FROM unnest(CAST(:names AS text[])) AS names(name)
            ORDER BY name ON CONFLICT (name) DO NOTHING
        """),
        params,
    )
    conn.execute(
        text("""
            INSERT INTO post_tags (post_id, tag_id)
            SELECT :id, id FROM tags WHERE name = ANY(:names)
        """),
        params,
    )

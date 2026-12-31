"""Publish a ranked snapshot. Run in the API container with python -m app.featured_lists KEY."""

import argparse
import os
from datetime import datetime

from sqlalchemy import Connection, create_engine, text

from .curation import TOTALS
from .feature_candidates import APPROVAL_JOIN


def publish_list(
    db: Connection,
    publish_key: str,
    *,
    limit: int | None = None,
    now: datetime | None = None,
) -> int:
    """Called in a READ COMMITTED transaction. Only the publisher records exposure."""
    if not publish_key.strip() or (limit is not None and limit < 1):
        raise ValueError("Supply a nonempty publish key and a positive list size")
    if now is not None and now.utcoffset() is None:
        raise ValueError("The publication clock must include a timezone")

    # One writer selects the first list and records all its slots atomically.
    # A waiter uses the next statement's fresh snapshot to see a committed replay.
    db.execute(text("SELECT pg_advisory_xact_lock(78, 2)"))
    previous = db.scalar(
        text("SELECT id FROM featured_lists WHERE publish_key=:key"),
        {"key": publish_key},
    )
    if previous is not None:
        return previous

    # A concurrent hide/downrank can remove the first choice while we wait.
    # Lock in post order and rank the surviving set after all waits. New approvals
    # outside that set are for the next publication.
    locked = db.scalars(
        text("""SELECT id FROM posts
                WHERE publication_state='public' AND feature_state='featured'
                ORDER BY id FOR UPDATE""")
    ).all()
    at = now or db.scalar(text("SELECT clock_timestamp()"))
    published = db.execute(
        text("""
            WITH stamp AS (SELECT timezone('Asia/Shanghai', :at)::date AS day)
            INSERT INTO featured_lists(publish_key,local_day,is_first,published_at)
            SELECT :key, day, NOT EXISTS (
                SELECT FROM featured_lists WHERE local_day=day
            ), :at FROM stamp RETURNING id,is_first
        """),
        {"key": publish_key, "at": at},
    ).one()
    # Restoration never changes the approval time. Both regular and exploration
    # placements count, even if the post has since disappeared from the page.
    db.execute(
        text(f"""
            WITH ranked AS (
                SELECT p.id, approval.id AS approval_id,
                    row_number() OVER (
                        ORDER BY votes.positive DESC, p.updated_at DESC, p.id DESC
                    ) AS rank,
                    :first AND approval.decided_at > :at - interval '24 hours'
                        AND NOT EXISTS (SELECT FROM placements WHERE post_id=p.id) AS fresh
                FROM posts p {APPROVAL_JOIN}
                CROSS JOIN LATERAL ({TOTALS.format(post="p.id")}) votes
                WHERE p.id=ANY(CAST(:locked AS bigint[]))
                  AND p.publication_state='public' AND p.feature_state='featured'
                  AND approval.decided_at <= :at
            ), ordered AS (
                SELECT id, approval_id, rank, min(rank) FILTER (WHERE fresh) OVER () AS explore
                FROM ranked
            )
            INSERT INTO placements(list_id, position, post_id, slot, approval_id)
            SELECT :list_id, row_number() OVER (ORDER BY (rank=explore) DESC,rank), id,
                   CASE WHEN rank=explore THEN 'explore' ELSE 'regular' END, approval_id
            FROM ordered ORDER BY (rank=explore) DESC,rank LIMIT :size
        """),
        {
            "first": published.is_first,
            "at": at,
            "locked": locked,
            "list_id": published.id,
            "size": limit,
        },
    )
    return published.id


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish a DevForum featured list")
    parser.add_argument("publish_key", help="Reuse the same key only for a retry")
    parser.add_argument(
        "--limit", type=int, help="Maximum placements (default: all eligible posts)"
    )
    args = parser.parse_args()
    engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
    try:
        with engine.begin() as db:
            list_id = publish_list(db, args.publish_key, limit=args.limit)
        print(f"featured list {list_id}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

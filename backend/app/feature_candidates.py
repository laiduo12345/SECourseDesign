"""Candidate lifecycle. All callers hold the public post lock until commit."""

from datetime import datetime

from sqlalchemy import Connection, text

THRESHOLD = 3


def open_candidate(db: Connection, post: int, basis: str, at: datetime) -> int:
    params = {"post": post, "basis": basis, "at": at}
    candidate = db.scalar(
        text(
            "SELECT id FROM featured_candidates WHERE post_id=:post AND closed_at IS NULL"
        ),
        params,
    )
    if candidate is None:
        candidate = db.scalar(
            text("""INSERT INTO featured_candidates(post_id,basis,created_at)
                    VALUES (:post,:basis,:at) RETURNING id"""),
            params,
        )
        db.execute(
            text("UPDATE posts SET feature_state='candidate' WHERE id=:post"), params
        )
    return candidate


def close_candidate(db: Connection, post: int, at: datetime | None = None) -> None:
    # A later restoration must not reuse nominations from before a hide.
    db.execute(
        text("""UPDATE featured_candidates
                SET closed_at=greatest(created_at, coalesce(:at, clock_timestamp()))
                WHERE post_id=:post AND closed_at IS NULL"""),
        {"post": post, "at": at},
    )


def reconcile_votes(
    db: Connection,
    post: int,
    positive: int,
    negative: int,
    at: datetime,
    added_positive: bool,
) -> None:
    # Only a fresh crossing can open a round. An unrelated vote after return
    # or moderation recovery must not re-submit the same rejected evidence.
    if added_positive and positive == THRESHOLD and negative < THRESHOLD:
        if (
            db.scalar(text("SELECT feature_state FROM posts WHERE id=:p"), {"p": post})
            == "normal"
        ):
            open_candidate(db, post, "三张有效正评", at)
    # A nomination remains an independent basis. Recheck its author and
    # current board scope at approval, even if no further vote arrives.
    elif positive < THRESHOLD and db.scalar(
        text("""SELECT 1 FROM featured_candidates c JOIN posts p ON c.post_id=p.id
                WHERE p.id=:post AND p.feature_state='candidate' AND c.closed_at IS NULL
                AND NOT EXISTS (SELECT FROM nominations n WHERE n.candidate_id=c.id)"""),
        {"post": post},
    ):
        close_candidate(db, post, at)
        db.execute(
            text("UPDATE posts SET feature_state='normal' WHERE id=:p"), {"p": post}
        )

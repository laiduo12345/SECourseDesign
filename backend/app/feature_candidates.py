"""Candidate lifecycle. All callers hold the public post lock until commit."""

import json
from datetime import datetime

from sqlalchemy import Connection, text

THRESHOLD = 3

# A restored article inherits its approval. A later, unrelated decision must
# never fall back to an older approval just because one exists in the history.
APPROVAL_JOIN = """
    LEFT JOIN LATERAL (
        SELECT id, action, approval_id FROM featured_decisions
        WHERE post_id=p.id ORDER BY decided_at DESC, id DESC LIMIT 1
    ) last_decision ON p.feature_state='featured'
    LEFT JOIN featured_decisions approval
      ON approval.post_id=p.id AND approval.action='approve'
     AND approval.id=CASE last_decision.action
         WHEN 'approve' THEN last_decision.id
         WHEN 'restore_featured' THEN last_decision.approval_id END
"""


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


def _downrank(
    db: Connection, post: int, positive: int, negative: int, at: datetime
) -> None:
    row = db.execute(
        text(f"""
            SELECT p.feature_state, p.post_version, approval.id AS approval_id, c.id AS candidate_id
            FROM posts p {APPROVAL_JOIN}
            LEFT JOIN featured_candidates c ON c.post_id=p.id AND c.closed_at IS NULL
            WHERE p.id=:post
        """),
        {"post": post},
    ).one()
    if row.feature_state == "downranked":
        return
    reason = f"有效低评达到 {negative} 票，撤出推荐并提交复核。"
    decision = db.scalar(
        text("""INSERT INTO featured_decisions
                (post_id, candidate_id, action, approval_id, reason, decided_at)
                VALUES (:post,:candidate,'downrank',:approval,:reason,:at) RETURNING id"""),
        {
            "post": post,
            "candidate": row.candidate_id,
            "approval": row.approval_id,
            "reason": reason,
            "at": at,
        },
    )
    close_candidate(db, post, at)
    db.execute(
        text("UPDATE posts SET feature_state='downranked' WHERE id=:post"),
        {"post": post},
    )
    before = {
        "featureState": row.feature_state,
        "postVersion": row.post_version,
        "positiveVotes": positive,
        "negativeVotes": negative,
        "approvalId": str(row.approval_id) if row.approval_id else None,
    }
    db.execute(
        text("""INSERT INTO audit_logs
                (task_key,target_kind,target_key,action,before_data,after_data,reason,occurred_at)
                VALUES (:task,'post',:post,'downrank',CAST(:before AS jsonb),
                        CAST(:after AS jsonb),:reason,:at)"""),
        {
            "task": f"downrank/{decision}",
            "post": str(post),
            "before": json.dumps(before),
            "after": json.dumps(
                {"featureState": "downranked", "decisionId": str(decision)}
            ),
            "reason": reason,
            "at": at,
        },
    )


def reconcile_votes(
    db: Connection,
    post: int,
    positive: int,
    negative: int,
    at: datetime,
    added_positive: bool,
    added_negative: bool,
) -> None:
    # A reviewer can reverse a downrank while the three votes still exist.
    # Only a new upward crossing may start another review.
    if added_negative and negative == THRESHOLD:
        _downrank(db, post, positive, negative, at)
        return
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

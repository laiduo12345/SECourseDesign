"""Resource history is append-only. Public posts pin their approved revision."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from sqlalchemy import Connection, text

from .records import Submission


def create(db: Connection, source_id: int | None, data: dict) -> int:
    resource = db.execute(
        text("INSERT INTO resources(source_id) VALUES (:source) RETURNING id"),
        {"source": source_id},
    ).scalar_one()
    _save(db, resource, data)
    return resource


def append_update(
    db: Connection, resource: int, address: int, submission: Submission
) -> int | None:
    """A different feed may link the original but cannot supply its next revision."""
    if not (submission.data.get("title") or "").strip():
        return None
    # The primary URL lock serializes updates. A confirmed alias is evidence
    # for a link only, even if that feed also submitted the original article.
    original = db.execute(
        text("""
            SELECT r.source_id FROM resources r JOIN resource_addresses a ON a.resource_id = r.id
            WHERE r.id = :id AND a.id = :address AND a.address_role = 'primary'
        """),
        {"id": resource, "address": address},
    ).one_or_none()
    if original is None:
        return None
    origin = original.source_id
    if origin is None:
        # If the member/seed won the race, keep its public attribution. The
        # earliest harvest receipt establishes which source can update it.
        origin = db.scalar(
            text("""
                SELECT r.source_id FROM intake_records i JOIN harvest_runs r ON r.id = i.run_id
                WHERE i.resource_id = :id AND i.address_id = :address ORDER BY i.id LIMIT 1
            """),
            {"id": resource, "address": address},
        )
    if origin is not None and origin != submission.source_id:
        return None
    # A new latest revision changes the input of the final similarity scan.
    db.execute(text("SELECT pg_advisory_xact_lock(78, 1)"))
    return _save(db, resource, submission.data)


def _save(db: Connection, resource: int, data: dict) -> int:
    title, summary = data["title"], data.get("summary") or None
    author = data.get("authorName") or None
    published = data.get("publishedAt")
    if published:
        published = datetime.fromisoformat(published).astimezone(UTC)
    # Preserve I1 fingerprints when no attribution/time is available.
    fields = [title, summary]
    if author or published:
        fields.extend([author, published.isoformat() if published else None])
    params = {
        "resource": resource,
        "fingerprint": sha256(json.dumps(fields).encode()).hexdigest(),
        "title": title,
        "summary": summary,
        "author": author,
        "published": published,
    }
    # Historical imports can use a different fingerprint format.
    existing = db.scalar(
        text("""
            SELECT revision FROM resource_versions
            WHERE resource_id = :resource AND title = :title
              AND summary IS NOT DISTINCT FROM :summary
              AND author_name IS NOT DISTINCT FROM :author
              AND published_at IS NOT DISTINCT FROM :published
            ORDER BY revision LIMIT 1
        """),
        params,
    )
    if existing is not None:
        return existing
    return db.execute(
        text("""
            INSERT INTO resource_versions
                (resource_id, revision, fingerprint, title, summary, author_name, published_at)
            SELECT :resource, COALESCE(MAX(revision), 0) + 1, :fingerprint, :title,
                   :summary, :author, :published
            FROM resource_versions WHERE resource_id = :resource
            RETURNING revision
        """),
        params,
    ).scalar_one()

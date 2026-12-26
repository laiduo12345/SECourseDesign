"""I1 database baseline.

The reviewed ``db/schema.sql`` is frozen in ``migrations/sql/0001_i1_baseline.sql``.
This first revision creates the 53-table baseline on an empty database and can
also adopt an existing database that was initialized from the reviewed SQL
before Alembic was introduced (it never drops or recreates existing tables).
"""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0001_i1_baseline"
down_revision = None
branch_labels = None
depends_on = None

BASELINE_SQL = Path(__file__).resolve().parents[1] / "sql" / "0001_i1_baseline.sql"
BASELINE_COLUMNS = 281

# Keep this list in the same order as db/schema.sql.  It is used only to
# distinguish an empty schema from an already-initialized baseline.
BASELINE_TABLES = frozenset(
    {
        "members",
        "profiles",
        "sessions",
        "roles",
        "member_roles",
        "boards",
        "board_grants",
        "account_restrictions",
        "posts",
        "external_drafts",
        "tags",
        "post_tags",
        "comments",
        "answers",
        "adoptions",
        "adoption_requests",
        "publication_actions",
        "bookmarks",
        "browsing_history",
        "follow_authors",
        "follow_tags",
        "request_receipts",
        "sources",
        "source_suggestions",
        "follow_sources",
        "harvest_runs",
        "harvest_items",
        "seed_imports",
        "resources",
        "resource_addresses",
        "resource_versions",
        "candidates",
        "candidate_drafts",
        "candidate_matches",
        "intake_records",
        "intake_decisions",
        "vote_submissions",
        "vote_reviews",
        "personal_filters",
        "featured_candidates",
        "nominations",
        "featured_decisions",
        "featured_lists",
        "placements",
        "reports",
        "moderation_decisions",
        "audit_logs",
        "knowledge_entries",
        "topics",
        "topic_entries",
        "corrections",
        "notification_events",
        "inbox_items",
    }
)

ROLE_ROWS = """
INSERT INTO roles (code, name)
VALUES ('member', '普通成员'), ('moderator', '版主'), ('admin', '管理员')
ON CONFLICT DO NOTHING
"""

# Existing development databases may predate the #67/#74 schema additions.  The
# reviewed standalone upgrade scripts are folded here as idempotent baseline
# adoption steps so `alembic upgrade head` can bring them forward without data
# loss.  The final column-count check below still rejects unknown schemas.
KNOWN_BASELINE_UPGRADES = """
ALTER TABLE posts ADD COLUMN IF NOT EXISTS draft_version integer NOT NULL DEFAULT 1 CHECK (draft_version > 0);
CREATE INDEX IF NOT EXISTS ix_author_drafts ON posts (author_id, updated_at DESC, id DESC) WHERE publication_state IN ('draft','pending');
ALTER TABLE posts ADD COLUMN IF NOT EXISTS post_version integer NOT NULL DEFAULT 1 CHECK (post_version > 0);
"""


def _table_names(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names()) - {"alembic_version"}


def _verify_existing_baseline(bind) -> None:
    rows = bind.exec_driver_sql(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema()"
    ).all()
    baseline_rows = [(row[0], row[1]) for row in rows if row[0] in BASELINE_TABLES]
    if len(baseline_rows) != BASELINE_COLUMNS:
        raise RuntimeError(
            "Existing schema does not match the I1 baseline: "
            f"expected {len(BASELINE_TABLES)} tables/{BASELINE_COLUMNS} columns, "
            f"found {len({row[0] for row in baseline_rows})} tables/"
            f"{len(baseline_rows)} columns. Back up the database and upgrade it "
            "with the migration path for its actual version instead of stamping."
        )


def upgrade() -> None:
    bind = op.get_bind()
    present = _table_names(bind)

    if not (present & BASELINE_TABLES):
        # Fresh, empty database: apply the reviewed baseline DDL.
        sql_text = BASELINE_SQL.read_text(encoding="utf-8")
        bind.exec_driver_sql(sql_text)
    elif BASELINE_TABLES <= present:
        # Existing database initialized from db/schema.sql before Alembic was
        # wired in.  Apply the known idempotent #67/#74 additions when they are
        # missing, then adopt it without touching its data; Alembic records this
        # revision in alembic_version after upgrade() returns.
        bind.exec_driver_sql(KNOWN_BASELINE_UPGRADES)
        _verify_existing_baseline(bind)
    else:
        missing = ", ".join(sorted(BASELINE_TABLES - present))
        raise RuntimeError(
            "Partial or unknown existing schema: missing baseline tables: " + missing
        )

    # Registration already relies on the member role; moderator/admin are needed
    # by the sample data and by later authorization checks.
    bind.exec_driver_sql(ROLE_ROWS)


def downgrade() -> None:
    raise NotImplementedError(
        "The I1 baseline is intentionally irreversible. "
        "Rebuild an isolated test database/schema instead of dropping baseline tables."
    )

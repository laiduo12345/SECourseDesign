"""Keep reviewed metadata separate from immutable intake snapshots."""

from alembic import op

revision = "0004_i2_candidate_review"
down_revision = "0003_i2_match_revision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE resources ADD COLUMN approved_source text")
    op.execute("""
        ALTER TABLE candidates
        ADD COLUMN review_version integer NOT NULL DEFAULT 1 CHECK (review_version > 0),
        ADD COLUMN review_board_id bigint REFERENCES boards,
        ADD COLUMN review_source text,
        ADD COLUMN attribution text
    """)
    op.execute("""
        ALTER TABLE intake_records ADD COLUMN original_candidate_id bigint REFERENCES candidates
    """)


def downgrade() -> None:
    op.drop_column("intake_records", "original_candidate_id")
    op.execute("""
        ALTER TABLE candidates DROP COLUMN attribution, DROP COLUMN review_source,
        DROP COLUMN review_board_id, DROP COLUMN review_version
    """)
    op.drop_column("resources", "approved_source")

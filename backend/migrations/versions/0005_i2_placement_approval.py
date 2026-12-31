"""Pin each new placement to its approval without guessing historical links."""

from alembic import op

revision = "0005_i2_placement_approval"
down_revision = "0004_i2_candidate_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE placements
        ADD COLUMN approval_id bigint,
        ADD FOREIGN KEY (post_id, approval_id) REFERENCES featured_decisions (post_id, id)
    """)


def downgrade() -> None:
    op.drop_column("placements", "approval_id")

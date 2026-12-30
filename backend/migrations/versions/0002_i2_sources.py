"""Add a per-feed default board without inferring one from the legacy domain."""
from alembic import op

revision = "0002_i2_sources"
down_revision = "0001_i1_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = op.get_bind()
    invalid = db.exec_driver_sql(
        "SELECT id FROM sources WHERE reputation NOT BETWEEN 0 AND 100 ORDER BY id LIMIT 20"
    ).scalars().all()
    if invalid:
        raise RuntimeError(
            "Resolve out-of-range reputation (0..100) before upgrading. "
            "First affected source IDs: " + ", ".join(map(str, invalid))
        )
    db.exec_driver_sql("""
        ALTER TABLE sources
        ADD COLUMN default_board_id bigint REFERENCES boards,
        ADD CONSTRAINT sources_reputation_check CHECK (reputation BETWEEN 0 AND 100)
    """)


def downgrade() -> None:
    op.drop_constraint("sources_reputation_check", "sources", type_="check")
    op.drop_column("sources", "default_board_id")

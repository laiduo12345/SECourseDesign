"""Pin the version used for each match. Earlier matches lack that evidence."""

from alembic import op

revision = "0003_i2_match_revision"
down_revision = "0002_i2_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
        ALTER TABLE candidate_matches
        ADD COLUMN matched_revision integer,
        ADD CONSTRAINT fk_match_version FOREIGN KEY (resource_id, matched_revision)
            REFERENCES resource_versions (resource_id, revision)
    """)


def downgrade() -> None:
    op.drop_column("candidate_matches", "matched_revision")

"""Add independent, owner-scoped policy comparison records."""
from alembic import op
import sqlalchemy as sa

revision = "0007_policy_impact"
down_revision = "0006_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("policy_impact_analyses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("old_id", sa.String(36), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("new_id", sa.String(36), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False))


def downgrade():
    op.drop_table("policy_impact_analyses")

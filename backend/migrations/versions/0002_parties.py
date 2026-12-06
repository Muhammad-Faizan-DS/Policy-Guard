"""Contract invitation acceptance and party consent. Existing fixtures accepted."""
from alembic import op
import sqlalchemy as sa

revision = "0002_parties"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("contracts", sa.Column("project_site", sa.Text(), nullable=False, server_default=""))
    op.add_column("contract_parties", sa.Column("accepted", sa.Boolean(), nullable=False, server_default="0"))
    op.add_column("contract_parties", sa.Column("cloud_allowed", sa.Boolean(), nullable=False, server_default="0"))
    op.execute("UPDATE contract_parties SET accepted = 1")


def downgrade():
    with op.batch_alter_table("contract_parties") as batch:
        batch.drop_column("cloud_allowed")
        batch.drop_column("accepted")
    with op.batch_alter_table("contracts") as batch:
        batch.drop_column("project_site")

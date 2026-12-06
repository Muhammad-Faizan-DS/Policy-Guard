"""Add review provenance and immutable revision lineage to existing records."""
from alembic import op
import sqlalchemy as sa

revision='0005_reviews'
down_revision='0004_audits'
branch_labels=None
depends_on=None


def upgrade():
    # SQLite supports nullable REFERENCES columns without rebuilding referenced
    # tables, preserving existing records and their foreign-key relationships.
    op.execute('ALTER TABLE contract_versions ADD COLUMN parent_version_id VARCHAR(36) REFERENCES contract_versions(id) ON DELETE RESTRICT')
    op.add_column('contract_versions',sa.Column('carried_finding_ids',sa.JSON(),nullable=False,server_default='[]'))
    op.execute('ALTER TABLE decisions ADD COLUMN party_id VARCHAR(36) REFERENCES contract_parties(id) ON DELETE RESTRICT')
    op.add_column('decisions',sa.Column('source_ids',sa.JSON(),nullable=False,server_default='[]'))
    for name,type_,default in [('state',sa.String(30),'queued'),('before_text',sa.Text(),''),('proposed_text',sa.Text(),''),('model_run_ids',sa.JSON(),'[]')]:
        op.add_column('revision_drafts',sa.Column(name,type_,nullable=False,server_default=default))
    op.execute('ALTER TABLE revision_drafts ADD COLUMN accepted_by VARCHAR(36) REFERENCES users(id) ON DELETE RESTRICT')
    for table,column,target in [('contract_versions','parent_version_id','contract_versions'),('decisions','party_id','contract_parties'),('revision_drafts','accepted_by','users')]:
        op.create_index('ix_'+table+'_'+column,table,[column])


def downgrade():
    raise RuntimeError('Review history is immutable; restore a reviewed backup instead of dropping it')

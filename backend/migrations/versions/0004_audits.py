"""Immutable audit bundles, per-run source inventory and persisted quota clock."""
from alembic import op
import sqlalchemy as sa

revision='0004_audits'
down_revision='0003_sources'
branch_labels=None
depends_on=None


def record():
    return [sa.Column('id',sa.String(36),primary_key=True),sa.Column('created_at',sa.Float(),nullable=False)]


def upgrade():
    op.create_table('version_sources',*record(),
        sa.Column('contract_version_id',sa.String(36),sa.ForeignKey('contract_versions.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('document_version_id',sa.String(36),sa.ForeignKey('document_versions.id',ondelete='RESTRICT'),nullable=False),
        sa.UniqueConstraint('contract_version_id','document_version_id'))
    for name in ('contract_version_id','document_version_id'):
        op.create_index('ix_version_sources_'+name,'version_sources',[name])
    op.create_table('extraction_sections',*record(),
        sa.Column('audit_run_id',sa.String(36),sa.ForeignKey('audit_runs.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('source_section_id',sa.String(36),sa.ForeignKey('source_sections.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('state',sa.String(30),nullable=False),sa.Column('reason',sa.Text(),nullable=False),
        sa.UniqueConstraint('audit_run_id','source_section_id'))
    for name in ('audit_run_id','source_section_id'):
        op.create_index('ix_extraction_sections_'+name,'extraction_sections',[name])
    op.create_table('provider_quotas',sa.Column('provider',sa.String(40),primary_key=True),
        sa.Column('next_allowed_at',sa.Float(),nullable=False))
    with op.batch_alter_table('policy_requirements') as batch:
        batch.add_column(sa.Column('audit_run_id',sa.String(36),nullable=True))
        batch.create_foreign_key('fk_policy_requirements_audit_run_id_audit_runs','audit_runs',['audit_run_id'],['id'],ondelete='RESTRICT')
        batch.create_index('ix_policy_requirements_audit_run_id',['audit_run_id'])


def downgrade():
    with op.batch_alter_table('policy_requirements') as batch:
        batch.drop_index('ix_policy_requirements_audit_run_id')
        batch.drop_constraint('fk_policy_requirements_audit_run_id_audit_runs',type_='foreignkey')
        batch.drop_column('audit_run_id')
    for name in ('provider_quotas','extraction_sections','version_sources'):
        op.drop_table(name)

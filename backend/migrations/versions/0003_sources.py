"""Immutable source metadata and complete section inventory."""
from alembic import op
import sqlalchemy as sa

revision="0003_sources"
down_revision="0002_parties"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column('document_versions',sa.Column('filename',sa.String(200),nullable=False,server_default=''))
    op.add_column('document_versions',sa.Column('parse_error',sa.String(100)))
    op.add_column('document_versions',sa.Column('index_state',sa.String(30),nullable=False,server_default='pending'))
    op.add_column('document_versions',sa.Column('parser_version',sa.String(50)))
    op.create_table('source_sections',
        sa.Column('id',sa.String(36),primary_key=True),sa.Column('created_at',sa.Float(),nullable=False),
        sa.Column('document_version_id',sa.String(36),sa.ForeignKey('document_versions.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('ordinal',sa.Integer(),nullable=False),sa.Column('location',sa.JSON(),nullable=False),
        sa.Column('text',sa.Text(),nullable=False),
        sa.Column('inventory_state',sa.String(30),nullable=False,server_default='not_processed'),
        sa.UniqueConstraint('document_version_id','ordinal'))
    op.create_index('ix_source_sections_document_version_id','source_sections',['document_version_id'])


def downgrade():
    op.drop_table('source_sections')
    with op.batch_alter_table('document_versions') as batch:
        for column in ('parser_version','index_state','parse_error','filename'):
            batch.drop_column(column)

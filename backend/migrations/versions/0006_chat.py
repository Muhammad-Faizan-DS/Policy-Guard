"""Owner-private, access-scoped chat provenance on existing records."""
from alembic import op
import sqlalchemy as sa
revision='0006_chat'
down_revision='0005_reviews'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('chat_threads',sa.Column('scope_fingerprint',sa.String(64),nullable=False,server_default=''))
    op.add_column('chat_messages',sa.Column('answer_metadata',sa.JSON(),nullable=False,server_default='{}'))

def downgrade():
    raise RuntimeError('Preserve chat history; restore a reviewed backup instead.')

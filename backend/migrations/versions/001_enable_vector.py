"""Enable pgvector for future document embeddings."""

from alembic import op

revision = "001_enable_vector"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # Do not drop a potentially shared extension.
    pass

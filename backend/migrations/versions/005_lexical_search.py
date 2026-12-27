"""Index English lexical search over chunk content."""

import sqlalchemy as sa
from alembic import op

revision = "005_lexical_search"
down_revision = "004_qwen_dimensions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "CREATE INDEX ix_chunks_content_fts ON document_chunks "
            "USING gin (to_tsvector('english'::regconfig, content))"
        )
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_content_fts", table_name="document_chunks")

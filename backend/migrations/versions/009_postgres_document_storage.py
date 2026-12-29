"""Store original document files in PostgreSQL."""

import sqlalchemy as sa
from alembic import op

revision = "009_postgres_document_storage"
down_revision = "008_conversation_titles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_files",
        sa.Column("storage_key", sa.String(length=500), primary_key=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("document_files")

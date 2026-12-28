"""Add editable conversation titles."""

import sqlalchemy as sa
from alembic import op

revision = "008_conversation_titles"
down_revision = "007_message_ordering"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("title", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "title")

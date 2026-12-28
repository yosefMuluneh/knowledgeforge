"""Add editable conversation titles and name existing chats from their first prompt."""

import sqlalchemy as sa
from alembic import op

revision = "008_conversation_titles"
down_revision = "007_message_ordering"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("title", sa.String(length=120), nullable=True))
    op.execute("""
        UPDATE conversations AS conversation
        SET title = LEFT(
            NULLIF(BTRIM((
                SELECT message.content
                FROM conversation_messages AS message
                WHERE message.conversation_id = conversation.id
                  AND message.role = 'user'
                ORDER BY message.sequence_number
                LIMIT 1
            )), ''),
            120
        )
    """)


def downgrade() -> None:
    op.drop_column("conversations", "title")

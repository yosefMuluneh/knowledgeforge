"""Add deterministic conversation message ordering."""

import sqlalchemy as sa
from alembic import op

revision = "007_message_ordering"
down_revision = "006_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversation_messages",
        sa.Column("sequence_number", sa.Integer(), nullable=True),
    )

    op.execute("""
        WITH ranked AS (
            SELECT id,
                   row_number() OVER (
                       PARTITION BY conversation_id
                       ORDER BY created_at, id
                   ) AS seq
            FROM conversation_messages
        )
        UPDATE conversation_messages AS m
        SET sequence_number = ranked.seq
        FROM ranked
        WHERE m.id = ranked.id
    """)

    op.alter_column(
        "conversation_messages",
        "sequence_number",
        existing_type=sa.Integer(),
        nullable=False,
    )

    op.create_unique_constraint(
        "uq_conversation_messages_sequence",
        "conversation_messages",
        ["conversation_id", "sequence_number"],
    )
    op.create_check_constraint(
        "ck_conversation_messages_sequence",
        "conversation_messages",
        "sequence_number > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_conversation_messages_sequence",
        "conversation_messages",
        type_="check",
    )
    op.drop_constraint(
        "uq_conversation_messages_sequence",
        "conversation_messages",
        type_="unique",
    )
    op.drop_column("conversation_messages", "sequence_number")

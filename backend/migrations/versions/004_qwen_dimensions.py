"""Resize empty embedding storage for Qwen; never silently discard vectors."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "004_qwen_dimensions"
down_revision = "003_chunk_embeddings"
branch_labels = None
depends_on = None


def resize_embeddings(dimensions: int) -> None:
    connection = op.get_bind()
    # Prevent concurrent writes between the check and the type change.
    connection.execute(sa.text("LOCK TABLE document_chunks IN ACCESS EXCLUSIVE MODE"))
    has_vectors = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM document_chunks WHERE embedding IS NOT NULL)")
    ).scalar_one()
    if has_vectors:
        raise RuntimeError(
            "Existing embeddings must be backed up and explicitly cleared before resizing."
        )
    op.drop_index("ix_chunks_embedding_cosine", table_name="document_chunks")
    op.alter_column(
        "document_chunks",
        "embedding",
        type_=Vector(dimensions),
        existing_type=Vector(1536 if dimensions == 1024 else 1024),
        existing_nullable=True,
    )
    op.create_index(
        "ix_chunks_embedding_cosine",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def upgrade() -> None:
    resize_embeddings(1024)


def downgrade() -> None:
    resize_embeddings(1536)

"""Add nullable embeddings for existing chunks and cosine search."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "003_chunk_embeddings"
down_revision = "002_document_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("document_chunks", sa.Column("embedding", Vector(1536), nullable=True))
    op.add_column("document_chunks", sa.Column("embedding_model", sa.String(500), nullable=True))
    op.create_index(
        "ix_chunks_embedding_cosine",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_embedding_cosine", table_name="document_chunks")
    op.drop_column("document_chunks", "embedding_model")
    op.drop_column("document_chunks", "embedding")

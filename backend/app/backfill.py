"""Backfill legacy completed documents: uv run python -m app.backfill."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.embeddings import EmbeddingProvider, get_embedding_provider, validate_vectors
from app.models import Document, DocumentChunk


def backfill(
    session: Session, provider: EmbeddingProvider, workspace_id: UUID | None = None
) -> int:
    statement = (
        select(DocumentChunk)
        .join(Document)
        .where(Document.status == "completed", DocumentChunk.embedding.is_(None))
    )
    if workspace_id is not None:
        statement = statement.where(Document.workspace_id == workspace_id)
    chunks = session.scalars(
        statement.order_by(DocumentChunk.id).with_for_update(of=DocumentChunk, skip_locked=True)
    ).all()
    for start in range(0, len(chunks), 32):
        batch = chunks[start : start + 32]
        vectors = provider.embed([chunk.content for chunk in batch])
        validate_vectors(vectors, len(batch))
        for chunk, vector in zip(batch, vectors, strict=True):
            chunk.embedding = vector
            chunk.embedding_model = provider.model_id
    session.commit()
    return len(chunks)


if __name__ == "__main__":
    with Session(engine) as session:
        print(f"Backfilled {backfill(session, get_embedding_provider())} chunks")

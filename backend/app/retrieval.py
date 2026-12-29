"""Workspace-scoped cosine retrieval over completed documents."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.embeddings import EmbeddingProvider, validate_vectors
from app.models import Document, DocumentChunk


def search_chunks(
    session: Session,
    workspace_id: UUID,
    query: str,
    limit: int,
    provider: EmbeddingProvider,
    document_id: UUID | None = None,
) -> list[dict]:
    embed_query = getattr(provider, "embed_query", None)
    vectors = [embed_query(query)] if callable(embed_query) else provider.embed([query])
    validate_vectors(vectors, 1)
    distance = DocumentChunk.embedding.cosine_distance(vectors[0]).label("distance")
    statement = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            distance,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.workspace_id == workspace_id,
            Document.status == "completed",
            DocumentChunk.embedding.is_not(None),
            DocumentChunk.embedding_model == provider.model_id,
        )
    )
    if document_id is not None:
        statement = statement.where(DocumentChunk.document_id == document_id)
    rows = session.execute(statement.order_by(distance, DocumentChunk.id).limit(limit)).mappings()
    return [dict(row) for row in rows]

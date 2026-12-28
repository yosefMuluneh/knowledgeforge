"""Lexical retrieval and reciprocal rank fusion for workspace-scoped chunks."""

from uuid import UUID

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.embeddings import EmbeddingProvider
from app.models import Document, DocumentChunk
from app.reranking import Reranker, rerank
from app.retrieval import search_chunks


def lexical_search(
    session: Session,
    workspace_id: UUID,
    query: str,
    limit: int,
    document_id: UUID | None = None,
) -> list[dict]:
    if not query.strip():
        return []
    config = literal_column("'english'::regconfig")
    vector = func.to_tsvector(config, DocumentChunk.content)
    terms = func.websearch_to_tsquery(config, query)
    rank = func.ts_rank_cd(vector, terms).label("lexical_score")
    statement = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            rank,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.workspace_id == workspace_id,
            Document.status == "completed",
            vector.op("@@")(terms),
        )
    )
    if document_id is not None:
        statement = statement.where(DocumentChunk.document_id == document_id)
    rows = session.execute(
        statement.order_by(rank.desc(), DocumentChunk.id).limit(limit)
    ).mappings()
    return [dict(row) for row in rows]


def reciprocal_rank_fusion(lists: list[list[dict]], limit: int, k: int = 60) -> list[dict]:
    if k < 1 or limit < 1:
        raise ValueError("k and limit must be positive")
    hits: dict[UUID, dict] = {}
    for ranked in lists:
        seen = set()
        for rank, row in enumerate(ranked, start=1):
            key = row["id"]
            if key in seen:
                continue
            seen.add(key)
            hit = hits.setdefault(key, {"id": key, "rrf_score": 0.0})
            hit.update({name: value for name, value in row.items() if name != "rrf_score"})
            hit["rrf_score"] += 1 / (k + rank)
    return sorted(hits.values(), key=lambda row: (-row["rrf_score"], str(row["id"])))[:limit]


def hybrid_search(
    session: Session,
    workspace_id: UUID,
    query: str,
    limit: int,
    provider: EmbeddingProvider,
    reranker: Reranker | None = None,
    document_id: UUID | None = None,
) -> list[dict]:
    candidates = min(100, max(20, limit * 2))
    semantic = search_chunks(
        session, workspace_id, query, candidates, provider, document_id
    )
    lexical = lexical_search(session, workspace_id, query, candidates, document_id)
    fused = reciprocal_rank_fusion([semantic, lexical], candidates if reranker else limit)
    return rerank(query, fused, reranker, limit) if reranker else fused

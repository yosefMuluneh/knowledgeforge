"""Document processing service; callable from a worker or a synchronous runner."""

from uuid import UUID

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.chunking import chunk_pages
from app.embeddings import EmbeddingProvider, get_embedding_provider, validate_vectors
from app.models import Document, DocumentChunk
from app.pdf import PdfParsingError, extract_pdf_pages
from app.storage import DocumentStorage


class DocumentNotFoundError(Exception):
    pass


class DocumentStateError(Exception):
    pass


def process_document(
    session: Session,
    storage: DocumentStorage,
    document_id: UUID,
    provider: EmbeddingProvider | None = None,
) -> None:
    document = session.get(Document, document_id)
    if document is None:
        raise DocumentNotFoundError
    key = document.storage_key
    claimed = session.execute(
        update(Document)
        .where(Document.id == document_id, Document.status.in_(["pending", "failed"]))
        .values(status="processing", error_message=None)
    )
    if claimed.rowcount != 1:
        session.rollback()
        raise DocumentStateError("Document is not available for processing")
    session.commit()

    try:
        pages = extract_pdf_pages(storage.read(key))
        chunks = chunk_pages(pages)
        provider = provider or get_embedding_provider()
        vectors = []
        for start in range(0, len(chunks), 32):
            batch = chunks[start : start + 32]
            embedded = provider.embed([chunk.content for chunk in batch])
            validate_vectors(embedded, len(batch))
            vectors.extend(embedded)
        session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        session.add_all(
            DocumentChunk(
                document_id=document_id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                content=chunk.content,
                embedding=vector,
                embedding_model=provider.model_id,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        session.execute(
            update(Document).where(Document.id == document_id).values(status="completed")
        )
        session.commit()
    except Exception as exc:
        session.rollback()
        # Do not expose internal paths or raw exceptions through document status.
        message = str(exc) if isinstance(exc, PdfParsingError) else "Document processing failed"
        session.execute(
            update(Document)
            .where(Document.id == document_id)
            .values(status="failed", error_message=message)
        )
        session.commit()
        raise

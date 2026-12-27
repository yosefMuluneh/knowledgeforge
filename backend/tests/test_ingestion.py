from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.embeddings import EMBEDDING_DIMENSIONS
from app.ingestion import DocumentNotFoundError, DocumentStateError, process_document
from app.models import Document, DocumentChunk, Workspace
from app.pdf import PdfPage, PdfParsingError
from app.storage import LocalDocumentStorage


class FakeEmbeddings:
    model_id = "test-model"

    def embed(self, texts):
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for _ in texts]


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    monkeypatch.setattr("app.ingestion.get_embedding_provider", FakeEmbeddings)


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
                yield db
        finally:
            transaction.rollback()


def make_document(session, storage, content=b"example"):
    workspace = Workspace(name="Ingestion")
    session.add(workspace)
    session.flush()
    key = f"{uuid4()}.pdf"
    storage.save(key, content)
    document = Document(workspace_id=workspace.id, filename="test.pdf", storage_key=key)
    session.add(document)
    session.commit()
    return document


def test_process_document(session: Session, tmp_path: Path, monkeypatch):
    storage = LocalDocumentStorage(tmp_path)
    document = make_document(session, storage)
    monkeypatch.setattr(
        "app.ingestion.extract_pdf_pages",
        lambda content: [PdfPage(1, "First page"), PdfPage(2, "Second page")],
    )
    process_document(session, storage, document.id)
    session.refresh(document)
    assert document.status == "completed"
    assert document.error_message is None
    chunks = session.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_index)
    ).all()
    assert [(c.chunk_index, c.page_number, c.content) for c in chunks] == [
        (0, 1, "First page"),
        (1, 2, "Second page"),
    ]
    assert all(c.embedding is not None and c.embedding_model == "test-model" for c in chunks)
    with pytest.raises(DocumentStateError):
        process_document(session, storage, document.id)


def test_failed_processing_can_retry(session: Session, tmp_path: Path, monkeypatch):
    storage = LocalDocumentStorage(tmp_path)
    document = make_document(session, storage)
    with pytest.raises(PdfParsingError):
        process_document(session, storage, document.id)
    session.refresh(document)
    assert document.status == "failed"
    assert document.error_message
    monkeypatch.setattr(
        "app.ingestion.extract_pdf_pages", lambda content: [PdfPage(1, "Recovered")]
    )
    process_document(session, storage, document.id)
    session.refresh(document)
    assert document.status == "completed"
    assert document.error_message is None


def test_missing_document(session: Session, tmp_path: Path):
    with pytest.raises(DocumentNotFoundError):
        process_document(session, LocalDocumentStorage(tmp_path), uuid4())

from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk, Workspace


@pytest.fixture
def db_session() -> Iterator[Session]:
    engine = create_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_workspace_document_and_chunks(db_session: Session) -> None:
    workspace = Workspace(name="Research")
    document = Document(filename="report.pdf", storage_key="test/report.pdf")
    workspace.documents.append(document)
    document.chunks.append(DocumentChunk(chunk_index=0, page_number=1, content="First page"))
    db_session.add(workspace)
    db_session.flush()
    workspace_id, document_id = workspace.id, document.id
    db_session.expire_all()

    stored = db_session.get(Workspace, workspace_id)
    assert stored is not None
    assert stored.documents[0].id == document_id
    assert stored.documents[0].status == "pending"
    assert stored.documents[0].chunks[0].page_number == 1
    assert stored.documents[0].chunks[0].content == "First page"


def test_workspace_delete_cascades(db_session: Session) -> None:
    workspace = Workspace(name="Temporary")
    document = Document(filename="report.pdf", storage_key="test/delete.pdf")
    chunk = DocumentChunk(chunk_index=0, page_number=1, content="Text")
    workspace.documents.append(document)
    document.chunks.append(chunk)
    db_session.add(workspace)
    db_session.flush()
    document_id, chunk_id = document.id, chunk.id
    db_session.expire_all()
    db_session.delete(workspace)
    db_session.flush()
    assert db_session.get(Document, document_id) is None
    assert db_session.get(DocumentChunk, chunk_id) is None


def test_invalid_document_status_rejected(db_session: Session) -> None:
    workspace = Workspace(name="Status validation")
    db_session.add(workspace)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            Document(
                workspace_id=workspace.id,
                filename="invalid.pdf",
                storage_key="test/invalid.pdf",
                status="unknown",
            )
        )
        db_session.flush()


def test_invalid_chunk_page_rejected(db_session: Session) -> None:
    workspace = Workspace(name="Page validation")
    document = Document(filename="report.pdf", storage_key="test/page.pdf")
    workspace.documents.append(document)
    db_session.add(workspace)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            DocumentChunk(document_id=document.id, chunk_index=0, page_number=0, content="Text")
        )
        db_session.flush()


def test_duplicate_chunk_index_rejected(db_session: Session) -> None:
    workspace = Workspace(name="Index validation")
    document = Document(filename="report.pdf", storage_key="test/index.pdf")
    workspace.documents.append(document)
    document.chunks.append(DocumentChunk(chunk_index=0, page_number=1, content="First"))
    db_session.add(workspace)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            DocumentChunk(document_id=document.id, chunk_index=0, page_number=2, content="Second")
        )
        db_session.flush()

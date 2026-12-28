from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.backfill import backfill
from app.database import engine
from app.embeddings import EMBEDDING_DIMENSIONS
from app.models import Document, DocumentChunk, Workspace
from app.retrieval import search_chunks


class FakeProvider:
    model_id = "test-model"

    def embed(self, texts):
        return [
            ([0.0, 1.0] if "other" in text else [1.0, 0.0]) + [0.0] * (EMBEDDING_DIMENSIONS - 2)
            for text in texts
        ]


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
                yield db
        finally:
            transaction.rollback()


def add_chunk(session, workspace, content, status="completed", model="test-model"):
    doc = Document(
        workspace_id=workspace.id, filename="test.pdf", storage_key=str(uuid4()), status=status
    )
    session.add(doc)
    session.flush()
    chunk = DocumentChunk(
        document_id=doc.id,
        chunk_index=0,
        page_number=1,
        content=content,
        embedding=FakeProvider().embed([content])[0],
        embedding_model=model,
    )
    session.add(chunk)
    session.flush()
    return chunk


def test_search_scopes_and_ranks(session):
    a, b = Workspace(name="A"), Workspace(name="B")
    session.add_all([a, b])
    session.flush()
    best = add_chunk(session, a, "relevant")
    selected = add_chunk(session, a, "other")
    add_chunk(session, a, "other")
    add_chunk(session, b, "relevant")
    add_chunk(session, a, "relevant", status="failed")
    add_chunk(session, a, "relevant", model="different-model")
    rows = search_chunks(session, a.id, "relevant", 5, FakeProvider())
    assert len(rows) == 3
    assert rows[0]["id"] == best.id
    assert rows[0]["distance"] < rows[1]["distance"]
    assert len(search_chunks(session, a.id, "relevant", 1, FakeProvider())) == 1
    scoped = search_chunks(session, a.id, "relevant", 5, FakeProvider(), selected.document_id)
    assert scoped
    assert {row["document_id"] for row in scoped} == {selected.document_id}


def test_backfill_legacy_chunks(session):
    workspace = Workspace(name="Legacy")
    session.add(workspace)
    session.flush()
    chunk = add_chunk(session, workspace, "legacy")
    chunk.embedding = None
    chunk.embedding_model = None
    session.flush()
    assert backfill(session, FakeProvider(), workspace.id) == 1
    assert chunk.embedding_model == "test-model"
    assert backfill(session, FakeProvider(), workspace.id) == 0

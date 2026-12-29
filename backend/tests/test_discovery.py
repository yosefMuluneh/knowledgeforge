from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.database import engine
from app.models import Document, DocumentChunk, Workspace
from app.routes import list_chunks, list_documents, list_workspaces


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
                yield db
        finally:
            transaction.rollback()


def test_discovery_and_workspace_isolation(session):
    a, b = Workspace(name="Discovery A"), Workspace(name="Discovery B")
    session.add_all([a, b])
    session.flush()
    doc = Document(workspace_id=a.id, filename="test.pdf", storage_key=str(uuid4()))
    session.add(doc)
    session.flush()
    chunk = DocumentChunk(document_id=doc.id, chunk_index=0, page_number=1, content="Example")
    session.add(chunk)
    session.flush()

    request = Request(
        {"type": "http", "method": "GET", "path": "/workspaces", "headers": []}
    )
    assert a.id in {w.id for w in list_workspaces(request, session)}
    assert [d.id for d in list_documents(a.id, session)] == [doc.id]
    assert list_documents(b.id, session) == []
    assert [c.id for c in list_chunks(a.id, doc.id, session)] == [chunk.id]
    with pytest.raises(HTTPException) as exc:
        list_chunks(b.id, doc.id, session)
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        list_documents(uuid4(), session)
    assert exc.value.status_code == 404

from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_session
from app.embeddings import EMBEDDING_DIMENSIONS
from app.main import app
from app.models import Document, Workspace
from app.pdf import PdfPage
from app.storage import LocalDocumentStorage
from app.worker import process_next_document, recover_interrupted_documents


class FakeProvider:
    model_id = "test-model"

    def embed(self, texts):
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for _ in texts]


def test_worker_and_status(tmp_path: Path, monkeypatch):
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                workspace = Workspace(name="Worker test")
                other = Workspace(name="Other")
                session.add_all([workspace, other])
                session.flush()
                storage = LocalDocumentStorage(tmp_path)
                key = f"{uuid4()}.pdf"
                storage.save(key, b"example")
                document = Document(workspace_id=workspace.id, filename="test.pdf", storage_key=key)
                session.add(document)
                session.commit()
                monkeypatch.setattr("app.worker.Session", lambda engine: nullcontext(session))
                monkeypatch.setattr("app.worker.get_document_storage", lambda: storage)
                monkeypatch.setattr(
                    "app.ingestion.extract_pdf_pages", lambda _: [PdfPage(1, "Text")]
                )
                monkeypatch.setattr("app.ingestion.get_embedding_provider", FakeProvider)
                app.dependency_overrides[get_session] = lambda: session
                try:
                    with TestClient(app) as client:
                        url = f"/workspaces/{workspace.id}/documents/{document.id}"
                        assert client.get(url).json()["status"] == "pending"
                        assert process_next_document()
                        assert client.get(url).json()["status"] == "completed"
                        assert not process_next_document()
                        assert (
                            client.get(
                                f"/workspaces/{other.id}/documents/{document.id}"
                            ).status_code
                            == 404
                        )

                        document.status = "processing"
                        session.commit()
                        assert recover_interrupted_documents() == 1
                        assert document.status == "pending"
                finally:
                    app.dependency_overrides.clear()
        finally:
            transaction.rollback()

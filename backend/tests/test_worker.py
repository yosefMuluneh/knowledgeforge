from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_session
from app.main import app
from app.models import Document, Workspace
from app.pdf import PdfPage
from app.storage import LocalDocumentStorage
from app.worker import process_next_document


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
                monkeypatch.setattr("app.worker.settings.storage_root", tmp_path)
                monkeypatch.setattr("app.ingestion.extract_pdf_pages", lambda _: [PdfPage(1, "Text")])
                app.dependency_overrides[get_session] = lambda: session
                try:
                    with TestClient(app) as client:
                        url = f"/workspaces/{workspace.id}/documents/{document.id}"
                        assert client.get(url).json()["status"] == "pending"
                        assert process_next_document()
                        assert client.get(url).json()["status"] == "completed"
                        assert not process_next_document()
                        assert client.get(
                            f"/workspaces/{other.id}/documents/{document.id}"
                        ).status_code == 404
                finally:
                    app.dependency_overrides.clear()
        finally:
            transaction.rollback()

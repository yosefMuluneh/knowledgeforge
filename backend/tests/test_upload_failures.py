from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine
from app.documents import store_document
from app.main import app
from app.models import Workspace
from app.storage import LocalDocumentStorage


def test_upload_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_pdf_bytes", 8)
    with TestClient(app) as client:
        response = client.post(
            f"/workspaces/{uuid4()}/documents",
            params={"filename": "report.pdf"},
            content=b"%PDF-1234",
            headers={"content-type": "application/pdf"},
        )
    assert response.status_code == 413


def test_database_failure_removes_stored_file(tmp_path: Path) -> None:
    storage = LocalDocumentStorage(tmp_path)
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                workspace = Workspace(name="Failure test")
                session.add(workspace)
                session.flush()
                workspace_id = workspace.id
                with (
                    patch.object(session, "commit", side_effect=RuntimeError("write failed")),
                    pytest.raises(RuntimeError, match="write failed"),
                ):
                    store_document(session, storage, workspace_id, "report.pdf", b"%PDF-1.7")
                assert not list(tmp_path.rglob("*.pdf"))
        finally:
            transaction.rollback()

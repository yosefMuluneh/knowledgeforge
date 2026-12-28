from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_session
from app.main import app
from app.models import Document
from app.routes import get_storage
from app.storage import LocalDocumentStorage


@pytest.fixture
def upload_client(tmp_path: Path) -> Iterator[TestClient]:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                app.dependency_overrides[get_session] = lambda: session
                app.dependency_overrides[get_storage] = lambda: LocalDocumentStorage(tmp_path)
                try:
                    with TestClient(app) as client:
                        yield client
                finally:
                    app.dependency_overrides.clear()
        finally:
            transaction.rollback()


def test_upload_pdf(upload_client: TestClient, tmp_path: Path) -> None:
    workspace = upload_client.post("/workspaces", json={"name": "Research"})
    assert workspace.status_code == 201
    workspace_id = workspace.json()["id"]
    content = b"%PDF-1.7\nexample"
    response = upload_client.post(
        f"/workspaces/{workspace_id}/documents",
        params={"filename": "report.pdf"},
        content=content,
        headers={"content-type": "application/pdf"},
    )
    assert response.status_code == 201
    document = response.json()
    assert document["workspace_id"] == workspace_id
    assert document["filename"] == "report.pdf"
    assert document["status"] == "pending"
    assert [p.read_bytes() for p in tmp_path.rglob("*.pdf")] == [content]


def test_upload_unknown_workspace(upload_client: TestClient) -> None:
    response = upload_client.post(
        f"/workspaces/{uuid4()}/documents",
        params={"filename": "report.pdf"},
        content=b"%PDF-1.7",
        headers={"content-type": "application/pdf"},
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    ("content_type", "filename", "content", "status"),
    [
        ("text/plain", "report.pdf", b"text", 415),
        ("application/pdf", "report.pdf", b"not a PDF", 422),
        ("application/pdf", "../report.pdf", b"%PDF-1.7", 422),
    ],
)
def test_invalid_upload(
    upload_client: TestClient, content_type: str, filename: str, content: bytes, status: int
) -> None:
    response = upload_client.post(
        f"/workspaces/{uuid4()}/documents",
        params={"filename": filename},
        content=content,
        headers={"content-type": content_type},
    )
    assert response.status_code == status


def test_open_document_pdf_returns_inline_file(
    upload_client: TestClient, tmp_path: Path
) -> None:
    workspace = upload_client.post("/workspaces", json={"name": "Reader"}).json()
    uploaded = upload_client.post(
        f"/workspaces/{workspace['id']}/documents",
        params={"filename": "research report.pdf"},
        content=b"%PDF-1.7\\nexample",
        headers={"content-type": "application/pdf"},
    ).json()
    session = app.dependency_overrides[get_session]()
    document = session.get(Document, uploaded["id"])
    assert document is not None
    document.status = "completed"
    session.commit()

    response = upload_client.get(
        f"/workspaces/{workspace['id']}/documents/{uploaded['id']}/file"
    )

    assert response.status_code == 200
    assert response.content == b"%PDF-1.7\\nexample"
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline;")
    assert response.headers["cache-control"] == "private, no-store"


def test_open_document_pdf_rejects_wrong_workspace(upload_client: TestClient) -> None:
    workspace = upload_client.post("/workspaces", json={"name": "Private"}).json()
    other = upload_client.post("/workspaces", json={"name": "Other"}).json()
    uploaded = upload_client.post(
        f"/workspaces/{workspace['id']}/documents",
        params={"filename": "private.pdf"},
        content=b"%PDF-1.7\\nexample",
        headers={"content-type": "application/pdf"},
    ).json()

    response = upload_client.get(
        f"/workspaces/{other['id']}/documents/{uploaded['id']}/file"
    )

    assert response.status_code == 404


def test_delete_document_removes_record_and_original_file(
    upload_client: TestClient, tmp_path: Path
) -> None:
    workspace = upload_client.post("/workspaces", json={"name": "Cleanup"})
    workspace_id = workspace.json()["id"]
    uploaded = upload_client.post(
        f"/workspaces/{workspace_id}/documents",
        params={"filename": "remove-me.pdf"},
        content=b"%PDF-1.7\\nexample",
        headers={"content-type": "application/pdf"},
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]
    assert len(list(tmp_path.rglob("*.pdf"))) == 1

    session = app.dependency_overrides[get_session]()
    document = session.get(Document, document_id)
    assert document is not None
    document.status = "completed"
    session.commit()

    deleted = upload_client.delete(f"/workspaces/{workspace_id}/documents/{document_id}")

    assert deleted.status_code == 204
    assert upload_client.get(f"/workspaces/{workspace_id}/documents").json() == []
    assert list(tmp_path.rglob("*.pdf")) == []


def test_delete_document_rejects_wrong_workspace(upload_client: TestClient) -> None:
    first = upload_client.post("/workspaces", json={"name": "First"}).json()
    second = upload_client.post("/workspaces", json={"name": "Second"}).json()
    uploaded = upload_client.post(
        f"/workspaces/{first['id']}/documents",
        params={"filename": "private.pdf"},
        content=b"%PDF-1.7\\nexample",
        headers={"content-type": "application/pdf"},
    ).json()

    response = upload_client.delete(f"/workspaces/{second['id']}/documents/{uploaded['id']}")

    assert response.status_code == 404

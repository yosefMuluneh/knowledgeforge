from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.database import get_session
from app.embeddings import get_embedding_provider
from app.llm import get_llm_provider
from app.main import app


@pytest.fixture
def ask_client():
    session = Mock()
    session.get.return_value = Mock()
    llm = Mock()
    embedding = Mock()

    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_embedding_provider] = lambda: embedding
    app.dependency_overrides[get_llm_provider] = lambda: llm

    try:
        with TestClient(app) as client:
            yield client, session, llm, embedding
    finally:
        app.dependency_overrides.clear()


def test_ask_returns_citations(ask_client):
    client, session, llm, embedding = ask_client
    workspace_id, chunk_id, document_id = uuid4(), uuid4(), uuid4()
    hits = [
        {
            "id": chunk_id,
            "document_id": document_id,
            "filename": "report.pdf",
            "page_number": 2,
            "content": "Revenue increased by 15%.",
        }
    ]
    llm.generate.return_value = "Revenue increased by 15% [S1]."

    with patch("app.routes.hybrid_search", return_value=hits) as search:
        response = client.post(
            f"/workspaces/{workspace_id}/ask",
            json={"query": "How did revenue change?"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Revenue increased by 15% [S1].",
        "abstained": False,
        "citations": [
            {
                "source_id": "S1",
                "chunk_id": str(chunk_id),
                "document_id": str(document_id),
                "filename": "report.pdf",
                "page_number": 2,
            }
        ],
    }
    search.assert_called_once_with(
        session, workspace_id, "How did revenue change?", 5, embedding, None, None
    )


def test_ask_unknown_workspace(ask_client):
    client, session, llm, _ = ask_client
    session.get.return_value = None

    response = client.post(f"/workspaces/{uuid4()}/ask", json={"query": "Hello"})

    assert response.status_code == 404
    llm.generate.assert_not_called()


def test_ask_blank_query(ask_client):
    client, _, _, _ = ask_client
    response = client.post(f"/workspaces/{uuid4()}/ask", json={"query": "   "})
    assert response.status_code == 422


def test_ask_no_evidence(ask_client):
    client, _, llm, _ = ask_client

    with patch("app.routes.hybrid_search", return_value=[]):
        response = client.post(f"/workspaces/{uuid4()}/ask", json={"query": "Hello"})

    assert response.status_code == 200
    assert response.json()["abstained"] is True
    assert response.json()["citations"] == []
    llm.generate.assert_not_called()


def test_ask_retrieval_failure(ask_client):
    client, _, llm, _ = ask_client

    with patch("app.routes.hybrid_search", side_effect=RuntimeError("unavailable")):
        response = client.post(f"/workspaces/{uuid4()}/ask", json={"query": "Hello"})

    assert response.status_code == 503
    llm.generate.assert_not_called()


def test_ask_invalid_rerank_mode(ask_client):
    client, _, _, _ = ask_client
    response = client.post(
        f"/workspaces/{uuid4()}/ask",
        json={"query": "Hello", "mode": "lexical", "rerank": True},
    )
    assert response.status_code == 422


def test_ask_restricts_retrieval_to_selected_document(ask_client):
    from types import SimpleNamespace

    client, session, llm, embedding = ask_client
    workspace_id, document_id, chunk_id = uuid4(), uuid4(), uuid4()
    session.get.side_effect = [
        Mock(),
        SimpleNamespace(workspace_id=workspace_id, status="completed"),
    ]
    llm.generate.return_value = "The project started in 2021 [S1]."
    hits = [
        {
            "id": chunk_id,
            "document_id": document_id,
            "filename": "selected.pdf",
            "page_number": 1,
            "content": "The project started in 2021.",
        }
    ]

    with patch("app.routes.hybrid_search", return_value=hits) as search:
        response = client.post(
            f"/workspaces/{workspace_id}/ask",
            json={"query": "When did the project start?", "document_id": str(document_id)},
        )

    assert response.status_code == 200
    assert response.json()["citations"][0]["document_id"] == str(document_id)
    search.assert_called_once_with(
        session, workspace_id, "When did the project start?", 5, embedding, None, document_id
    )


def test_ask_rejects_document_that_is_not_ready(ask_client):
    from types import SimpleNamespace

    client, session, llm, _ = ask_client
    workspace_id, document_id = uuid4(), uuid4()
    session.get.side_effect = [
        Mock(),
        SimpleNamespace(workspace_id=workspace_id, status="processing"),
    ]

    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"query": "What is in this file?", "document_id": str(document_id)},
    )

    assert response.status_code == 409
    llm.generate.assert_not_called()

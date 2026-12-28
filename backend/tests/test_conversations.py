from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.database import get_session
from app.embeddings import get_embedding_provider
from app.llm import get_llm_provider
from app.main import app
from app.models import ConversationMessage
from app.routes import AskResponse, CitationResponse


@pytest.fixture
def conversation_client():
    session = Mock()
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


def test_create_conversation_unknown_workspace(conversation_client):
    client, session, _, _ = conversation_client
    session.get.return_value = None

    response = client.post(f"/workspaces/{uuid4()}/conversations")

    assert response.status_code == 404
    session.add.assert_not_called()
    session.commit.assert_not_called()


def test_list_conversations_unknown_workspace(conversation_client):
    client, session, _, _ = conversation_client
    session.get.return_value = None

    response = client.get(f"/workspaces/{uuid4()}/conversations")

    assert response.status_code == 404


def test_cross_workspace_conversation_rejected(conversation_client):
    client, session, llm, _ = conversation_client
    session.scalar.return_value = None
    workspace_id, conversation_id = uuid4(), uuid4()

    base = f"/workspaces/{workspace_id}/conversations/{conversation_id}"

    assert client.get(f"{base}/messages").status_code == 404

    response = client.post(f"{base}/ask", json={"query": "Hello"})

    assert response.status_code == 404
    llm.generate.assert_not_called()
    session.commit.assert_not_called()


def test_ask_persists_ordered_messages_and_citations(conversation_client):
    client, session, _, _ = conversation_client
    workspace_id, conversation_id = uuid4(), uuid4()

    citation = CitationResponse(
        source_id="S1",
        chunk_id=uuid4(),
        document_id=uuid4(),
        filename="report.pdf",
        page_number=2,
    )

    result = AskResponse(
        answer="Revenue increased by 15% [S1].",
        abstained=False,
        citations=[citation],
    )

    session.scalar.side_effect = [Mock(), Mock(), 4]
    saved = []

    def capture_messages(messages):
        saved.extend(messages)

    def assign_ids():
        for message in saved:
            message.id = uuid4()

    session.add_all.side_effect = capture_messages
    session.flush.side_effect = assign_ids

    with patch("app.routes.ask_workspace", return_value=result):
        response = client.post(
            f"/workspaces/{workspace_id}/conversations/{conversation_id}/ask",
            json={"query": "  How did revenue change?  "},
        )

    assert response.status_code == 200
    body = response.json()

    assert body["conversation_id"] == str(conversation_id)
    assert body["answer"] == result.answer
    assert body["citations"] == [citation.model_dump(mode="json")]

    assert len(saved) == 2
    user, assistant = saved

    assert isinstance(user, ConversationMessage)
    assert user.role == "user"
    assert user.sequence_number == 5
    assert user.content == "How did revenue change?"

    assert assistant.role == "assistant"
    assert assistant.sequence_number == 6
    assert assistant.content == result.answer
    assert assistant.abstained is False
    assert assistant.citations == [citation.model_dump(mode="json")]

    assert body["user_message_id"] == str(user.id)
    assert body["assistant_message_id"] == str(assistant.id)
    session.commit.assert_called_once()


def test_abstention_is_persisted(conversation_client):
    client, session, _, _ = conversation_client
    workspace_id, conversation_id = uuid4(), uuid4()

    result = AskResponse(
        answer="I don't have enough evidence in the provided documents to answer.",
        abstained=True,
        citations=[],
    )

    session.scalar.side_effect = [Mock(), Mock(), None]
    saved = []
    session.add_all.side_effect = lambda messages: saved.extend(messages)

    def assign_ids():
        for message in saved:
            message.id = uuid4()

    session.flush.side_effect = assign_ids

    with patch("app.routes.ask_workspace", return_value=result):
        response = client.post(
            f"/workspaces/{workspace_id}/conversations/{conversation_id}/ask",
            json={"query": "Unknown topic"},
        )

    assert response.status_code == 200
    assert response.json()["abstained"] is True
    assert saved[0].sequence_number == 1
    assert saved[1].sequence_number == 2
    assert saved[1].abstained is True
    assert saved[1].citations == []
    session.commit.assert_called_once()


def test_generation_failure_does_not_save_messages(conversation_client):
    client, session, _, _ = conversation_client
    session.scalar.return_value = Mock()

    with patch(
        "app.routes.ask_workspace",
        side_effect=HTTPException(
            status_code=503,
            detail="Answer generation unavailable",
        ),
    ):
        response = client.post(
            f"/workspaces/{uuid4()}/conversations/{uuid4()}/ask",
            json={"query": "Hello"},
        )

    assert response.status_code == 503
    session.add_all.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()


def test_create_conversation(conversation_client):
    from datetime import UTC, datetime

    client, session, _, _ = conversation_client
    workspace_id = uuid4()
    conversation_id = uuid4()

    def assign_defaults(conversation):
        conversation.id = conversation_id
        conversation.created_at = datetime.now(UTC)

    session.add.side_effect = assign_defaults

    response = client.post(f"/workspaces/{workspace_id}/conversations")

    assert response.status_code == 201
    assert response.json()["id"] == str(conversation_id)
    assert response.json()["workspace_id"] == str(workspace_id)
    session.commit.assert_called_once()


def test_list_conversations_scoped_to_workspace(conversation_client):
    from sqlalchemy.dialects import postgresql

    client, session, _, _ = conversation_client
    workspace_id = uuid4()
    session.scalars.return_value = []

    response = client.get(f"/workspaces/{workspace_id}/conversations")

    assert response.status_code == 200
    assert response.json() == []

    statement = session.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert "conversations.workspace_id =" in str(compiled)
    assert workspace_id in compiled.params.values()


def test_message_history_returns_ordered_citations(conversation_client):
    from datetime import UTC, datetime

    client, session, _, _ = conversation_client
    workspace_id, conversation_id = uuid4(), uuid4()

    citation = {
        "source_id": "S1",
        "chunk_id": str(uuid4()),
        "document_id": str(uuid4()),
        "filename": "report.pdf",
        "page_number": 2,
    }

    now = datetime.now(UTC)
    messages = [
        ConversationMessage(
            id=uuid4(),
            conversation_id=conversation_id,
            sequence_number=1,
            role="user",
            content="What changed?",
            abstained=None,
            citations=None,
            created_at=now,
        ),
        ConversationMessage(
            id=uuid4(),
            conversation_id=conversation_id,
            sequence_number=2,
            role="assistant",
            content="Revenue increased [S1].",
            abstained=False,
            citations=[citation],
            created_at=now,
        ),
    ]

    session.scalar.return_value = Mock()
    session.scalars.return_value = messages

    response = client.get(f"/workspaces/{workspace_id}/conversations/{conversation_id}/messages")

    assert response.status_code == 200
    history = response.json()

    assert [m["sequence_number"] for m in history] == [1, 2]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["citations"] is None
    assert history[1]["citations"] == [citation]
    assert history[1]["abstained"] is False

    statement = session.scalars.call_args.args[0]
    assert "ORDER BY conversation_messages.sequence_number" in str(statement)


def test_rename_conversation(conversation_client):
    from datetime import UTC, datetime

    client, session, _, _ = conversation_client
    workspace_id, conversation_id = uuid4(), uuid4()
    conversation = Mock(
        id=conversation_id,
        workspace_id=workspace_id,
        title="Old title",
        created_at=datetime.now(UTC),
    )
    session.scalar.return_value = conversation

    response = client.patch(
        f"/workspaces/{workspace_id}/conversations/{conversation_id}",
        json={"title": "  Quarterly research  "},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Quarterly research"
    assert conversation.title == "Quarterly research"
    session.commit.assert_called_once()


def test_rename_conversation_rejects_blank_title(conversation_client):
    client, session, _, _ = conversation_client
    session.scalar.return_value = Mock()

    response = client.patch(
        f"/workspaces/{uuid4()}/conversations/{uuid4()}",
        json={"title": "   "},
    )

    assert response.status_code == 422
    session.commit.assert_not_called()


def test_delete_conversation(conversation_client):
    client, session, _, _ = conversation_client
    workspace_id, conversation_id = uuid4(), uuid4()
    conversation = Mock()
    session.scalar.return_value = conversation

    response = client.delete(
        f"/workspaces/{workspace_id}/conversations/{conversation_id}"
    )

    assert response.status_code == 204
    session.delete.assert_called_once_with(conversation)
    session.commit.assert_called_once()


def test_delete_unknown_conversation(conversation_client):
    client, session, _, _ = conversation_client
    session.scalar.return_value = None

    response = client.delete(
        f"/workspaces/{uuid4()}/conversations/{uuid4()}"
    )

    assert response.status_code == 404
    session.delete.assert_not_called()
    session.commit.assert_not_called()


def test_first_question_sets_conversation_title(conversation_client):
    client, session, _, _ = conversation_client
    workspace_id, conversation_id = uuid4(), uuid4()
    conversation = Mock(title=None)
    session.scalar.side_effect = [conversation, Mock(), 0]
    saved = []
    session.add_all.side_effect = lambda messages: saved.extend(messages)
    def assign_message_ids():
        for message in saved:
            message.id = uuid4()

    session.flush.side_effect = assign_message_ids

    result = AskResponse(answer="Grounded answer.", abstained=False, citations=[])
    with patch("app.routes.ask_workspace", return_value=result):
        response = client.post(
            f"/workspaces/{workspace_id}/conversations/{conversation_id}/ask",
            json={"query": "  Summarize the quarterly revenue trends  "},
        )

    assert response.status_code == 200
    assert conversation.title == "Summarize the quarterly revenue trends"

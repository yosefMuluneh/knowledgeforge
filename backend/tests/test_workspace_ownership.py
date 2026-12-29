from datetime import UTC, datetime
from uuid import uuid4

from starlette.requests import Request

from app.config import settings
from app.models import Workspace
from app.routes import WorkspaceCreate, create_workspace, list_workspaces


def make_request(user_id):
    request = Request({"type": "http", "method": "POST", "path": "/workspaces", "headers": []})
    request.state.user_id = user_id
    return request


def test_create_workspace_assigns_authenticated_owner(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    user_id = uuid4()
    session = __import__("unittest.mock", fromlist=["Mock"]).Mock()

    def persist(workspace):
        workspace.id = uuid4()
        workspace.created_at = datetime.now(UTC)

    session.add.side_effect = persist

    result = create_workspace(WorkspaceCreate(name="Private workspace"), make_request(user_id), session)

    assert result.name == "Private workspace"
    assert session.add.call_args.args[0].user_id == user_id
    session.commit.assert_called_once()


def test_list_workspaces_filters_by_authenticated_owner(monkeypatch):
    from sqlalchemy.dialects import postgresql
    from unittest.mock import Mock

    monkeypatch.setattr(settings, "auth_enabled", True)
    user_id = uuid4()
    session = Mock()
    session.scalars.return_value = []

    assert list_workspaces(make_request(user_id), session) == []

    statement = session.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "workspaces.user_id =" in str(compiled)
    assert user_id in compiled.params.values()


def test_legacy_mode_keeps_unowned_workspace_behavior(monkeypatch):
    from unittest.mock import Mock

    monkeypatch.setattr(settings, "auth_enabled", False)
    session = Mock()
    session.scalars.return_value = []

    assert list_workspaces(make_request(None), session) == []
    statement = session.scalars.call_args.args[0]
    assert "workspaces.user_id" not in str(statement)
